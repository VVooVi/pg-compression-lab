"""Подключение PostgreSQL и проверка хранения выбранного набора."""

import argparse
import csv
from datetime import datetime
from pathlib import Path

import psycopg

from .storage import check_storage

ROOT = Path(__file__).resolve().parents[1]


def connect(**settings):
    return psycopg.connect(connect_timeout=5, application_name="pg-compression-lab",
                           **settings)


def run(sample, **settings):
    with connect(**settings) as conn:
        print(f"psycopg {psycopg.__version__} | PostgreSQL "
              f"{conn.info.parameter_status('server_version')} | {conn.info.dbname}")
        rows = check_storage(conn, sample)
        fields = ("kind", "mode", "rows", "original_bytes", "pg_compressed",
                  "out_of_line", "stored_bytes", "total_bytes", "index_bytes", "toast_bytes")
        folder = ROOT / "results/raw"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / datetime.now().strftime("storage_%Y%m%d_%H%M%S_%f.csv")
        with path.open("x", encoding="utf8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(fields)
            writer.writerows(rows)
        print(path)
        print(*fields)
        for row in rows:
            print(*row)
        print("Проверено записей:", sum(r[2] for r in rows if r[1] == "external"))
        return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=Path, default=ROOT / "data/sample.csv")
    args = parser.parse_args()
    try:
        run(args.sample)
    except (OSError, ValueError, psycopg.Error) as exc:
        parser.error(str(exc))
