#!/usr/bin/env python3
"""Telusuri container bertingkat di dalam .tpk.

Layout yang diuji (dugaan dari tabel awal enam .tpk):

  header  : u32 1, 1, 0, ukuran_header (0x20/0x40), ukuran_body, a, n
  body +0 : u32 0, n, a, x
  body +16: u32 0, offset[n], ukuran[n]   (offset relatif ke awal body)

Read-only. Tidak mengekstrak aset. Laporan hanya memuat hitungan, rentang
ukuran, signature, dan pola u32 yang nilainya di atas 0x1000 disamarkan.
"""
import argparse
import os
import sys
from collections import Counter

from audit_dump import FormatError, read_at, table, unpack
from audit_tpk_index import entries, magic_label, parse_index
from audit_tpk_records import SAMPLE, shape

MAX_SECTIONS = 4096
MAX_DEPTH = 8
MAX_NODES = 2_000_000
MAX_ROWS = 40


def container_header(head):
    """(ukuran_header, ukuran_body, a, n) bila diawali header container."""
    if len(head) < 28:
        return None
    v0, v1, v2, header_size, body_size, a, n = unpack("<7I", head)
    if (v0, v1, v2) != (1, 1, 0) or header_size not in (0x20, 0x40):
        return None
    return header_size, body_size, a, n


def parse_sections(f, base, limit, header):
    """Daftar (offset_absolut, ukuran) dan sifat tabel. FormatError bila tidak cocok."""
    header_size, body_size, a, n = header
    if header_size + body_size > limit:
        raise FormatError("body melebihi ruang")
    if not 0 < n <= MAX_SECTIONS:
        raise FormatError("jumlah section di luar batas")
    table_size = 20 + 8 * n
    if table_size > body_size:
        raise FormatError("tabel melebihi body")
    body = base + header_size
    raw = read_at(f, body, table_size)
    if len(raw) != table_size:
        raise FormatError("tabel terpotong")
    zero, count, kind, _x, zero2 = unpack("<5I", raw)
    if (zero, count, kind, zero2) != (0, n, a, 0):
        raise FormatError("awalan tabel tidak cocok")
    values = unpack(f"<{2 * n}I", raw, 20)
    spans = list(zip(values[:n], values[n:]))
    if any(off < table_size or off + size > body_size for off, size in spans):
        raise FormatError("section di luar body")
    ordered = sorted(s for s in spans if s[1])
    flags = {
        "tanpa tumpang tindih": all(o + s <= nxt for (o, s), (nxt, _) in zip(ordered, ordered[1:])),
        "bersambung rapat": all(o + s == nxt for (o, s), (nxt, _) in zip(ordered, ordered[1:])),
        "berakhir di ujung body": bool(ordered) and sum(ordered[-1]) == body_size,
    }
    return [(body + off, size) for off, size in spans], flags


def looks_like_text(sample):
    """Apakah sampel didominasi ASCII tercetak dan NUL (kandidat tabel nama)?"""
    printable = sum(32 <= b < 127 for b in sample)
    return (len(sample) >= 16 and printable >= len(sample) * 0.3
            and printable + sample.count(0) >= len(sample) * 0.95)


def leaf_label(sample):
    label = magic_label(sample[:16])
    if label != "lainnya":
        return label
    if looks_like_text(sample):
        return "kandidat teks"
    return "pola " + shape(sample)


