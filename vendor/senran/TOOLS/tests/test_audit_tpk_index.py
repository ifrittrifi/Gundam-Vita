"""Tes dengan indeks sintetis. Layout fixture adalah karangan, bukan format game."""
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import audit_tpk_index as ti


def make_index(records):
    return struct.pack("<4I", 1, 1, len(records), 0) + b"".join(struct.pack("<4I", *r) for r in records)


class TpkIndexTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.dump = os.path.join(tmp.name, "dump")
        os.makedirs(os.path.join(self.dump, "tpk"))
        tpk = bytearray(0x2000)
        struct.pack_into("<8I", tpk, 0, 1, 1, 0, 0x40, 0x7C0, 0, 1, 0)
        tpk[0x800:0x804] = b"GXT\0"
        tpk[0x1000:0x1004] = b"ABCD"
        tpk[0x1800:0x1804] = b"\x01\x02\x03\x04"
        # (ukuran, 0, offset, 0): header+tabel, dua aset, satu kosong, satu aset.
        self.records = [(0x800, 0, 0, 0), (0x800, 0, 0x800, 0), (0x800, 0, 0x1000, 0),
                        (0, 0, 0x1800, 0), (0x800, 0, 0x1800, 0)]
        self.write("Chunk00.tpk", bytes(tpk))
        self.write("Chunk00.bin", make_index(self.records))

    def write(self, name, data):
        with open(os.path.join(self.dump, "tpk", name), "wb") as f:
            f.write(data)

    def path(self, name):
        return os.path.join(self.dump, "tpk", name)

    def test_contiguous_layout(self):
        r = ti.audit_pair(self.path("Chunk00.bin"), self.path("Chunk00.tpk"))
        self.assertEqual(list(r["layout"].values()), [True, True, "4 dari 4", True, 0, True, 1, True])
        self.assertEqual(dict(r["magics"]), {"GXT": 1, "teks 'ABCD'": 1, "lainnya": 1})

    def test_gap_is_reported(self):
        records = list(self.records)
        records[1] = (0x7C0, 0, 0x800, 0)
        self.write("Chunk00.bin", make_index(records))
        layout = ti.audit_pair(self.path("Chunk00.bin"), self.path("Chunk00.tpk"))["layout"]
        self.assertEqual(layout["pasangan bersambung (offset + ukuran = offset berikutnya)"], "3 dari 4")
        self.assertFalse(layout["total ukuran = ukuran tpk"])

    def test_record_outside_file(self):
        self.write("Chunk00.bin", make_index(self.records + [(0x40, 0, 0, 1)]))  # offset 2^32
        r = ti.audit_pair(self.path("Chunk00.bin"), self.path("Chunk00.tpk"))
        self.assertEqual(r["layout"]["record di luar file"], 1)
        self.assertEqual(sum(r["magics"].values()), 3)

    def test_bad_count_and_empty(self):
        for data in (make_index(self.records)[:-1], make_index([]), b"abc"):
            with self.assertRaises(ti.FormatError):
                ti.parse_index(data)

    def test_cli(self):
        report = os.path.join(self.root, "r.md")
        self.assertEqual(ti.main([self.dump, "-o", report]), 0)
        with open(report, encoding="utf-8") as f:
            self.assertIn("## Chunk00", f.read())
        for target in (report, self.path("baru.md")):
            with self.assertRaises(SystemExit):
                ti.main([self.dump, "-o", target])

    def test_cli_missing_index(self):
        os.remove(self.path("Chunk00.bin"))
        self.assertEqual(ti.main([self.dump, "-o", os.path.join(self.root, "r.md")]), 1)


if __name__ == "__main__":
    unittest.main()
