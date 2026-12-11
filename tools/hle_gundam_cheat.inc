#include <time.h>
#include <string.h>

/* ---- cheat buka-kunci di memori: dipasang pada isi data0000.bin SESUDAH dibaca ke memori game; berkas di SD tidak disentuh.
   Baru masuk ke SD bila pemain menyimpan game (kondisi memori itulah yang ditulis).
   Peta save (docs/PCSE00915_save_map.txt): unit = 0x25C + id*0x4C (+0 status: 2 = tersedia), 256 slot;
   misi = 0x4E5C + id*0x45 (+0 status: 5 = terbuka, 7 = clear), 256 slot. */
extern int switch_config(const char *key);
static void gc_set(uint8_t *buf, uint64_t off, size_t n, uint64_t pos, uint8_t v) {
    if (pos >= off && pos < off + n) buf[pos - off] = v;
}
/* Satu cheat "unlock_everything" (menggantikan unlock_all_gundam / unlock_all_stage / unlock_all_star / unlock_stage_full), meniru save Vita yang lengkap:
   - misi id 1..255: status 7 (id 55 = 15, nilai khusus), bintang 1..3 = 2 (dicek pada save lengkap: 254 slot status 7 + slot 55 = 15, semua bintang 2);
   - flag event 0x4A564+id = 1 untuk id yang diset pada save lengkap (1, 5, 8, 12, 13, 15, 18);
   - unit: saat berkas dibaca, id 0..107 (yang terisi pada save lengkap) status 2 bila masih 0; sisanya oleh gundam_unlock_units_thread di bawah,
     yang membaca jumlah unit dari data master game (tabel di [0x8156B144], +0xC = jumlah) setelah master dimuat. */
/* [PROTEKSI: CHEAT] unlock_everything + max_unit_level + unlimited_gp (saat save dibaca). */
void gundam_cheat_apply(uint8_t *buf, uint64_t off, size_t n) {
    static int logged;
    { const int gp = switch_config("unlimited_gp");   /* GP (uang/poin) di 0x228 (maks game 999999999); nilai config = jumlah GP */
      if (gp > 0) {
        gc_set(buf, off, n, 0x228u, gp & 0xFF); gc_set(buf, off, n, 0x229u, (gp >> 8) & 0xFF); gc_set(buf, off, n, 0x22Au, (gp >> 16) & 0xFF); gc_set(buf, off, n, 0x22Bu, (gp >> 24) & 0xFF);
        gc_set(buf, off, n, 0x4A4F0u, gp & 0xFF); gc_set(buf, off, n, 0x4A4F1u, (gp >> 8) & 0xFF); gc_set(buf, off, n, 0x4A4F2u, (gp >> 16) & 0xFF); gc_set(buf, off, n, 0x4A4F3u, (gp >> 24) & 0xFF);   /* mata uang kedua (0x81000804 / 0x81001C58) */
      } }
    if (switch_config("max_unit_level")) {   /* EXP unit (+0x04 slot unit) = 1000 -> level MAX, semua link skill (level 2..MAX) terbuka */
        for (uint32_t id = 0; id <= 107; id++) {
            uint64_t b = 0x25Cu + 0x4Cu * id + 4u;
            gc_set(buf, off, n, b, 0xE8); gc_set(buf, off, n, b + 1, 0x03); gc_set(buf, off, n, b + 2, 0); gc_set(buf, off, n, b + 3, 0);
        }
    }
    if (!switch_config("unlock_everything")) return;
    for (uint32_t id = 1; id < 256; id++) {
        uint64_t b = 0x4E5Cu + 0x45u * id;
        gc_set(buf, off, n, b, id == 55 ? 15 : 7);
        for (uint32_t k = 2; k <= 4; k++) gc_set(buf, off, n, b + k, 2);
    }
    static const uint8_t flag_ids[] = { 1, 5, 8, 12, 13, 15, 18 };
    for (unsigned i = 0; i < sizeof flag_ids; i++) gc_set(buf, off, n, 0x4A564u + flag_ids[i], 1);
    for (uint32_t id = 0; id <= 107; id++) {
        uint64_t b = 0x25Cu + 0x4Cu * id;
        if (b >= off && b < off + n && buf[b - off] == 0) buf[b - off] = 2;
        gc_set(buf, off, n, 0x49EC4u + id, 2);
    }
    if (!logged) { logged = 1; fprintf(stderr, "[cheat] unlock_everything: 255 misi clear + bintang penuh, unit 0..107 tersedia (di memori; berkas SD tidak diubah)\n"); }
}
#include <pthread.h>
#include <unistd.h>
/* unit sesuai data master: jumlah unit dibaca dari tabel master game di memori guest setelah dimuat; id yang statusnya 0 dijadikan 2 */
/* [PROTEKSI: CHEAT] unlock_everything: unit sesuai data master. */
static void *gundam_unlock_units_thread(void *arg) {
    (void)arg;
    int last = -1;
    for (;;) {
        sleep(2);
        uint32_t save = *(const volatile uint32_t *)(MEM + 0x8162EF00u), tbl = *(const volatile uint32_t *)(MEM + 0x8156B144u);
        if (save < 0x80000000u || save >= 0xB0000000u || tbl < 0x80000000u || tbl >= 0xB0000000u) continue;
        uint32_t count = *(const volatile uint32_t *)(MEM + tbl + 0xC);
        if (count == 0 || count > 256) continue;
        int changed = 0;
        for (uint32_t i = 0; i < count; i++) {
            volatile uint8_t *st = MEM + save + 0x25Cu + 0x4Cu * i;
            if (*st == 0) { *st = 2; changed++; }
            volatile uint8_t *col = MEM + save + 0x49EC4u + i;
            if (*col == 1) *col = 2;
        }
        if ((int)count != last || changed) { fprintf(stderr, "[cheat] unit master=%u, %d unit dibuka (status 0 -> 2)\n", count, changed); last = (int)count; }
    }
    return NULL;
}
void gundam_unlock_units_start(void) {
    if (!switch_config("unlock_everything")) return;
    pthread_t t; pthread_create(&t, NULL, gundam_unlock_units_thread, NULL); pthread_detach(t);
}

