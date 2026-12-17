"""Выбор способа хранения по замерам одного набора."""

import argparse
import csv
from collections import defaultdict
from datetime import datetime
from math import isfinite
from pathlib import Path

from .database import ROOT
from .performance import OPERATIONS
from .storage import modes

PROFILES = ("storage", "read", "write", "balanced")
METRICS = ["total_bytes"] + [op + "_ms" for op in OPERATIONS]
FIELDS = ["kind", "profile", "mode", "rows", *METRICS, "score", "saving_pct"]


def rank(rows, profile, max_read=None, max_write=None):
    """Порог чтения относится к полной выборке, записи — ко всей вставке."""
    if profile not in PROFILES:
        raise ValueError(profile)
    if any(v is not None and (not isfinite(v) or v < 0) for v in (max_read, max_write)):
        raise ValueError("Недопустимый лимит времени")
    if any(not isfinite(row[k]) or row[k] <= 0 for row in rows for k in METRICS):
        raise ValueError("Ожидались положительные замеры")
    best = {k: min(r[k] for r in rows) for k in METRICS}
    candidates = []
    for row in rows:
        if max_read is not None and row["select_all_ms"] > max_read:
            continue
        if max_write is not None and row["insert_ms"] > max_write:
            continue
        costs = {k: row[k] / best[k] for k in METRICS}
        read = sum(costs[k] for k in METRICS if k.startswith("select_")) / 3
        write = (costs["insert_ms"] + costs["update_ms"]) / 2
        space = costs["total_bytes"]
        scores = dict(storage=space, read=read, write=write,
                      balanced=(space + read + write) / 3)
        candidates.append(dict(row, profile=profile, score=scores[profile]))
    return sorted(candidates, key=lambda x: (x["score"], x["total_bytes"],
                                             x["mode"] != "external", x["mode"]))


def recommend(storage, performance, profile="all", max_read=None, max_write=None):
    sizes = {(kind, mode): (int(n), int(total))
             for kind, mode, n, _, _, _, _, total, *_ in storage}
    groups = defaultdict(list)
    if len(sizes) != len(storage) or not sizes:
        raise ValueError("Повторные или пустые измерения объёма")
    for kind, mode, n, _, *times in performance:
        if (kind, mode) not in sizes or sizes[kind, mode][0] != int(n):
            raise ValueError("Наборы измерений не совпадают")
        values = [sizes[kind, mode][1], *map(float, times)]
        groups[kind].append(dict(kind=kind, mode=mode, rows=int(n),
                                 **dict(zip(METRICS, values, strict=True))))
    expected = {m.name for m in modes()}
    if len(performance) != len(sizes):
        raise ValueError("Разное число измерений")
    output = []
    for kind, rows in groups.items():
        if len(rows) != len(expected) or {r["mode"] for r in rows} != expected:
            raise ValueError(f"{kind}: нужна полная серия из семи режимов")
        for name in PROFILES if profile == "all" else [profile]:
            ranked = rank(rows, name, max_read, max_write)
            if not ranked:
                output.append(dict(kind=kind, profile=name, mode="no_match"))
                continue
            winner = ranked[0]
            base = sizes[kind, "external"][1]
            winner["saving_pct"] = round(100 * (1 - winner["total_bytes"] / base), 2)
            output.append(winner)
    return output


def save(rows):
    folder = ROOT / "results/raw"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / datetime.now().strftime("adaptive_%Y%m%d_%H%M%S_%f.csv")
    with path.open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(path)
    for row in rows:
        print(row["kind"], row["profile"], row["mode"])
    return path


def add_options(parser):
    parser.add_argument("--profile", choices=["all", *PROFILES], default="all")
    parser.add_argument("--max-read-ms", type=float)
    parser.add_argument("--max-write-ms", type=float)


def run(sample, runs, profile, max_read, max_write, **settings):
    from .database import run as storage_run
    from .performance import run as performance_run
    storage = storage_run(sample, **settings)
    timings = performance_run(sample, runs, **settings)
    return save(recommend(storage, timings, profile, max_read, max_write))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    add_options(parser)
    parser.add_argument("--sample", type=Path, default=ROOT / "data/sample.csv")
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    run(args.sample, args.runs, args.profile, args.max_read_ms, args.max_write_ms)
