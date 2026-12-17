import tempfile
import unittest
from pathlib import Path

from src.storage import modes, read_groups


class StorageTests(unittest.TestCase):
    def test_modes(self):
        methods = list(modes())
        self.assertEqual([m.name for m in methods], [
            "external", "pglz", "lz4", "client_lz4", "zstd_1", "zstd_3", "zstd_9"])
        data = bytes(range(256)) * 40
        for mode in methods:
            self.assertEqual(mode.decode(mode.encode(data)), data)
            if mode.server:
                self.assertEqual(mode.encode(data), data)

    def test_keys_are_unique_within_group(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.csv"
            text = "kind,id,payload_hex\na,1,00\nb,1,ff\n"
            path.write_text(text)
            self.assertEqual(read_groups(path)["b"][1], bytes([255]))
            path.write_text(text + "a,1,ff\n")
            with self.assertRaises(ValueError):
                read_groups(path)