/* max_unit_level: EXP unit (s32 di slot unit +0x04; level dihitung 0x81005378, maks EXP 1000 = level 6/MAX) diisi 1000 untuk semua unit master */
/* [PROTEKSI: CHEAT] max_unit_level. */
static void *gundam_maxlevel_thread(void *arg) {
    (void)arg; int last = -1;
    for (;;) {
        sleep(2);
        uint32_t save = *(const volatile uint32_t *)(MEM + 0x8162EF00u), tbl = *(const volatile uint32_t *)(MEM + 0x8156B144u);
        if (save < 0x80000000u || save >= 0xB0000000u || tbl < 0x80000000u || tbl >= 0xB0000000u) continue;
        uint32_t count = *(const volatile uint32_t *)(MEM + tbl + 0xC);
        if (count == 0 || count > 256) continue;
        int changed = 0;
        for (uint32_t i = 0; i < count; i++) {
            volatile uint32_t *xp = (volatile uint32_t *)(MEM + save + 0x25Cu + 0x4Cu * i + 4u);
            if (*xp != 1000u) { *xp = 1000u; changed++; }
        }
        if (changed != last && changed) { fprintf(stderr, "[cheat] max_unit_level: %d unit diset EXP 1000 (level MAX)\n", changed); last = changed; }
    }
    return NULL;
}
void gundam_maxlevel_start(void) {
    if (!switch_config("max_unit_level")) return;
    pthread_t t; pthread_create(&t, NULL, gundam_maxlevel_thread, NULL); pthread_detach(t);
}

/* unlimited_gp: GP (u32 di save+0x228, getter/setter di sekitar 0x810012AA, dijepit 999999999) dijaga penuh di memori */
/* [PROTEKSI: CHEAT] unlimited_gp. */
static void *gundam_gp_thread(void *arg) {
    (void)arg; int ok = 0; const uint32_t gp = (uint32_t)switch_config("unlimited_gp");
    for (;;) {
        sleep(1);
        uint32_t save = *(const volatile uint32_t *)(MEM + 0x8162EF00u);
        if (save < 0x80000000u || save >= 0xB0000000u) continue;
        volatile uint32_t *a = (volatile uint32_t *)(MEM + save + 0x228u), *b = (volatile uint32_t *)(MEM + save + 0x4A4F0u);
        if (*a != gp || *b != gp) { *a = gp; *b = gp; if (!ok) { ok = 1; fprintf(stderr, "[cheat] unlimited_gp: GP diset %u\n", gp); } }
    }
    return NULL;
}
void gundam_gp_start(void) {
    if (switch_config("unlimited_gp") <= 0) return;
    pthread_t t; pthread_create(&t, NULL, gundam_gp_thread, NULL); pthread_detach(t);
}

