#!/usr/bin/env python3
"""
vita_func_cards.py — Kartu fakta per fungsi dari output vita_elf_prep.py + llvm-objdump.

Per fungsi: alamat, ukuran, mode (T/A), callee (bl/blx/b.w ke fungsi lain, termasuk stub import),
caller, string yang dirujuk (movw/movt / literal), alamat data yang dirujuk.
Hanya fakta dari byte/relokasi; tidak ada tafsiran.

Pemakaian:
  llvm-objdump -d --triple=thumbv7a-none-eabi --mcpu=cortex-a9 --no-show-raw-insn OUT/linked.elf > OUT/text.s
  python vita_func_cards.py eboot.elf OUT          → OUT/cards.tsv, OUT/callgraph.tsv
  python vita_func_cards.py eboot.elf OUT IDX_A IDX_B  → cetak kartu fungsi indeks A..B
"""
import bisect, collections, os, pickle, re, struct, sys

def build(src, W):
    elf = open(src, "rb").read()
    phoff, phnum = struct.unpack_from("<I", elf, 28)[0], struct.unpack_from("<H", elf, 44)[0]
    ph = [struct.unpack_from("<8I", elf, phoff + i * 32) for i in range(phnum)]
    segs = [(p[2], elf[p[1]:p[1] + p[4]]) for p in ph if p[0] == 1]

    def rd(va, n):
        for base, d in segs:
            if base <= va < base + len(d):
                return d[va - base:va - base + n]
        return b""

    def cstr(va):
        d = rd(va, 400)
        e = d.find(b"\0")
        if e < 2:
            return None
        s = d[:e]
        if all(32 <= c < 127 or c in (9, 10, 13) for c in s):
            return s.decode()
        try:
            t = s.decode("utf-8")
            return t if sum(ord(c) > 127 for c in t) >= 1 else None
        except UnicodeDecodeError:
            return None

    funcs = [l.rstrip("\n").split("\t") for l in open(os.path.join(W, "funcs.tsv"))]
    starts = [int(f[0], 16) for f in funcs]
    imps = {int(l.split("\t")[0], 16): l.rstrip("\n").split("\t")[1:] for l in open(os.path.join(W, "imports.tsv"))}

    def fidx(a):
        i = bisect.bisect_right(starts, a) - 1
        return i if i >= 0 and a < int(funcs[i][1], 16) else None

    strs = collections.defaultdict(list)
    data = collections.defaultdict(set)
    ptrrefs = collections.defaultdict(list)  # fungsi yang alamatnya disimpan di data (vtable/tabel callback)
    startset = set(starts)
    for l in open(os.path.join(W, "xrefs.tsv")):
        P, t, V = l.split("\t")
        if t == "THM_MOVT_ABS":
            continue
        P, V = int(P, 16), int(V, 16)
        i = fidx(P)
        if i is None:
            if t == "ABS32" and (V & ~1) in startset:
                ptrrefs[V & ~1].append(P)
            continue
        s = cstr(V)
        if s is not None:
            strs[i].append((V, s))
        else:
            data[i].add(V)
    calls = collections.defaultdict(list)
    rx = re.compile(r"^([0-9a-f]{8}):\s+(bl|blx|b\.w|b)\s+0x([0-9a-f]+)")
    for ln in open(os.path.join(W, "text.s")):
        m = rx.match(ln)
        if not m:
            continue
        P, op, T = int(m.group(1), 16), m.group(2), int(m.group(3), 16)
        i = fidx(P)
        if i is None:
            continue
        if T in imps:
            calls[i].append(("imp", T))
            continue
        j = fidx(T)
        if j is None or j == i:
            continue
        if op in ("b", "b.w") and starts[j] != T:
            continue
        calls[i].append(("fn", starts[j]))
    callers = collections.defaultdict(set)
    for i, cs in calls.items():
        for k, T in cs:
            if k == "fn":
                callers[T].add(starts[i])
    pickle.dump(dict(funcs=funcs, strs=dict(strs), data={k: sorted(v) for k, v in data.items()},
                     calls=dict(calls), ptrrefs=dict(ptrrefs), callers={k: sorted(v) for k, v in callers.items()}, imps=imps),
                open(os.path.join(W, "cards.pkl"), "wb"))
    with open(os.path.join(W, "callgraph.tsv"), "w") as f:
        for i, cs in sorted(calls.items()):
            for k, T in cs:
                f.write(f"{starts[i]:08X}\t{T:08X}\t{'imp:' + imps[T][2] if k == 'imp' else ''}\n")

def show(W, a, b):
    D = pickle.load(open(os.path.join(W, "cards.pkl"), "rb"))
    funcs, imps = D["funcs"], D["imps"]
    for i in range(a, b + 1):
        s, e, _, m = funcs[i]
        S = int(s, 16)
        pr = D["ptrrefs"].get(S, [])
        print(f"#{i} fn_{s} [{m}] size=0x{int(e, 16) - S:X} callers={len(D['callers'].get(S, []))}"
              + (f" ptr@" + ",".join(f"{p:08X}" for p in pr[:4]) + ("…" if len(pr) > 4 else "") if pr else ""))
        cs = []
        for k, T in D["calls"].get(i, []):
            n = f"{imps[T][2]}" if k == "imp" else f"fn_{T:08X}"
            if n not in cs:
                cs.append(n)
        if cs:
            print("  calls:", " ".join(cs))
        for V, t in D["strs"].get(i, []):
            print(f"  str 0x{V:08X}: {t[:120]!r}")
        if D["data"].get(i):
            print("  data:", " ".join(f"0x{v:08X}" for v in D["data"][i][:16]))

if __name__ == "__main__":
    if len(sys.argv) == 3:
        build(sys.argv[1], sys.argv[2])
    else:
        show(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
