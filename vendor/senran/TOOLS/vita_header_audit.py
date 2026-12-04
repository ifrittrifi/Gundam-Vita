#!/usr/bin/env python3
"""
vita_header_audit.py — Audit header/signature dump PS Vita (tahap 4–6 roadmap).

Hanya membaca dump. Tidak mengubah file sumber. Stdlib saja (jalan di Termux).

Pemakaian:
  python vita_header_audit.py DUMP_DIR -o laporan.md [--scan-mb 64] [--extract-elf OUT_DIR]

  DUMP_DIR       folder dump, mis. /storage/emulated/0/ASENRAN/PCSE00787
  -o             file laporan markdown (default: header_audit.md)
  --scan-mb N    berapa MB awal tiap file besar dipindai untuk signature (0 = seluruh file)
  --extract-elf  jika segmen SELF tidak terenkripsi, tulis ELF hasil rekonstruksi ke folder
                 ini (TETAP di perangkat, jangan di-commit).

Semua nilai di laporan adalah hasil baca langsung; tidak ada tebakan format.
"""
import argparse, hashlib, math, os, re, struct, sys, zlib, datetime

NIDDB = {}  # nid -> nama, dari db vita-headers (opsional)

def load_niddb(d):
    rx = re.compile(r"^\s+([A-Za-z_][\w]*):\s*(0x[0-9A-Fa-f]{8})\s*$")
    for r, _, fs in os.walk(d):
        for fn in fs:
            if fn.endswith((".yml", ".yaml")):
                with open(os.path.join(r, fn), encoding="utf-8", errors="replace") as f:
                    for ln in f:
                        m = rx.match(ln)
                        if m:
                            NIDDB.setdefault(int(m.group(2), 16), m.group(1))

def nidname(n):
    return NIDDB.get(n, "?")

# ---------------------------------------------------------------- util
def hexdump(b, base=0, width=16):
    out = []
    for i in range(0, len(b), width):
        chunk = b[i:i + width]
        hx = " ".join(f"{x:02X}" for x in chunk)
        asc = "".join(chr(x) if 32 <= x < 127 else "." for x in chunk)
        out.append(f"{base + i:08X}  {hx:<{width * 3}} {asc}")
    return "\n".join(out)

def entropy(b):
    if not b:
        return 0.0
    c = [0] * 256
    for x in b:
        c[x] += 1
    n = len(b)
    return -sum((v / n) * math.log2(v / n) for v in c if v)

