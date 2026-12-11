
/* ---- pendeteksi macet (Gundam) ----
   Bila game tidak memanggil sceDisplaySetFrameBuf selama 12 detik, tulis ke Gundam-Switch.log posisi setiap thread
   (dua sampel berjarak 2 detik): nama, %CPU, dan jejak fungsi (f_XXXXXXXX = fungsi guest). */
volatile unsigned gundam_flips;          /* dinaikkan di compat.cpp */
#define GW_DEPTH 28
static struct { char name[32]; unsigned n, cpu; u64 pc[GW_DEPTH]; } gw_snap[MAX_TRACKED];

static void gw_dump(int sample) {
    static u64 ticks0[MAX_TRACKED];
    static Handle handles[MAX_TRACKED];
    unsigned count;
    mutexLock(&tracked_lock);
    count = tracked_count;
    for (unsigned i = 0; i < count; i++) { handles[i] = tracked[i].handle; memcpy(gw_snap[i].name, tracked[i].name, 32); }
    mutexUnlock(&tracked_lock);
    for (unsigned i = 0; i < count; i++) if (!thread_ticks(handles[i], &ticks0[i])) ticks0[i] = 0;
    svcSleepThread(1000000000ull);
    /* ambil semua alamat dulu; selama sebuah thread dihentikan dilarang malloc/printf (kunci bisa dipegangnya) */
    for (unsigned i = 0; i < count; i++) {
        ThreadContext ctx;
        u64 now = 0;
        gw_snap[i].n = 0; gw_snap[i].cpu = 0;
        if (handles[i] == threadGetCurHandle()) continue;
        if (thread_ticks(handles[i], &now) && now >= ticks0[i]) gw_snap[i].cpu = (unsigned)(armTicksToNs(now - ticks0[i]) / 10000000ull);
        if (R_FAILED(svcSetThreadActivity(handles[i], ThreadActivity_Paused))) continue;
        if (R_SUCCEEDED(svcGetThreadContext3(&ctx, handles[i]))) {
            u64 fp = ctx.fp; const u64 sp = ctx.sp;
            gw_snap[i].pc[gw_snap[i].n++] = ctx.pc.x;
            gw_snap[i].pc[gw_snap[i].n++] = ctx.lr;
            while (gw_snap[i].n < GW_DEPTH && !(fp & 15) && fp >= sp && fp - sp < 0x100000) {
                const u64 up = ((u64 *)fp)[0];
                gw_snap[i].pc[gw_snap[i].n++] = ((u64 *)fp)[1];
                if (up <= fp) break;
                fp = up;
            }
        }
        svcSetThreadActivity(handles[i], ThreadActivity_Runnable);
    }
    for (unsigned i = 0; i < count; i++) {
        if (!gw_snap[i].n) continue;
        fprintf(stderr, "[macet] sampel %d | %s | cpu %u%% |", sample, gw_snap[i].name, gw_snap[i].cpu);
        for (unsigned k = 0; k < gw_snap[i].n; k++) {
            const int s = prof_syms_state > 0 ? prof_find(gw_snap[i].pc[k]) : -1;
            if (s >= 0) fprintf(stderr, " %s+0x%llx", prof_syms[s].name, (unsigned long long)(gw_snap[i].pc[k] - prof_slide - prof_syms[s].addr));
            else fprintf(stderr, " 0x%llx", (unsigned long long)gw_snap[i].pc[k]);
        }
        fputc('\n', stderr);
    }
    fsync(fileno(stderr));
}

/* Jejak semua thread sekarang juga (tanpa tidur): dipakai pemantau pool saat kerusakan terdeteksi, supaya terlihat fungsi guest
   yang sedang berjalan (penulis blok yang sudah dibebaskan biasanya masih dekat). Dipanggil dari thread lain, aman dipanggil berulang. */
/* [BOLEH-DIPANGKAS: DIAGNOSTIK] jejak tumpukan untuk [pool-jejak]; hapus bersama pemanggilnya di pool_watch_thread bila bug use-after-free sudah teratasi. */
void gundam_stack_snapshot(const char *tag) {
    static Handle handles[MAX_TRACKED];
    static struct { char name[32]; unsigned n; u64 pc[GW_DEPTH]; } sn[MAX_TRACKED];
    unsigned count;
    mutexLock(&tracked_lock);
    count = tracked_count;
    for (unsigned i = 0; i < count; i++) { handles[i] = tracked[i].handle; memcpy(sn[i].name, tracked[i].name, 32); }
    mutexUnlock(&tracked_lock);
    if (!prof_syms_state) prof_load_symbols();
    for (unsigned i = 0; i < count; i++) {
        ThreadContext ctx; sn[i].n = 0;
        if (handles[i] == threadGetCurHandle()) continue;
        if (R_FAILED(svcSetThreadActivity(handles[i], ThreadActivity_Paused))) continue;
        if (R_SUCCEEDED(svcGetThreadContext3(&ctx, handles[i]))) {
            u64 fp = ctx.fp; const u64 sp = ctx.sp;
            sn[i].pc[sn[i].n++] = ctx.pc.x;
            sn[i].pc[sn[i].n++] = ctx.lr;
            while (sn[i].n < GW_DEPTH && !(fp & 15) && fp >= sp && fp - sp < 0x100000) {
                const u64 up = ((u64 *)fp)[0];
                sn[i].pc[sn[i].n++] = ((u64 *)fp)[1];
                if (up <= fp) break;
                fp = up;
            }
        }
        svcSetThreadActivity(handles[i], ThreadActivity_Runnable);
    }
    for (unsigned i = 0; i < count; i++) {
        if (!sn[i].n) continue;
        fprintf(stderr, "[%s] %s |", tag, sn[i].name);
        for (unsigned k = 0; k < sn[i].n; k++) {
            const int s = prof_syms_state > 0 ? prof_find(sn[i].pc[k]) : -1;
            if (s >= 0) fprintf(stderr, " %s+0x%llx", prof_syms[s].name, (unsigned long long)(sn[i].pc[k] - prof_slide - prof_syms[s].addr));
            else fprintf(stderr, " 0x%llx", (unsigned long long)sn[i].pc[k]);
        }
        fputc('\n', stderr);
    }
    fflush(stderr);
}

static void gw_thread(void *arg) {
    (void)arg;
    unsigned last = 0, quiet = 0, episodes = 0;
    for (;;) {
        svcSleepThread(1000000000ull);
        const unsigned now = gundam_flips;
        if (now != last || !now) { last = now; quiet = 0; continue; }
        if (++quiet != 12 || episodes >= 3) continue;
        episodes++;
        if (!prof_syms_state) prof_load_symbols();
        fprintf(stderr, "[macet] tidak ada frame baru 12 detik (flip ke-%u)\n", now);
        gw_dump(1);
        svcSleepThread(1000000000ull);
        gw_dump(2);
        fprintf(stderr, "[macet] selesai; aplikasi boleh ditutup\n");
        fsync(fileno(stderr));
    }
}

static void gundam_watch_start(void) {
    static Thread t;
    if (R_SUCCEEDED(threadCreate(&t, gw_thread, NULL, NULL, 0x10000, 0x2B, -2))) threadStart(&t);
}
