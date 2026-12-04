"""Salin penerjemah milik referensi ke folder kerja dan tambah instruksi yang dipakai Gundam.
Pakai: patch_armrecomp.py <TOOLS/recomp referensi> <folder_baru>. Setiap penggantian wajib mengena."""
import glob, os, shutil, sys

src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
for f in glob.glob(os.path.join(src, "*.py")):
    shutil.copy(f, out)
path = os.path.join(out, "armrecomp.py")
text = open(path, encoding="utf-8").read()

def rep(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)

rep('vswp vacgt vacge sdiv udiv bkpt udf""".split())', 'vswp vacgt vacge sdiv udiv bkpt udf uqsub8""".split())')

# uqsub8: kurang per byte, jenuh di 0 (strcpy/strcmp libc)
rep('''    elif base == "clz":
''', '''    elif base == "uqsub8":
        d, n, m_ = reg(ops[0]), reg(ops[1]), reg(ops[2])
        E(f"{{ uint32_t _a = {R(n)}, _b = {R(m_)}, _r = 0; for (int _i = 0; _i < 32; _i += 8) {{"
          f" uint32_t _x = (_a >> _i) & 255u, _y = (_b >> _i) & 255u; if (_x > _y) _r |= (_x - _y) << _i; }} {R(d)} = _r; }}")
    elif base == "clz":
''')

# pembandingan u32; geser 64-bit
rep('''    if base in ("vceq", "vcgt", "vcge", "vclt", "vcle", "vacgt", "vacge") and suf in ("f32", "i32", "s32") and len(ops) == 3:
''', '''    if base in ("vshr", "vshl") and suf in ("u64", "s64") and len(ops) == 3:
        d, a = lanes(vreg(ops[0])), lanes(vreg(ops[1]))
        b = None if ops[2].startswith("#") else lanes(vreg(ops[2]))
        E("{ uint32_t _t[4];")
        for i in range(0, len(d), 2):
            A = f"(((uint64_t)c->s[{a[i+1]}] << 32) | c->s[{a[i]}])"
            if b is None:
                n = imm(ops[2]); n = n if base == "vshl" else -n
                s = str(n)
            else:
                s = f"(int8_t)c->s[{b[i]}]"          # geseran register: byte bawah bertanda, negatif = kanan
            if suf == "u64":
                right = f"(_s <= -64 ? 0 : _v >> (-_s & 63))"
            else:
                right = f"(uint64_t)((int64_t)_v >> (_s <= -64 ? 63 : (-_s & 63)))"
            E(f"  {{ int _s = {s}; uint64_t _v = {A}, _r = _s >= 0 ? (_s >= 64 ? 0 : _v << (_s & 63)) : {right};"
              f" _t[{i}] = (uint32_t)_r; _t[{i+1}] = (uint32_t)(_r >> 32); }}")
        for i in range(len(d)):
            E(f"  c->s[{d[i]}] = _t[{i}];")
        E("}"); return
    if base in ("vceq", "vcgt", "vcge", "vclt", "vcle", "vacgt", "vacge") and suf in ("f32", "i32", "s32", "u32") and len(ops) == 3:
''')
# setjmp/longjmp guest (skrip gerak & AI m2c_*): setjmp harus dibungkus di frame C pemanggil agar longjmp
# benar-benar kembali ke sana; sisi longjmp ada di hle_gundam.c.
rep('''        E(ctx.call_expr(t, addr))
        if t in ctx.imps and ctx.imps[t][2] in NORETURN_IMPS:''', '''        if t in ctx.imps and ctx.imps[t][2] == "setjmp":
            E(f"{{ extern jmp_buf *gundam_jmp_slot(CPU *); if (setjmp(*gundam_jmp_slot(c)) == 0) {{ {ctx.call_expr(t, addr)} }} }}")
            return ("call", L)
        E(ctx.call_expr(t, addr))
        if t in ctx.imps and ctx.imps[t][2] in NORETURN_IMPS:''')
open(path, "w", encoding="utf-8").write(text)