/* ---- boost tanpa batas (config unlimited_boost): gauge boost pemain = u32 di struct bertanda tangan tetap (dump 3 titik: 10000 penuh, 4620 setengah, 0 kosong).
   Alamat struct ada di heap game dan berubah tiap battle, jadi dicari oleh thread latar tiap 2 detik selama alamat yang tersimpan tidak lagi cocok;
   nilainya diisi ulang ke 10000 di setiap frame. Struct ditemukan 2 salinan. Tanda tangan eboot lama (w[2]=0x40258200 dst.) tidak ada di eboot baru; tanda tangan sekarang dari dump versi update:
   gauge 10000/3320/0 di 0x92acb9a0 dan 0x953909f0, w[7]=0xaaaaaa00, w[11]=0xaa000101, w[12..15]=1.0f, tepat 2 kecocokan di tiap dump. */
#include <pthread.h>
#include <unistd.h>
static volatile uint32_t gb_addr[8];
static volatile int gb_count;
/* [PROTEKSI: CHEAT] unlimited_boost (gb_*: pola gauge, pemindai, pengisi; jangan dipangkas). */
static int gb_sig(uint32_t a) {
    /* struct gauge boost PEMAIN: w[7] dan w[11] berbeda antar unit, jadi tidak dipakai; unit AI punya w[12..15] = 0.15f, pemain 1.0f */
    const uint32_t *w = (const uint32_t *)(MEM + a);
    /* w[1] (0 saat diam, 5 saat boost) dan w[5] (1,0 saat diam, 1,25 saat boost) berubah selama boost, jadi tidak diperiksa (log 9b0143d5) */
    return w[0] <= 10000u && w[3] == 0 && w[4] >= 0x3f000000u && w[4] <= 0x3f800000u
        && w[8] == 0 && w[9] == 0 && w[10] == 0
        && w[12] == 0x3f800000u && w[13] == 0x3f800000u && w[14] == 0x3f800000u && w[15] == 0x3f800000u;
}
/* pemeriksaan ringan untuk struct yang sudah ditemukan: w[7] dan w[11] berbeda antar unit dan bisa berubah, jadi tidak dipakai */
static int gb_loose(uint32_t a) {
    const uint32_t *w = (const uint32_t *)(MEM + a);
    return w[0] <= 10000u && w[3] == 0 && w[8] == 0 && w[9] == 0 && w[10] == 0 && w[12] == 0x3f800000u && w[13] == 0x3f800000u;
}
/* gauge boost layout {ffffffff,0,0,maks, NILAI,0,maks,0, ffffffff x4} (log 596b1ab dan 0267ab4d; maks 0x1000). Dipindai langsung dari heap, tidak
   bergantung pada struct pemain (pada battle struct acuan lama tidak ditemukan sehingga pelacak berhenti dan tidak ada yang diisi). */
