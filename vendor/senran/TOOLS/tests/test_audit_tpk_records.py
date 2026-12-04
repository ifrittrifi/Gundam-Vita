"""Tes dengan record sintetis."""
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import audit_tpk_records as tr


class HelperTests(unittest.TestCase):
    def test_shape_masks_large_values(self):
        head = struct.pack("<8I", 1, 0x1000, 0x1001, 0xDEADBEEF, 0, 2, 3, 4)
        self.assertEqual(tr.shape(head), "1 1000 * * 0 2 3 4")
        self.assertEqual(tr.shape(b"ab"), "(kurang dari 4 byte)")

    def test_entropy(self):
        self.assertEqual(tr.entropy_class(b"\0" * 2048), "rendah")
        self.assertEqual(tr.entropy_class(bytes(range(256)) * 8), "tinggi")
        self.assertEqual(tr.entropy_class(bytes(range(64)) * 32), "sedang")
        self.assertEqual(tr.entropy_class(b"\0" * 100), "sampel kecil")

    def test_nested_header(self):
        head = struct.pack("<5I", 1, 1, 0, 0x40, 0x100)
        self.assertEqual(tr.nested_header(head, 0x140), "muat dalam record")
        self.assertEqual(tr.nested_header(head, 0x13F), "melebihi record")
        self.assertIsNone(tr.nested_header(struct.pack("<5I", 2, 1, 0, 0x40, 0), 0x100))
        self.assertIsNone(tr.nested_header(head[:19], 0x1000))


class CliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.dump = os.path.join(tmp.name, "dump")
        os.makedirs(os.path.join(self.dump, "tpk"))
        blocks = [
            b"\0" * 0x40,                                                  # record 0: dilewati
            struct.pack("<5I", 1, 1, 0, 0x40, 0x40).ljust(0x80, b"\0"),   # bertingkat
            struct.pack("<2I", 7, 0x12345678).ljust(0x40, b"\0"),
            struct.pack("<2I", 7, 0x23456789).ljust(0x80, b"\0"),
            b"",                                                           # kosong
            b"@UTF".ljust(0x40, b"\0"),
        ]
        records, offset = [], 0
        for block in blocks:
            records.append((len(block), 0, offset, 0))
            offset += len(block)
        records.append((0x40, 0, offset, 0))  # di luar file
        self.write("Chunk00.tpk", b"".join(blocks))
        self.write("Chunk00.bin", struct.pack("<4I", 1, 1, len(records), 0)
                   + b"".join(struct.pack("<4I", *r) for r in records))

    def write(self, name, data):
        with open(os.path.join(self.dump, "tpk", name), "wb") as f:
            f.write(data)

    def test_grouping_and_report(self):
        groups, totals = {}, tr.Counter()
        folder = os.path.join(self.dump, "tpk")
        tr.scan_pair("Chunk00", os.path.join(folder, "Chunk00.bin"),
                     os.path.join(folder, "Chunk00.tpk"), groups, totals)
        self.assertEqual(totals["belum dikenali"], 3)
        self.assertEqual(totals["kosong"], 1)
        self.assertEqual(totals["di luar file"], 1)
        self.assertEqual(totals["sudah dikenali: CRI @UTF table"], 1)
        self.assertEqual(totals["header mirip .tpk, muat dalam record"], 1)
        group = groups["7 * 0 0 0 0 0 0"]
        self.assertEqual((group["count"], group["min"], group["max"]), (2, 0x40, 0x80))
        report = tr.render(groups, totals, [])
        self.assertNotIn("12345678", report)
        self.assertIn("Jumlah pola berbeda: 2", report)

    def test_cli(self):
        report = os.path.join(self.root, "r.md")
        self.assertEqual(tr.main([self.dump, "-o", report]), 0)
        for target in (report, os.path.join(self.dump, "x.md")):
            with self.assertRaises(SystemExit):
                tr.main([self.dump, "-o", target])

    def test_cli_missing_index(self):
        os.remove(os.path.join(self.dump, "tpk", "Chunk00.bin"))
        self.assertEqual(tr.main([self.dump, "-o", os.path.join(self.root, "r.md")]), 1)


if __name__ == "__main__":
    unittest.main()
