"""Генерация образцов для проверки хранения bytea в PostgreSQL."""

import argparse
import csv
import json
import random
from pathlib import Path


SAMPLE_PATH = Path(__file__).resolve().parents[1] / "data" / "sample.csv"
BLOCK_SIZE = 8192


def samples(row_id: int, seed: int) -> dict[str, bytes]:
    rng = random.Random(f"{seed}:{row_id}")
    line = f"INFO request={row_id} path=/api/orders status=200 elapsed=12ms\n".encode()
    log = (line * (BLOCK_SIZE // len(line) + 1))[:BLOCK_SIZE]

    readings = [
        {"sensor": i, "temperature": rng.randint(150, 300) / 10, "unit": "C"}
        for i in range(160)
    ]
    doc = json.dumps({"id": row_id, "readings": readings}, separators=(",", ":"))
    return {
        "short": line,
        "log": log,
        "json": doc.encode("utf-8"),
        "random": rng.randbytes(BLOCK_SIZE),
    }


def controlled(row_id, seed, sizes, repeats):
    """Доля байтов повторяющегося префикса задаётся в процентах."""
    for size in sizes:
        rng = random.Random(f"{seed}:{row_id}:{size}")
        noise = rng.randbytes(size)
        pattern = rng.randbytes(16)
        prefix = pattern * (size // len(pattern) + 1)
        for percent in repeats:
            boundary = size * percent // 100
            yield f"mix_{size}_{percent}", prefix[:boundary] + noise[boundary:]


def add_options(parser):
    parser.add_argument("--rows", type=int, default=32, help="строк на группу")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--sizes", type=int, nargs="+", help="размеры в байтах")
    parser.add_argument("--repeat", type=int, nargs="+", help="проценты от 0 до 100")


def write_sample(path: Path, rows: int, seed: int, sizes=None, repeats=None) -> None:
    if rows < 1:
        raise ValueError("Число строк должно быть положительным")
    if repeats is not None and sizes is None:
        raise ValueError("Для --repeat задайте --sizes")
    if sizes is not None and (not sizes or min(sizes) < 1 or len(set(sizes)) != len(sizes)):
        raise ValueError("Размеры должны быть положительными и уникальными")
    if repeats is None:
        repeats = [0, 50, 100]
    if not repeats or len(set(repeats)) != len(repeats) or not all(0 <= n <= 100 for n in repeats):
        raise ValueError("Укажите уникальные проценты от 0 до 100")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["kind", "id", "payload_hex"])
        for row_id in range(1, rows + 1):
            values = (controlled(row_id, seed, sizes, repeats) if sizes
                      else samples(row_id, seed).items())
            for kind, payload in values:
                writer.writerow([kind, row_id, payload.hex()])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_options(parser)
    args = parser.parse_args()
    try:
        write_sample(SAMPLE_PATH, args.rows, args.seed, args.sizes, args.repeat)
    except ValueError as exc:
        parser.error(str(exc))
    print(f"data/sample.csv | {args.rows} строк каждого типа | seed={args.seed}")


if __name__ == "__main__":
    main()
