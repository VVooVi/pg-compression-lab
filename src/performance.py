"""Время SQL-операций на клиенте с учётом передачи и кодеков."""

import argparse
import csv
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median, mean, stdev, quantiles
from time import perf_counter_ns

from psycopg import sql

from .database import ROOT, connect
from .storage import create_table, modes, read_groups

OPERATIONS = ("insert", "select_one", "select_range", "select_all", "update")


def workload(keys, trial):
    # Один и тот же ключ для всех режимов в данном повторе.
    pos = (len(keys) // 2 + trial * 7919) % len(keys)
    width = min(100, max(1, len(keys) // 10))
    start = min(pos, len(keys) - width)
    return keys[pos], keys[start:start + width]


def changed(payload):
    return bytes([payload[0] ^ 1]) + payload[1:] if payload else b"1"


def trial_times(cur, mode, values, key, span):
    create_table(cur, mode)
    insert = sql.SQL("INSERT INTO {} (id, payload) VALUES (%s, %s)").format(mode.table)
    select = sql.SQL("SELECT id, payload FROM {}").format(mode.table)
    point = select + sql.SQL(" WHERE id = %s")
    interval = select + sql.SQL(" WHERE id BETWEEN %s AND %s")
    update = sql.SQL("UPDATE {} SET payload = %s WHERE id = %s").format(mode.table)
    timings = []

    def stop(start):
        timings.append((perf_counter_ns() - start) / 1e6)

    start = perf_counter_ns()
    cur.executemany(insert, ((k, mode.encode(v)) for k, v in values.items()))
    stop(start)
    if cur.rowcount != len(values):
        raise ValueError("Неполная вставка")
    cur.execute(sql.SQL("ANALYZE {}").format(mode.table))

    # Первый запрос после ANALYZE прогревает доступ к новой таблице.
    cur.execute(point, (key,), binary=True)
    cur.fetchone()
    for query, params, expected in (
        (point, (key,), {key: values[key]}),
        (interval, (span[0], span[-1]), {i: values[i] for i in span}),
        (select, (), values),
    ):
        start = perf_counter_ns()
        cur.execute(query, params, binary=True)
        result = {k: mode.decode(data) for k, data in cur}
        stop(start)
        if result != expected:
            raise ValueError(f"{mode.name}: данные SELECT не совпали")
        del result

    replacement = changed(values[key])
    start = perf_counter_ns()
    cur.execute(update, (mode.encode(replacement), key))
    stop(start)
    if cur.rowcount != 1:
        raise ValueError("UPDATE должен изменить одну строку")
    cur.execute(point, (key,), binary=True)
    if mode.decode(cur.fetchone()[1]) != replacement:
        raise ValueError(f"{mode.name}: ошибка проверки UPDATE")
    return timings


def describe(values):
    p95 = quantiles(values, n=100, method="inclusive")[94] if len(values) > 1 else values[0]
    return len(values), mean(values), median(values), stdev(values) if len(values) > 1 else None, p95


def run(sample, runs=3, **settings):
    if runs < 1:
        raise ValueError("Число повторов должно быть положительным")
    groups = read_groups(sample)
    methods = list(modes())
    records = []
    summary = defaultdict(list)
    with connect(**settings) as conn:
        conn.prepare_threshold = None
        for kind, values in groups.items():
            keys = sorted(values)
            print(f"{kind}: {len(keys)} строк, прогрев и {runs} повт.")
            for trial in range(runs + 1):
                key, span = workload(keys, trial)
                offset = trial % len(methods)
                for mode in methods[offset:] + methods[:offset]:
                    with conn.transaction(force_rollback=True), conn.cursor() as cur:
                        times = trial_times(cur, mode, values, key, span)
                    if trial:
                        records.append((kind, mode.name, len(keys), len(span),
                                        trial, key, span[0], span[-1], *times))
                        summary[kind, mode.name, len(keys), len(span)].append(times)

    folder = ROOT / "results/raw"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    fields = ["kind", "mode", "rows", "range_rows"]
    metrics = [op + "_ms" for op in OPERATIONS]
    medians = [(*key, *(median(col) for col in zip(*samples)))
               for key, samples in summary.items()]
    for label, extra, rows in (
        ("runs", ["trial", "key", "range_start", "range_end"], records),
        ("median", [], medians),
    ):
        path = folder / f"performance_{label}_{stamp}.csv"
        with path.open("x", encoding="utf8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(fields + extra + metrics)
            writer.writerows(rows)
        print(path)
    path = folder / f"performance_stats_{stamp}.csv"
    with path.open("x", encoding="utf8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields + ["operation", "runs", "mean_ms", "median_ms", "std_ms", "p95_ms"])
        for key, samples in summary.items():
            for operation, column in zip(OPERATIONS, zip(*samples)):
                writer.writerow((*key, operation, *describe(column)))
    print(path)
    print("Медианы, мс")
    print(*fields, *metrics)
    for row in medians:
        print(*row)
    return medians


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=Path, default=ROOT / "data/sample.csv")
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    run(args.sample, args.runs)