class Walker:
    def __init__(self):
        self.totals = Counter()
        self.failures = Counter()
        self.flags = Counter()
        self.leaves = {}
        self.nodes = 0

    def add_leaf(self, key, size):
        stat = self.leaves.setdefault(key, [0, size, size])
        stat[0] += 1
        stat[1] = min(stat[1], size)
        stat[2] = max(stat[2], size)

    def on_leaf(self, f, offset, size, sample):
        """Kait untuk alat lain; dipanggil untuk tiap section yang bukan container."""

    def walk(self, f, base, limit, header, depth):
        """Urai satu container. Mengembalikan False bila tabelnya tidak cocok."""
        try:
            sections, flags = parse_sections(f, base, limit, header)
        except FormatError as exc:
            self.failures[str(exc)] += 1
            return False
        _, _, a, n = header
        self.totals[f"container terurai, kedalaman {depth}"] += 1
        self.flags.update(k for k, ok in flags.items() if ok)
        self.flags["diperiksa"] += 1
        for index, (offset, size) in enumerate(sections):
            self.nodes += 1
            if self.nodes > MAX_NODES:
                raise FormatError("terlalu banyak section")
            if not size:
                self.add_leaf((a, n, index, "kosong"), 0)
                continue
            sample = read_at(f, offset, min(size, SAMPLE))
            child = container_header(sample)
            if child and depth < MAX_DEPTH:
                ok = self.walk(f, offset, size, child, depth + 1)
                label = "container" if ok else "mirip container, tabel tidak cocok"
            else:
                label = leaf_label(sample)
                self.on_leaf(f, offset, size, sample)
            self.add_leaf((a, n, index, label), size)
        return True

    def scan_pair(self, index_path, tpk_path):
        with open(index_path, "rb") as f:
            _, records = parse_index(f.read())
        tpk_size = os.path.getsize(tpk_path)
        with open(tpk_path, "rb") as f:
            for size, offset in entries(records):
                if not size or offset + size > tpk_size:
                    self.totals["record kosong atau di luar file"] += 1
                    continue
                header = container_header(read_at(f, offset, min(size, 28)))
                if not header:
                    self.totals["record tanpa header container"] += 1
                    continue
                self.totals["record dengan header container"] += 1
                if self.walk(f, offset, size, header, 1):
                    self.totals["record terurai"] += 1
                    if header[0] + header[1] < size:
                        extra = offset + header[0] + header[1]
                        rest = size - header[0] - header[1]
                        self.totals["record terurai dengan data setelah body"] += 1
                        self.add_leaf(("-", "-", "setelah body",
                                       leaf_label(read_at(f, extra, min(rest, SAMPLE)))), rest)


def render(walker, errors):
    out = ["# Laporan Container TPK", "", "## Ringkasan", ""]
    out += table(["Kategori", "Jumlah"], sorted(walker.totals.items()))
    out += ["", "## Sifat tabel pada container terurai", ""]
    out += table(["Sifat", "Jumlah"], sorted(walker.flags.items()))
    out += ["", "## Kegagalan parse", ""]
    out += table(["Alasan", "Jumlah"], walker.failures.most_common()) if walker.failures else ["Tidak ada."]
    ordered = sorted(walker.leaves.items(), key=lambda item: (-item[1][0], str(item[0])))
    out += ["", "## Isi section", "",
            f"- {len(ordered)} kombinasi; ditampilkan {min(len(ordered), MAX_ROWS)} terbesar",
            "- `a`, `n` = u32[5] dan u32[6] container induk; `*` = nilai di atas 0x1000", ""]
    out += table(["a", "n", "Section", "Isi", "Jumlah", "Ukuran min", "Ukuran maks"],
                 [list(key) + stat for key, stat in ordered[:MAX_ROWS]])
    text = [(key, stat) for key, stat in ordered if key[3] == "kandidat teks"]
    out += ["", "## Semua kombinasi berisi kandidat teks", ""]
    out += (table(["a", "n", "Section", "Isi", "Jumlah", "Ukuran min", "Ukuran maks"],
                  [list(key) + stat for key, stat in text]) if text else ["Tidak ada."])
    out += ["", "## Error", ""]
    out += table(["Chunk", "Pesan"], errors) if errors else ["Tidak ada."]
    return "\n".join(out + [""])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dump", help="direktori dump, mis. .../PCSE00787")
    ap.add_argument("-o", "--output", help="file laporan Markdown (default: stdout)")
    args = ap.parse_args(argv)

    root = os.path.realpath(args.dump)
    folder = os.path.join(root, "tpk")
    if not os.path.isdir(folder):
        ap.error(f"folder tpk tidak ditemukan di: {args.dump}")
    if args.output:
        target = os.path.realpath(args.output)
        if os.path.commonpath([root, target]) == root:
            ap.error("laporan tidak boleh ditulis di dalam direktori dump")
        if os.path.exists(target):
            ap.error("file laporan sudah ada; pakai nama lain")

    names = sorted(n for n in os.listdir(folder) if n.lower().endswith(".tpk"))
    if not names:
        print("Tidak ada file .tpk.", file=sys.stderr)
        return 1
    walker, errors = Walker(), []
    for name in names:
        stem = os.path.splitext(name)[0]
        try:
            walker.scan_pair(os.path.join(folder, stem + ".bin"), os.path.join(folder, name))
        except (OSError, FormatError) as exc:
            errors.append((stem, str(exc)))
    report = render(walker, errors)
    if args.output:
        with open(target, "x", encoding="utf-8") as f:
            f.write(report)
        print(f"{len(names)} chunk, {walker.totals['record terurai']} record terurai, "
              f"{len(errors)} error. Laporan: {target}")
    else:
        print(report)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
