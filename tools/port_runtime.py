#!/usr/bin/env python3
"""Salin runtime referensi (SenranEV) ke folder baru dan sesuaikan alamat/nama untuk PCSE00915.

Pemakaian: python3 port_runtime.py <referensi_senranev> <folder_baru> <folder_link>
Tiap penggantian wajib kena; bila tidak, skrip gagal (referensi berubah).
"""
import os, re, shutil, sys

FIBER = {"80445%03X" % o: "80481%03X" % o for o in (0x000, 0x064, 0x098, 0x0B0, 0x0E4, 0x124, 0x128, 0x148, 0x05D)}
# wrapper malloc/free/calloc/realloc/memalign di libc (dari ekspor modul libc dump ini)
ALLOC = {"8032A9C4": "8032BA18", "8032A9D4": "8032BA28", "8032A9E4": "8032BA38",
         "8032A9F4": "8032BA48", "8032AA04": "8032BA58"}


def patch(path, table):
    s = open(path, encoding="utf-8").read()
    hit = 0
    for old, new in table.items():
        s, n = re.subn(old, new, s, flags=re.I)
        hit += n
    if not hit:
        raise SystemExit("tidak ada yang diganti di " + path)
    open(path, "w", encoding="utf-8").write(s)


def exact(path, old, new):
    s = open(path, encoding="utf-8").read()
    if s.count(old) != 1:
        raise SystemExit("penggantian harus kena tepat sekali di " + path)
    open(path, "w", encoding="utf-8").write(s.replace(old, new))