static volatile uint32_t gb2_addr[512]; static volatile int gb2_n;
static int gb_sig2(uint32_t a) {
    const uint32_t *w = (const uint32_t *)(MEM + a);
    return w[-1] == w[2] && w[-1] >= 0x800u && w[-1] <= 10000u && w[0] <= w[-1] && w[1] == 0 && w[3] == 0 && w[-2] == 0
        && w[4] == 0xffffffffu && w[5] == 0xffffffffu && w[6] == 0xffffffffu && w[7] == 0xffffffffu;
}
static void gb_scan2(void) {
    uint32_t found[512]; int n = 0;
    for (uint32_t a = 0x90000010u; a < 0xB0000000u - 0x40u && n < 512; a += 4) {
        const uint32_t *w = (const uint32_t *)(MEM + a);
        if (w[4] == 0xffffffffu && w[7] == 0xffffffffu && w[1] == 0 && w[3] == 0 && w[-1] == w[2] && gb_sig2(a)) found[n++] = a;
    }
    static int lg; static int last_n = -1;
    if (n != last_n && lg++ < 20) {
        fprintf(stderr, "[boost] pola gauge ditemukan: %d lokasi", n);
        for (int i = 0; i < n && i < 6; i++) fprintf(stderr, " %08x=%u/%u", found[i], *(const uint32_t *)(MEM + found[i]), *(const uint32_t *)(MEM + found[i] - 4));
        fprintf(stderr, "\n"); fflush(stderr);
    }
    last_n = n;
    for (int i = 0; i < n; i++) gb2_addr[i] = found[i];
    gb2_n = n;
}
static void *gb_thread(void *arg) {
    (void)arg;
    fprintf(stderr, "[boost] thread pindai aktif\n"); fflush(stderr);
    for (;;) {
        sleep(2);
        { static int tick; if (gb2_n == 0 || (tick++ % 3) == 0) gb_scan2(); }
        int ok = gb_count > 0;
        for (int i = 0; i < gb_count && ok; i++) if (!gb_loose(gb_addr[i])) ok = 0;
        if (ok) continue;
        if (gb_count > 0) {   /* diagnostik: isi struct terakhir saat pemeriksaan gagal */
            static int lg; const uint32_t *w = (const uint32_t *)(MEM + gb_addr[0]);
            if (lg++ < 8) { fprintf(stderr, "[boost] struct hilang %08x:", (unsigned)gb_addr[0]); for (int k = 0; k < 16; k++) fprintf(stderr, " %08x", w[k]); fprintf(stderr, "\n"); fflush(stderr); }
        }
        uint32_t found[8]; int n = 0; int nc = 0; static int diag_baris;
        for (uint32_t a = 0x90000000u; a < 0xB0000000u; a += 16) {
            const uint32_t *w = (const uint32_t *)(MEM + a);
            if (n < 8 && gb_sig(a)) found[n++] = a;
            else if (n == 0 && w[0] == 10000u && w[1] == 0 && w[3] == 0 && w[4] >= 0x3f000000u && w[4] <= 0x3f800000u && diag_baris < 12 && nc < 3) {
                nc++; diag_baris++;   /* diagnostik: kandidat yang mirip gauge tetapi tidak lolos tanda tangan */
                fprintf(stderr, "[boost] kandidat %08x:", a);
                for (int k = 0; k < 16; k++) fprintf(stderr, " %08x", w[k]);
                fprintf(stderr, "\n");
            }
        }
        for (int i = 0; i < n; i++) gb_addr[i] = found[i];
        static int lf; if (n != gb_count && lf++ < 20) { fprintf(stderr, "[boost] struct gauge ditemukan: %d (%08x %08x)\n", n, n > 0 ? found[0] : 0, n > 1 ? found[1] : 0); fflush(stderr); }
        gb_count = n;
    }
    return NULL;
}
/* isi ulang tiap 0,5 ms (bukan hanya sekali per frame) agar pengurangan oleh game tidak sempat terlihat di layar */
/* kandidat gauge dari pelacak: alamat + nilai tertinggi yang pernah terlihat; diisi ulang oleh gb_fill_thread (maks 4) */
static volatile uint32_t gb_cand_addr[32]; static volatile int gb_cand_n;
static void *gb_fill_thread(void *arg) {
    (void)arg;
    fprintf(stderr, "[boost] isi-ulang 0,5 ms aktif\n"); fflush(stderr);
    for (;;) {
        usleep(500);
        for (int i = 0; i < gb_count; i++) {
            uint32_t a = gb_addr[i];
            if (gb_loose(a)) { volatile uint32_t *w = (volatile uint32_t *)(MEM + a); if (w[0] < 10000u) w[0] = 10000u; }
        }
        for (int i = 0; i < gb2_n && i < 512; i++) {
            const uint32_t a = gb2_addr[i];
            if (gb_sig2(a)) { volatile uint32_t *w = (volatile uint32_t *)(MEM + a); if (w[0] < w[-1]) w[0] = w[-1]; }
        }
        /* layout gauge boost (log 596b1ab): {maks, nilai, 0, maks} => w[-1] == w[2] == maks (0x1000), nilai <= maks */
        for (int i = 0; i < gb_cand_n && i < 32; i++) {
            volatile uint32_t *w = (volatile uint32_t *)(MEM + gb_cand_addr[i]);
            if (w[-1] == w[2] && w[-1] >= 0x800u && w[-1] <= 10000u && w[0] < w[-1]) w[0] = w[-1];
        }
    }
    return NULL;
}
/* pelacak amunisi (config trace_ammo, hanya diagnostik): jendela +-1 MB di sekitar gauge boost (array struct unit ada berdekatan: 9027d024, d424, d824, ...),
   disalin tiap 50 ms; per jendela ~3 detik dicatat kata 16-bit bernilai 0..999 yang turun tepat 1 (tembakan) dan hampir tidak berubah selain itu
   (tembakan paling banyak puluhan kali, bukan tiap frame seperti timer). Kandidat dicatat ke log dengan awalan [amunisi]; isi ulang (reload) tampil
   sebagai kenaikan. Setelah alamat jelas, cheat unlimited_ammo tinggal menahan nilai itu. Amunisi 8-bit tidak dicakup. */

/* pelacak amunisi 2: HUD memperlihatkan tiga senjata dengan angka (rifle 1..5, saber 1, senjata ke-3 100). Cari tripel kata 32-bit
   {X, 1, 100} (X<=5, jarak 1..4 kata) di heap, lalu catat tiap X yang berubah (tembak -> turun, reload -> naik). */
