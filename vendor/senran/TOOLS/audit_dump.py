#!/usr/bin/env python3
"""Audit read-only untuk dump PS Vita (roadmap tahap 2, 4, 5).

Hanya membaca header dan metadata. Tidak mendekripsi, mengekstrak, atau
menyalin aset. Hanya memakai pustaka standar Python (bisa jalan di Termux).
"""
import argparse
import hashlib
import os
import struct
import sys
from collections import Counter

HEAD_SIZE = 4096
MAX_USM_CHUNKS = 2_000_000


class FormatError(ValueError):
    pass


def unpack(fmt, data, off=0):
    if off < 0 or off + struct.calcsize(fmt) > len(data):
        raise FormatError(f"data terpotong pada offset 0x{off:X}")
    return struct.unpack_from(fmt, data, off)


def read_at(f, off, size):
    if not 0 <= off < 1 << 62:
        raise FormatError("offset di luar batas")
    f.seek(off)
    return f.read(size)


def clean(value):
    """Buat string dari file aman untuk dimasukkan ke tabel Markdown."""
    text = "".join(c if c.isprintable() else " " for c in str(value))
    return text.replace("|", "\\|").replace("`", "'")


def identify(head):
    """Kenali format dari signature, bukan dari ekstensi."""
    signatures = (
        (b"SCE\0", "SCE/SELF"),
        (b"\x7fELF", "ELF"),
        (b"\0PSF", "PSF (param.sfo)"),
        (b"AFS2", "AFS2 (AWB)"),
        (b"CRID", "CRI USM"),
        (b"@UTF", "CRI @UTF table"),
        (b"CPK ", "CRI CPK"),
        (b"GXT\0", "GXT"),
        (b"\x89PNG\r\n\x1a\n", "PNG"),
        (b"RIFF", "RIFF"),
        (b"PK\x03\x04", "ZIP"),
        (b"<?xml", "XML"),
        (b"\xef\xbb\xbf<?xml", "XML"),
    )
    for magic, name in signatures:
        if head.startswith(magic):
            return name
    return "tidak dikenal" if head else "kosong"


def parse_sfo(data):
    magic, _version, key_table, data_table, count = unpack("<4sIIII", data)
    if magic != b"\0PSF":
        raise FormatError("bukan file PSF")
    if count > 1024:
        raise FormatError(f"jumlah entri tidak wajar: {count}")
    result = {}
    for i in range(count):
        key_off, fmt, length, _max_len, value_off = unpack("<HHIII", data, 20 + i * 16)
        start = key_table + key_off
        end = data.find(b"\0", start)
        if start >= len(data) or end < 0:
            raise FormatError("tabel kunci rusak")
        key = data[start:end].decode("utf-8", "replace")
        pos = data_table + value_off
        raw = data[pos:pos + length]
        if len(raw) != length:
            raise FormatError(f"nilai {key} terpotong")
        if fmt == 0x0404:
            result[key] = unpack("<I", raw)[0]
        else:
            result[key] = raw.rstrip(b"\0").decode("utf-8", "replace")
    return result


def parse_elf_header(data):
    if data[:4] != b"\x7fELF":
        raise FormatError("bukan header ELF")
    ei_class, ei_data = unpack("<BB", data, 4)
    if ei_class != 1 or ei_data != 1:
        return {"kelas": ei_class, "endian": ei_data, "catatan": "bukan ELF32 little-endian"}
    e_type, machine, _ver, entry, _phoff = unpack("<HHIII", data, 16)
    phnum = unpack("<H", data, 44)[0]
    return {
        "kelas": "ELF32",
        "endian": "little",
        "e_type": f"0x{e_type:04X}",
        "e_machine": "ARM (0x28)" if machine == 0x28 else f"0x{machine:04X}",
        "entry": f"0x{entry:08X}",
        "program_headers": phnum,
    }


