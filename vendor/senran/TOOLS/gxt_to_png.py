#!/usr/bin/env python3
"""Konversi SAMPEL tekstur GXT ke PNG untuk memeriksa apakah dekodenya benar.

Dump hanya dibaca. PNG hasilnya adalah aset game: simpan di perangkat dan
jangan dimasukkan ke repository.

Dasar layout:
- format dan urutan kanal: vitasdk/vita-headers (gxm.h);
- SWIZZLED: urutan Morton dengan y di bit genap; tekstur non-persegi diisi per
  kotak terbesar sepanjang sisi panjang (referensi pihak ketiga);
- SWIZZLED_ARBITRARY: ukuran blok dibulatkan ke pangkat dua lalu dipotong;
  disimpulkan dari ukuran data dan pemeriksaan visual sampel.
"""
import argparse
import os
import struct
import sys
import zlib
from collections import Counter

from audit_dump import FormatError, read_at, table
from audit_gxt import FORMATS, TYPES, check_texture, parse_gxt
from audit_tpk_tree import Walker

SWIZZLED, ARBITRARY = 0x00000000, 0xA0000000
RGBA8_ARGB = 0x0C001000
BC_BYTES = {0x85000000: 8, 0x86000000: 16, 0x87000000: 16}  # swizzle ABGR (standar)


def next_pow2(n):
    return 1 << (n - 1).bit_length()


def compact_bits(value):
    """Ambil bit pada posisi genap dan rapatkan."""
    result = shift = 0
    while value:
        result |= (value & 1) << shift
        value >>= 2
        shift += 1
    return result


def morton_position(index, width, height):
    """(x, y) elemen ke-index pada layout swizzle; width dan height pangkat dua."""
    side = min(width, height)
    square, inner = divmod(index, side * side)
    x, y = compact_bits(inner >> 1), compact_bits(inner)
    if width > height:
        x += square * side
    else:
        y += square * side
    return x, y


def color565(value):
    r, g, b = value >> 11, (value >> 5) & 63, value & 31
    return (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2)


