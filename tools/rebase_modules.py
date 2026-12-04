#!/usr/bin/env python3
"""Beri tiap modul PRX alamat dasar unik sebelum rekompilasi statis.

Pemakaian: python3 rebase_modules.py <folder_elf> <folder_keluaran> [--base 0x84000000]
Masukan: ELF Vita polos (*.elf, *.suprx). SELF/terenkripsi dilewati.
Yang diubah hanya p_vaddr segmen PT_LOAD pada salinan; relokasi kemudian
diterapkan oleh vita_elf_prep.py (referensi SenranEV) memakai alamat baru.
Keluaran berisi kode game: jangan di-commit.
"""
import os, struct, sys

ALIGN, LIMIT = 0x10000, 0x8F000000   # 0x8F000000 = area variabel HLE di referensi


def up(x):
    return (x + ALIGN - 1) & ~(ALIGN - 1)


def rebase(data, base):
    """Kembalikan (elf_baru, alamat_akhir)."""
    if data[:6] != b"\x7fELF\x01\x01" or struct.unpack_from("<H", data, 16)[0] != 0xFE04:
        raise ValueError("bukan ELF ET_SCE_RELEXEC polos")
    out = bytearray(data)
    phoff = struct.unpack_from("<I", data, 28)[0]
    entsize, num = struct.unpack_from("<HH", data, 42)
    cur, loads = base, 0
    for i in range(num):
        o = phoff + i * entsize
        if struct.unpack_from("<I", data, o)[0] != 1:
            continue
        memsz = struct.unpack_from("<I", data, o + 20)[0]
        struct.pack_into("<I", out, o + 8, cur)
        cur = up(cur + max(memsz, 1))
        loads += 1
    if not loads:
        raise ValueError("tidak ada segmen PT_LOAD")
    return bytes(out), cur


def main(argv):
    base = 0x84000000
    if "--base" in argv:
        i = argv.index("--base")
        base = int(argv[i + 1], 16)
        argv = argv[:i] + argv[i + 2:]
    if len(argv) != 3:
        print(__doc__)
        return 2
    src, out = os.path.realpath(argv[1]), os.path.realpath(argv[2])
    if not os.path.isdir(src) or os.path.commonpath([src, out]) == src:
        print("Folder masukan harus ada, dan keluaran harus di luarnya.")
        return 1
    paths = sorted(os.path.relpath(os.path.join(r, f), src) for r, _, fs in os.walk(src)
                   for f in fs if f.lower().endswith((".suprx", ".elf")) and f.lower() != "eboot.elf")
    os.makedirs(out, exist_ok=True)
    rows, skipped = [], []
    for rel in paths:
        with open(os.path.join(src, rel), "rb") as f:
            data = f.read()
        try:
            new, end = rebase(data, base)
            if end > LIMIT:
                print("Ruang alamat habis di", rel)
                return 1
        except (ValueError, struct.error) as e:
            skipped.append((rel, str(e)))
            continue
        dst = os.path.join(out, os.path.splitext(rel)[0] + ".elf")
        if os.path.exists(dst) and any(r[0] == os.path.relpath(dst, out) for r in rows):
            print("Nama keluaran bentrok:", rel)
            return 1
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(new)
        rows.append((os.path.relpath(dst, out), base, end))
        base = end
    with open(os.path.join(out, "layout.tsv"), "w") as f:
        f.writelines("%s\t%08X\t%08X\n" % r for r in rows)
    for rel, why in skipped:
        print("dilewati: %s (%s)" % (rel, why))
    print("modul ditata: %d, dilewati: %d, akhir: 0x%08X" % (len(rows), len(skipped), base))
    return 0 if rows else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
