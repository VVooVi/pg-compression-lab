"""Выбор реальных данных для sql/check_toast.sql."""

import argparse
import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

DATA = Path(__file__).resolve().parents[1] / "data"
ARCHIVE = DATA / "compression-datasets.zip"
SHA256 = "4d36efba9ec1de5dd1e773d8ec4ab4528020f2c8d03276b6d2d72e5d658f9a5a"
COUNTS = {
    "wiki_ru": 2000, "usgs": 10000, "usgs_25": 400, "usgs_25_gzip": 400,
    "apache": 2000, "apache_50": 40, "har_text": 2000, "har_f64": 2000,
}


def select_rows(source, target, kinds):
    target.write(next(source))
    counts = dict.fromkeys(kinds, 0)
    for line in source:
        kind = line.partition(b",")[0].decode("ascii")
        if kind in counts:
            target.write(line)
            counts[kind] += 1
    return counts


def prepare(names, output):
    if not names or ("all" in names and len(names) != 1):
        raise ValueError("Укажите группу или all отдельно")
    kinds = list(COUNTS) if "all" in names else names
    if set(kinds) - COUNTS.keys():
        raise ValueError("Неизвестная группа")
    with ARCHIVE.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
            raise ValueError("Контрольная сумма архива не совпадает")
    output.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(ARCHIVE) as archive, archive.open("data/sample.csv") as source:
        with NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
            path = Path(tmp.name)
            try:
                counts = select_rows(source, tmp, kinds)
                if counts != {k: COUNTS[k] for k in kinds}:
                    raise ValueError("Неполная выборка")
                tmp.close()
                path.replace(output)
            finally:
                tmp.close()
                path.unlink(missing_ok=True)
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("groups", nargs="*", help="Названия групп или all")
    args = parser.parse_args()
    try:
        counts = prepare(args.groups, DATA / "sample.csv") if args.groups else COUNTS
    except (OSError, ValueError) as error:
        parser.error(str(error))
    for group, count in counts.items():
        print(group, count)
