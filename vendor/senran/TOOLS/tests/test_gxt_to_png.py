"""Tes dekoder dengan data sintetis yang nilainya dihitung manual."""
import os
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gxt_to_png as gp
from test_audit_gxt import make_gxt
from test_audit_tpk_tree import container

RED565, BLUE565 = 0xF800, 0x001F


class SwizzleTests(unittest.TestCase):
    def order(self, w, h):
        return [gp.morton_position(i, w, h) for i in range(w * h)]

    def test_known_orders(self):
        self.assertEqual(self.order(2, 2), [(0, 0), (0, 1), (1, 0), (1, 1)])
        self.assertEqual(self.order(4, 4)[:8],
                         [(0, 0), (0, 1), (1, 0), (1, 1), (0, 2), (0, 3), (1, 2), (1, 3)])
        self.assertEqual(self.order(4, 2)[4:], [(2, 0), (2, 1), (3, 0), (3, 1)])
        self.assertEqual(self.order(2, 4)[4:], [(0, 2), (0, 3), (1, 2), (1, 3)])

    def test_every_position_visited_once(self):
        for w, h in ((1, 1), (1, 8), (8, 1), (16, 4), (4, 32), (64, 64), (256, 128)):
            self.assertEqual(set(self.order(w, h)), {(x, y) for x in range(w) for y in range(h)})


class DecodeTests(unittest.TestCase):
    def test_bc1_four_and_three_color(self):
        four = gp.decode_block(0x85000000, struct.pack("<HHI", RED565, BLUE565, 0b11100100))
        self.assertEqual(four[:4], [(255, 0, 0, 255), (0, 0, 255, 255), (170, 0, 85, 255), (85, 0, 170, 255)])
        three = gp.decode_block(0x85000000, struct.pack("<HHI", BLUE565, RED565, 0b11100100))
        self.assertEqual(three[2:4], [(127, 0, 127, 255), (0, 0, 0, 0)])

    def test_bc2_bc3_alpha_and_forced_four_color(self):
        color = struct.pack("<HHI", BLUE565, RED565, 0b11)
        bc2 = gp.decode_block(0x86000000, bytes([0xF0]) + bytes(7) + color)
        self.assertEqual((bc2[0][3], bc2[1][3]), (0, 255))
        self.assertEqual(bc2[0][:3], (170, 0, 85))  # tetap mode 4 warna walau c0 < c1
        bits = (0 | 1 << 3 | 2 << 6).to_bytes(6, "little")
        bc3 = gp.decode_block(0x87000000, bytes([255, 0]) + bits + color)
        self.assertEqual([p[3] for p in bc3[:3]], [255, 0, 218])
        bits = (6 | 7 << 3).to_bytes(6, "little")
        bc3 = gp.decode_block(0x87000000, bytes([0, 255]) + bits + color)
        self.assertEqual([p[3] for p in bc3[:2]], [0, 255])

    def test_rgba_channel_order_and_swizzle(self):
        pixels = [bytes([10 * i + 3, 10 * i + 2, 10 * i + 1, 200]) for i in range(4)]  # B G R A
        image = gp.decode_texture(gp.RGBA8_ARGB, gp.SWIZZLED, 2, 2, b"".join(pixels))
        # urutan simpan: (0,0) (0,1) (1,0) (1,1) -> baris keluaran: 0, 2, 1, 3
        self.assertEqual(image, b"".join(bytes([10 * i + 1, 10 * i + 2, 10 * i + 3, 200]) for i in (0, 2, 1, 3)))

    def test_arbitrary_is_cropped(self):
        # 12x4 -> 3 blok, dibulatkan menjadi 4 blok.
        self.assertEqual(gp.mip0_size(0x85000000, gp.ARBITRARY, 12, 4), 32)
        blocks = b"".join(struct.pack("<HHI", c, 0, 0) for c in (RED565, BLUE565, 0x07E0, 0xFFFF))
        image = gp.decode_texture(0x85000000, gp.ARBITRARY, 12, 4, blocks)
        self.assertEqual(len(image), 12 * 4 * 4)
        self.assertEqual([tuple(image[x * 4:x * 4 + 3]) for x in (0, 4, 8)],
                         [(255, 0, 0), (0, 0, 255), (0, 255, 0)])

    def test_rejects_unsupported(self):
        for args in ((0x95000000, gp.SWIZZLED, 4, 4), (0x85000000, 0x60000000, 4, 4),
                     (0x85000000, gp.SWIZZLED, 12, 4)):
            with self.assertRaises(gp.FormatError):
                gp.mip0_size(*args)
        with self.assertRaises(gp.FormatError):
            gp.decode_texture(0x85000000, gp.SWIZZLED, 8, 8, bytes(31))

    def test_png_roundtrip(self):
        rgba = bytes(range(24))
        png = gp.png_bytes(3, 2, rgba)
        self.assertEqual(struct.unpack(">II", png[16:24]), (3, 2))
        start = png.index(b"IDAT")
        length = struct.unpack(">I", png[start - 4:start])[0]
        raw = zlib.decompress(png[start + 4:start + 4 + length])
        self.assertEqual(raw, b"\0" + rgba[:12] + b"\0" + rgba[12:])


class CliTests(unittest.TestCase):
    def test_samples_and_output_rules(self):
        with tempfile.TemporaryDirectory() as root:
            dump = os.path.join(root, "dump")
            os.makedirs(os.path.join(dump, "tpk"))
            gxt = make_gxt(width=64, height=64, kind=0, size=2048)
            short = make_gxt(width=96, height=64, kind=0xA0000000, size=3072)  # layout butuh 4096
            record = container([gxt, gxt, gxt, short])
            files = {"tpk/Chunk00.tpk": record,
                     "tpk/Chunk00.bin": struct.pack("<8I", 1, 1, 1, 0, len(record), 0, 0, 0),
                     "font.gxt": gxt}
            for rel, data in files.items():
                with open(os.path.join(dump, rel), "wb") as f:
                    f.write(data)
            out = os.path.join(root, "out")
            self.assertEqual(gp.main([dump, "-o", out]), 0)
            names = sorted(n for n in os.listdir(out) if n.endswith(".png"))
            self.assertEqual(names, ["file_UBC1_SWIZZLED_1_64x64.png", "tpk_UBC1_SWIZZLED_1_64x64.png",
                                     "tpk_UBC1_SWIZZLED_2_64x64.png"])
            with open(os.path.join(out, "laporan_sampel.md"), encoding="utf-8") as f:
                self.assertIn("layout butuh 4096", f.read())
            repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            for bad in (out, os.path.join(dump, "x"), os.path.join(repo, "x")):
                with self.assertRaises(SystemExit):
                    gp.main([dump, "-o", bad])


if __name__ == "__main__":
    unittest.main()