def parse_self(f, size):
    head = read_at(f, 0, HEAD_SIZE)
    magic, version, _sdk, header_type, _meta = unpack("<4sIHHI", head)
    if magic != b"SCE\0":
        raise FormatError("bukan file SCE")
    info = {"versi_sce": version, "header_type": header_type}
    if header_type != 1:
        info["catatan"] = "header SCE bukan tipe SELF"
        return info
    header_len, elf_size, self_size = unpack("<QQQ", head, 16)
    appinfo_off, elf_off = unpack("<QQ", head, 56)
    section_info_off = unpack("<Q", head, 88)[0]
    info.update(header_length=header_len, ukuran_elf=elf_size, ukuran_self=self_size)
    if appinfo_off + 16 <= size:
        authid = unpack("<Q", read_at(f, appinfo_off, 8))[0]
        info["authid"] = f"0x{authid:016X}"
    elf = parse_elf_header(read_at(f, elf_off, 52))
    info.update({f"elf_{k}": v for k, v in elf.items()})
    count = elf.get("program_headers", 0)
    if not 0 < count <= 64:
        return info
    # Tiap entri segment info: offset, length, compression, encryption.
    states = []
    for i in range(count):
        raw = read_at(f, section_info_off + i * 32, 32)
        _off, _length, compression, encryption = unpack("<QQQQ", raw)
        comp = {1: "tidak terkompresi", 2: "terkompresi"}.get(compression, f"?{compression}")
        enc = {1: "terenkripsi", 2: "tidak terenkripsi"}.get(encryption, f"?{encryption}")
        states.append(f"{comp}, {enc}")
    for state, n in Counter(states).items():
        info[f"segmen ({state})"] = n
    return info


def classify_audio(head):
    if head.startswith(b"VAGp"):
        return "VAG"
    if head.startswith(b"RIFF"):
        return "RIFF (kemungkinan ATRAC9/WAV)"
    # Signature HCA bisa disamarkan dengan bit tinggi pada tiap byte.
    if len(head) >= 4 and bytes(b & 0x7F for b in head[:4]) == b"HCA\0":
        return "HCA" if head[:3] == b"HCA" else "HCA (header tersamar)"
    if head.startswith(b"\x80\x00"):
        return "kemungkinan ADX"
    return "tidak dikenal"


def parse_awb(f, size):
    head = read_at(f, 0, 16)
    magic, version, off_size, id_size, count, align, subkey = unpack("<4sBBHIHH", head)
    if magic != b"AFS2":
        raise FormatError("bukan AFS2")
    if off_size not in (2, 4) or id_size not in (2, 4) or not 0 < count <= 100_000:
        raise FormatError("header AFS2 tidak wajar")
    table_pos = 16 + count * id_size
    raw = read_at(f, table_pos, (count + 1) * off_size)
    offsets = unpack(f"<{count + 1}{'H' if off_size == 2 else 'I'}", raw)
    if any(a > b for a, b in zip(offsets, offsets[1:])) or offsets[-1] > size:
        raise FormatError("tabel offset di luar file atau tidak berurutan")
    codecs = Counter()
    for off in offsets[:-1]:
        if align:
            off = (off + align - 1) // align * align
        codecs[classify_audio(read_at(f, off, 8))] += 1
    return {
        "versi": version,
        "jumlah_stream": count,
        "alignment": align,
        "subkey_tidak_nol": subkey != 0,
        "codec": ", ".join(f"{k}: {v}" for k, v in sorted(codecs.items())),
        "ukuran_cocok": offsets[-1] == size,
    }


def parse_usm(f, size):
    if read_at(f, 0, 4) != b"CRID":
        raise FormatError("bukan USM (CRID)")
    chunks = Counter()
    pos = 0
    for _ in range(MAX_USM_CHUNKS):
        if pos + 8 > size:
            break
        magic, length = unpack(">4sI", read_at(f, pos, 8))
        if magic not in (b"CRID", b"@SFV", b"@SFA", b"@ALP", b"@SBT", b"@CUE"):
            break
        if pos + 8 + length > size:
            break
        chunks[magic.decode("ascii")] += 1
        pos += 8 + length
    return {
        "chunk": ", ".join(f"{k}: {v}" for k, v in sorted(chunks.items())),
        "struktur_utuh_sampai_akhir": pos == size,
        "byte_terbaca": pos,
    }


def parse_gxt(f, size):
    magic, version, count, data_off, data_size = unpack("<4sIIII", read_at(f, 0, 20))
    if magic != b"GXT\0":
        raise FormatError("bukan GXT")
    return {
        "versi": f"0x{version:08X}",
        "jumlah_tekstur": count,
        "data_offset": data_off,
        "data_size": data_size,
        "data_dalam_batas_file": data_off + data_size <= size,
    }


