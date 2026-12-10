/* HLE tambahan khusus Gundam (PCSE00915), dipakai bersama HLE referensi SenranEV.
   Sebagian besar stub minimal untuk melewati startup; perilaku asli belum diverifikasi. */
#include "recomp_funcs.h"
#include "hle_util.h"
#include <stdio.h>
#include <string.h>

#define OK(name) void hlen_##name(CPU *c) { c->r[0] = 0; }
void hlen_sceKernelGetProcessId(CPU *c) { c->r[0] = 0x10005u; }
OK(sceKernelChangeThreadVfpException)
OK(sceKernelChangeThreadPriority2)
/* overlay FIOS di kernel: belum ada overlay */
OK(sceFiosOverlayAddForProcess02)
OK(sceFiosOverlayRemoveForProcess02)
OK(sceFiosOverlayModifyForProcess02)
OK(sceFiosOverlayThreadSetDisabled02)
OK(sceFiosOverlayGetRecommendedScheduler02)
/* GetList: tulis jumlah overlay = 0 bila pointer keluaran valid */
void hlen_sceFiosOverlayGetList02(CPU *c) { c->r[0] = 0; }
void hlen_sceFiosOverlayGetInfoForProcess02(CPU *c) { c->r[0] = 0x80820000u; }
/* fungsi ARM di SceLibHttp yang tidak diterjemahkan rekompiler */
#include <stdlib.h>
#include <pthread.h>
void f_804A2198(CPU *c) { (void)c; fprintf(stderr, "[stub] fn 804A2198 (SceLibHttp) tidak diterjemahkan\n"); abort(); }

/* Modul unit (40msc/50ai) sudah ditautkan statis dan di-start saat boot, jadi muat/lepas cukup mengembalikan UID.
   Batasan: segmen data tidak direset saat modul "dimuat ulang". (path, args, argp, flags, option, status*) */
void hlen_sceKernelLoadStartModule(CPU *c) {
    static uint32_t uid = 0x40010000u;
    uint32_t status = STACK_ARG(c, 1);
    fprintf(stderr, "[modul] muat %s\n", GSTR(c->r[0]));
    if (status) ST32(status, 0);
    c->r[0] = ++uid;
}
void hlen_sceKernelStopUnloadModule(CPU *c) {
    uint32_t status = STACK_ARG(c, 1);
    if (status) ST32(status, 0);
    c->r[0] = 0;
}

/* varian CB: callback belum diproses, perilakunya sama dengan versi biasa */
void hlen_sceKernelWaitSema(CPU *c);
void hlen_sceKernelWaitSemaCB(CPU *c) { hlen_sceKernelWaitSema(c); }

/* fungsi lain yang diimpor eboot dan belum ada di referensi */
#include <sys/stat.h>
#include <unistd.h>
#include <time.h>
void hlen_sceCtrlReadBufferPositive(CPU *c);
void hlen_sceCtrlPeekBufferPositive(CPU *c) { hlen_sceCtrlReadBufferPositive(c); }
/* eboot baru memakai varian "2" (port, SceCtrlData*, count): tata letak sama, tombol tambahan (L2/R2/L3/R3) tidak dipakai */
/* varian "2" mengikat tombol bahu L/R fisik ke SCE_CTRL_L1 (0x400) / R1 (0x800), bukan LTRIGGER/RTRIGGER (0x100/0x200) seperti varian biasa
   (komentar vita-headers ctrl.h). Game memakai varian ini, jadi L/R (menu sort, serangan spesial L+segitiga/kotak) tidak terbaca selama
   bit 0x100/0x200 yang dikirim. Bit 0x100/0x200 tetap dikirim (sebagai L2/R2). */
static void ctrl2_remap(CPU *c) {
    uint32_t p = c->r[1]; int n = (int)c->r[0];
    for (int i = 0; i < n; i++) {
        uint32_t d = p + 0x20u * i, b = LD32(d + 8);
        if (b & 0x100u) b |= 0x400u;
        if (b & 0x200u) b |= 0x800u;
        ST32(d + 8, b);
    }
}
void hlen_sceCtrlPeekBufferPositive2(CPU *c) { uint32_t p = c->r[1]; hlen_sceCtrlReadBufferPositive(c); c->r[1] = p; ctrl2_remap(c); }
void hlen_sceCtrlReadBufferPositive2(CPU *c) { uint32_t p = c->r[1]; hlen_sceCtrlReadBufferPositive(c); c->r[1] = p; ctrl2_remap(c); }
void hlen_sceRtcGetTickResolution(CPU *c) { c->r[0] = 1000000u; }
OK(sceAppUtilSaveDataSlotSetParam)
OK(sceAppUtilMusicMount)
OK(sceAppUtilMusicUmount)
OK(sceNetCtlAdhocUnregisterCallback)
OK(sceNpBasicRegisterInGameDataMessageHandler)
OK(sceNpBasicUnregisterInGameDataMessageHandler)
OK(sceDisplayRegisterVblankStartCallback)   /* callback tidak pernah dipanggil */
void hlen_sceDisplayWaitVblankStartMulti(CPU *c) {
    uint64_t ns = 16666667ull * (c->r[0] ? c->r[0] : 1);
    struct timespec t = { (time_t)(ns / 1000000000ull), (long)(ns % 1000000000ull) };
    nanosleep(&t, NULL);
    c->r[0] = 0;
}
static void path_op(CPU *c, int op) {
    char p[1024];
    hle_map_path(GSTR(c->r[0]), p, sizeof p);
    int r = op == 0 ? mkdir(p, 0777) : op == 1 ? unlink(p) : rmdir(p);
    c->r[0] = r ? 0x80010002u : 0;
}
void hlen_sceIoMkdir(CPU *c) { path_op(c, 0); }
void hlen_sceIoRemove(CPU *c) { path_op(c, 1); }
void hlen_sceIoRmdir(CPU *c) { path_op(c, 2); }

