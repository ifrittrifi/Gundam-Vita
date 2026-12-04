#!/usr/bin/env python3
"""Audit read-only untuk dump Vita: SELF/ELF, modul, import/export, indeks PSARC.

Hanya membaca metadata. Tidak mendekripsi, tidak mengekstrak aset.
Pemakaian: python3 vita_audit.py <folder_dump> <folder_laporan>
Hanya butuh pustaka standar Python 3.
"""
import collections, hashlib, json, lzma, os, struct, sys, zlib

ELF_TYPES = {2: "ET_EXEC", 0xFE00: "ET_SCE_EXEC", 0xFE04: "ET_SCE_RELEXEC"}


def u(fmt, data, off):
    return struct.unpack_from("<" + fmt, data, off)


def parse_elf_header(d, off=0):
    if d[off:off + 4] != b"\x7fELF" or d[off + 4:off + 6] != b"\x01\x01":
        raise ValueError("bukan ELF32 little-endian")
    etype, machine, _, entry, phoff = u("HHIII", d, off + 16)
    phentsize, phnum = u("HH", d, off + 42)
    return dict(type=etype, machine=machine, entry=entry, phoff=phoff,
                phentsize=phentsize, phnum=phnum)


def parse_phdr(d, off):
    t, offset, vaddr, paddr, filesz, memsz, flags, _ = u("8I", d, off)
    return dict(type=t, offset=offset, vaddr=vaddr, paddr=paddr,
                filesz=filesz, memsz=memsz, flags=flags)


def load_image(d):
    """Kembalikan (info, elf_header, [(phdr, bytes|None)])."""
    info = {"container": "ELF", "encrypted": False}
    if d[:4] == b"SCE\0":
        info["container"] = "SELF"
        elf_off, ph_off = u("QQ", d, 64)
        seg_off = u("Q", d, 88)[0]
        eh = parse_elf_header(d, elf_off)
        segs = []
        for i in range(eh["phnum"]):
            ph = parse_phdr(d, ph_off + i * eh["phentsize"])
            off, length, comp, enc = u("QQQI", d, seg_off + i * 32)
            blob = None
            if enc == 1:
                info["encrypted"] = True
            else:
                blob = d[off:off + length]
                if comp == 2:
                    blob = zlib.decompress(blob)
            segs.append((ph, blob))
        return info, eh, segs
    eh = parse_elf_header(d)
    segs = []
    for i in range(eh["phnum"]):
        ph = parse_phdr(d, eh["phoff"] + i * eh["phentsize"])
        segs.append((ph, d[ph["offset"]:ph["offset"] + ph["filesz"]]))
    return info, eh, segs


def read_vaddr(segs, addr, size):
    for ph, blob in segs:
        if ph["type"] == 1 and blob is not None and ph["vaddr"] <= addr < ph["vaddr"] + len(blob):
            o = addr - ph["vaddr"]
            return blob[o:o + size]
    raise ValueError("alamat 0x%08x di luar segmen" % addr)


def cstr(segs, addr):
    if not addr:
        return ""
    return read_vaddr(segs, addr, 256).split(b"\0")[0].decode("ascii", "replace")