def decode_color(block, allow_transparent):
    c0, c1, bits = struct.unpack("<HHI", block)
    a, b = color565(c0), color565(c1)
    palette = [a + (255,), b + (255,)]
    if c0 > c1 or not allow_transparent:
        palette += [tuple((2 * p + q) // 3 for p, q in zip(a, b)) + (255,),
                    tuple((p + 2 * q) // 3 for p, q in zip(a, b)) + (255,)]
    else:
        palette += [tuple((p + q) // 2 for p, q in zip(a, b)) + (255,), (0, 0, 0, 0)]
    return [palette[bits >> (2 * i) & 3] for i in range(16)]


def decode_bc3_alpha(block):
    a0, a1 = block[0], block[1]
    if a0 > a1:
        values = [a0, a1] + [((7 - i) * a0 + i * a1) // 7 for i in range(1, 7)]
    else:
        values = [a0, a1] + [((5 - i) * a0 + i * a1) // 5 for i in range(1, 5)] + [0, 255]
    bits = int.from_bytes(block[2:8], "little")
    return [values[bits >> (3 * i) & 7] for i in range(16)]


def decode_block(fmt, block):
    """16 piksel RGBA (baris demi baris) dari satu blok BC1/BC2/BC3."""
    if fmt == 0x85000000:
        return decode_color(block, True)
    colors = decode_color(block[8:], False)
    if fmt == 0x86000000:
        bits = int.from_bytes(block[:8], "little")
        alpha = [(bits >> (4 * i) & 15) * 17 for i in range(16)]
    else:
        alpha = decode_bc3_alpha(block[:8])
    return [c[:3] + (a,) for c, a in zip(colors, alpha)]


def layout(fmt, kind, width, height):
    """(lebar, tinggi) dalam elemen, ukuran piksel per elemen, byte per elemen."""
    if kind not in (SWIZZLED, ARBITRARY):
        raise FormatError(f"tipe tidak didukung 0x{kind:08X}")
    if fmt == RGBA8_ARGB:
        step, nbytes = 1, 4
    elif fmt in BC_BYTES:
        step, nbytes = 4, BC_BYTES[fmt]
    else:
        raise FormatError(f"format tidak didukung 0x{fmt:08X}")
    cols, rows = -(-width // step), -(-height // step)
    if kind == SWIZZLED and (cols != next_pow2(cols) or rows != next_pow2(rows)):
        raise FormatError("SWIZZLED dengan dimensi bukan pangkat dua")
    return next_pow2(cols), next_pow2(rows), step, nbytes


def mip0_size(fmt, kind, width, height):
    cols, rows, _, nbytes = layout(fmt, kind, width, height)
    return cols * rows * nbytes


def decode_texture(fmt, kind, width, height, data):
    """RGBA8 untuk mip pertama."""
    cols, rows, step, nbytes = layout(fmt, kind, width, height)
    if len(data) < cols * rows * nbytes:
        raise FormatError("data lebih kecil dari ukuran layout")
    image = bytearray(width * height * 4)
    for index in range(cols * rows):
        ex, ey = morton_position(index, cols, rows)
        px, py = ex * step, ey * step
        if px >= width or py >= height:
            continue
        element = data[index * nbytes:(index + 1) * nbytes]
        if fmt == RGBA8_ARGB:  # byte di memori: B, G, R, A
            b, g, r, a = element
            pixels = [(r, g, b, a)]
        else:
            pixels = decode_block(fmt, element)
        for i, pixel in enumerate(pixels):
            x, y = px + i % step, py + i // step
            if x < width and y < height:
                image[(y * width + x) * 4:(y * width + x) * 4 + 4] = bytes(pixel)
    return bytes(image)


def png_bytes(width, height, rgba):
    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))
    stride = width * 4
    raw = b"".join(b"\0" + rgba[y * stride:(y + 1) * stride] for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class Sampler:
    """Pilih beberapa tekstur per kombinasi (kelompok, format, tipe) dan konversi."""

    def __init__(self, out_dir, per_combo, min_side, max_side):
        self.out_dir, self.per_combo = out_dir, per_combo
        self.min_side, self.max_side = min_side, max_side
        self.taken = Counter()
        self.rows, self.failures = [], []

    def add(self, f, base, size, group, source):
        try:
            header, textures = parse_gxt(f, base, size)
        except FormatError:
            return
        for number, tex in enumerate(textures):
            key = (group, tex["format"], tex["type"])
            sides = (tex["width"], tex["height"])
            if (self.taken[key] >= self.per_combo or min(sides) < self.min_side
                    or max(sides) > self.max_side or check_texture(header, tex)):
                continue
            self.taken[key] += 1
            label = (f"{group}_{FORMATS[tex['format'] >> 24][0]}_{TYPES[tex['type'] >> 24]}"
                     f"_{self.taken[key]}_{sides[0]}x{sides[1]}")
            try:
                needed = mip0_size(tex["format"], tex["type"], *sides)
                if tex["size"] < needed:
                    raise FormatError(f"data {tex['size']} byte, layout butuh {needed}")
                data = read_at(f, base + tex["offset"], needed)
                png = png_bytes(*sides, decode_texture(tex["format"], tex["type"], *sides, data))
            except FormatError as exc:
                self.failures.append((label, source, str(exc)))
                continue
            with open(os.path.join(self.out_dir, label + ".png"), "xb") as out:
                out.write(png)
            self.rows.append((label + ".png", source, number, f"0x{tex['format']:08X}", tex["size"], needed))


class SampleWalker(Walker):
    def __init__(self, sampler):
        super().__init__()
        self.sampler, self.source = sampler, ""

    def on_leaf(self, f, offset, size, sample):
        if sample.startswith(b"GXT\0"):
            self.sampler.add(f, offset, size, "tpk", f"{self.source} @0x{offset:X}")


def convert(root, sampler):
    errors = []
    for base, dirs, names in os.walk(root):
        dirs.sort()
        for name in sorted(names):
            path = os.path.join(base, name)
            if name.lower().endswith(".gxt") and os.path.isfile(path) and not os.path.islink(path):
                rel = os.path.relpath(path, root).replace(os.sep, "/")
                with open(path, "rb") as f:
                    sampler.add(f, 0, os.path.getsize(path), "file", rel)
    folder = os.path.join(root, "tpk")
    walker = SampleWalker(sampler)
    for name in sorted(n for n in os.listdir(folder) if n.lower().endswith(".tpk")):
        stem = os.path.splitext(name)[0]
        walker.source = stem
        try:
            walker.scan_pair(os.path.join(folder, stem + ".bin"), os.path.join(folder, name))
        except (OSError, FormatError) as exc:
            errors.append((stem, str(exc)))
    return errors


def render(sampler, errors):
    out = ["# Laporan Sampel Konversi GXT", "", f"- PNG dibuat: {len(sampler.rows)}",
           f"- Gagal: {len(sampler.failures)}", "", "## Berhasil", ""]
    out += table(["PNG", "Sumber", "Tekstur ke", "Format", "Byte tekstur", "Byte mip pertama"], sampler.rows)
    out += ["", "## Gagal", ""]
    out += table(["Sampel", "Sumber", "Alasan"], sampler.failures) if sampler.failures else ["Tidak ada."]
    out += ["", "## Error", ""]
    out += table(["Sumber", "Pesan"], errors) if errors else ["Tidak ada."]
    out += ["", "> PNG yang berhasil dibuat belum tentu benar. Periksa secara visual.", ""]
    return "\n".join(out)


def is_inside(path, parent):
    return os.path.commonpath([path, parent]) == parent


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dump", help="direktori dump, mis. .../PCSE00787")
    ap.add_argument("-o", "--output", required=True, help="folder baru atau kosong untuk PNG")
    ap.add_argument("--per-combo", type=int, default=2, help="sampel per kombinasi (1-10)")
    ap.add_argument("--min-side", type=int, default=64)
    ap.add_argument("--max-side", type=int, default=1024)
    args = ap.parse_args(argv)

    root = os.path.realpath(args.dump)
    if not os.path.isdir(os.path.join(root, "tpk")):
        ap.error(f"folder tpk tidak ditemukan di: {args.dump}")
    if not 1 <= args.per_combo <= 10:
        ap.error("--per-combo harus 1 sampai 10")
    target = os.path.realpath(args.output)
    repo = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    if is_inside(target, root) or is_inside(target, repo):
        ap.error("folder keluaran tidak boleh di dalam dump atau repository")
    if os.path.exists(target) and (not os.path.isdir(target) or os.listdir(target)):
        ap.error("folder keluaran harus baru atau kosong")
    os.makedirs(target, exist_ok=True)

    sampler = Sampler(target, args.per_combo, args.min_side, args.max_side)
    errors = convert(root, sampler)
    with open(os.path.join(target, "laporan_sampel.md"), "x", encoding="utf-8") as f:
        f.write(render(sampler, errors))
    print(f"{len(sampler.rows)} PNG, {len(sampler.failures)} gagal, {len(errors)} error. Folder: {target}")
    return 1 if errors or not sampler.rows else 0


if __name__ == "__main__":
    sys.exit(main())