def main(ref, out, link):
    for d in ("TOOLS", "SOURCE", "THIRD_PARTY"):
        shutil.copytree(os.path.join(ref, d), os.path.join(out, d))
    hle = os.path.join(out, "TOOLS", "recomp", "hle")
    patch(os.path.join(hle, "hle_fiber.c"), FIBER)
    patch(os.path.join(hle, "hle_libc_alloc.c"), ALLOC)
    # sceKernelGetFreeMemorySize: Gundam mengalokasikan (sisa - 126 MB) sebagai satu blok, jadi sisa harus
    # kelipatan halaman. Dibatasi 352 MB karena blok CDRAM di runtime ini berbagi heap guest yang sama.
    patch(os.path.join(hle, "hle_kernel.c"),
          {r"uint32_t free_ = GUEST_HEAP_SIZE - g_heap\.used;":
           "uint32_t free_ = (GUEST_HEAP_SIZE - g_heap.used) & ~0xFFFFFu;\n    if (free_ > 0x16000000u) free_ = 0x16000000u;"})
    # _Ctype: referensi tidak memakainya; Gundam mengimpornya. Isi dengan penunjuk tabel milik libc dump.
    patch(os.path.join(hle, "hle_crt.c"),
          {r"ST32\(VAR_SceLibKernel_93B8AA67, 0x5EC0A11Eu\);":
           "ST32(VAR_SceLibKernel_93B8AA67, 0x5EC0A11Eu);\n    ST32(VAR_SceLibc_3CE6109D, LD32(0x80364158u));"})
    sw = os.path.join(out, "SOURCE", "PLATFORM", "switch")
    for name in ("switch_setup.c", "switch_cheat.c"):
        patch(os.path.join(sw, name), {"Senran-Switch": "Gundam-Switch", "PCSE00787": "PCSE00915"}
              if name == "switch_setup.c" else {"Senran-Switch": "Gundam-Switch"})
    compat = os.path.join(out, "SOURCE", "PLATFORM", "vita3k_compat")
    patch(os.path.join(compat, "src", "compat.cpp"), {"PCSE00787": "PCSE00915", "Senran-Switch": "Gundam-Switch"})
    patch(os.path.join(compat, "include", "io", "state.h"), {"PCSE00787": "PCSE00915"})
    patch(os.path.join(out, "TOOLS", "recomp", "main_boot.c"), {"PCSE00787": "PCSE00915"})

    patch(os.path.join(out, "TOOLS", "ci", "switch_compile_check.sh"),
          {"Senran Kagura: Estival Versus": "Mobile Suit Gundam: Extreme VS Force", "SenranEV-Vita": "Gundam-Vita",
           "Senran-Switch": "Gundam-Switch"})
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hle_gundam.c"), hle)
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.jpg"), sw)  # ikon NRO 256x256
    tools = os.path.dirname(os.path.abspath(__file__))
    os.remove(os.path.join(hle, "hle_cheat_ninpou.c"))   # cheat khusus Senran
    shutil.copy(os.path.join(tools, "hle_gundam_stubs.c"), hle)
    shutil.copy(os.path.join(tools, "hle_gundam_audiodec.c"), hle)
    # pencatat crash tahan-rusak (menimpa versi referensi) dan penyiapannya
    shutil.copy(os.path.join(tools, "switch_crash.c"), sw)
    patch(os.path.join(sw, "switch_setup.c"),
          {r"    romfsInit\(\);\n": "    romfsInit();\n    { void switch_crash_prepare(void); switch_crash_prepare(); }\n"})
    shutil.copy(os.path.join(tools, "hle_gundam_extra.c"), hle)
    # pendeteksi macet: dump posisi semua thread bila game berhenti mengirim frame
    setup = os.path.join(sw, "switch_setup.c")
    patch(setup, {r"#define MAX_TRACKED 32\n": "#define MAX_TRACKED 96\n"})
    patch(setup, {r"void switch_setup\(void\) \{\n    mkdir": "static void gundam_watch_start(void);\nvoid switch_setup(void) {\n    mkdir"})
    patch(setup, {r"    ram_boost\(\);      ": "    gundam_watch_start();\n    ram_boost();      "})
    with open(os.path.join(tools, "switch_hang.inc"), encoding="utf-8") as inc, open(setup, "a", encoding="utf-8") as f:
        f.write(inc.read())
    cpp = os.path.join(compat, "src", "compat.cpp")
    patch(cpp, {r"static unsigned n;\n(?=        if \(n < 5)": "static unsigned n;\n        gundam_flips = gundam_flips + 1;\n"})
    s = open(cpp, encoding="utf-8").read()
    open(cpp, "w", encoding="utf-8").write('#ifdef __SWITCH__\nextern "C" volatile unsigned gundam_flips;\n#endif\n' + s)
    kernel = os.path.join(hle, "hle_kernel.c")
    # WaitLwCond: daftar sebagai penunggu SEBELUM lwmutex dilepas; kalau tidak, sinyal yang datang di sela itu
    # hilang (di Gundam: semua thread pekerja tidur, thread utama menunggu selamanya).
    exact(kernel, """    pthread_mutex_lock(&mx->m);
    int saved = mx->count;
    mx->owned = 0; mx->count = 0; pthread_cond_broadcast(&mx->cv);
    pthread_mutex_unlock(&mx->m);
    struct timespec dl; int hd = 0, to = 0;
    pthread_mutex_lock(&o->m);
    uint64_t gen = o->signal_gen; o->waiters++;
""", """    struct timespec dl; int hd = 0, to = 0;
    pthread_mutex_lock(&o->m);
    uint64_t gen = o->signal_gen; o->waiters++;
    pthread_mutex_lock(&mx->m);
    int saved = mx->count;
    mx->owned = 0; mx->count = 0; pthread_cond_broadcast(&mx->cv);
    pthread_mutex_unlock(&mx->m);
""")
    # CancelSema(setCount = -1) mengembalikan hitungan ke nilai awal: simpan nilai awalnya.
    exact(kernel, "int sem_max, deleted;", "int sem_max, sem_init, deleted;")
    exact(kernel, "kobj[i].count = (int)c->r[2]; kobj[i].sem_max = (int)c->r[3];",
          "kobj[i].count = kobj[i].sem_init = (int)c->r[2]; kobj[i].sem_max = (int)c->r[3];")
    with open(os.path.join(tools, "hle_gundam_kernel.inc"), encoding="utf-8") as inc, \
         open(os.path.join(hle, "hle_kernel.c"), "a", encoding="utf-8") as f:
        f.write(inc.read())
    with open(os.path.join(tools, "hle_gundam_alloc.inc"), encoding="utf-8") as inc, \
         open(os.path.join(hle, "hle_libc_alloc.c"), "a", encoding="utf-8") as f:
        f.write(inc.read())

    # Variabel import yang dipakai HLE referensi tetapi tidak diimpor Gundam: beri alamat cadangan.
    have = set(re.findall(r"#define (VAR_\w+)", open(os.path.join(link, "recomp_vars.h")).read()))
    used = set()
    for f in os.listdir(hle):
        used |= set(re.findall(r"\bVAR_Sce\w+_[0-9A-F]{8}\b", open(os.path.join(hle, f), encoding="utf-8").read()))
    with open(os.path.join(link, "recomp_vars.h"), "a") as f:
        for i, v in enumerate(sorted(used - have)):
            f.write("#define %s 0x%08Xu  /* cadangan: tidak diimpor */\n" % (v, 0x8F080000 + i * 0x1000))
    print("runtime disesuaikan; variabel cadangan:", len(used - have))


if __name__ == "__main__":
    main(*sys.argv[1:4])
