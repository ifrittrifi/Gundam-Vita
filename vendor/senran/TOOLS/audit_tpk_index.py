#!/usr/bin/env python3
"""Uji dugaan struktur indeks tpk/ChunkNN.bin terhadap tpk/ChunkNN.tpk.

Read-only. Isi aset tidak diekstrak: dari .tpk hanya dibaca 64 byte header,
awal tabel di 0x40, dan 16 byte pertama tiap record untuk mengenali signature.
"""
import argparse
import os
import re
import sys
from collections import Counter

from audit_dump import FormatError, identify, read_at, table, unpack

HEADER = 16
RECORD = 16
TABLE_START = 0x40
MAX_INDEX_SIZE = 16 << 20


def parse_index(data):
    v0, v1, count, v3 = unpack("<4I", data)
    if len(data) != HEADER + count * RECORD:
        raise FormatError(f"ukuran {len(data)} tidak cocok dengan jumlah record {count}")
    if not count:
        raise FormatError("indeks tidak punya record")
    records = [unpack("<4I", data, HEADER + i * RECORD) for i in range(count)]
    return (v0, v1, count, v3), records


def entries(records):
    """(ukuran, offset): k0/k1 dan k2/k3 dibaca sebagai u64 little-endian.

    Pembacaan 64-bit adalah dugaan: k1 dan k3 selalu nol pada dump yang diaudit.
    """
    return [(r[0] | r[1] << 32, r[2] | r[3] << 32) for r in records]


def check_layout(spans, tpk_size, tpk_header):
    pairs = list(zip(spans, spans[1:]))
    return {
        "record pertama di offset 0": spans[0][1] == 0,
        "ukuran record pertama = tpk u32[3] + u32[4]": spans[0][0] == tpk_header[3] + tpk_header[4],
        "pasangan bersambung (offset + ukuran = offset berikutnya)":
            f"{sum(off + size == nxt for (size, off), (_, nxt) in pairs)} dari {len(pairs)}",
        "akhir record terakhir = ukuran tpk": sum(spans[-1]) == tpk_size,
        "record di luar file": sum(off + size > tpk_size for size, off in spans),
        "offset kelipatan 0x40": all(off % 0x40 == 0 for _, off in spans),
        "record berukuran 0": sum(size == 0 for size, _ in spans),
        "total ukuran = ukuran tpk": sum(size for size, _ in spans) == tpk_size,
    }


def magic_label(head):
    kind = identify(head)
    if kind not in ("tidak dikenal", "kosong"):
        return kind
    if re.fullmatch(rb"[A-Z0-9@][A-Za-z0-9 _@]{2}[A-Za-z0-9 _\x00]", head[:4]):
        return "teks " + repr(head[:4].rstrip(b"\0").decode("ascii"))
    return "lainnya"


def audit_pair(index_path, tpk_path):
    if os.path.getsize(index_path) > MAX_INDEX_SIZE:
        raise FormatError("file indeks terlalu besar")
    with open(index_path, "rb") as f:
        header, records = parse_index(f.read())
    tpk_size = os.path.getsize(tpk_path)
    with open(tpk_path, "rb") as f:
        tpk_header = unpack("<8I", read_at(f, 0, 32))
        table_rows = []
        for i in range(8):
            raw = read_at(f, TABLE_START + i * RECORD, RECORD)
            if len(raw) == RECORD:
                table_rows.append(unpack("<4I", raw))
        spans = entries(records)
        magics = Counter()
        # Record 0 adalah header + tabel tpk sendiri; record kosong tidak punya data.
        for size, offset in spans[1:]:
            if size and offset + size <= tpk_size:
                magics[magic_label(read_at(f, offset, min(size, 16)))] += 1
    return {
        "header": header,
        "records": records,
        "tpk_size": tpk_size,
        "tpk_header": tpk_header,
        "table_rows": table_rows,
        "layout": check_layout(spans, tpk_size, tpk_header),
        "magics": magics,
    }


def hex_rows(rows, start=0):
    return table(["#", "k0", "k1", "k2", "k3"],
                 [[start + i] + [f"0x{v:08X}" for v in r] for i, r in enumerate(rows)])


def render(name, result):
    records = result["records"]
    count = len(records)
    out = [f"## {name}", "",
           f"- Record: {count}; ukuran tpk: {result['tpk_size']} byte",
           "- Header indeks: " + " ".join(f"0x{v:X}" for v in result["header"]),
           "- Header tpk: " + " ".join(f"0x{v:X}" for v in result["tpk_header"]),
           "", "### Uji layout (ukuran = k0, offset = k2)", ""]
    out += table(["Pemeriksaan", "Hasil"], result["layout"].items())
    out += ["", "### Signature di awal tiap record (tanpa record 0 dan record kosong)", ""]
    out += table(["Signature", "Jumlah"], result["magics"].most_common(15))
    out += ["", "### Record awal", ""] + hex_rows(records[:12])
    tail = max(len(records) - 4, 0)
    out += ["", "### Record akhir", ""] + hex_rows(records[tail:], tail)
    out += ["", "### Awal tabel tpk (offset 0x40)", ""] + hex_rows(result["table_rows"])
    return out + [""]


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
    out, failed = ["# Laporan Indeks TPK", ""], 0
    for name in names:
        stem = os.path.splitext(name)[0]
        try:
            out += render(stem, audit_pair(os.path.join(folder, stem + ".bin"), os.path.join(folder, name)))
        except (OSError, FormatError) as exc:
            failed += 1
            out += [f"## {stem}", "", f"Gagal: {exc}", ""]
    report = "\n".join(out)
    if args.output:
        with open(target, "x", encoding="utf-8") as f:
            f.write(report)
        print(f"{len(names)} chunk diperiksa, {failed} gagal. Laporan: {target}")
    else:
        print(report)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
