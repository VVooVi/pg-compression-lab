"""Подбор по части строк и независимая проверка на оставшихся строках."""

import csv
import random
from datetime import datetime

from . import database, performance
from .adaptive import recommend
from .storage import read_groups


def partition(values, seed):
    if len(values) < 2:
        raise ValueError("Для проверки нужны хотя бы две строки в каждой группе")
    keys = sorted(values)
    chosen = set(random.Random(seed).sample(keys, max(1, len(keys) // 5)))
    return [{k: values[k] for k in keys if (k in chosen) == pilot}
            for pilot in (True, False)]


def validate(sample, args, settings):
    pilot, control = sample.parent / "pilot.csv", sample.parent / "control.csv"
    with pilot.open("w", newline="") as a, control.open("w", newline="") as b:
        writers = [csv.writer(a), csv.writer(b)]
        for writer in writers:
            writer.writerow(["kind", "id", "payload_hex"])
        for kind, values in read_groups(sample).items():
            for writer, part in zip(writers, partition(values, args.seed)):
                writer.writerows((kind, key, value.hex()) for key, value in part.items())

    def evaluate(path):
        size = database.run(path, **settings)
        timing = performance.run(path, args.runs, **settings)
        # Абсолютные лимиты применяются только к контрольному объёму.
        return size, timing, recommend(size, timing, args.profile)

    print("Подбор на 20% строк")
    _, _, choices = evaluate(pilot)
    print("Проверка на остальных строках")
    sizes, timings, _ = evaluate(control)
    best = recommend(sizes, timings, args.profile, args.max_read_ms, args.max_write_ms)
    metrics = {(k, m): (n, total) for k, m, n, _, _, _, _, total, *_ in sizes}
    times = {(k, m): (insert, full) for k, m, _, _, insert, _, _, full, _ in timings}
    path = database.ROOT / "results/raw" / datetime.now().strftime("validation_%Y%m%d_%H%M%S_%f.csv")
    with path.open("x", encoding="utf8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["kind", "profile", "seed", "pilot_rows", "control_rows",
                         "selected", "control_best", "match", "meets_limits",
                         "total_bytes", "insert_ms", "select_all_ms"])
        for choice, optimum in zip(choices, best, strict=True):
            kind, mode = choice["kind"], choice["mode"]
            n, size = metrics[kind, mode]
            insert, full = times[kind, mode]
            ok = ((args.max_read_ms is None or full <= args.max_read_ms) and
                  (args.max_write_ms is None or insert <= args.max_write_ms))
            writer.writerow([kind, choice["profile"], args.seed, choice["rows"], n,
                             mode, optimum["mode"], mode == optimum["mode"], ok,
                             size, insert, full])
            print(kind, choice["profile"], mode, "контроль:", optimum["mode"])
    print(path)
    return path
