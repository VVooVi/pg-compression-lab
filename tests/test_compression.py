import tempfile
import unittest
from pathlib import Path

from src.generate import controlled, write_sample
from src.benchmark import codecs, measure


class CompressionTests(unittest.TestCase):
    def test_controlled(self):
        rows = dict(controlled(1, 42, [128, 8192], [0, 50, 100]))
        self.assertEqual(len(rows), 6)
        for size in (128, 8192):
            noise, mixed, repeated = (rows[f"mix_{size}_{n}"] for n in (0, 50, 100))
            self.assertEqual(len(mixed), size)
            self.assertEqual(repeated, repeated[:16] * (size // 16))
            self.assertEqual(mixed, repeated[:size//2] + noise[size//2:])

    def test_invalid_options(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.csv"
            for sizes, repeats in (([0], None), ([128], [101]), (None, [10])):
                with self.assertRaises(ValueError):
                    write_sample(path, 1, 42, sizes, repeats)
            self.assertFalse(path.exists())

    def test_roundtrip(self):
        for name, encode, decode in codecs():
            with self.subTest(codec=name):
                size, _, _ = measure([b"a" * 8192, bytes(range(256))], encode, decode)
                self.assertLess(size, 8192)

    def test_corruption(self):
        with self.assertRaises(ValueError):
            measure([b"abc"], bytes, lambda _: b"bad")
