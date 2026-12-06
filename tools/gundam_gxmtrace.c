/* Diagnostik sementara "badan mobile suit tidak kelihatan": asal panggilan sceGxmDraw (alamat kembali di stack
   guest) untuk beberapa frame battle, dicocokkan dengan baris [draw] lewat alamat indeks. Hapus setelah selesai. */
#include <stdio.h>
#include "recomp_rt.h"

#ifdef __SWITCH__
extern volatile unsigned gundam_flips;
#else
static volatile unsigned gundam_flips;
#endif
volatile unsigned gundam_dump_flip, gundam_dump_id, gundam_last_frame_draws;   /* terakhir: dibaca switch_input.c */
#ifdef __SWITCH__
extern volatile unsigned gundam_dump_requests;   /* naik tiap L3+R3 ditekan (switch_input.c) */
#else
static volatile unsigned gundam_dump_requests;
#endif   /* dibaca gundam_modeltrace.c */
CPU *rt_current_cpu(void);
uint32_t hle_current_thread_uid(void);

void gundam_gxm_trace(unsigned count, uint32_t idx) {
    static unsigned frame, draws_now, dumps, n;
    static int active;
    const unsigned flips = gundam_flips;
    if (flips != frame) {
        const unsigned previous = draws_now;
        gundam_last_frame_draws = previous;
        frame = flips;
        draws_now = 0;
        active = previous > 120 && dumps < 12 && dumps < gundam_dump_requests;   /* manual: L3+R3 */
        if (active) { dumps++; n = 0; gundam_dump_flip = flips; gundam_dump_id = dumps; }
    }
    draws_now++;
    CPU *c = rt_current_cpu();
    if (!active || n >= 800 || !c) return;
    char line[256];
    int len = snprintf(line, sizeof line, "[gxm] %u.%u n=%u idx=%x t=%x lr=%08x", dumps, n++, count, idx,
        hle_current_thread_uid(), c->r[14]);
    int found = 0;
    for (uint32_t off = 0; off < 0x800 && found < 10 && len < (int)sizeof line - 12; off += 4) {
        const uint32_t v = LD32(c->r[13] + off);
        if ((v & 1) && v > 0x81000000u && v < 0x81460000u) { len += snprintf(line + len, sizeof line - len, " %08x", v); found++; }
    }
    fprintf(stderr, "%s\n", line);
}
