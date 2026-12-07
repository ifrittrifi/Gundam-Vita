/* Diagnostik sementara "badan mobile suit tidak kelihatan": game berhenti mengirim draw pass utama karakter.
   Fungsi penyusun draw model di eboot dibungkus (--wrap di tools/ci/recompile.sh); tiap panggilan dicatat selama
   3 flip sesudah tiap tekanan L3+R3. Hanya membaca memori guest. Hapus setelah selesai. */
#include <stdio.h>
#include "recomp_rt.h"

#ifdef __SWITCH__
extern volatile unsigned gundam_flips;
#else
static volatile unsigned gundam_flips;
#endif
#ifdef __SWITCH__
extern volatile unsigned gundam_dump_requests;   /* naik tiap L3+R3 (switch_input.c) */
#else
static volatile unsigned gundam_dump_requests;
#endif
uint32_t hle_current_thread_uid(void);

/* Merekam semua panggilan selama 3 flip sejak panggilan pertama sesudah tiap tekanan L3+R3 (nomor = urutan tekanan,
   sama dengan nomor dump [draw]/[gxm]). Produsen draw jalan beberapa frame lebih awal dari dump, jadi satu frame
   tepat tidak cukup. */
static unsigned gundam_dump_id;
static int recording(unsigned *n) {
    static unsigned served, start, count;
    const unsigned req = gundam_dump_requests, flips = gundam_flips;
    if (req != served) { served = req; start = flips; count = 0; gundam_dump_id = req; }
    if (!served || flips - start > 2) return 0;
    const unsigned i = __atomic_fetch_add(&count, 1, __ATOMIC_RELAXED);
    if (i >= 900) return 0;
    *n = i;
    return 1;
}

/* metode gambar model: r0 = objek model; jumlah bagian ada di +0xA */
static unsigned pc_mode4, pc_mode0, pc_other, pc_model, pc_flip = ~0u, pc_lines;
static void prod_tick(unsigned *counter);
static void model(CPU *c, uint32_t fn) {
    unsigned n;
    if (fn == 0x8107215Eu) prod_tick(&pc_model);
    if (!recording(&n)) return;
    const uint32_t m = c->r[0];
    char line[320];
    int len = snprintf(line, sizeof line, "[model] %u.%u fn=%08x this=%08x r1=%08x r2=%08x r3=%08x a4=%08x parts=%u "
        "w0=%08x w4=%08x t=%x lr=%08x st", gundam_dump_id, n, fn, m, c->r[1], c->r[2], c->r[3], LD32(c->r[13]),
        m ? (unsigned)LD16(m + 0xA) : 0u, m ? LD32(m) : 0u, m ? LD32(m + 4) : 0u, hle_current_thread_uid(), c->r[14]);
    int found = 0;
    for (uint32_t off = 0; off < 0x600 && found < 8 && len < (int)sizeof line - 12; off += 4) {
        const uint32_t v = LD32(c->r[13] + off);
        if ((v & 1) && v > 0x81000000u && v < 0x81460000u) { len += snprintf(line + len, sizeof line - len, " %08x", v); found++; }
    }
    fprintf(stderr, "%s\n", line);
}

/* satu bagian model: bit 0 pada +0x26 membuat bagian dilewati */
static void part(CPU *c, uint32_t fn) {
    unsigned n;
    const uint32_t p = c->r[0];
    if (!p || !recording(&n)) return;
    fprintf(stderr, "[part] %u.%u fn=%08x part=%08x f26=%04x h28=%04x h2a=%04x r1=%08x r2=%08x r3=%08x a4=%08x lr=%08x\n",
        gundam_dump_id, n, fn, p, (unsigned)LD16(p + 0x26), (unsigned)LD16(p + 0x28), (unsigned)LD16(p + 0x2A),
        c->r[1], c->r[2], c->r[3], LD32(c->r[13]), c->r[14]);
}

/* pembuat perintah gambar: mesh = [r0+0x10+r3*4]; bit 0x10 pada mesh+8 membuatnya dilewati */
static void mesh(CPU *c, uint32_t fn) {
    unsigned n;
    const uint32_t h = c->r[0];
    if (!h || !recording(&n)) return;
    uint32_t m = LD32(h + 0x10 + c->r[3] * 4);
    if (!m) m = LD32(h + 0x10 + (LD16(h + 0x22) & 3u) * 4);
    fprintf(stderr, "[mesh] %u.%u fn=%08x obj=%08x idx=%u mesh=%08x f8=%04x r1=%08x r2=%08x lr=%08x\n",
        gundam_dump_id, n, fn, h, c->r[3], m, m ? (unsigned)LD16(m + 8) : 0u, c->r[1], c->r[2], c->r[14]);
}

