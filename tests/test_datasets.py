import unittest
from io import BytesIO

from src.datasets import select_rows


class DatasetTests(unittest.TestCase):
    def test_exact_names_and_long_rows(self):
        header = b"kind,id,payload_hex"
        row = b"usgs,1," + b"ab" * 200000
        target = BytesIO()
        source = iter([header, b"usgs_25,1,aa", row])
        self.assertEqual(select_rows(source, target, ["usgs"]), {"usgs": 1})
        self.assertEqual(target.getvalue(), header + row)

    def test_missing_group(self):
        counts = select_rows(iter([b"header"]), BytesIO(), ["apache"])
        self.assertEqual(counts, {"apache": 0})