def sha1_file(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()

def u16(b, o): return struct.unpack_from("<H", b, o)[0]
def u32(b, o): return struct.unpack_from("<I", b, o)[0]
def u64(b, o): return struct.unpack_from("<Q", b, o)[0]
def be32(b, o): return struct.unpack_from(">I", b, o)[0]
def be16(b, o): return struct.unpack_from(">H", b, o)[0]

# Signature yang dicari saat memindai isi file (hanya dilaporkan, tidak ditafsirkan).
SIGS = {
    b"\x7fELF": "ELF",
    b"SCE\x00": "SCE header",
    b"GXT\x00": "GXT",
    b"@UTF": "CRI @UTF",
    b"AFS2": "CRI AFS2",
    b"CRID": "CRI USM CRID",
    b"HCA\x00": "HCA (plain)",
    b"\xC8\xC3\xC1\x00": "HCA (masked)",
    b"\x89PNG": "PNG",
    b"DDS ": "DDS",
    b"RIFF": "RIFF",
    b"\x00PSF": "SFO",
    b"PK\x03\x04": "ZIP",
    b"\x1f\x8b\x08": "GZIP",
    b"\x78\x9c": "zlib 78 9C",
    b"\x78\xda": "zlib 78 DA",
    b"\x28\xb5\x2f\xfd": "ZSTD",
    b"\xDC\xA2\x4D\x00": "TRP",
}
LONG_SIGS = {k: v for k, v in SIGS.items() if len(k) >= 4}  # 2-byte zlib terlalu banyak false positive

def scan_sigs(path, limit):
    counts, first = {}, {}
    size = os.path.getsize(path)
    end = size if limit == 0 else min(size, limit)
    blk = 1 << 22
    with open(path, "rb") as f:
        pos, tail = 0, b""
        while pos < end:
            data = f.read(min(blk, end - pos))
            if not data:
                break
            buf = tail + data
            base = pos - len(tail)
            for sig, name in LONG_SIGS.items():
                i = buf.find(sig)
                while i != -1:  # tail 3 byte < panjang sig, jadi tidak ada hitungan ganda
                    counts[name] = counts.get(name, 0) + 1
                    first.setdefault(name, base + i)
                    i = buf.find(sig, i + 1)
            tail = buf[-3:]
            pos += len(data)
    return end, counts, first

# ---------------------------------------------------------------- SFO
SFO_FMT = {0x0004: "utf8-s", 0x0204: "utf8", 0x0404: "int32"}

def parse_sfo(b):
    if b[:4] != b"\x00PSF":
        return None
    ver, kt, dt, n = u32(b, 4), u32(b, 8), u32(b, 12), u32(b, 16)
    out = [("version", f"0x{ver:08X}")]
    for i in range(n):
        e = 20 + i * 16
        ko, fmt, ln, mx, do = struct.unpack_from("<HHIII", b, e)
        key = b[kt + ko:b.index(b"\x00", kt + ko)].decode("ascii", "replace")
        raw = b[dt + do:dt + do + ln]
        if fmt == 0x0404:
            val = f"0x{u32(raw, 0):08X} ({u32(raw, 0)})"
        else:
            val = raw.rstrip(b"\x00").decode("utf-8", "replace")
        out.append((key, f"{val}  [fmt=0x{fmt:04X} len={ln} max={mx}]"))
    return out

# ---------------------------------------------------------------- ELF / SELF
ETYPES = {0xFE00: "ET_SCE_EXEC", 0xFE04: "ET_SCE_RELEXEC", 0xFE0C: "ET_SCE_STUBLIB",
          0xFFA5: "ET_SCE_PSP2RELEXEC", 2: "ET_EXEC", 3: "ET_DYN", 1: "ET_REL"}
PTYPES = {1: "PT_LOAD", 0x60000000: "PT_SCE_RELA", 0x60000001: "PT_SCE_COMMENT",
          0x60000002: "PT_SCE_VERSION", 0x70000001: "PT_ARM_EXIDX", 7: "PT_TLS"}

def parse_elf_header(e):
    if e[:4] != b"\x7fELF":
        return None
    h = {}
    h["class"] = e[4]; h["data"] = e[5]
    (h["type"], h["machine"], h["version"], h["entry"], h["phoff"], h["shoff"], h["flags"],
     h["ehsize"], h["phentsize"], h["phnum"], h["shentsize"], h["shnum"], h["shstrndx"]) = \
        struct.unpack_from("<HHIIIIIHHHHHH", e, 16)
    return h

def parse_phdrs(e, h, base=0):
    ph = []
    for i in range(h["phnum"]):
        o = base + h["phoff"] + i * h["phentsize"]
        t, off, va, pa, fsz, msz, fl, al = struct.unpack_from("<IIIIIIII", e, o)
        ph.append(dict(type=t, offset=off, vaddr=va, paddr=pa, filesz=fsz, memsz=msz, flags=fl, align=al))
    return ph

def fmt_elf(h, ph, lines):
    lines.append(f"- class={h['class']} (1=32-bit) data={h['data']} (1=LE)")
    lines.append(f"- e_type=0x{h['type']:04X} ({ETYPES.get(h['type'], '?')}) e_machine=0x{h['machine']:X} "
                 f"({'ARM' if h['machine'] == 0x28 else '?'})")
    lines.append(f"- e_entry=0x{h['entry']:08X} (segmen modinfo={h['entry'] >> 30}, offset=0x{h['entry'] & 0x3FFFFFFF:X})")
    lines.append(f"- e_phnum={h['phnum']} e_shnum={h['shnum']} e_flags=0x{h['flags']:08X}")
    lines.append("")
    lines.append("| # | type | offset | vaddr | filesz | memsz | flags |")
    lines.append("|---:|---|---:|---:|---:|---:|---|")
    for i, p in enumerate(ph):
        fl = ("R" if p["flags"] & 4 else "-") + ("W" if p["flags"] & 2 else "-") + ("X" if p["flags"] & 1 else "-")
        lines.append(f"| {i} | {PTYPES.get(p['type'], hex(p['type']))} | 0x{p['offset']:X} | 0x{p['vaddr']:08X} "
                     f"| 0x{p['filesz']:X} | 0x{p['memsz']:X} | {fl} |")

def read_cstr(b, o, mx=256):
    if o < 0 or o >= len(b):
        return None
    e = b.find(b"\x00", o, o + mx)
    if e == -1:
        e = o + mx
    return b[o:e].decode("ascii", "replace")

def parse_modinfo(elf, h, ph, lines):
    """Baca sceModuleInfo + tabel export/import dari ELF plaintext."""
    seg = h["entry"] >> 30
    off = h["entry"] & 0x3FFFFFFF
    if seg >= len(ph):
        lines.append("- modinfo: indeks segmen di luar jangkauan, dilewati.")
        return
    s = ph[seg]
    mo = s["offset"] + off
    if mo + 0x5C > len(elf):
        lines.append("- modinfo: offset di luar file, dilewati.")
        return
    attr, ver = u16(elf, mo), u16(elf, mo + 2)
    name = elf[mo + 4:mo + 31].split(b"\x00")[0].decode("ascii", "replace")
    (mtype,) = struct.unpack_from("<B", elf, mo + 31)
    (gp, exp_top, exp_end, imp_top, imp_end, mnid, tls_s, tls_f, tls_m, mstart, mstop,
     exidx_t, exidx_e, extab_t, extab_e) = struct.unpack_from("<15I", elf, mo + 32)
    lines.append(f"- module name: `{name}` attr=0x{attr:04X} ver=0x{ver:04X} type={mtype}")
    lines.append(f"- module_nid=0x{mnid:08X} gp=0x{gp:08X} module_start=0x{mstart:08X} module_stop=0x{mstop:08X}")
    lines.append(f"- export 0x{exp_top:X}–0x{exp_end:X}, import 0x{imp_top:X}–0x{imp_end:X} (offset relatif segmen {seg})")
    lines.append(f"- TLS start=0x{tls_s:X} filesz=0x{tls_f:X} memsz=0x{tls_m:X}; exidx 0x{exidx_t:X}–0x{exidx_e:X}")

    def va2off(va):
        for p in ph:
            if p["type"] == 1 and p["vaddr"] <= va < p["vaddr"] + p["filesz"]:
                return p["offset"] + va - p["vaddr"]
        return None

    def nid_list(va, n):
        o = va2off(va) if va else None
        if o is None:
            return []
        return [u32(elf, o + 4 * i) for i in range(n)]

    # Exports
    lines.append("")
    lines.append("#### Export")
    lines.append("")
    lines.append("| library | lib NID | fungsi | variabel |")
    lines.append("|---|---:|---:|---:|")
    p = s["offset"] + exp_top
    endp = s["offset"] + exp_end
    while p < endp:
        size = elf[p]
        if size == 0:
            break
        nf, nv = u16(elf, p + 6), u16(elf, p + 8)
        lnid, lname_va = u32(elf, p + 0x10), u32(elf, p + 0x14)
        lo = va2off(lname_va) if lname_va else None
        lname = read_cstr(elf, lo) if lo is not None else "(tanpa nama/NONAME)"
        lines.append(f"| {lname} | 0x{lnid:08X} | {nf} | {nv} |")
        p += size

    # Imports
    lines.append("")
    lines.append("#### Import")
    lines.append("")
    imports = []
    p = s["offset"] + imp_top
    endp = s["offset"] + imp_end
    while p < endp:
        size = u16(elf, p)
        if size == 0x34:
            nf, nv, nt = u16(elf, p + 6), u16(elf, p + 8), u16(elf, p + 10)
            lnid, lname_va = u32(elf, p + 0x10), u32(elf, p + 0x14)
            fnid_va, vnid_va = u32(elf, p + 0x1C), u32(elf, p + 0x24)
        elif size == 0x24:
            nf, nv, nt = u16(elf, p + 6), u16(elf, p + 8), 0
            lnid, lname_va = u32(elf, p + 0x0C), u32(elf, p + 0x10)
            fnid_va, vnid_va = u32(elf, p + 0x14), u32(elf, p + 0x1C)
        else:
            lines.append(f"- entri import size tak dikenal 0x{size:X} pada 0x{p:X}, berhenti.")
            break
        lo = va2off(lname_va)
        lname = read_cstr(elf, lo) if lo is not None else "?"
        imports.append((lname, lnid, nf, nv, nt, nid_list(fnid_va, nf), nid_list(vnid_va, nv)))
        p += size
    lines.append(f"Total library import: **{len(imports)}**, total fungsi: **{sum(i[2] for i in imports)}**, "
                 f"total variabel: **{sum(i[3] for i in imports)}**")
    lines.append("")
    lines.append("| library | lib NID | fungsi | variabel | tls |")
    lines.append("|---|---:|---:|---:|---:|")
    for lname, lnid, nf, nv, nt, _, _ in imports:
        lines.append(f"| {lname} | 0x{lnid:08X} | {nf} | {nv} | {nt} |")
    lines.append("")
    if NIDDB:
        allf = [n for i in imports for n in i[5] + i[6]]
        unk = sum(1 for n in allf if n not in NIDDB)
        lines.append(f"NID terselesaikan dengan db vita-headers: {len(allf) - unk}/{len(allf)} (tidak dikenal: {unk})")
        lines.append("")
    lines.append("<details><summary>Daftar NID import per library</summary>")
    lines.append("")
    lines.append("```text")
    for lname, lnid, nf, nv, nt, fn, vn in imports:
        lines.append(f"[{lname}] 0x{lnid:08X}")
        for n in fn:
            lines.append(f"  F 0x{n:08X} {nidname(n)}")
        for n in vn:
            lines.append(f"  V 0x{n:08X} {nidname(n)}")
    lines.append("```")
    lines.append("</details>")

    # string komentar/versi berguna (SDK)
    for i, ph_ in enumerate(ph):
        if ph_["type"] in (0x60000001, 0x60000002) and ph_["filesz"]:
            raw = elf[ph_["offset"]:ph_["offset"] + min(ph_["filesz"], 256)]
            lines.append(f"- segmen {i} ({PTYPES[ph_['type']]}) hex awal:")
            lines.append("```text\n" + hexdump(raw[:64]) + "\n```")

def audit_self(path, b_head, lines, extract_dir):
    """Header SCE/SELF Vita. b_head = seluruh file jika kecil, cukup untuk header."""
    with open(path, "rb") as f:
        b = f.read()
    magic, ver, sdk, htype, meta_off = struct.unpack_from("<IIHHI", b, 0)
    hdr_len, elf_sz, self_sz, unk, self_off, appinfo_off, elf_off, phdr_off, shdr_off, \
        secinfo_off, scever_off, ctrl_off, ctrl_sz = struct.unpack_from("<13Q", b, 0x10)
    lines.append(f"- SCE header: version={ver} sdk_type=0x{sdk:X} header_type={htype} (1=SELF) metadata_offset=0x{meta_off:X}")
    lines.append(f"- header_len=0x{hdr_len:X} elf_filesize=0x{elf_sz:X} self_filesize=0x{self_sz:X}")
    lines.append(f"- appinfo@0x{appinfo_off:X} elf@0x{elf_off:X} phdr@0x{phdr_off:X} secinfo@0x{secinfo_off:X} "
                 f"controlinfo@0x{ctrl_off:X} (size 0x{ctrl_sz:X})")
    if appinfo_off + 0x20 <= len(b):
        authid, vendor, stype, sver = struct.unpack_from("<QIIQ", b, appinfo_off)
        lines.append(f"- appinfo: authid=0x{authid:016X} vendor_id=0x{vendor:08X} self_type={stype} version=0x{sver:016X}")
    eh = parse_elf_header(b[elf_off:elf_off + 0x34])
    if not eh:
        lines.append("- ELF header di dalam SELF tidak terbaca.")
        return
    ph = []
    for i in range(eh["phnum"]):
        o = phdr_off + i * 0x20
        t, off, va, pa, fsz, msz, fl, al = struct.unpack_from("<IIIIIIII", b, o)
        ph.append(dict(type=t, offset=off, vaddr=va, paddr=pa, filesz=fsz, memsz=msz, flags=fl, align=al))
    lines.append("")
    lines.append("**ELF header (plaintext di dalam SELF):**")
    lines.append("")
    fmt_elf(eh, ph, lines)
    lines.append("")
    lines.append("**Segment info SELF:**")
    lines.append("")
    lines.append("| seg | offset | length | kompresi | enkripsi |")
    lines.append("|---:|---:|---:|---|---|")
    segs = []
    for i in range(eh["phnum"]):
        so, sl, sc, se = struct.unpack_from("<4Q", b, secinfo_off + i * 0x20)
        segs.append((so, sl, sc, se))
        lines.append(f"| {i} | 0x{so:X} | 0x{sl:X} | {sc} ({'zlib' if sc == 2 else 'tidak'}) "
                     f"| {se} ({'TERENKRIPSI' if se == 1 else 'plain' if se == 2 else '?'}) |")
    enc = any(s[3] == 1 for s in segs if s[1])
    lines.append("")
    if enc:
        lines.append("- **Kesimpulan terverifikasi:** ada segmen terenkripsi. Analisis kode butuh ELF hasil dekripsi "
                     "dari konsol (mis. dump dengan FAGDec / vitadump → `eboot.elf` / `self` plain).")
        return
    lines.append("- **Kesimpulan terverifikasi:** semua segmen plain; ELF dapat direkonstruksi.")
    # rekonstruksi ELF
    elf = bytearray(elf_sz if elf_sz else 0)
    need = max([p["offset"] + p["filesz"] for p in ph] + [eh["phoff"] + eh["phnum"] * 0x20, 0x34])
    if len(elf) < need:
        elf.extend(b"\x00" * (need - len(elf)))
    elf[0:0x34] = b[elf_off:elf_off + 0x34]
    for i in range(eh["phnum"]):
        elf[eh["phoff"] + i * 0x20:eh["phoff"] + (i + 1) * 0x20] = b[phdr_off + i * 0x20:phdr_off + (i + 1) * 0x20]
    ok = True
    for i, (so, sl, sc, se) in enumerate(segs):
        if not sl:
            continue
        data = b[so:so + sl]
        if sc == 2:
            try:
                data = zlib.decompress(data)
            except zlib.error as ex:
                lines.append(f"- segmen {i}: dekompresi gagal ({ex})")
                ok = False
                continue
        p = ph[i]
        elf[p["offset"]:p["offset"] + len(data)] = data
    elf = bytes(elf)
    lines.append(f"- ELF rekonstruksi: {len(elf)} byte, sha1 `{hashlib.sha1(elf).hexdigest()}`")
    if extract_dir and ok:
        os.makedirs(extract_dir, exist_ok=True)
        rel = os.path.basename(path) + ".elf"
        with open(os.path.join(extract_dir, rel), "wb") as f:
            f.write(elf)
        lines.append(f"- ELF ditulis ke `{os.path.join(extract_dir, rel)}` (lokal, jangan di-commit).")
    lines.append("")
    lines.append("**Module info:**")
    lines.append("")
    try:
        parse_modinfo(elf, eh, ph, lines)
    except Exception as ex:
        lines.append(f"- gagal parse modinfo: {ex!r}")

def audit_plain_elf(path, lines):
    with open(path, "rb") as f:
        b = f.read()
    h = parse_elf_header(b)
    ph = parse_phdrs(b, h)
    fmt_elf(h, ph, lines)
    lines.append("")
    lines.append("**Module info:**")
    lines.append("")
    try:
        parse_modinfo(b, h, ph, lines)
    except Exception as ex:
        lines.append(f"- gagal parse modinfo: {ex!r}")

# ---------------------------------------------------------------- CRI / lain-lain
def describe_known(head, lines):
    m = head[:4]
    if m == b"AFS2":
        ver, osz, isz = head[4], head[5], head[6]
        cnt, align, subkey = u32(head, 8), u16(head, 12), u16(head, 14)
        lines.append(f"- AFS2: version={ver} offset_size={osz} id_size={isz} file_count={cnt} "
                     f"alignment={align} subkey=0x{subkey:04X}")
        return ("AFS2", cnt, osz, isz, align)
    if m == b"@UTF":
        lines.append(f"- @UTF: table_size={be32(head, 4)} (big-endian)")
    elif m == b"CRID":
        lines.append(f"- USM CRID: chunk_size={be32(head, 4)}")
    elif m == b"GXT\x00":
        lines.append(f"- GXT: version=0x{u32(head, 4):08X} num_textures={u32(head, 8)} "
                     f"data_offset=0x{u32(head, 12):X} total_size=0x{u32(head, 16):X} "
                     f"num_p4={u32(head, 20)} num_p8={u32(head, 24)}")
    elif m == b"\x89PNG":
        if head[12:16] == b"IHDR":
            lines.append(f"- PNG {be32(head, 16)}x{be32(head, 20)} depth={head[24]} color={head[25]}")
    elif m == b"\xDC\xA2\x4D\x00":
        lines.append(f"- TRP: version={be32(head, 4)} file_size={struct.unpack_from('>Q', head, 8)[0]} "
                     f"entries={be32(head, 16)}")
    return None

def afs2_entries(path, info, lines):
    _, cnt, osz, isz, align = info
    with open(path, "rb") as f:
        need = 16 + cnt * isz + (cnt + 1) * osz
        hd = f.read(need)
        if len(hd) < need:
            lines.append("- tabel AFS2 terpotong.")
            return
        ids = [int.from_bytes(hd[16 + i * isz:16 + (i + 1) * isz], "little") for i in range(cnt)]
        ob = 16 + cnt * isz
        offs = [int.from_bytes(hd[ob + i * osz:ob + (i + 1) * osz], "little") for i in range(cnt + 1)]
        magics = {}
        sample = []
        for i in range(min(cnt, 4096)):
            o = offs[i]
            if align:
                o = (o + align - 1) // align * align
            f.seek(o)
            mg = f.read(4)
            key = mg.hex().upper()
            magics[key] = magics.get(key, 0) + 1
            if i < 3:
                f.seek(o)
                sample.append((ids[i], o, offs[i + 1] - o, f.read(32)))
    lines.append(f"- magic entri (hex 4 byte → jumlah): " + ", ".join(f"{k}:{v}" for k, v in magics.items()))
    for sid, o, ln, raw in sample:
        extra = ""
        if raw[:4] in (b"HCA\x00", b"\xC8\xC3\xC1\x00"):
            extra = f" HCA ver=0x{be16(raw, 4):04X} header_size={be16(raw, 6)}"
        lines.append(f"  - id={sid} offset=0x{o:X} size=0x{ln:X}{extra}")

def hca_cipher(path, info):
    """Cari chunk 'ciph' di header HCA entri pertama → tipe cipher (0=none,1=static,56=keyed)."""
    _, cnt, osz, isz, align = info
    if not cnt:
        return None
    with open(path, "rb") as f:
        f.seek(16 + cnt * isz)
        o = int.from_bytes(f.read(osz), "little")
        if align:
            o = (o + align - 1) // align * align
        f.seek(o)
        h = f.read(0x200)
    if h[:4] not in (b"HCA\x00", b"\xC8\xC3\xC1\x00"):
        return None
    hs = be16(h, 6)
    hh = bytes(x & 0x7F for x in h[:hs])
    i = hh.find(b"ciph")
    if i == -1:
        return "tidak ada chunk ciph (0)"
    return str(be16(hh, i + 4))

# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dump")
    ap.add_argument("-o", "--out", default="header_audit.md")
    ap.add_argument("--scan-mb", type=int, default=64)
    ap.add_argument("--extract-elf", default=None)
    ap.add_argument("--nid-db", default=None, help="folder db vita-headers (db/*.yml) untuk nama NID")
    ap.add_argument("--no-sha1", action="store_true", help="lewati sha1 file besar (lebih cepat)")
    a = ap.parse_args()

    if a.nid_db:
        load_niddb(a.nid_db)
    root = os.path.abspath(a.dump)
    files = []
    for d, _, fs in os.walk(root):
        for fn in fs:
            p = os.path.join(d, fn)
            files.append((os.path.relpath(p, root).replace(os.sep, "/"), p))
    files.sort()

    L = []
    L.append("# Audit Header & Signature — dump PS Vita")
    L.append("")
    L.append(f"- Waktu: {datetime.datetime.now().isoformat(timespec='seconds')}")
    L.append(f"- Root: `{root}`")
    L.append(f"- Tool: `TOOLS/vita_header_audit.py`, Python {sys.version.split()[0]}")
    L.append(f"- Pemindaian signature: {'seluruh file' if a.scan_mb == 0 else f'{a.scan_mb} MB awal per file'}")
    L.append(f"- Jumlah file: {len(files)}")
    if a.nid_db:
        L.append(f"- DB NID: `{a.nid_db}` ({len(NIDDB)} entri)")
    L.append("")

    # SFO dulu
    sfo = os.path.join(root, "sce_sys", "param.sfo")
    L.append("## sce_sys/param.sfo")
    L.append("")
    if os.path.exists(sfo):
        with open(sfo, "rb") as f:
            r = parse_sfo(f.read())
        if r:
            L.append("| key | value |")
            L.append("|---|---|")
            for k, v in r:
                L.append(f"| {k} | {v} |")
        else:
            L.append("- magic bukan `\\0PSF`.")
    else:
        L.append("- tidak ditemukan.")
    L.append("")
    L.append(f"- Folder `sce_sys/package` ada: {os.path.isdir(os.path.join(root, 'sce_sys', 'package'))}")
    L.append(f"- File `sce_sys/package/work.bin` ada: {os.path.exists(os.path.join(root, 'sce_sys', 'package', 'work.bin'))}")
    L.append("")

    # ringkasan magic
    L.append("## Ringkasan magic per file")
    L.append("")
    L.append("| file | ukuran | magic (hex) | magic (ascii) | entropi 64KB awal |")
    L.append("|---|---:|---|---|---:|")
    heads = {}
    for rel, p in files:
        with open(p, "rb") as f:
            h = f.read(65536)
        heads[rel] = h
        asc = "".join(chr(x) if 32 <= x < 127 else "." for x in h[:8])
        L.append(f"| {rel} | {os.path.getsize(p)} | {h[:8].hex().upper()} | `{asc}` | {entropy(h):.3f} |")
    L.append("")

    # detail
    L.append("## Detail per file")
    L.append("")
    for rel, p in files:
        h = heads[rel]
        size = os.path.getsize(p)
        L.append(f"### {rel}")
        L.append("")
        L.append(f"- ukuran: {size} byte")
        if not a.no_sha1 or size < (64 << 20):
            L.append(f"- sha1: `{sha1_file(p)}`")
        if rel.endswith(".png"):
            describe_known(h, L)
            L.append("")
            continue
        if h[:4] == b"SCE\x00":
            try:
                audit_self(p, h, L, a.extract_elf)
            except Exception as ex:
                L.append(f"- gagal parse SELF: {ex!r}")
        elif h[:4] == b"\x7fELF":
            try:
                audit_plain_elf(p, L)
            except Exception as ex:
                L.append(f"- gagal parse ELF: {ex!r}")
        else:
            info = describe_known(h, L)
            if info:
                try:
                    afs2_entries(p, info, L)
                    c = hca_cipher(p, info)
                    if c is not None:
                        L.append(f"- HCA cipher type entri pertama: {c}")
                except Exception as ex:
                    L.append(f"- gagal baca entri AFS2: {ex!r}")
        L.append("")
        L.append("Hex 256 byte awal:")
        L.append("```text")
        L.append(hexdump(h[:256]))
        L.append("```")
        L.append("u32 LE 0x00–0x3F: " + " ".join(f"{u32(h, i):08X}" for i in range(0, min(64, len(h) - 3), 4)))
        if size > 65536 and h[:4] not in (b"SCE\x00", b"\x7fELF"):
            lim = a.scan_mb << 20
            scanned, cnt, first = scan_sigs(p, lim)
            L.append(f"- pindai signature {scanned} byte: " +
                     (", ".join(f"{k}×{v} (pertama @0x{first[k]:X})" for k, v in sorted(cnt.items(), key=lambda x: -x[1]))
                      or "tidak ada signature dikenal"))
            # entropi beberapa titik
            pts = []
            with open(p, "rb") as f:
                for frac in (0.25, 0.5, 0.75):
                    f.seek(int(size * frac))
                    pts.append(f"{int(frac * 100)}%={entropy(f.read(65536)):.3f}")
            L.append("- entropi 64KB di " + ", ".join(pts))
        L.append("")
        sys.stderr.write(f"ok {rel}\n")

    with open(a.out, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    sys.stderr.write(f"Laporan: {a.out}\n")

if __name__ == "__main__":
    main()
