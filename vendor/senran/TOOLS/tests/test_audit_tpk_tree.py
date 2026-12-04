"""Tes dengan container sintetis."""
import io
import os
import random
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import audit_tpk_tree as tt


def container(sections, a=0, header_size=0x40):
    n = len(sections)
    first = (20 + 8 * n + 0x3F) // 0x40 * 0x40
    offsets, position = [], first
    for data in sections:
        offsets.append(position)
        position += len(data)
    prefix = struct.pack(f"<5I{2 * n}I", 0, n, a, 0x40, 0, *offsets, *map(len, sections))
    body = prefix.ljust(first, b"\0") + b"".join(sections)
    return struct.pack("<7I", 1, 1, 0, header_size, len(body), a, n).ljust(header_size, b"\0") + body


def walk(blob):
    walker = tt.Walker()
    ok = walker.walk(io.BytesIO(blob), 0, len(blob), tt.container_header(blob), 1)
    return ok, walker


class TreeTests(unittest.TestCase):
    def test_nested(self):
        inner = container([b"GXT\0" + b"\0" * 60], a=2, header_size=0x20)
        text = b"model_name\0\0\0\0\0\0" * 4
        ok, walker = walk(container([inner, text, b""]))
        self.assertTrue(ok)
        self.assertEqual(walker.totals["container terurai, kedalaman 2"], 1)
        self.assertEqual({k[3] for k in walker.leaves}, {"container", "GXT", "kandidat teks", "kosong"})
        self.assertEqual(walker.flags["bersambung rapat"], 2)
        self.assertEqual(walker.flags["berakhir di ujung body"], 2)
        self.assertNotIn("model_name", tt.render(walker, []))

    def test_layout_from_report(self):
        # Angka tabel awal Chunk04 (tpk_index_audit_v2.md): 5 section.
        offsets = [0x40, 0xD6100, 0xD6480, 0x126600, 0x1534C0]
        sizes = [0xD60C0, 0x380, 0x50180, 0x2CEC0, 0x1B9A00]
        raw = struct.pack("<15I", 0, 5, 0, 0x40, 0, *offsets, *sizes)

        sections, flags = tt.parse_sections(io.BytesIO(b"\0" * 0x40 + raw), 0, 0x30CF00, (0x40, 0x30CEC0, 0, 5))
        self.assertEqual(sections[1], (0x40 + 0xD6100, 0x380))
        self.assertTrue(all(flags.values()))

    def test_rejects_bad_tables(self):
        good = container([b"x" * 64])
        for position, value in ((0x44, 2), (0x54, 0x10), (0x58, 0x10000), (24, 0), (24, 0x7FFFFFFF)):
            blob = bytearray(good)
            struct.pack_into("<I", blob, position, value)
            ok, walker = walk(bytes(blob))
            self.assertFalse(ok, (position, value))
            self.assertEqual(sum(walker.failures.values()), 1)

    def test_depth_limit(self):
        blob = b"x" * 64
        for _ in range(tt.MAX_DEPTH + 3):
            blob = container([blob])
        ok, walker = walk(blob)
        self.assertTrue(ok)
        self.assertEqual(sum(v for k, v in walker.totals.items() if k.startswith("container")), tt.MAX_DEPTH)

    def test_random_corruption_never_crashes(self):
        random.seed(1)
        good = container([container([b"y" * 64, b""]), b"z" * 64])
        for _ in range(5000):
            blob = bytearray(good)
            for _ in range(random.randint(1, 4)):
                struct.pack_into("<I", blob, random.randrange(len(blob) - 4),
                                 random.choice((0, 1, 0x40, 0xFFFFFFFF, random.getrandbits(32))))
            header = tt.container_header(bytes(blob))
            if header:
                tt.Walker().walk(io.BytesIO(bytes(blob)), 0, len(blob), header, 1)

    def test_cli_with_trailing_data(self):
        with tempfile.TemporaryDirectory() as root:
            folder = os.path.join(root, "dump", "tpk")
            os.makedirs(folder)
            record = container([b"abc" * 30]) + b"CRID" + b"\0" * 60
            with open(os.path.join(folder, "Chunk00.tpk"), "wb") as f:
                f.write(record)
            with open(os.path.join(folder, "Chunk00.bin"), "wb") as f:
                f.write(struct.pack("<8I", 1, 1, 1, 0, len(record), 0, 0, 0))
            report = os.path.join(root, "r.md")
            self.assertEqual(tt.main([os.path.join(root, "dump"), "-o", report]), 0)
            with open(report, encoding="utf-8") as f:
                self.assertIn("| - | - | setelah body | CRI USM | 1 |", f.read())
            for target in (report, os.path.join(folder, "x.md")):
                with self.assertRaises(SystemExit):
                    tt.main([os.path.join(root, "dump"), "-o", target])


if __name__ == "__main__":
    unittest.main()
