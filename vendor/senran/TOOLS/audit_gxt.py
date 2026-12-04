#!/usr/bin/env python3
"""Validasi header GXT, baik file .gxt maupun section GXT di dalam .tpk.

Read-only. Hanya header dan tabel info tekstur yang dibaca; data piksel dan
palet tidak dibaca atau disalin.

Struktur dan nilai format mengikuti include/psp2/gxt.h dan gxm.h dari
vitasdk/vita-headers.
"""
import argparse
import os
import sys
from collections import Counter

from audit_dump import FormatError, read_at, table, unpack
from audit_tpk_tree import Walker

VERSION_3 = 0x10000003
HEADER = ENTRY = 32
MAX_TEXTURES = 4096
MAX_DIMENSION = 4096

TYPES = {0x00: "SWIZZLED", 0x40: "CUBE", 0x60: "LINEAR", 0x80: "TILED",
         0xA0: "SWIZZLED_ARBITRARY", 0xC0: "LINEAR_STRIDED", 0xE0: "CUBE_ARBITRARY"}

# kode (format >> 24): (nama, lebar blok, tinggi blok, bit per blok)
FORMATS = {code: (name, 1, 1, bits) for code, name, bits in (
    (0x00, "U8", 8), (0x01, "S8", 8), (0x02, "U4U4U4U4", 16), (0x03, "U8U3U3U2", 16),
    (0x04, "U1U5U5U5", 16), (0x05, "U5U6U5", 16), (0x06, "S5S5U6", 16), (0x07, "U8U8", 16),
    (0x08, "S8S8", 16), (0x0C, "U8U8U8U8", 32), (0x0D, "S8S8S8S8", 32), (0x94, "P4", 4),
    (0x95, "P8", 8), (0x98, "U8U8U8", 24), (0x99, "S8S8S8", 24))}
FORMATS.update({
    0x80: ("PVRT2BPP", 8, 4, 64), 0x81: ("PVRT4BPP", 4, 4, 64),
    0x82: ("PVRTII2BPP", 8, 4, 64), 0x83: ("PVRTII4BPP", 4, 4, 64),
    0x85: ("UBC1", 4, 4, 64), 0x86: ("UBC2", 4, 4, 128), 0x87: ("UBC3", 4, 4, 128),
    0x88: ("UBC4", 4, 4, 64), 0x89: ("SBC4", 4, 4, 64),
    0x8A: ("UBC5", 4, 4, 128), 0x8B: ("SBC5", 4, 4, 128)})


