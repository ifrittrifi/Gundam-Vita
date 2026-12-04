"""Uji dengan ELF sintetis. Uji integrasi butuh tools/fetch_reference.sh."""
import os, struct, subprocess, sys, tempfile, unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import rebase_modules as rm

PREP = os.path.join(ROOT, "third_party", "ref", "senranev", "TOOLS", "vita_elf_prep.py")


def make_module():
    """Dua PT_LOAD + satu relokasi ABS32: data[0] -> seg0+0x10."""
    text = bytearray(0x200)
    struct.pack_into("<27s", text, 4, b"mot_test")          # SceModuleInfo di offset 0
    struct.pack_into("<I", text, 0x44, 0xFFFFFFFF)
    struct.pack_into("<I", text, 0x48, 0xFFFFFFFF)
    struct.pack_into("<2I", text, 0x4C, 0x100, 0x100)       # exidx kosong
    data = bytes(0x20)
    # format 1: symseg 0, kode ABS32, datseg 1, offset 0, addend 0x10
    rela = struct.pack("<2I", 1 | (2 << 8) | (1 << 16), 0x10 << 10)
    off = 52 + 3 * 32
    ph = struct.pack("<8I", 1, off, 0x81000000, 0, len(text), len(text), 5, 16)
    ph += struct.pack("<8I", 1, off + len(text), 0x81001000, 0, len(data), len(data), 6, 16)
    ph += struct.pack("<8I", 0x60000000, off + len(text) + len(data), 0, 0, len(rela), 0, 0, 4)
    eh = b"\x7fELF\x01\x01\x01" + bytes(9) + struct.pack(
        "<HHIIIIIHHHHHH", 0xFE04, 40, 1, 0, 52, 0, 0, 52, 32, 3, 0, 0, 0)
    return eh + ph + bytes(text) + data + rela


def vaddr(elf, i):
    return struct.unpack_from("<I", elf, 52 + i * 32 + 8)[0]


class Tests(unittest.TestCase):
    def test_segments_do_not_overlap(self):
        a, end = rm.rebase(make_module(), 0x84000000)
        b, _ = rm.rebase(make_module(), end)
        self.assertEqual([vaddr(a, 0), vaddr(a, 1), vaddr(b, 0), vaddr(b, 1)],
                         [0x84000000, 0x84010000, 0x84020000, 0x84030000])

    def test_self_is_rejected(self):
        with self.assertRaises(ValueError):
            rm.rebase(b"SCE\0" + bytes(100), 0x84000000)

    @unittest.skipUnless(os.path.exists(PREP), "referensi belum diambil")
    def test_reference_prep_relocates_to_new_base(self):
        with tempfile.TemporaryDirectory() as d:
            src, out, work = (os.path.join(d, n) for n in ("in", "out", "work"))
            os.mkdir(src)
            with open(os.path.join(src, "m.suprx"), "wb") as f:
                f.write(make_module())
            self.assertEqual(rm.main(["x", src, out, "--base", "0x85000000"]), 0)
            subprocess.run([sys.executable, PREP, os.path.join(out, "m.elf"), work],
                           check=True, capture_output=True)
            with open(os.path.join(work, "xrefs.tsv")) as f:
                self.assertEqual(f.read().split(), ["85010000", "ABS32", "85000010"])


if __name__ == "__main__":
    unittest.main()