#define AT3_MAX 20000
static uint32_t at3_addr[AT3_MAX], at3_last[AT3_MAX]; static int at3_n;
/* [BOLEH-DIPANGKAS: DIAGNOSTIK] riset cheat amunisi (ditunda; trace_ammo). */
static void at3_scan(void) {
    int n = 0;
    for (uint32_t a = 0x90000040u; a < 0xB0000000u - 0x40u && n < AT3_MAX; a += 4) {
        const uint32_t *w = (const uint32_t *)(MEM + a);
        if (w[0] != 100u) continue;
        for (int s = 1; s <= 4; s++) {
            if (w[-s] == 1u && w[-2 * s] <= 99u && w[-2 * s] >= 1u) { at3_addr[n] = a - 2 * s * 4; at3_last[n] = w[-2 * s]; n++; break; }
        }
    }
    at3_n = n;
}
static void *ammo_trace3_thread(void *arg) {
    (void)arg; int tick = 0, lg = 0;
    fprintf(stderr, "[amunisi3] pelacak tripel {X,1,100} aktif\n"); fflush(stderr);
    for (;;) {
        usleep(100000);
        if ((tick++ % 100) == 0) { at3_scan(); if (lg < 30) { lg++; fprintf(stderr, "[amunisi3] tripel ditemukan: %d\n", at3_n); fflush(stderr); } continue; }
        static int dilapor;
        for (int i = 0; i < at3_n; i++) {
            const uint32_t v = *(const volatile uint32_t *)(MEM + at3_addr[i]);
            if (v != at3_last[i]) {
                if (dilapor < 600 && v <= 99u) { dilapor++; fprintf(stderr, "[amunisi3] %08x: %u -> %u\n", at3_addr[i], at3_last[i], v); }
                at3_last[i] = v;
            }
        }
    }
    return NULL;
}
#define AT_N 1048576u
/* [BOLEH-DIPANGKAS: DIAGNOSTIK] riset cheat amunisi (ditunda; trace_ammo). */
static void *ammo_trace_thread(void *arg) {
    (void)arg;
    static uint16_t prev[2 * AT_N / 2], mx[2 * AT_N / 2]; static uint8_t n1[2 * AT_N / 2], nx[2 * AT_N / 2], nu[2 * AT_N / 2];
    uint32_t base = 0; int samples = 0, laporan = 0, tick = 0;
    fprintf(stderr, "[amunisi] pelacak aktif (tembak terus beberapa detik di battle)\n"); fflush(stderr);
    for (;;) {
        usleep(50000);
        if (gb2_n == 0) { if ((tick++ % 40) == 0) gb_scan2(); if (gb2_n == 0) { base = 0; continue; } }
        uint32_t nb = 0x90200000u;   /* jendela tetap 2 MB: halaman pool objek unit (struct pemain 902827e0, gauge 9027xxxx) */
        const uint16_t *cur = (const uint16_t *)(MEM + nb);
        const uint32_t cnt = 2 * AT_N / 2;
        if (nb != base) { base = nb; samples = 0; memcpy(prev, cur, sizeof prev); memset(n1, 0, sizeof n1); memset(nx, 0, sizeof nx); memset(nu, 0, sizeof nu); memset(mx, 0, sizeof mx); continue; }
        for (uint32_t i = 0; i < cnt; i++) {
            const uint16_t v = cur[i], o = prev[i];
            if (v != o) {
                if (o <= 999u && v <= 999u && v + 1u == o) { if (n1[i] < 255) n1[i]++; }
                else if (o <= 999u && v <= 999u && v > o) { if (nu[i] < 255) nu[i]++; }
                else { if (nx[i] < 255) nx[i]++; }
            }
            if (v <= 999u && v > mx[i]) mx[i] = v;
            prev[i] = v;
        }
        if (++samples >= 60) {
            int n = 0;
            for (uint32_t i = 0; i < cnt && n < 10; i++)
                if (n1[i] >= 2 && n1[i] <= 40 && nx[i] <= 2 && nu[i] <= 3 && cur[i] <= 999u && laporan < 60) {
                    fprintf(stderr, "[amunisi] kandidat %08x nilai=%u maks=%u turun1=%u naik=%u lain=%u | sekitar(u16):", nb + i * 2, cur[i], mx[i], n1[i], nu[i], nx[i]);
                    for (int k = -6; k < 6; k++) if ((int)i + k >= 0 && i + k < cnt) fprintf(stderr, " %04x", cur[i + k]);
                    fprintf(stderr, "\n"); n++;
                }
            if (n) { laporan++; fflush(stderr); }
            samples = 0; memset(n1, 0, sizeof n1); memset(nx, 0, sizeof nx); memset(nu, 0, sizeof nu); memset(mx, 0, sizeof mx);
        }
    }
    return NULL;
}
/* diagnostik tanpa menjeda game: tiap 50 ms salin jendela +-1 MB di sekitar struct pemain, hitung kata yang terus turun (nilai <= 10000);
   kata seperti itu adalah kandidat gauge boost "hidup" yang dipakai saat boost ditahan. Dilaporkan maks 8 kali ke log. */