def minimum_size(code, width, height):
    """Batas bawah byte untuk mip pertama; None bila format tidak ada di tabel."""
    if code not in FORMATS:
        return None
    _, block_w, block_h, bits = FORMATS[code]
    return (-(-width // block_w) * -(-height // block_h) * bits + 7) // 8


def parse_gxt(f, base, size):
    """Kembalikan (header, tekstur). FormatError bila struktur dasarnya rusak."""
    if size < HEADER:
        raise FormatError("lebih kecil dari header")
    magic, version, count, data_off, data_size, p4, p8 = unpack("<4s6I", read_at(f, base, 28))
    if magic != b"GXT\0":
        raise FormatError("magic bukan GXT")
    if version != VERSION_3:
        raise FormatError(f"versi tidak didukung 0x{version:08X}")
    if not 0 < count <= MAX_TEXTURES:
        raise FormatError("jumlah tekstur di luar batas")
    table_end = HEADER + count * ENTRY
    if table_end > size:
        raise FormatError("tabel tekstur terpotong")
    if data_off < table_end:
        raise FormatError("data menimpa tabel tekstur")
    if data_off + data_size > size:
        raise FormatError("data melebihi ukuran")
    raw = read_at(f, base + HEADER, count * ENTRY)
    if len(raw) != count * ENTRY:
        raise FormatError("tabel tekstur terpotong")
    keys = ("offset", "size", "palette", "flags", "type", "format", "width", "height", "mips")
    textures = [dict(zip(keys, unpack("<6I2HB", raw, i * ENTRY))) for i in range(count)]
    header = {"data_off": data_off, "data_size": data_size, "p4": p4, "p8": p8,
              "table_end": table_end, "slack": size - data_off - data_size}
    return header, textures


def check_texture(header, texture):
    """Daftar masalah satu tekstur (kosong berarti lolos semua pemeriksaan)."""
    problems = []
    start, end = header["data_off"], header["data_off"] + header["data_size"]
    if not (start <= texture["offset"] and texture["offset"] + texture["size"] <= end):
        problems.append("data di luar blok data")
    width, height = texture["width"], texture["height"]
    if not (0 < width <= MAX_DIMENSION and 0 < height <= MAX_DIMENSION):
        problems.append("dimensi tidak wajar")
        return problems
    if texture["type"] >> 24 not in TYPES or texture["type"] & 0xFFFFFF:
        problems.append("tipe tidak dikenal")
    code = texture["format"] >> 24
    needed = minimum_size(code, width, height)
    if needed is None:
        problems.append("format tidak dikenal")
    elif texture["size"] < needed:
        problems.append("data lebih kecil dari mip pertama")
    palettes = {0x94: header["p4"], 0x95: header["p8"]}.get(code)
    if palettes is not None and texture["palette"] >= palettes:
        problems.append("indeks palet di luar batas")
    return problems


class Stats:
    def __init__(self):
        self.totals = Counter()
        self.errors = Counter()
        self.problems = Counter()
        self.formats = Counter()
        self.dimensions = Counter()
        self.mips = Counter()
        self.sources = Counter()

    def add(self, f, base, size, source):
        self.totals["GXT ditemukan"] += 1
        self.sources[source, "GXT"] += 1
        try:
            header, textures = parse_gxt(f, base, size)
        except FormatError as exc:
            self.errors[str(exc)] += 1
            return
        self.totals["GXT dengan header valid"] += 1
        self.totals["data mulai tepat setelah tabel"] += header["data_off"] == header["table_end"]
        slack = header["slack"]
        self.totals["sisa setelah data: " + ("0" if not slack else "1-63" if slack < 64 else "64 atau lebih")] += 1
        bad = False
        for texture in textures:
            self.totals["tekstur"] += 1
            self.sources[source, "tekstur"] += 1
            problems = check_texture(header, texture)
            self.problems.update(problems)
            self.totals["tekstur lolos semua pemeriksaan"] += not problems
            bad = bad or bool(problems)
            code = texture["format"] >> 24
            name = FORMATS.get(code, (f"0x{code:02X}",))[0]
            kind = TYPES.get(texture["type"] >> 24, "?")
            self.formats[name, kind, f"0x{texture['format']:08X}", f"0x{texture['type']:08X}"] += 1
            self.dimensions[f"{texture['width']}x{texture['height']}"] += 1
            self.mips[texture["mips"]] += 1
        self.totals["GXT tanpa masalah tekstur"] += not bad


class GxtWalker(Walker):
    def __init__(self, stats):
        super().__init__()
        self.stats = stats
        self.source = ""

    def on_leaf(self, f, offset, size, sample):
        if sample.startswith(b"GXT\0"):
            self.stats.add(f, offset, size, self.source)


def section(title, headers, rows):
    return ["", f"## {title}", ""] + (table(headers, rows) if rows else ["Tidak ada."])


def render(embedded, standalone, walker, errors):
    out = ["# Laporan Validasi GXT"]
    for title, stats in (("GXT di dalam TPK", embedded), ("File .gxt (pembanding)", standalone)):
        out += section(f"{title}: ringkasan", ["Kategori", "Jumlah"], sorted(stats.totals.items()))
        out += section(f"{title}: GXT yang gagal diparsing", ["Alasan", "Jumlah"], stats.errors.most_common())
        out += section(f"{title}: masalah tekstur", ["Masalah", "Jumlah"], stats.problems.most_common())
        out += section(f"{title}: format", ["Format dasar", "Tipe", "Nilai format", "Nilai tipe", "Jumlah"],
                       [list(key) + [n] for key, n in stats.formats.most_common()])
        out += section(f"{title}: 20 dimensi terbanyak", ["Dimensi", "Jumlah"], stats.dimensions.most_common(20))
        out += section(f"{title}: jumlah mip", ["Mip", "Jumlah"], sorted(stats.mips.items()))
    out += section("Sebaran per sumber", ["Sumber", "Jenis", "Jumlah"],
                   [[*key, n] for key, n in sorted(embedded.sources.items())])
    out += section("Penelusuran TPK", ["Kategori", "Jumlah"], sorted(walker.totals.items()))
    out += section("Kegagalan parse container", ["Alasan", "Jumlah"], walker.failures.most_common())
    out += section("Error file", ["Sumber", "Pesan"], errors)
    out += ["", "> Lolos pemeriksaan berarti header konsisten. Data piksel tidak didekode, jadi gambarnya "
            "belum terbukti benar. Batas ukuran hanya memeriksa mip pertama.", ""]
    return "\n".join(out)


def audit(root):
    folder = os.path.join(root, "tpk")
    embedded, standalone, errors = Stats(), Stats(), []
    walker = GxtWalker(embedded)
    for name in sorted(n for n in os.listdir(folder) if n.lower().endswith(".tpk")):
        stem = os.path.splitext(name)[0]
        walker.source = stem
        try:
            walker.scan_pair(os.path.join(folder, stem + ".bin"), os.path.join(folder, name))
        except (OSError, FormatError) as exc:
            errors.append((stem, str(exc)))
    for base, dirs, names in os.walk(root):
        dirs.sort()
        for name in sorted(names):
            path = os.path.join(base, name)
            if name.lower().endswith(".gxt") and os.path.isfile(path) and not os.path.islink(path):
                rel = os.path.relpath(path, root).replace(os.sep, "/")
                try:
                    with open(path, "rb") as f:
                        standalone.add(f, 0, os.path.getsize(path), rel)
                except OSError as exc:
                    errors.append((rel, str(exc)))
    return embedded, standalone, walker, errors


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dump", help="direktori dump, mis. .../PCSE00787")
    ap.add_argument("-o", "--output", help="file laporan Markdown (default: stdout)")
    args = ap.parse_args(argv)

    root = os.path.realpath(args.dump)
    if not os.path.isdir(os.path.join(root, "tpk")):
        ap.error(f"folder tpk tidak ditemukan di: {args.dump}")
    if args.output:
        target = os.path.realpath(args.output)
        if os.path.commonpath([root, target]) == root:
            ap.error("laporan tidak boleh ditulis di dalam direktori dump")
        if os.path.exists(target):
            ap.error("file laporan sudah ada; pakai nama lain")

    embedded, standalone, walker, errors = audit(root)
    report = render(embedded, standalone, walker, errors)
    if args.output:
        with open(target, "x", encoding="utf-8") as f:
            f.write(report)
        print(f"{embedded.totals['GXT ditemukan']} GXT di TPK, {standalone.totals['GXT ditemukan']} file .gxt, "
              f"{len(errors)} error. Laporan: {target}")
    else:
        print(report)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
