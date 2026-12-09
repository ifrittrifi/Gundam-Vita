#!/usr/bin/env python3
"""Beri tiap modul m2c_*.elf alamat dasar unik (semua dump asli berbasis 0x81000000 dan saling bertumpukan).
Hanya p_vaddr/p_paddr segmen PT_LOAD yang digeser; relokasi PT_SCE_RELA dihitung dari basis baru oleh vita_elf_prep
(CI) dan oleh pemuat runtime (rt_host.c). Urutan nama + ukuran menentukan alamat, jadi hasilnya deterministik.
pemakaian: m2c_rebase.py <folder elf> <folder keluar>   -> keluar/*.elf (header digeser) dan keluar/bases.tsv"""
import os, struct, sys

START, LIMIT = 0x82100000, 0x8F000000   # eboot (data+bss) berakhir di 0x8207CF30

def main():
    src, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    names = sorted(n for n in os.listdir(src) if n.startswith("m2c_") and n.endswith(".elf"))
    cur, rows = START, []
    for n in names:
        b = bytearray(open(os.path.join(src, n), "rb").read())
        if b[:4] != b"\x7fELF":
            print(f"lewati {n}: bukan ELF"); continue
        phoff, phnum = struct.unpack_from("<I", b, 28)[0], struct.unpack_from("<H", b, 44)[0]
        loads = [phoff + 32 * i for i in range(phnum) if struct.unpack_from("<I", b, phoff + 32 * i)[0] == 1]
        if not loads:
            print(f"lewati {n}: tanpa PT_LOAD"); continue
        lo = min(struct.unpack_from("<I", b, o + 8)[0] for o in loads)
        hi = max(struct.unpack_from("<I", b, o + 8)[0] + struct.unpack_from("<I", b, o + 20)[0] for o in loads)
        span = (hi - lo + 0xFFFF) & ~0xFFFF
        if cur + span > LIMIT:
            raise SystemExit(f"ruang alamat modul habis di {n}")
        delta = cur - lo
        for o in loads:
            for k in (8, 12):
                struct.pack_into("<I", b, o + k, (struct.unpack_from("<I", b, o + k)[0] + delta) & 0xFFFFFFFF)
        open(os.path.join(out, n), "wb").write(b)
        rows.append(f"{n}\t{lo:08X}\t{cur:08X}\t{span:X}")
        cur += span
    open(os.path.join(out, "bases.tsv"), "w").write("\n".join(rows) + "\n")
    print(f"{len(rows)} modul dipindah ke 0x{START:08X}-0x{cur:08X}")

main()