#define GT_N 1048576u
/* [BOLEH-DIPANGKAS: DIAGNOSTIK] pelacak boost (hanya riset; pengisian ada di gb_fill_thread). */
static void *gb_trace_thread(void *arg) {
    (void)arg;
    static uint32_t prev[2 * GT_N / 4]; static uint16_t dec[2 * GT_N / 4], inc[2 * GT_N / 4], mx[2 * GT_N / 4];
    uint32_t base = 0; int samples = 0, laporan = 0, sepi = 0;
    fprintf(stderr, "[boost] pelacak aktif\n"); fflush(stderr);
    for (;;) {
        usleep(50000);
        /* jangkar jendela: pola gauge (gb2, urut naik; ambil median supaya stabil), cadangan struct lama; di battle struct lama tidak ada */
        uint32_t anchor = 0;
        { const int n2 = gb2_n; if (n2 > 0) anchor = gb2_addr[n2 / 2]; else if (gb_count > 0) anchor = gb_addr[0]; }
        if (!anchor) { base = 0; continue; }
        uint32_t nb = (anchor & ~0xFFFFFu) - GT_N / 2;
        const uint32_t *cur = (const uint32_t *)(MEM + nb);
        if (nb != base) { base = nb; samples = 0; memcpy(prev, cur, sizeof prev); memset(dec, 0, sizeof dec); memset(inc, 0, sizeof inc); memset(mx, 0, sizeof mx); continue; }
        for (uint32_t i = 0; i < 2 * GT_N / 4; i++) {
            uint32_t v = cur[i], o = prev[i];
            if (v != o) { if (v < o && v <= 10000u && o <= 10000u) dec[i]++; else inc[i]++; }
            if (v <= 10000u && v > mx[i]) mx[i] = (uint16_t)v;
            prev[i] = v;
        }
        if (++samples >= 60) {   /* ~3 detik */
            int n = 0;
            for (uint32_t i = 0; i < 2 * GT_N / 4 && n < 6; i++)
                if (dec[i] >= 6 && dec[i] > inc[i] * 2 && nb + i * 4 != (gb_addr[0] & ~3u) ) {
                    static uint32_t dicetak[160]; static int n_dicetak; int sudah = 0;
                    for (int j = 0; j < n_dicetak; j++) if (dicetak[j] == nb + i * 4) sudah = 1;
                    if (!sudah && n_dicetak < 160) {
                        dicetak[n_dicetak++] = nb + i * 4;
                        fprintf(stderr, "[boost] turun-terus %08x nilai=%u maks=%u turun=%u naik=%u | sekitar:", nb + i * 4, cur[i], mx[i], dec[i], inc[i]); n++;
                        for (int k = -4; k < 8; k++) if (i + k >= 0 && i + k < 2 * GT_N / 4) fprintf(stderr, " %08x", cur[i + k]);
                        fprintf(stderr, "\n");
                    }
                    if (dec[i] >= 6 && i >= 1 && i + 2 < 2 * GT_N / 4 && cur[i - 1] == cur[i + 2] && cur[i - 1] >= 0x800u && cur[i - 1] <= 10000u && cur[i] <= cur[i - 1] && gb_cand_n < 32) {
                        int dup = 0; for (int j = 0; j < gb_cand_n; j++) if (gb_cand_addr[j] == nb + i * 4) dup = 1;
                        if (!dup) { gb_cand_addr[gb_cand_n] = nb + i * 4; gb_cand_n++; fprintf(stderr, "[boost] gauge boost %08x (maks %u) diisi ulang\n", nb + i * 4, cur[i - 1]); }
                    }
                }
            if (n) laporan++;
            else if (sepi++ < 6) fprintf(stderr, "[boost] pelacak hidup: struct=%d, belum ada nilai yang turun-terus\n", gb_count);
            fflush(stderr);
            samples = 0; memset(dec, 0, sizeof dec); memset(inc, 0, sizeof inc); memset(mx, 0, sizeof mx);
        }
    }
    return NULL;
}
/* diagnostik crash alokator: halaman pool 16-byte di 0x90480000 selalu rusak (kepala daftar blok kosong = 0x18) pada crash stage;
   pantau headernya tiap 0,2 ms dan catat saat pertama kali tidak valid, supaya langkah loading penyebabnya terlihat dari urutan log. */
