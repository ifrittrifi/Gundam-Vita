/* hle_cheat_ninpou.c — cheat unlimited_ultimate (ninpou) dan health_regen (config.ini). health_regen BELUM DIUJI.
   Objek karakter (kelas yang sama untuk pemain dan lawan): this+0xA34 = bar oranye (float 0..1, dikonfirmasi dari dua dump:
   1.0 penuh, 0.0 kosong), this+0xA38 = stok ninpou sekarang, this+0xA3C = maksimum
   (log uji: sekarang 0..5, maks 5, hitungan ikon ninja). HP: this+0x604 = HP maksimum (float; 540/700 di dump), this+0x608 = HP sekarang
   (float; 291,5 lalu 540 pada dua dump slot 0, 381,6 lalu 540 pada slot 1). health_regen (angka persen 0.1..100, 0 = mati) menambah persen itu dari HP maksimum tiap health_regen_interval detik (0.1..10, bawaan 0.5; jam monotonik, jadwal tanpa penumpukan telat, kejar maks 4 isian) untuk slot 0 selama HP sekarang > 0 (yang sudah kalah tidak dihidupkan). Dua fungsi eboot dibungkus (armrecomp.py --wrap; aslinya *_real):
     f_810BF528  inisialisasi gauge dari tabel parameter (this = r0): objek didaftarkan sejak dibuat, jadi stok penuh dari awal.
     f_810C02E4  tambah/kurangi stok (r1 = selisih; log uji: hanya dipanggil saat stok dipakai, -1).
   senran_ninpou_tick() (tiap frame, thread renderer) mengisi semua objek terdaftar. Objek dilepas bila kata pertamanya
   (vtable) berubah, tanda memori sudah dibebaskan dan dipakai ulang. Hanya objek slot 0 (this+0x458 == 0, pemain 1; dikonfirmasi dari 3 dump: 0..3 berurutan) yang diisi. */
#include "recomp_funcs.h"
#include <stdio.h>
#include <string.h>
#include <time.h>

void f_810C02E4_real(CPU *c);
void f_810BF528_real(CPU *c);
#ifdef __SWITCH__
int switch_config(const char *key);
float switch_config_health_regen_interval(void);   /* detik, 0.1..10 */
float switch_config_health_regen(void);   /* switch_setup.c; persen, 0 = mati */

#define SLOTS 24
static struct { uint32_t obj, vtable; } known[SLOTS];
static unsigned next_slot;
static int ult_enabled = -1;
static float regen_percent = -1.0f;

static int ult_on(void) { if (ult_enabled < 0) ult_enabled = switch_config("unlimited_ultimate"); return ult_enabled; }
static float regen_pct(void) { if (regen_percent < 0.0f) regen_percent = switch_config_health_regen(); return regen_percent; }
static int regen_on(void) { return regen_pct() > 0.0f; }
static int on(void) { return ult_on() || regen_on(); }   /* objek didaftarkan bila salah satu cheat hidup */

static int valid(unsigned i) {
    const uint32_t obj = known[i].obj;
    if (!obj) return 0;
    if (LD32(obj) != known[i].vtable) { known[i].obj = 0; return 0; }
    return 1;
}

/* this+0xA34 = bar oranye (float 0..1; dump penuh = 1.0, kosong = 0.0); saat mencapai 1.0 game menambah stok +0xA38 */
static void fill(uint32_t obj) {
    if (LD32(obj + 0x458) != 0) return;   /* hanya slot 0 (pemain 1); lawan/CPU = slot 1..3 */
    const int32_t cur = (int32_t)LD32(obj + 0xA38), max = (int32_t)LD32(obj + 0xA3C);
    if (!(max > 0 && max < 1000 && cur >= 0 && cur <= max)) return;
    if (cur < max) ST32(obj + 0xA38, (uint32_t)max);
    ST32(obj + 0xA34, 0x3F800000u);
}

#define REGEN_CATCH_UP 4   /* paling banyak isian sekaligus bila game tersendat */
static void regen(uint32_t obj, unsigned times) {
    if (LD32(obj + 0x458) != 0) return;
    float max, cur;
    const uint32_t mw = LD32(obj + 0x604), cw = LD32(obj + 0x608);
    memcpy(&max, &mw, 4); memcpy(&cur, &cw, 4);
    if (!(max > 1.0f && max < 100000.0f && cur > 0.0f && cur < max)) return;   /* kalah (<= 0) tidak dihidupkan */
    cur += max * regen_pct() / 100.0f * (float)times;
    if (cur > max) cur = max;
    memcpy(&cw, &cur, 4);
    ST32(obj + 0x608, cw);
}

static void remember(uint32_t obj, const char *from) {
    static int logged;
    if (!obj) return;
    const int32_t max = (int32_t)LD32(obj + 0xA3C);
    if (max <= 0 || max >= 1000) return;
    for (unsigned i = 0; i < SLOTS; i++) if (valid(i) && known[i].obj == obj) return;
    unsigned slot = SLOTS;
    for (unsigned i = 0; i < SLOTS; i++) if (!valid(i)) { slot = i; break; }
    if (slot == SLOTS) slot = next_slot++ % SLOTS;
    known[slot].obj = obj; known[slot].vtable = LD32(obj);
    if (logged < 16) { logged++; fprintf(stderr, "[ninpou] %s obj=%08X slot=%u sekarang=%d maks=%d\n", from, obj, LD32(obj + 0x458), (int)LD32(obj + 0xA38), (int)max); }
}
#endif

void f_810BF528(CPU *c) {
    const uint32_t self = c->r[0];
    f_810BF528_real(c);
#ifdef __SWITCH__
    if (on()) remember(self, "init");
#else
    (void)self;
#endif
}

void f_810C02E4(CPU *c) {
    const uint32_t self = c->r[0];
    f_810C02E4_real(c);
#ifdef __SWITCH__
    if (on()) remember(self, "tambah");
#else
    (void)self;
#endif
}

/* dipanggil sekali per frame (thread renderer) */
void senran_ninpou_tick(void) {
#ifdef __SWITCH__
    static long long last_regen;
    if (!on()) return;
    unsigned do_regen = 0;
    if (regen_on()) {
        struct timespec ts;
        clock_gettime(CLOCK_MONOTONIC, &ts);
        const long long now = ts.tv_sec * 1000000000LL + ts.tv_nsec;
        const long long interval = (long long)(switch_config_health_regen_interval() * 1e9f);
        if (!last_regen) last_regen = now;
        long long n = (now - last_regen) / interval;
        if (n >= 1) {
            /* jadwal dihitung dari jadwal sebelumnya (tanpa penumpukan keterlambatan); isian yang tertinggal dikejar paling banyak REGEN_CATCH_UP */
            if (n > REGEN_CATCH_UP) { n = REGEN_CATCH_UP; last_regen = now; } else last_regen += n * interval;
            do_regen = (unsigned)n;
        }
    }
    for (unsigned i = 0; i < SLOTS; i++) if (valid(i)) {
        if (ult_on()) fill(known[i].obj);
        if (do_regen) regen(known[i].obj, do_regen);
    }
#endif
}
