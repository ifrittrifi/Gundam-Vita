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

#include <pthread.h>
#include <unistd.h>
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
/* [PROTEKSI: CHEAT+FIX-BUG] dipanggil tiap frame (hook swap): memulai pool_watch (fix) dan thread cheat. Log [waktu] di dalamnya boleh dipangkas. */
void gundam_frame_tick(void) {
    static int pw, frame_no;
    {   /* waktu startup: ms sejak main pada frame tertentu (bandingkan dengan [waktu] di awal log) */
        extern long gundam_boot_ms(void);
        static const int tandai[] = { 1, 30, 60, 120, 180, 240, 300, 420, 600, 900 };
        frame_no++;
        for (unsigned k = 0; k < sizeof tandai / sizeof *tandai; k++) if (frame_no == tandai[k]) fprintf(stderr, "[waktu] frame game %d: %ld ms sejak main\n", frame_no, gundam_boot_ms());
    }
    if (!pw) { pw = 1; pthread_t tp; pthread_create(&tp, NULL, pool_watch_thread, NULL); pthread_detach(tp); gundam_unlock_units_start(); gundam_maxlevel_start(); gundam_gp_start(); }
}

/* menutup fd baca data0000.bin yang masih terbuka (dipakai sceAppUtilSaveDataDataSave sebelum menulis); mengembalikan jumlah yang ditutup */
int gundam_release_save_fds(void) {
    int n = 0;
    for (int i = 1; i < MAX_FD; i++) if (fds[i] && savefd[i]) { close(fds[i] - 1); fds[i] = 0; savefd[i] = 0; n++; }
    return n;
}
