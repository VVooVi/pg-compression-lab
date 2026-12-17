import unittest

from src.performance import describe
from src.validation import partition


class ValidationTests(unittest.TestCase):
    def test_split(self):
        rows = {k: bytes([k]) for k in range(100)}
        a, b = partition(rows, 42)
        self.assertEqual(len(a), 20)
        self.assertFalse(a.keys() & b.keys())
        self.assertEqual(a | b, rows)
        self.assertEqual(a, partition(rows, 42)[0])

    def test_single(self):
        with self.assertRaises(ValueError):
            partition({1: b"a"}, 42)
        self.assertEqual(describe([4]), (1, 4, 4, None, 4))

    def test_stats(self):
        self.assertEqual(describe([1, 2, 3]), (3, 2, 2, 1, 2.9))
