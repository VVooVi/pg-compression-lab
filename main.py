"""Локальная проверка стенда в отдельном временном кластере."""

import argparse
import ctypes
import shutil
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parent
TOOLS = ROOT / "local-tools"


def postgres_bin():
    path = TOOLS / "pgsql" / "bin"
    if not path.is_dir():
        executable = shutil.which("initdb.exe")
        if not executable:
            raise SystemExit("Нужен PostgreSQL 18 в PATH или local-tools/pgsql")
        path = Path(executable).parent
    if path.as_posix().isascii():
        return path
    buf = ctypes.create_unicode_buffer(32768)
    short_path = ctypes.WinDLL("kernel32", use_last_error=True).GetShortPathNameW
    short_path.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
    short_path.restype = ctypes.c_uint32
    length = short_path(str(path), buf, len(buf))
    if length == 0:
        raise ctypes.WinError(ctypes.get_last_error())
    if length >= len(buf):
        raise OSError("Слишком длинный путь к PostgreSQL")
    return Path(buf.value)


def main():
    python = TOOLS / "python" / "python.exe"
    if python.is_file() and not python.samefile(sys.executable):
        command = [str(python), "-B", "-X", "utf8", str(ROOT / "main.py"), *sys.argv[1:]]
        raise SystemExit(subprocess.call(command, cwd=ROOT))

    from src.generate import add_options
    parser = argparse.ArgumentParser()
    parser.add_argument("--bench", action="store_true")
    parser.add_argument("--no-pause", action="store_true")
    parser.add_argument("groups", nargs="*")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--performance", action="store_true")
    parser.add_argument("--runs", type=int, default=3)
    from src.adaptive import add_options as adaptive_options
    adaptive_options(parser)
    mode.add_argument("--adaptive", action="store_true")
    add_options(parser)
    mode.add_argument("--validate", action="store_true", help="Подбор на 20%% и проверка на 80%%")
    args = parser.parse_args()
    BIN = postgres_bin()
    if args.runs < 1:
        parser.error("--runs должен быть положительным")
    groups = args.groups
    if groups and (args.sizes or args.repeat):
        parser.error("Выберите либо реальные группы, либо синтетические блоки")
    print("Тесты проекта")
    subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"],
        cwd=ROOT, check=True,
    )
    from src.generate import write_sample

    with tempfile.TemporaryDirectory(prefix="pg_lab_") as name:
        temp = Path(name)
        if groups:
            from src.datasets import prepare
            print(prepare(groups, temp / "data/sample.csv"))
        else:
            write_sample(temp / "data/sample.csv", args.rows, args.seed, args.sizes, args.repeat)
            print(f"Строк на группу: {args.rows}, seed={args.seed}")
        if args.bench:
            from src.benchmark import run
            run(temp / "data/sample.csv", ROOT / "results/raw")
        data = temp / "db"
        password = secrets.token_hex(24)
        pwfile = temp / "pw"
        pwfile.write_text(password, encoding="ascii")
        print("\nПодготовка временной базы PostgreSQL...")
        init = subprocess.run(
            [BIN / "initdb.exe", "-D", data, "-U", "lab", "-A", "scram-sha-256",
             "--pwfile", pwfile, "--no-sync", "--locale=C", "-E", "UTF8"],
            cwd=temp, capture_output=True,
        )
        pwfile.unlink()
        if init.returncode:
            sys.stderr.buffer.write(init.stderr)
            init.check_returncode()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = str(sock.getsockname()[1])
        options = ["-h", "127.0.0.1", "-p", port, "-U", "lab", "-d", "postgres"]
        log = temp / "server.log"
        with log.open("wb") as stream:
            db = subprocess.Popen(
                [BIN / "postgres.exe", "-D", data, "-h", "127.0.0.1", "-p", port],
                stdout=stream, stderr=stream, cwd=temp,
            )
        try:
            for attempt in range(80):
                if db.poll() is not None:
                    raise RuntimeError(log.read_text(encoding="utf-8", errors="replace"))
                if (data / "postmaster.pid").exists() and subprocess.run(
                    [BIN / "pg_isready.exe", "-q", "-t", "1", *options], cwd=temp
                ).returncode == 0:
                    break
                time.sleep(0.2)
            else:
                raise TimeoutError("Не удалось запустить PostgreSQL")
            settings = dict(host="127.0.0.1", port=int(port), user="lab",
                            dbname="postgres", password=password)
            if args.validate:
                from src.validation import validate
                validate(temp / "data/sample.csv", args, settings)
            elif args.adaptive:
                from src.adaptive import run as recommend
                recommend(temp / "data/sample.csv", args.runs, args.profile,
                          args.max_read_ms, args.max_write_ms, **settings)
            elif args.performance:
                from src.performance import run as measure
                measure(temp / "data/sample.csv", args.runs, **settings)
            else:
                from src.database import run as check_database
                check_database(temp / "data/sample.csv", **settings)
        finally:
            if db.poll() is None:
                subprocess.run(
                    [BIN / "pg_ctl.exe", "-D", data, "-s", "-w", "stop", "-m", "fast"],
                    check=True, cwd=temp,
                )
                db.wait(timeout=15)
    print("Данные совпадают во всех семи режимах. Временная база удалена.")


if __name__ == "__main__":
    main()
