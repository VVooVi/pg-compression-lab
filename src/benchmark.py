"""Построчное сжатие на клиенте. База данных в замеры не входит."""

import csv
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import lz4.frame
import zstandard as zstd


def codecs():
    yield "lz4", lz4.frame.compress, lz4.frame.decompress
    for level in (1, 3, 9):
        encoder = zstd.ZstdCompressor(level=level)
        decoder = zstd.ZstdDecompressor()
        yield f"zstd_{level}", encoder.compress, decoder.decompress


def measure(values, encode, decode, runs=5):
    timings = []
    for trial in range(runs + 1):
        start = perf_counter_ns()
        packed = list(map(encode, values))
        middle = perf_counter_ns()
        restored = list(map(decode, packed))
        end = perf_counter_ns()
        if restored != values:
            raise ValueError("После распаковки данные изменились")
        if trial:
            timings.append((middle - start, end - middle))
        size = sum(map(len, packed))
        del packed, restored
    return size, *(round(median(t) / 1e6, 4) for t in zip(*timings))


def run(source, results):
    csv.field_size_limit(2**31 - 1)
    groups = defaultdict(list)
    with source.open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            groups[row["kind"]].append(bytes.fromhex(row["payload_hex"]))
    if not groups:
        raise ValueError("Пустая выборка")
    rows = []
    for kind, values in groups.items():
        raw = sum(map(len, values))
        for name, encode, decode in codecs():
            size, enc, dec = measure(values, encode, decode)
            saving = round(100 * (1 - size / raw), 2)
            rows.append((kind, name, len(values), raw, size, saving, enc, dec))
    results.mkdir(parents=True, exist_ok=True)
    path = results / datetime.now().strftime("codecs_%Y%m%d_%H%M%S_%f.csv")
    with path.open("x", encoding="utf8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["kind", "codec", "rows", "raw_bytes", "packed_bytes",
                         "saving_pct", "compress_ms", "decompress_ms"])
        writer.writerows(rows)
    print("Группа            Метод     Экономия    Сжатие, мс   Распаковка, мс")
    for kind, name, _, _, _, saving, enc, dec in rows:
        print(f"{kind:17} {name:8} {saving:9.2f}% {enc:12.4f} {dec:14.4f}")
    print(path)
    return path


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    run(root / "data/sample.csv", root / "results/raw")
