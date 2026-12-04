#!/usr/bin/env python3
"""Kelompokkan record TPK yang belum dikenali menurut pola header-nya.

Read-only. Isi aset tidak diekstrak atau disalin: laporan hanya memuat pola
(angka u32 kecil; angka lain disamarkan), hitungan, rentang ukuran, dan
kelas entropi.
"""
import argparse
import math
import os
import sys
from collections import Counter

from audit_dump import FormatError, identify, read_at, table, unpack
from audit_tpk_index import entries, parse_index

SAMPLE = 4096
WORDS = 8
SMALL = 0x1000
MAX_GROUPS = 25


def shape(head):
    """Pola 8 u32 pertama. Hanya nilai <= 0x1000 yang ditampilkan."""
    parts = []
    for i in range(min(len(head) // 4, WORDS)):
        value = unpack("<I", head, i * 4)[0]
        parts.append(f"{value:X}" if value <= SMALL else "*")
    return " ".join(parts) or "(kurang dari 4 byte)"


def entropy_class(sample):
    if len(sample) < 1024:
        return "sampel kecil"
    total = len(sample)
    bits = -sum(n / total * math.log2(n / total) for n in Counter(sample).values())
    if bits >= 7.5:
        return "tinggi"
    return "sedang" if bits >= 5 else "rendah"


def nested_header(head, size):
    """Apakah record diawali header seperti .tpk: 1 1 0 0x40 <ukuran tabel>?"""
    if len(head) < 20:
        return None
    v0, v1, v2, header_size, table_size = unpack("<5I", head)
    if (v0, v1, v2, header_size) != (1, 1, 0, 0x40):
        return None
    return "muat dalam record" if header_size + table_size <= size else "melebihi record"


def new_group():
    return {"count": 0, "min": None, "max": 0, "chunks": Counter(), "entropy": Counter()}


def scan_pair(stem, index_path, tpk_path, groups, totals):
    with open(index_path, "rb") as f:
        _, records = parse_index(f.read())
    tpk_size = os.path.getsize(tpk_path)
    with open(tpk_path, "rb") as f:
        for size, offset in entries(records)[1:]:
            if not size:
                totals["kosong"] += 1
                continue
            if offset + size > tpk_size:
                totals["di luar file"] += 1
                continue
            sample = read_at(f, offset, min(size, SAMPLE))
            if identify(sample[:16]) != "tidak dikenal":
                totals["sudah dikenali: " + identify(sample[:16])] += 1
                continue
            totals["belum dikenali"] += 1
            nested = nested_header(sample, size)
            if nested:
                totals["header mirip .tpk, " + nested] += 1
            group = groups.setdefault(shape(sample), new_group())
            group["count"] += 1
            group["min"] = size if group["min"] is None else min(group["min"], size)
            group["max"] = max(group["max"], size)
            group["chunks"][stem] += 1
            group["entropy"][entropy_class(sample)] += 1


def counts_text(counter):
    return ", ".join(f"{k}: {v}" for k, v in sorted(counter.items()))


def render(groups, totals, errors):
    out = ["# Laporan Pola Record TPK", "", "## Ringkasan", ""]
    out += table(["Kategori", "Jumlah"], sorted(totals.items()))
    ordered = sorted(groups.items(), key=lambda item: (-item[1]["count"], item[0]))
    shown = ordered[:MAX_GROUPS]
    covered = sum(g["count"] for _, g in shown)
    out += ["", "## Kelompok pola", "",
            f"- Jumlah pola berbeda: {len(ordered)}",
            f"- {len(shown)} pola terbesar mencakup {covered} dari {totals['belum dikenali']} record",
            "- Pola: delapan u32 pertama (little-endian, heksadesimal); `*` = nilai di atas 0x1000", ""]
    out += table(["Pola", "Jumlah", "Ukuran min", "Ukuran maks", "Chunk", "Entropi (sampel awal)"],
                 [[key, g["count"], g["min"], g["max"], counts_text(g["chunks"]), counts_text(g["entropy"])]
                  for key, g in shown])
    out += ["", "## Error", ""]
    out += table(["Chunk", "Pesan"], errors) if errors else ["Tidak ada."]
    out += ["", "> Pola yang sama tidak membuktikan format yang sama. Entropi tinggi tidak membedakan "
            "kompresi, enkripsi, atau data acak.", ""]
    return "\n".join(out)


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
    groups, totals, errors = {}, Counter(), []
    for name in names:
        stem = os.path.splitext(name)[0]
        try:
            scan_pair(stem, os.path.join(folder, stem + ".bin"), os.path.join(folder, name), groups, totals)
        except (OSError, FormatError) as exc:
            errors.append((stem, str(exc)))
    report = render(groups, totals, errors)
    if args.output:
        with open(target, "x", encoding="utf-8") as f:
            f.write(report)
        print(f"{len(names)} chunk, {totals['belum dikenali']} record belum dikenali, "
              f"{len(errors)} error. Laporan: {target}")
    else:
        print(report)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