static struct timespec pool_t0;
/* telusuri daftar blok kosong halaman 0x90480000; kembalikan jumlah blok valid, *bad=1 bila rusak */
/* [PROTEKSI: FIX-BUG] pool_walk/pool_watch_thread: perbaikan otomatis daftar bebas pool 0x90480000 yang rusak (use-after-free game, penyebab crash/UI ADV). */
static int pool_walk(int *bad) {
    const uint32_t pg = 0x90480000u; int n = 0; *bad = 0;
    uint32_t node = *(const volatile uint32_t *)(MEM + pg + 8);
    while (node != 0 && n < 8192) {
        if (node < pg + 0x10 || node >= pg + 0x10000u || (node & 3)) { *bad = 1; break; }
        n++; node = *(const volatile uint32_t *)(MEM + node);
    }
    return n;
}
/* dipanggil dari HLE (hle_appdlg.c) agar urutan DataSave terhadap kerusakan pool terlihat di log */
void gundam_pool_tag(const char *tag) {
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); int bad; int n = pool_walk(&bad);
    fprintf(stderr, "[pool] %ld ms: %s daftar=%d blok %s\n",
            (long)((t.tv_sec - pool_t0.tv_sec) * 1000 + (t.tv_nsec - pool_t0.tv_nsec) / 1000000), tag, n, bad ? "RUSAK" : "ok");
}
static void *pool_watch_thread(void *arg) {
    (void)arg;
    const uint32_t pg = 0x90480000u; int lapor = 0, repairs = 0; clock_gettime(CLOCK_MONOTONIC, &pool_t0); struct timespec t0 = pool_t0;
    static uint32_t prev[4096]; int nprev = 0;
    fprintf(stderr, "[pool] pemantau halaman %08x aktif (v2: telusuri daftar blok kosong)\n", pg); fflush(stderr);
    for (;;) {
        usleep(100);
        const volatile uint32_t *h = (const volatile uint32_t *)(MEM + pg);
        uint32_t cur[4096]; int n = 0; uint32_t node = h[2]; int bad = 0;
        while (node != 0 && n < 4096) {
            if (node < pg + 0x10 || node >= pg + 0x10000u || (node & 3)) { bad = 1; break; }
            cur[n++] = node;
            node = *(const volatile uint32_t *)(MEM + node);
        }
        if (bad) {   /* baca ulang sesaat kemudian: pembacaan yang berbarengan dengan alokator di thread game bisa terlihat rusak sekejap (log 0267ab4d, 69102 ms) */
            usleep(300); int b2; pool_walk(&b2);
            if (b2 == 0) continue;
        }
        if (bad) {
            static int jejak;
            if (jejak < 6) { jejak++; extern void gundam_stack_snapshot(const char *); gundam_stack_snapshot("pool-jejak"); }
            if (lapor++ < 3) {
                struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
                fprintf(stderr, "[pool] %ld ms: daftar rusak setelah %d blok, nilai buruk=%08x, sebelumnya %d blok\n",
                        (long)((t.tv_sec - t0.tv_sec) * 1000 + (t.tv_nsec - t0.tv_nsec) / 1000000), n, node, nprev);
                fprintf(stderr, "[pool] header:"); for (int k = 0; k < 8; k++) fprintf(stderr, " %08x", h[k]);
                fprintf(stderr, "\n");
                if (n > 0) {
                    uint32_t last = cur[n - 1];
                    fprintf(stderr, "[pool] blok terakhir valid %08x:", last);
                    for (int k = -4; k < 8; k++) fprintf(stderr, " %08x", *(const volatile uint32_t *)(MEM + last + k * 4));
                    fprintf(stderr, "\n");
                    int pi = -1; for (int k = 0; k < nprev; k++) if (prev[k] == last) pi = k;
                    fprintf(stderr, "[pool] blok itu sebelumnya %s di daftar (indeks %d)\n", pi >= 0 ? "ada" : "TIDAK ada", pi);
                }
                fflush(stderr);
            }
            /* perbaikan: potong daftar di blok valid terakhir dan sesuaikan jumlah blok kosong (sisakan margin 8 karena game bisa
               mengambil/mengembalikan blok bersamaan); blok sesudahnya hilang (bocor, tidak berbahaya) tetapi allocator tidak lagi
               membaca alamat 0x18 */
            if (repairs < 50) {
                repairs++;
                int bad2; int n2 = pool_walk(&bad2);
                if (bad2 && n2 > 0) {
                    uint32_t last = cur[n2 - 1 < n ? n2 - 1 : n - 1];
                    uint32_t w = *(const volatile uint32_t *)(MEM + pg + 8);
                    uint32_t nd = w; int k = 0;
                    while (nd >= pg + 0x10 && nd < pg + 0x10000u && !(nd & 3) && k < n2 - 1) { nd = *(const volatile uint32_t *)(MEM + nd); k++; }
                    last = nd;
                    *(volatile uint32_t *)(MEM + last) = 0;
                    *(volatile uint16_t *)(MEM + pg + 0xC) = (uint16_t)(n2 > 8 ? n2 - 8 : 0);
                    fprintf(stderr, "[pool] diperbaiki: daftar dipotong di %08x, %d blok, jumlah kosong=%d\n", last, n2, n2 > 8 ? n2 - 8 : 0);
                    fflush(stderr);
                } else if (bad2 && n2 == 0) {
                    *(volatile uint32_t *)(MEM + pg + 8) = 0; *(volatile uint16_t *)(MEM + pg + 0xC) = 0;
                    fprintf(stderr, "[pool] diperbaiki: daftar kosong\n"); fflush(stderr);
                }
            }
        } else {
            nprev = n < 4096 ? n : 4096; memcpy(prev, cur, (size_t)nprev * 4);
            if (lapor > 0) { lapor = 0; fprintf(stderr, "[pool] daftar valid lagi\n"); fflush(stderr); }
        }
    }
    return NULL;
}
/* [PROTEKSI: CHEAT+FIX-BUG] dipanggil tiap frame: memulai pool_watch (fix) dan thread cheat. Log [waktu] di dalamnya boleh dipangkas. */
void switch_boost_tick(void) {
    static int on = -1;
    static int pw, frame_no;
    {   /* waktu startup: ms sejak main pada frame tertentu (bandingkan dengan [waktu] di awal log) */
        extern long gundam_boot_ms(void);
        static const int tandai[] = { 1, 30, 60, 120, 180, 240, 300, 420, 600, 900 };
        frame_no++;
        for (unsigned k = 0; k < sizeof tandai / sizeof *tandai; k++) if (frame_no == tandai[k]) fprintf(stderr, "[waktu] frame game %d: %ld ms sejak main\n", frame_no, gundam_boot_ms());
    }
    if (!pw) { pw = 1; pthread_t tp; pthread_create(&tp, NULL, pool_watch_thread, NULL); pthread_detach(tp); gundam_unlock_units_start(); gundam_maxlevel_start(); gundam_gp_start(); }
    { static int ta; if (!ta) { ta = 1; if (switch_config("trace_ammo") != 0) { pthread_t t4; pthread_create(&t4, NULL, ammo_trace_thread, NULL); pthread_detach(t4); pthread_t t5; pthread_create(&t5, NULL, ammo_trace3_thread, NULL); pthread_detach(t5); } } }
    if (on < 0) {
        on = switch_config("unlimited_boost") != 0;
        fprintf(stderr, "[boost] hook swap aktif, unlimited_boost=%d (build 171f59e+)\n", on); fflush(stderr);
        if (on) { pthread_t t, t2; pthread_create(&t, NULL, gb_thread, NULL); pthread_detach(t); pthread_create(&t2, NULL, gb_fill_thread, NULL); pthread_detach(t2); pthread_t t3; pthread_create(&t3, NULL, gb_trace_thread, NULL); pthread_detach(t3); }
    }
    if (!on) return;
    for (int i = 0; i < gb_count; i++) {
        uint32_t a = gb_addr[i];
        if (gb_loose(a)) { uint32_t *w = (uint32_t *)(MEM + a); if (w[0] < 10000u) w[0] = 10000u; }
    }
}

/* menutup fd baca data0000.bin yang masih terbuka (dipakai sceAppUtilSaveDataDataSave sebelum menulis); mengembalikan jumlah yang ditutup */
int gundam_release_save_fds(void) {
    int n = 0;
    for (int i = 1; i < MAX_FD; i++) if (fds[i] && savefd[i]) { close(fds[i] - 1); fds[i] = 0; savefd[i] = 0; n++; }
    return n;
}
