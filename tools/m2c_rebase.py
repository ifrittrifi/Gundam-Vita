#!/usr/bin/env python3
"""Beri tiap modul m2c_*.elf alamat dasar unik (semua dump asli berbasis 0x81000000 dan saling bertumpukan).
Hanya p_vaddr/p_paddr segmen PT_LOAD yang digeser; relokasi PT_SCE_RELA dihitung dari basis baru oleh vita_elf_prep
(CI) dan oleh pemuat runtime (rt_host.c). Urutan nama + ukuran menentukan alamat, jadi hasilnya deterministik.
Pustaka sistem (libc, libfios2, ...) yang berbasis 0x81000000 juga bisa digeser, ke alamat tetap dari tabel lib_bases.txt
(baris "nama 0xALAMAT"); alamat itu dipilih agar override fungsi di recompile.sh tetap berlaku.
pemakaian: m2c_rebase.py <folder elf> <folder keluar> [lib_bases.txt]   -> keluar/*.elf (header digeser) dan keluar/bases.tsv"""
import os, struct, sys

START, LIMIT = 0x82100000, 0x8F000000   # eboot (data+bss) berakhir di 0x8207CF30

def main():
    src, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    fixed = {}
    if len(sys.argv) > 3:
        for l in open(sys.argv[3]):
            l = l.split("#")[0].split()
            if len(l) == 2: fixed[l[0] + ".elf"] = int(l[1], 16)
    names = sorted(n for n in os.listdir(src) if (n.startswith("m2c_") or n in fixed) and n.endswith(".elf"))
    cur, rows, real = START, [], {}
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
        span = (hi - lo + 0xFFFF) & ~0xFFFF; real[n] = hi - lo
        base = fixed.get(n, cur)
        if n not in fixed and cur + span > LIMIT:
            raise SystemExit(f"ruang alamat modul habis di {n}")
        delta = base - lo
        for o in loads:
            for k in (8, 12):
                struct.pack_into("<I", b, o + k, (struct.unpack_from("<I", b, o + k)[0] + delta) & 0xFFFFFFFF)
        open(os.path.join(out, n), "wb").write(b)
        rows.append(f"{n}\t{lo:08X}\t{base:08X}\t{span:X}")
        if n not in fixed: cur += span
    # pustaka bertabel tetap tidak boleh saling tumpang tindih (ukuran sebenarnya, bukan yang dibulatkan)
    ext = sorted((int(r.split("\t")[2], 16), int(r.split("\t")[2], 16) + real[r.split("\t")[0]]) for r in rows if r.split("\t")[0] in fixed)
    for (a0, a1), (b0, b1) in zip(ext, ext[1:]):
        if a1 > b0: raise SystemExit(f"pustaka tumpang tindih: 0x{a0:08X}-0x{a1:08X} dan 0x{b0:08X}-0x{b1:08X}")
    open(os.path.join(out, "bases.tsv"), "w").write("\n".join(rows) + "\n")
    print(f"{len(rows)} modul dipindah (m2c: 0x{START:08X}-0x{cur:08X}, pustaka tetap: {len(fixed)})")

main()
