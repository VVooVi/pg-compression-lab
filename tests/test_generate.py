import csv
import json
import tempfile
import unittest
from pathlib import Path

from src.generate import samples, write_sample


class SampleTests(unittest.TestCase):
    def test_seed(self):
        self.assertEqual(samples(1, 42), samples(1, 42))
        self.assertNotEqual(samples(1, 42)["random"], samples(1, 43)["random"])
        self.assertNotEqual(samples(1, 42)["random"], samples(2, 42)["random"])

    def test_payloads(self):
        data = samples(7, 42)
        self.assertEqual(set(data), {"short", "log", "json", "random"})
        self.assertLess(len(data["short"]), 256)
        self.assertEqual(len(data["log"]), 8192)
        self.assertEqual(len(data["random"]), 8192)
        self.assertTrue(data["log"].startswith(data["short"] * 2))
        self.assertEqual(json.loads(data["json"])["id"], 7)
        self.assertGreater(len(data["json"]), 2048)

    def test_csv_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.csv"
            write_sample(path, rows=2, seed=10)
            with path.open(encoding="utf-8", newline="") as stream:
                records = list(csv.DictReader(stream))
        self.assertEqual(len(records), 8)
        actual = {(r["kind"], int(r["id"])): bytes.fromhex(r["payload_hex"]) for r in records}
        expected = {
            (kind, i): payload
            for i in (1, 2)
            for kind, payload in samples(i, 10).items()
        }
        self.assertEqual(actual, expected)

    def test_invalid_row_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.csv"
            with self.assertRaises(ValueError):
                write_sample(path, rows=0, seed=42)
            self.assertFalse(path.exists())
