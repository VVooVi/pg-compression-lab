import unittest

from src.adaptive import METRICS, rank


def row(name, size, read, write):
    return dict(mode=name, **dict(zip(METRICS, [size, write, read, read, read, write])))


class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        self.rows = [row("small", 1, 5, 5), row("fast", 5, 1, 5),
                     row("quick", 5, 5, 1), row("middle", 2, 2, 2)]

    def test_priorities(self):
        for profile, winner in zip(("storage", "read", "write", "balanced"),
                                   ("small", "fast", "quick", "middle")):
            self.assertEqual(rank(self.rows, profile)[0]["mode"], winner)

    def test_limits(self):
        self.assertEqual(rank(self.rows, "storage", 2, 2)[0]["mode"], "middle")
        self.assertEqual(rank(self.rows, "storage", 1, 1), [])

    def test_equal_cost(self):
        rows = [row(name, 1, 1, 1) for name in ("lz4", "external")]
        self.assertEqual(rank(rows, "balanced")[0]["mode"], "external")

    def test_invalid_times(self):
        with self.assertRaises(ValueError):
            rank([row("bad", 10, 0, 1)], "read")
