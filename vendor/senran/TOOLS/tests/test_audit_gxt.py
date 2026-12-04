"""Tes dengan GXT sintetis."""
import io
import os
import random
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import audit_gxt as ag
from test_audit_tpk_tree import container


def make_gxt(width=16, height=16, fmt=0x85000000, kind=0x60000000, size=128, p8=0, palette=0xFFFFFFFF,
             version=ag.VERSION_3):
    head = struct.pack("<4s7I", b"GXT\0", version, 1, 64, size, 0, p8, 0)
    info = struct.pack("<6I2HB3x", 64, size, palette, 0, kind, fmt, width, height, 1)
    return head + info + b"\0" * size


def run(blob):
    stats = ag.Stats()
    stats.add(io.BytesIO(blob), 0, len(blob), "x")
    return stats


class GxtTests(unittest.TestCase):
    def test_valid(self):
        stats = run(make_gxt())
        self.assertEqual(stats.totals["tekstur lolos semua pemeriksaan"], 1)
        self.assertEqual(stats.totals["data mulai tepat setelah tabel"], 1)
        self.assertEqual(stats.totals["sisa setelah data: 0"], 1)
        self.assertIn(("UBC1", "LINEAR", "0x85000000", "0x60000000"), stats.formats)

    def test_minimum_sizes(self):
        self.assertEqual(ag.minimum_size(0x85, 16, 16), 128)
        self.assertEqual(ag.minimum_size(0x87, 5, 5), 64)
        self.assertEqual(ag.minimum_size(0x80, 16, 16), 64)
        self.assertEqual(ag.minimum_size(0x0C, 3, 3), 36)
        self.assertEqual(ag.minimum_size(0x94, 3, 3), 5)
        self.assertIsNone(ag.minimum_size(0x77, 4, 4))

    def test_texture_problems(self):
        cases = {
            "data lebih kecil dari mip pertama": make_gxt(size=127),
            "format tidak dikenal": make_gxt(fmt=0x77000000),
            "tipe tidak dikenal": make_gxt(kind=0x12000000),
            "dimensi tidak wajar": make_gxt(width=0),
            "indeks palet di luar batas": make_gxt(fmt=0x95000000, size=256, p8=1, palette=1),
        }
        for problem, blob in cases.items():
            self.assertEqual(dict(run(blob).problems), {problem: 1}, problem)
        blob = bytearray(make_gxt())
        struct.pack_into("<I", blob, 32, 65)  # offset tekstur melewati blok data
        self.assertEqual(dict(run(bytes(blob)).problems), {"data di luar blok data": 1})

    def test_header_errors(self):
        for blob in (make_gxt()[:20], make_gxt()[:-1], make_gxt(version=0x10000002), b"XXXX" + bytes(60)):
            stats = run(blob)
            self.assertEqual(sum(stats.errors.values()), 1)
            self.assertEqual(stats.totals["tekstur"], 0)

    def test_random_corruption_never_crashes(self):
        random.seed(1)
        for _ in range(20000):
            blob = bytearray(make_gxt())
            for _ in range(random.randint(1, 4)):
                struct.pack_into("<I", blob, random.randrange(60),
                                 random.choice((0, 1, 0xFFFFFFFF, random.getrandbits(32))))
            run(bytes(blob[:random.randint(0, len(blob))]))

    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as root:
            dump = os.path.join(root, "dump")
            os.makedirs(os.path.join(dump, "tpk"))
            record = container([container([make_gxt()]), make_gxt(fmt=0x87000000, size=256), b"lain" * 8])
            files = {"tpk/Chunk00.tpk": record,
                     "tpk/Chunk00.bin": struct.pack("<8I", 1, 1, 1, 0, len(record), 0, 0, 0),
                     "font.gxt": make_gxt()}
            for rel, data in files.items():
                with open(os.path.join(dump, rel), "wb") as f:
                    f.write(data)
            embedded, standalone, _, errors = ag.audit(dump)
            self.assertEqual((embedded.totals["GXT ditemukan"], embedded.totals["tekstur"]), (2, 2))
            self.assertEqual(standalone.totals["GXT ditemukan"], 1)
            self.assertEqual(errors, [])
            report = os.path.join(root, "r.md")
            self.assertEqual(ag.main([dump, "-o", report]), 0)
            for target in (report, os.path.join(dump, "x.md")):
                with self.assertRaises(SystemExit):
                    ag.main([dump, "-o", target])


if __name__ == "__main__":
    unittest.main()
