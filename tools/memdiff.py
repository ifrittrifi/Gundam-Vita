#!/usr/bin/env python3
"""Analisis dump memori Gundam-Switch (cache/dump_memori/NN/memori.bin.gz) untuk mencari alamat bar atau angka.
Pemakaian:
  memdiff.py cari  D1.gz NILAI [--tipe u32|u16|u8|f32]            alamat yang bernilai NILAI (angka di layar)
  memdiff.py ubah  D1.gz D2.gz [--dari A --ke B] [--turun|--naik]   alamat yang berubah dari D1 ke D2
  memdiff.py saring D1.gz D2.gz D3.gz ... --pola "turun,turun"       tahan alamat yang polanya cocok di tiap pasangan
  memdiff.py baca  D1.gz ALAMAT [--jumlah 16]                        tampilkan isi memori
Alamat guest 0x9xxxxxxx = heap game, 0x81xxxxxx = eboot/data. --tipe default u32; bar HP sering float (f32) atau u16/u32.
Dump kedua dan seterusnya diambil setelah nilai di layar berubah (mis. kena damage); alamat yang konsisten berubah = kandidat cheat."""
import argparse, gzip, struct, sys
import numpy as np

T = {"u8": np.uint8, "u16": np.dtype("<u2"), "u32": np.dtype("<u4"), "f32": np.dtype("<f4")}

def muat(path):
    data = gzip.open(path, "rb").read()
    if data[:6] != b"GMEM1\n":
        sys.exit(f"{path}: bukan dump GMEM1")
    out, o = {}, 6
    while o < len(data):
        a, n = struct.unpack_from("<II", data, o); o += 8
        out[a] = np.frombuffer(data, np.uint8, n, o); o += n
    return out

def tipe(arr, t):
    dt = np.dtype(T[t]); k = dt.itemsize
    return arr[: len(arr) // k * k].view(dt)

def kosong(n): return np.zeros(n, np.uint8)

def pasangan(d1, d2, t):
    """Hasilkan (alamat_dasar, v1, v2) untuk tiap blok yang ada di salah satu dump."""
    k = np.dtype(T[t]).itemsize
    for a in sorted(set(d1) | set(d2)):
        b1, b2 = d1.get(a), d2.get(a)
        n = len(b1 if b1 is not None else b2)
        b1 = b1 if b1 is not None else kosong(n); b2 = b2 if b2 is not None else kosong(n)
        yield a, tipe(b1, t), tipe(b2, t), k

def cmd_cari(a):
    d = muat(a.dump1); t = a.tipe
    v = np.dtype(T[t]).type(float(a.nilai) if t == "f32" else int(a.nilai, 0))
    hasil = []
    for base, arr in d.items():
        x = tipe(arr, t)
        for i in np.nonzero(x == v)[0]:
            hasil.append(base + int(i) * np.dtype(T[t]).itemsize)
    for h in hasil[: a.batas]: print(f"0x{h:08X}")
    print(f"-- {len(hasil)} alamat", file=sys.stderr)

def cocok(x1, x2, a):
    m = x1 != x2
    if a.dari is not None: m &= x1 == np.dtype(x1.dtype).type(float(a.dari) if a.tipe == "f32" else int(a.dari, 0))
    if a.ke is not None: m &= x2 == np.dtype(x2.dtype).type(float(a.ke) if a.tipe == "f32" else int(a.ke, 0))
    if a.turun: m &= x2 < x1
    if a.naik: m &= x2 > x1
    return m

def cmd_ubah(a):
    d1, d2 = muat(a.dump1), muat(a.dump2); n = 0
    for base, x1, x2, k in pasangan(d1, d2, a.tipe):
        for i in np.nonzero(cocok(x1, x2, a))[0]:
            if n < a.batas: print(f"0x{base + int(i) * k:08X}  {x1[i]} -> {x2[i]}")
            n += 1
    print(f"-- {n} alamat berubah", file=sys.stderr)

def cmd_saring(a):
    pola = a.pola.split(","); dumps = [muat(p) for p in a.dumps]
    if len(pola) != len(dumps) - 1: sys.exit("jumlah pola harus = jumlah dump - 1")
    kandidat = None
    for j, p in enumerate(pola):
        cur = set()
        class A: pass
        o = A(); o.tipe = a.tipe; o.dari = o.ke = None; o.turun = p == "turun"; o.naik = p == "naik"
        for base, x1, x2, k in pasangan(dumps[j], dumps[j + 1], a.tipe):
            m = (x1 == x2) if p == "tetap" else cocok(x1, x2, o)
            cur.update(base + int(i) * k for i in np.nonzero(m)[0])
        kandidat = cur if kandidat is None else kandidat & cur
        print(f"-- setelah pasangan {j + 1}: {len(kandidat)} kandidat", file=sys.stderr)
    last = dumps[-1]
    for h in sorted(kandidat)[: a.batas]:
        base = max(b for b in last if b <= h); i = (h - base) // np.dtype(T[a.tipe]).itemsize
        print(f"0x{h:08X}  nilai terakhir {tipe(last[base], a.tipe)[i]}")

def cmd_baca(a):
    d = muat(a.dump1); h = int(a.alamat, 0)
    base = max((b for b in d if b <= h), default=None)
    if base is None or h - base >= len(d[base]): sys.exit("alamat tidak ada di dump (blok nol atau di luar rentang)")
    seg = bytes(d[base][h - base: h - base + a.jumlah])
    print(" ".join(f"{b:02x}" for b in seg))
    for t, f in (("u32", "<I"), ("f32", "<f"), ("u16", "<H")):
        k = struct.calcsize(f)
        if len(seg) >= k: print(t, struct.unpack_from(f, seg)[0])

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    for nama in ("cari", "ubah", "saring", "baca"):
        s = sp.add_parser(nama); s.add_argument("--tipe", default="u32", choices=list(T)); s.add_argument("--batas", type=int, default=200)
        if nama == "cari": s.add_argument("dump1"); s.add_argument("nilai")
        if nama == "ubah":
            s.add_argument("dump1"); s.add_argument("dump2"); s.add_argument("--dari"); s.add_argument("--ke")
            s.add_argument("--turun", action="store_true"); s.add_argument("--naik", action="store_true")
        if nama == "saring": s.add_argument("dumps", nargs="+"); s.add_argument("--pola", required=True, help="turun|naik|ubah|tetap, dipisah koma")
        if nama == "baca": s.add_argument("dump1"); s.add_argument("alamat"); s.add_argument("--jumlah", type=int, default=16)
    a = p.parse_args()
    {"cari": cmd_cari, "ubah": cmd_ubah, "saring": cmd_saring, "baca": cmd_baca}[a.cmd](a)

main()
