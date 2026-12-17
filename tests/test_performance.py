import unittest

from src.performance import changed, workload


class PerformanceTests(unittest.TestCase):
    def test_ranges(self):
        for size in (1, 40, 10000):
            keys = list(range(5, 5 + size * 3, 3))
            for trial in range(5):
                key, span = workload(keys, trial)
                self.assertIn(key, span)
                self.assertEqual(len(span), min(100, max(1, size // 10)))
                self.assertEqual(span, [i for i in keys if span[0] <= i <= span[-1]])

    def test_update_changes_payload(self):
        for payload in (b"", b"abc", bytes(range(256))):
            self.assertNotEqual(changed(payload), payload)
            if payload:
                self.assertEqual(len(changed(payload)), len(payload))