/* __tls_get_addr: di Vita nomor modul pada tls_index diisi loader (di dump bernilai -1), sehingga versi LLE libc
   mengembalikan 0. Hanya eboot yang memakai TLS (memsz 0x2C, tanpa data awal): satu blok nol per thread,
   penunjuknya disimpan di slot TLS 0xFF. */
#include "guest_heap.h"
#define GUNDAM_TLS_SIZE 0x2Cu
void hlen_sceKernelGetTLSAddr(CPU *c);
void hlen___tls_get_addr(CPU *c) {
    uint32_t offset = LD32(c->r[0] + 4), lr = c->r[14];
    c->r[0] = 0xFF;
    hlen_sceKernelGetTLSAddr(c);
    uint32_t slot = c->r[0], block = LD32(slot);
    if (!block) {
        block = gheap_memalign(&g_heap, 16, GUNDAM_TLS_SIZE);
        memset(MEM + block, 0, GUNDAM_TLS_SIZE);
        ST32(slot, block);
    }
    c->r[14] = lr;
    c->r[0] = block + offset;
}

/* Di build Switch tidak ada yang menyediakan keduanya (referensi tidak mengimpornya). */
void hlen_sceAppMgrIsGameProgram(CPU *c) { c->r[0] = 1; }
void hlen_sceAppMgrIsNonGameProgram(CPU *c) { c->r[0] = 0; }

/* libhttp (zlib): adler32(adler, buf, len) versi NEON diganti C (armrecomp --override 804A1CD0). */
void f_804A1CD0(CPU *c);
void f_804A1CD0(CPU *c) {
    uint32_t a = c->r[0] & 0xFFFFu, b = c->r[0] >> 16, len = c->r[2];
    if (!c->r[1]) { c->r[0] = 1; return; }
    const uint8_t *p = MEM + c->r[1];
    while (len) {
        uint32_t n = len < 5552 ? len : 5552;
        len -= n;
        while (n--) { a += *p++; b += a; }
        a %= 65521u; b %= 65521u;
    }
    c->r[0] = b << 16 | a;
}

/* ---- setjmp/longjmp guest (dipakai skrip gerak & AI di modul m2c_*) ----
   setjmp: penerjemah membungkus pemanggil dengan setjmp host (lihat patch_armrecomp.py), lalu libc guest
   menyimpan register ke buf. longjmp: libc guest memulihkan register (r0 = nilai), lalu longjmp host ke
   frame C yang sama. Tanpa langkah kedua, kode jalan terus setelah longjmp dan merusak stack. */
typedef struct JmpSlot { struct JmpSlot *next; uint32_t buf; CPU *cpu; jmp_buf jb; } JmpSlot;
static JmpSlot *jmp_slots[1024];
static pthread_mutex_t jmp_lock = PTHREAD_MUTEX_INITIALIZER;

static JmpSlot *jmp_find(uint32_t buf, int create) {
    pthread_mutex_lock(&jmp_lock);
    JmpSlot **head = &jmp_slots[(buf >> 3) % 1024], *s = *head;
    while (s && s->buf != buf) s = s->next;
    if (!s && create && (s = calloc(1, sizeof *s))) { s->buf = buf; s->next = *head; *head = s; }
    pthread_mutex_unlock(&jmp_lock);
    return s;
}

jmp_buf *gundam_jmp_slot(CPU *c) {
    JmpSlot *s = jmp_find(c->r[0], 1);
    if (!s) { fprintf(stderr, "[setjmp] memori habis\n"); abort(); }
    s->cpu = c;
    return &s->jb;
}

void hlen_longjmp(CPU *c) {
    const uint32_t buf = c->r[0];
    JmpSlot *s = jmp_find(buf, 0);
    if (!s || s->cpu != c) {
        fprintf(stderr, "[longjmp] tujuan tak dikenal: buf=0x%08X lr=0x%08X%s\n", buf, c->r[14], s ? " (thread lain)" : "");
        abort();
    }
    f_80330098(c);          /* longjmp libc guest: pulihkan r4-r11, sp, lr, d8-d15; r0 = nilai */
    longjmp(s->jb, 1);
}