def nids(segs, addr, count):
    if not count:
        return []
    raw = read_vaddr(segs, addr, count * 4)
    return ["0x%08X" % n for n in struct.unpack("<%dI" % (len(raw) // 4), raw)]


def find_module_info(eh, segs):
    if eh["type"] == 0xFE04:
        index, off = eh["entry"] >> 30, eh["entry"] & 0x3FFFFFFF
    elif eh["type"] == 0xFE00:
        ph = segs[0][0]
        index, off = 0, (ph["paddr"] & 0x3FFFFFFF) - ph["offset"]
    else:
        raise ValueError("tipe ELF tanpa SceModuleInfo yang dikenali")
    blob = segs[index][1]
    if blob is None or off < 0 or off + 92 > len(blob):
        raise ValueError("SceModuleInfo tidak terbaca")
    return blob, off


def parse_tables(segs, blob, top, btm, is_import):
    out, off = [], top
    if not 0 <= top <= btm <= len(blob):
        raise ValueError("rentang tabel import/export tidak valid")
    while off < btm:
        size = u("H", blob, off)[0]
        if is_import and size == 0x34:
            nfunc, nvar = u("HH", blob, off + 6)
            nid, name = u("II", blob, off + 16)
            table = u("I", blob, off + 28)[0]
        elif is_import and size == 0x24:
            nfunc, nvar = u("HH", blob, off + 6)
            nid, name, table = u("III", blob, off + 12)
        elif not is_import and size == 0x20:
            nfunc = u("H", blob, off + 6)[0]
            nvar = u("I", blob, off + 8)[0]
            nid, name, table = u("III", blob, off + 16)
        else:
            raise ValueError("ukuran entri tabel tidak dikenal: 0x%X" % size)
        out.append(dict(library=cstr(segs, name), library_nid="0x%08X" % nid,
                        functions=nfunc, variables=nvar,
                        function_nids=nids(segs, table, nfunc)))
        off += size
    return out


def audit_module(path):
    with open(path, "rb") as f:
        d = f.read()
    r = {"size": len(d), "sha256": hashlib.sha256(d).hexdigest(), "magic": d[:4].hex()}
    try:
        info, eh, segs = load_image(d)
        r.update(info)
        r["elf_type"] = ELF_TYPES.get(eh["type"], "0x%04X" % eh["type"])
        r["machine"] = "ARM" if eh["machine"] == 40 else eh["machine"]
        r["segments"] = [{k: p[k] for k in ("type", "vaddr", "filesz", "memsz", "flags")}
                         for p, _ in segs]
        if info["encrypted"]:
            r["status"] = "terenkripsi"
            return r
        blob, off = find_module_info(eh, segs)
        r["module_name"] = blob[off + 4:off + 31].split(b"\0")[0].decode("ascii", "replace")
        exp_top, exp_btm, imp_top, imp_btm, nid = u("5I", blob, off + 36)
        r["module_nid"] = "0x%08X" % nid
        r["exports"] = parse_tables(segs, blob, exp_top, exp_btm, False)
        r["imports"] = parse_tables(segs, blob, imp_top, imp_btm, True)
        r["status"] = "ok"
    except (ValueError, struct.error, zlib.error, IndexError) as e:
        r["status"] = "gagal: %s" % e
    return r


def audit_psarc(path):
    with open(path, "rb") as f:
        head = f.read(32)
        if head[:4] != b"PSAR":
            return {"status": "gagal: magic bukan PSAR", "magic": head[:4].hex()}
        major, minor, comp, toc_len, esize, count, bsize, flags = struct.unpack(">HH4sIIIII", head[4:])
        r = {"version": "%d.%d" % (major, minor), "compression": comp.decode("ascii", "replace"),
             "entries": count, "block_size": bsize, "flags": flags}
        if flags & 4:
            r["status"] = "TOC terenkripsi"
            return r
        try:
            if esize != 30 or not count or not 1 < bsize <= 1 << 32:
                raise ValueError("header tidak didukung")
            toc = f.read(toc_len - 32)
            entries = []
            for i in range(count):
                e = toc[i * 30:i * 30 + 30]
                if len(e) != 30:
                    raise ValueError("TOC terpotong")
                entries.append((struct.unpack(">I", e[16:20])[0],
                                int.from_bytes(e[20:25], "big"), int.from_bytes(e[25:30], "big")))
            width = 1
            while 256 ** width < bsize:
                width += 1
            table = toc[count * 30:]
            sizes = [int.from_bytes(table[i:i + width], "big") for i in range(0, len(table), width)]
            # Entri 0 adalah manifest berisi nama file.
            block, length, offset = entries[0]
            f.seek(offset)
            out = bytearray()
            while len(out) < length:
                stored = sizes[block]
                chunk = f.read(stored or bsize)
                if not chunk:
                    raise ValueError("manifest terpotong")
                if stored and comp == b"zlib" and chunk[:1] == b"\x78":
                    chunk = zlib.decompress(chunk)
                elif stored and comp == b"lzma" and chunk[:1] == b"\x5d":
                    chunk = lzma.decompress(chunk)
                out += chunk
                block += 1
            names = bytes(out[:length]).decode("utf-8", "replace").replace("\0", "\n").split("\n")
            names = [n for n in names if n]
            if len(names) != count - 1:
                r["warning"] = "jumlah nama %d != entri %d" % (len(names), count - 1)
            r["files"] = [{"name": n, "size": e[1]} for n, e in zip(names, entries[1:])]
            r["status"] = "ok"
        except (ValueError, struct.error, zlib.error, lzma.LZMAError, IndexError) as e:
            r["status"] = "gagal: %s" % e
    return r


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    src, out = os.path.realpath(argv[1]), os.path.realpath(argv[2])
    if not os.path.isdir(src):
        print("Folder dump tidak ditemukan:", src)
        return 1
    if os.path.commonpath([src, out]) == src:
        print("Folder laporan harus di luar folder dump (dump bersifat read-only).")
        return 1
    modules, archives = {}, {}
    for root, _, files in os.walk(src):
        for name in sorted(files):
            path = os.path.join(root, name)
            rel = os.path.relpath(path, src).replace(os.sep, "/")
            low = name.lower()
            if low == "eboot.bin" or low.endswith((".suprx", ".skprx")):
                modules[rel] = audit_module(path)
            elif low.endswith(".psarc"):
                archives[rel] = audit_psarc(path)
    os.makedirs(out, exist_ok=True)
    for fname, data in (("modules.json", modules), ("psarc.json", archives)):
        with open(os.path.join(out, fname), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, sort_keys=True)

    lines = ["# Ringkasan audit", "", "## Modul", ""]
    for status, n in sorted(collections.Counter(m["status"] for m in modules.values()).items()):
        lines.append("- %s: %d" % (status, n))
    if "eboot.bin" in modules:
        e = modules["eboot.bin"]
        lines += ["", "## eboot.bin", ""]
        lines += ["- %s: %s" % (k, e[k]) for k in
                  ("status", "container", "encrypted", "elf_type", "module_name", "size", "sha256") if k in e]
    libs = collections.Counter(i["library"] for m in modules.values() for i in m.get("imports", []))
    lines += ["", "## Library yang diimpor (jumlah modul pemakai)", ""]
    lines += ["- %s: %d" % kv for kv in libs.most_common()] or ["- (tidak ada yang terbaca)"]
    lines += ["", "## PSARC", ""]
    for rel, a in sorted(archives.items()):
        lines.append("- %s: %s, %s entri, %s" % (rel, a["status"], a.get("entries"), a.get("compression")))
        ext = collections.Counter(os.path.splitext(x["name"])[1] or "(tanpa)" for x in a.get("files", []))
        lines += ["  - %s: %d" % kv for kv in ext.most_common()]
    with open(os.path.join(out, "SUMMARY.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
