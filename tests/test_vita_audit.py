"""Uji dengan data sintetis (tanpa konten game)."""
import os, struct, sys, tempfile, unittest, zlib

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import vita_audit as va

BASE = 0x81000000


def make_elf(import_size=0x34):
    seg = bytearray(0x400)
    exp, imp = 0x100, 0x120
    struct.pack_into("<27s", seg, 4, b"TestMod")
    struct.pack_into("<5I", seg, 36, exp, exp + 0x20, imp, imp + import_size, 0x1234)
    struct.pack_into("<HHHHIIIII", seg, exp, 0x20, 1, 0, 1, 0, 0, 0xAAAA, 0, BASE + 0x200)
    struct.pack_into("<H4xH", seg, imp, import_size, 2)
    at, tab = (16, 28) if import_size == 0x34 else (12, 20)
    struct.pack_into("<II", seg, imp + at, 0xBBBB, BASE + 0x220)
    struct.pack_into("<I", seg, imp + tab, BASE + 0x200)
    struct.pack_into("<2I", seg, 0x200, 0x11, 0x22)
    seg[0x220:0x228] = b"SceTest\0"
    eh = b"\x7fELF\x01\x01\x01" + bytes(9) + struct.pack(
        "<HHIIIIIHHHHHH", 0xFE04, 40, 1, 0, 52, 0, 0, 52, 32, 1, 0, 0, 0)
    ph = struct.pack("<8I", 1, 84, BASE, 0, len(seg), len(seg), 5, 16)
    return eh + ph + bytes(seg)


def make_self(encrypted):
    elf = make_elf()
    payload = zlib.compress(elf[84:])
    head = bytearray(0x200)
    head[:4] = b"SCE\0"
    struct.pack_into("<QQ", head, 64, 0x80, 0xC0)
    struct.pack_into("<Q", head, 88, 0x100)
    head[0x80:0x80 + 52] = elf[:52]
    head[0xC0:0xC0 + 32] = elf[52:84]
    struct.pack_into("<QQQI", head, 0x100, 0x200, len(payload), 2, 1 if encrypted else 2)
    return bytes(head) + payload


def make_psarc():
    manifest, data = b"a/x.bin", b"hello"
    packed = zlib.compress(manifest)
    toc_len = 32 + 60 + 4
    head = b"PSAR" + struct.pack(">HH4sIIIII", 1, 4, b"zlib", toc_len, 30, 2, 65536, 0)
    entry = lambda b, n, o: bytes(16) + struct.pack(">I", b) + n.to_bytes(5, "big") + o.to_bytes(5, "big")
    toc = entry(0, len(manifest), toc_len) + entry(1, len(data), toc_len + len(packed))
    toc += struct.pack(">HH", len(packed), len(data))
    return head + toc + packed + data


class Tests(unittest.TestCase):
    def run_on(self, fn, data):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f")
            with open(p, "wb") as f:
                f.write(data)
            return fn(p)

    def check_module(self, r):
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["module_name"], "TestMod")
        self.assertEqual(r["imports"][0]["library"], "SceTest")
        self.assertEqual(r["imports"][0]["function_nids"], ["0x00000011", "0x00000022"])
        self.assertEqual(r["exports"][0]["functions"], 1)

    def test_elf_both_import_layouts(self):
        for size in (0x34, 0x24):
            self.check_module(self.run_on(va.audit_module, make_elf(size)))

    def test_self_plain_compressed(self):
        self.check_module(self.run_on(va.audit_module, make_self(False)))

    def test_self_encrypted_is_only_reported(self):
        self.assertEqual(self.run_on(va.audit_module, make_self(True))["status"], "terenkripsi")

    def test_garbage_does_not_crash(self):
        for data in (b"", b"junk" * 10, make_elf()[:100]):
            self.assertTrue(self.run_on(va.audit_module, data)["status"].startswith("gagal"))

    def test_psarc(self):
        r = self.run_on(va.audit_psarc, make_psarc())
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["files"], [{"name": "a/x.bin", "size": 5}])

    def test_refuses_output_inside_dump(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(va.main(["x", d, os.path.join(d, "out")]), 1)


if __name__ == "__main__":
    unittest.main()
