"""Tes dengan fixture sintetis. Tidak memakai data game."""
import io
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import audit_dump as ad


def make_sfo(values):
    keys, data, entries = b"", b"", b""
    for key, value in values.items():
        raw = value.encode() + b"\0"
        entries += struct.pack("<HHIII", len(keys), 0x0204, len(raw), len(raw), len(data))
        keys += key.encode() + b"\0"
        data += raw
    key_table = 20 + len(entries)
    header = struct.pack("<4sIIII", b"\0PSF", 0x101, key_table, key_table + len(keys), len(values))
    return header + entries + keys + data


def make_self(encryption):
    appinfo, elf, segments = 0x80, 0xA0, 0x100
    header = struct.pack("<4sIHHI", b"SCE\0", 3, 0, 1, 0)
    header += struct.pack("<13Q", 0x1000, 0x2000, 0x3000, 0, 4, appinfo, elf, 0, 0, segments, 0, 0, 0)
    blob = bytearray(0x200)
    blob[:len(header)] = header
    blob[appinfo:appinfo + 8] = struct.pack("<Q", 0x2F00000000000001)
    ehdr = bytearray(52)
    ehdr[:6] = b"\x7fELF\x01\x01"
    struct.pack_into("<HHIII", ehdr, 16, 0xFE04, 0x28, 1, 0x1234, 52)
    struct.pack_into("<H", ehdr, 44, 2)
    blob[elf:elf + 52] = ehdr
    for i in range(2):
        struct.pack_into("<QQQQ", blob, segments + i * 32, 0, 0, 1, encryption)
    return bytes(blob)


def make_awb():
    # 2 stream, offset 4 byte, id 2 byte, alignment 32.
    head = struct.pack("<4sBBHIHH", b"AFS2", 2, 4, 2, 2, 32, 0) + struct.pack("<2H", 0, 1)
    head += struct.pack("<3I", 32, 70, 104)
    blob = bytearray(104)
    blob[:len(head)] = head
    blob[32:36] = b"HCA\0"
    blob[96:100] = b"\xc8\xc3\xc1\x00"  # entri kedua: 70 dibulatkan ke 96
    return bytes(blob)


def chunk(magic, length):
    return magic + struct.pack(">I", length) + b"\0" * length


class ParserTests(unittest.TestCase):
    def test_sfo(self):
        self.assertEqual(ad.parse_sfo(make_sfo({"TITLE_ID": "PCSE00787"})), {"TITLE_ID": "PCSE00787"})

    def test_sfo_truncated(self):
        with self.assertRaises(ad.FormatError):
            ad.parse_sfo(make_sfo({"TITLE_ID": "PCSE00787"})[:-4])

    def test_self_segment_states(self):
        for value, label in ((1, "terenkripsi"), (2, "tidak terenkripsi")):
            blob = make_self(value)
            info = ad.parse_self(io.BytesIO(blob), len(blob))
            self.assertEqual(info["elf_e_machine"], "ARM (0x28)")
            self.assertEqual(info["elf_entry"], "0x00001234")
            self.assertEqual(info[f"segmen (tidak terkompresi, {label})"], 2)

    def test_self_garbage_offset(self):
        blob = bytearray(make_self(2))
        struct.pack_into("<Q", blob, 88, 2**64 - 1)  # section_info_offset
        with self.assertRaises(ad.FormatError):
            ad.parse_self(io.BytesIO(blob), len(blob))

    def test_awb(self):
        blob = make_awb()
        info = ad.parse_awb(io.BytesIO(blob), len(blob))
        self.assertEqual(info["jumlah_stream"], 2)
        self.assertEqual(info["codec"], "HCA: 1, HCA (header tersamar): 1")
        self.assertTrue(info["ukuran_cocok"])

    def test_awb_truncated(self):
        blob = make_awb()[:80]
        with self.assertRaises(ad.FormatError):
            ad.parse_awb(io.BytesIO(blob), len(blob))

    def test_usm_complete_and_truncated(self):
        blob = chunk(b"CRID", 24) + chunk(b"@SFV", 40) + chunk(b"@SFA", 8)
        self.assertTrue(ad.parse_usm(io.BytesIO(blob), len(blob))["struktur_utuh_sampai_akhir"])
        cut = blob[:-3]
        self.assertFalse(ad.parse_usm(io.BytesIO(cut), len(cut))["struktur_utuh_sampai_akhir"])

    def test_gxt(self):
        blob = struct.pack("<4sIIII", b"GXT\0", 0x10000003, 1, 64, 16) + b"\0" * 60
        self.assertTrue(ad.parse_gxt(io.BytesIO(blob), len(blob))["data_dalam_batas_file"])


class EndToEndTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dump = os.path.join(tmp.name, "PCSE00787")
        self.report = os.path.join(tmp.name, "report.md")
        self.write("sce_sys/param.sfo", make_sfo({"TITLE_ID": "PCSE00787", "TITLE": "A|B\nC"}))
        self.write("eboot.bin", make_self(2))
        self.write("sound/a.awb", make_awb())
        self.write("sound/broken.awb", b"AFS2")
        self.write("tpk/Chunk00.tpk", bytes(range(64)))
        self.write("empty", b"")

    def write(self, rel, data):
        path = os.path.join(self.dump, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def test_report(self):
        self.assertEqual(ad.main([self.dump, "-o", self.report, "--hash"]), 0)
        with open(self.report, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("**cocok**", text)
        self.assertIn("A\\|B C", text)
        self.assertIn("### tpk/Chunk00.tpk", text)
        self.assertIn("| sound/broken.awb | data terpotong", text)
        self.assertIn("SHA-256", text)

    def test_refuses_output_inside_dump_or_overwrite(self):
        with open(self.report, "w") as f:
            f.write("lama")
        for target in (os.path.join(self.dump, "eboot.bin"), self.report):
            with self.assertRaises(SystemExit):
                ad.main([self.dump, "-o", target])
        with open(self.report) as f:
            self.assertEqual(f.read(), "lama")


if __name__ == "__main__":
    unittest.main()