/* pencarian objek penggambar model berdasarkan id (810572D0 memanggilnya; hasil 0 = model dilewati diam-diam) */
static unsigned lookup_count;
void f_81057898_real(CPU *c);
void f_81057898(CPU *c) {
    uint32_t id = c->r[1], tbl = c->r[0], lr = c->r[14];
    f_81057898_real(c);
    unsigned n, rec = 0;
    { unsigned dummy; rec = recording(&dummy); n = dummy; (void)n; }
    if (!rec) return;
    const unsigned i = __atomic_fetch_add(&lookup_count, 1, __ATOMIC_RELAXED);
    if (i >= 1500) return;
    const uint32_t obj = c->r[0], vt = obj ? LD32(obj) : 0;
    /* vt+0x40 / vt+0x44 = fungsi yang dipanggil 81057224 / 810572D0 untuk menyusun perintah gambar model */
    fprintf(stderr, "[cari] %u.%u tabel=%08x id=%08x hasil=%08x vt=%08x f40=%08x f44=%08x lr=%08x t=%x\n", gundam_dump_id, i, tbl, id, obj, vt,
        vt ? LD32(vt + 0x40) : 0u, vt ? LD32(vt + 0x44) : 0u, lr, hle_current_thread_uid());
}

/* Hitung produsen per flip (game thread), tanpa jendela: satu baris [prod] per flip, maks 4000.
   Dicocokkan dengan [badan] (renderer) menurut nomor flip; selisih tetap (jeda render) bisa terbaca dari pola naik-turunnya. */
static void prod_tick(unsigned *counter) {
    const unsigned f = gundam_flips;
    unsigned old = __atomic_load_n(&pc_flip, __ATOMIC_RELAXED);
    if (old != f && __atomic_compare_exchange_n(&pc_flip, &old, f, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED) && old != ~0u
        && pc_lines < 4000) {
        pc_lines++;
        fprintf(stderr, "[prod] flip=%u mode4=%u mode0=%u lain=%u model=%u\n", old,
            __atomic_exchange_n(&pc_mode4, 0, __ATOMIC_RELAXED), __atomic_exchange_n(&pc_mode0, 0, __ATOMIC_RELAXED),
            __atomic_exchange_n(&pc_other, 0, __ATOMIC_RELAXED), __atomic_exchange_n(&pc_model, 0, __ATOMIC_RELAXED));
    }
    __atomic_fetch_add(counter, 1, __ATOMIC_RELAXED);
}

/* rantai pemanggil model: tiap tingkat mencatat argumennya (r0-r3 dan 4 kata stack) selama jendela rekaman */
static void chain(CPU *c, uint32_t fn) {
    unsigned n;
    if (fn == 0x812F9C16u) {
        const uint32_t m = c->r[2] & 0xFu;
        prod_tick(m == 4 ? &pc_mode4 : m == 0 ? &pc_mode0 : &pc_other);
    }
    if (!recording(&n)) return;
    fprintf(stderr, "[rantai] %u.%u fn=%08x r0=%08x r1=%08x r2=%08x r3=%08x s=%08x,%08x,%08x,%08x lr=%08x\n",
        gundam_dump_id, n, fn, c->r[0], c->r[1], c->r[2], c->r[3],
        LD32(c->r[13]), LD32(c->r[13] + 4), LD32(c->r[13] + 8), LD32(c->r[13] + 12), c->r[14]);
}

#define WRAP(kind, a) void f_##a##_real(CPU *c); void f_##a(CPU *c) { kind(c, 0x##a##u); f_##a##_real(c); }
WRAP(model, 81072050)
WRAP(model, 8107215E)
WRAP(model, 81072474)
WRAP(model, 81072590)
WRAP(model, 81072974)
WRAP(part, 8107182C)
WRAP(part, 810719F6)
WRAP(part, 81071C10)
WRAP(mesh, 81072B8C)
WRAP(mesh, 81072CA8)
WRAP(mesh, 81072E8A)
WRAP(chain, 812F9C16)
WRAP(chain, 812F43EE)
WRAP(chain, 81076ADE)
WRAP(chain, 812F8E56)
WRAP(chain, 8122AE4C)
