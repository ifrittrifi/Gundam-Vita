/* switch_crash.c (Gundam) — turunan versi referensi SenranEV.
   Crash dicatat ke crash.txt TANPA newlib (stdio/heap bisa rusak saat crash, dan handler yang memakai fprintf
   pernah crash berulang sampai laporan aslinya hilang): symbols.txt dimuat saat start, teks disusun sendiri,
   ditulis lewat libnx fs. */
#include <switch.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

alignas(16) u8 __nx_exception_stack[0x10000];
u64 __nx_exception_stack_size = sizeof(__nx_exception_stack);
u32 __nx_exception_ignoredebug = 1;

extern uint8_t *MEM;
void switch_setup(void);   /* jangkar untuk menghitung selisih alamat jalan vs alamat ELF */

/* libnx fs mengirim path sebagai buffer FS_MAX_PATH: wajib sebesar itu */
static char crash_path[FS_MAX_PATH] = "/switch/Gundam-Switch/crash.txt";
static char *syms; static u64 sym_slide; static int sym_ready;
static FsFileSystem *sd;

static u64 parse_hex(const char **p) {
    u64 v = 0;
    for (;; (*p)++) {
        const char ch = **p;
        if (ch >= '0' && ch <= '9') v = v * 16 + (u64)(ch - '0');
        else if (ch >= 'a' && ch <= 'f') v = v * 16 + (u64)(ch - 'a' + 10);
        else return v;
    }
}
/* baris "alamat T nama" (nm -n); hasil: nama (berakhir di '\n') simbol terakhir <= target */
static const char *lookup(u64 target, u64 *at) {
    const char *best = NULL; *at = 0;
    for (const char *p = syms; p && *p;) {
        const u64 v = parse_hex(&p);
        if (p[0] == ' ' && p[1] && p[2] == ' ' && v <= target && v >= *at) { *at = v; best = p + 3; }
        p = strchr(p, '\n'); if (p) p++;
    }
    return best;
}

/* dipanggil sekali dari switch_setup, saat heap masih sehat */
void switch_crash_prepare(void) {
    sd = fsdevGetDeviceFileSystem("sdmc");
    if (sd) fsFsDeleteFile(sd, crash_path);
    FILE *f = fopen("romfs:/symbols.txt", "r");
    if (!f) return;
    fseek(f, 0, SEEK_END); const long size = ftell(f); fseek(f, 0, SEEK_SET);
    char *text = size > 0 ? malloc((size_t)size + 1) : NULL;
    if (!text || fread(text, 1, (size_t)size, f) != (size_t)size) { free(text); fclose(f); return; }
    fclose(f); text[size] = 0; syms = text;
    for (const char *p = syms; p && *p;) {
        const u64 v = parse_hex(&p);
        if (p[0] == ' ' && !strncmp(p + 3, "switch_setup\n", 13)) { sym_slide = (u64)(uintptr_t)&switch_setup - v; sym_ready = 1; break; }
        p = strchr(p, '\n'); if (p) p++;
    }
}

/* ---- penyusun teks tanpa newlib */
static char out[0x4000] __attribute__((aligned(0x1000)));
static size_t out_n;
static void put(const char *s) { while (*s && out_n < sizeof out) out[out_n++] = *s++; }
static void puthex(u64 v) {
    char b[17]; int i = 16; b[16] = 0;
    do { b[--i] = "0123456789abcdef"[v & 15]; v >>= 4; } while (v);
    put("0x"); put(b + i);
}
static void field(const char *name, u64 v) { put(name); puthex(v); }
static void flush_file(void) {
    FsFile f;
    if (!sd) return;
    fsFsCreateFile(sd, crash_path, 0, 0);
    if (R_FAILED(fsFsOpenFile(sd, crash_path, FsOpenMode_Write | FsOpenMode_Append, &f))) return;
    fsFileSetSize(&f, (s64)out_n);
    fsFileWrite(&f, 0, out, out_n, FsWriteOption_Flush);
    fsFileClose(&f);
    fsFsCommit(sd);
}

static int readable(u64 a, u64 n) {
    MemoryInfo mi; u32 page;
    if (R_FAILED(svcQueryMemory(&mi, &page, a))) return 0;
    return (mi.perm & Perm_R) && a + n <= mi.addr + mi.size;
}
static int walk(u64 fp, u64 *bt, int n, int max) {
    while (n < max && fp && !(fp & 15) && readable(fp, 16)) {
        const u64 next = ((const u64 *)fp)[0], ret = ((const u64 *)fp)[1];
        if (!ret) break;
        bt[n++] = ret;
        if (next <= fp) break;
        fp = next;
    }
    return n;
}
static void trace(const u64 *addr, int n) {
    for (int i = 0; i < n; i++) {
        field("[crash]  alamat=", addr[i]);
        if (sym_ready) {
            const u64 target = addr[i] - sym_slide; u64 at;
            field(" elf=", target);
            const char *name = lookup(target, &at);
            if (name) {
                put(" ");
                for (int k = 0; k < 150 && name[k] && name[k] != '\n' && out_n < sizeof out; k++) out[out_n++] = name[k];
                field("+", target - at);
            }
        }
        put("\n");
        flush_file();   /* simpan sedikit demi sedikit */
    }
}

/* jejak panggilan thread saat ini (dipakai pencatat error OpenGL) */
void switch_log_backtrace(void) {
    static Mutex lock;
    mutexLock(&lock);
    u64 bt[20];
    const int n = walk((u64)(uintptr_t)__builtin_frame_address(0), bt, 0, 20);
    for (int i = 0; i < n; i++) {
        u64 at; const char *name = sym_ready ? lookup(bt[i] - sym_slide, &at) : NULL;
        fprintf(stderr, "[trace] #%d 0x%llx %.*s\n", i, (unsigned long long)(bt[i] - sym_slide),
            name ? (int)strcspn(name, "\n") : 1, name ? name : "?");
    }
    mutexUnlock(&lock);
}

void __libnx_exception_handler(ThreadExceptionDump *d) {
    static int entered;
    /* masuk kedua kali (handler sendiri crash, atau thread lain ikut crash): berhenti, jangan timpa laporan pertama */
    if (__atomic_exchange_n(&entered, 1, __ATOMIC_SEQ_CST)) { svcSleepThread(3000000000ull); svcExitProcess(); }
    field("[crash] jenis=", d->error_desc); field(" esr=", d->esr); field(" pc=", d->pc.x); field(" lr=", d->lr.x);
    field(" sp=", d->sp.x); field(" far=", d->far.x); field(" switch_setup=", (u64)(uintptr_t)&switch_setup); put("\n");
    if (MEM) {
        field("[crash] MEM=", (u64)(uintptr_t)MEM);
        const u64 g = d->far.x - (u64)(uintptr_t)MEM;
        if (g < (1ull << 32)) field(" alamat guest yang diakses: ", g);
        put("\n");
    }
    for (int i = 0; i < 29; i++) { field(" x", (u64)i); field("=", d->cpu_gprs[i].x); if (i % 4 == 3 || i == 28) put("\n"); }
    flush_file();
    u64 bt[32]; int n = 0;
    bt[n++] = d->pc.x; bt[n++] = d->lr.x;
    n = walk(d->fp.x, bt, n, 32);
    trace(bt, n);
}