def probe_unknown(head):
    """Ringkasan header untuk format yang belum dikenal (mis. TPK, CAT)."""
    words = [f"0x{unpack('<I', head, i)[0]:08X}" for i in range(0, min(len(head), 32) - 3, 4)]
    return {"header_u32_le": " ".join(words)}


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def audit(root, with_hash=False):
    files, errors = [], []
    walk_error = lambda e: errors.append((str(e.filename), str(e)))
    for base, dirs, names in os.walk(root, onerror=walk_error):
        dirs.sort()
        for name in sorted(names):
            path = os.path.join(base, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            if os.path.islink(path) or not os.path.isfile(path):
                errors.append((rel, "dilewati: bukan file biasa"))
                continue
            entry = {"path": rel, "details": None}
            try:
                entry["size"] = os.path.getsize(path)
                with open(path, "rb") as f:
                    head = f.read(32)
                    kind = entry["format"] = identify(head)
                    parser = {
                        "SCE/SELF": parse_self,
                        "AFS2 (AWB)": parse_awb,
                        "CRI USM": parse_usm,
                        "GXT": parse_gxt,
                    }.get(kind)
                    if kind == "PSF (param.sfo)":
                        if entry["size"] > 1 << 20:
                            raise FormatError("param.sfo terlalu besar")
                        entry["details"] = parse_sfo(read_at(f, 0, entry["size"]))
                    elif kind == "ELF":
                        entry["details"] = parse_elf_header(read_at(f, 0, 52))
                    elif parser:
                        entry["details"] = parser(f, entry["size"])
                    elif rel.lower().endswith((".tpk", ".cat", ".bin", ".acf", ".dat")):
                        entry["details"] = probe_unknown(head)
                if with_hash:
                    entry["sha256"] = sha256(path)
            except (OSError, FormatError) as exc:
                errors.append((rel, str(exc)))
            files.append(entry)
    return files, errors


def table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(clean(c) for c in row) + " |" for row in rows]
    return lines


def render(files, errors, expected_title):
    total = sum(f.get("size", 0) for f in files)
    out = ["# Laporan Audit Header Dump", "",
           f"- Jumlah file: {len(files)}", f"- Total byte: {total}", ""]

    out += ["## Identitas title", ""]
    sfo = next((f for f in files if f["path"].lower() == "sce_sys/param.sfo"), None)
    if sfo and sfo["details"]:
        keys = ("TITLE_ID", "TITLE", "CONTENT_ID", "CATEGORY", "APP_VER", "VERSION", "PSP2_SYSTEM_VER")
        d = sfo["details"]
        out += table(["Kunci", "Nilai"], [(k, d[k]) for k in keys if k in d])
        match = "cocok" if d.get("TITLE_ID") == expected_title else "TIDAK COCOK"
        out += ["", f"TITLE_ID terhadap `{clean(expected_title)}`: **{match}**"]
    else:
        out.append("`sce_sys/param.sfo` tidak ada atau tidak dapat dibaca.")

    out += ["", "## Format menurut signature", ""]
    counts = Counter((os.path.splitext(f["path"])[1].lower() or "(tanpa)", f.get("format", "gagal dibaca"))
                     for f in files)
    out += table(["Ekstensi", "Signature", "Jumlah"],
                 [(ext, kind, n) for (ext, kind), n in sorted(counts.items())])

    out += ["", "## Detail per file", ""]
    for f in files:
        if not f["details"] or f is sfo:
            continue
        out += [f"### {clean(f['path'])}", "", f"Signature: {f['format']}; ukuran: {f['size']} byte", ""]
        out += table(["Field", "Nilai"], f["details"].items()) + [""]

    out += ["## Manifest", ""]
    hashed = any("sha256" in f for f in files)
    headers = ["Path", "Byte", "Signature"] + (["SHA-256"] if hashed else [])
    out += table(headers, [
        [f["path"], f.get("size", "?"), f.get("format", "?")] + ([f.get("sha256", "?")] if hashed else [])
        for f in files])

    out += ["", "## Error dan anomali", ""]
    out += table(["Path", "Pesan"], errors) if errors else ["Tidak ada."]
    out += ["", "> Signature yang cocok tidak membuktikan dump lengkap atau isi file utuh.", ""]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dump", help="direktori dump, mis. .../PCSE00787")
    ap.add_argument("-o", "--output", help="file laporan Markdown (default: stdout)")
    ap.add_argument("--hash", action="store_true", help="hitung SHA-256 tiap file (lambat)")
    ap.add_argument("--title-id", default="PCSE00787")
    args = ap.parse_args(argv)

    root = os.path.realpath(args.dump)
    if not os.path.isdir(root):
        ap.error(f"direktori tidak ditemukan: {args.dump}")
    if args.output:
        target = os.path.realpath(args.output)
        if os.path.commonpath([root, target]) == root:
            ap.error("laporan tidak boleh ditulis di dalam direktori dump")
        if os.path.exists(target):
            ap.error("file laporan sudah ada; pakai nama lain")

    files, errors = audit(root, args.hash)
    if not files:
        print("Tidak ada file yang terbaca.", file=sys.stderr)
        return 1
    report = render(files, errors, args.title_id)
    if args.output:
        with open(target, "x", encoding="utf-8") as f:
            f.write(report)
        print(f"{len(files)} file diperiksa, {len(errors)} error. Laporan: {target}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
