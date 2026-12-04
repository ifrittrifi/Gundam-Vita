/* HLE tambahan untuk Gundam: SceRtcUser, sceClib*, dan SceIofilemgr yang belum ada di referensi SenranEV.
   Signature dari vita-headers. */
#include "recomp_funcs.h"
#include "hle_util.h"
#include "guest_io.h"
#include <ctype.h>
#include <dirent.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define RET(v) do { c->r[0] = (uint32_t)(v); return; } while (0)
#define RTC_UNIX_EPOCH  62135596800000000ull
#define RTC_ERR_POINTER 0x80251001u
#define RTC_ERR_VALUE   0x80251002u
static uint32_t io_err(int e) { return 0x80010000u | (uint32_t)e; }
static uint64_t ld64(uint32_t a) { return (uint64_t)LD32(a) | (uint64_t)LD32(a + 4) << 32; }
static void st64(uint32_t a, uint64_t v) { ST32(a, (uint32_t)v); ST32(a + 4, (uint32_t)(v >> 32)); }

/* ------------------------------------------------------------- SceRtcUser */
static void put_datetime(uint32_t p, const struct tm *m, uint32_t us) {
    ST16(p, m->tm_year + 1900); ST16(p + 2, m->tm_mon + 1); ST16(p + 4, m->tm_mday);
    ST16(p + 6, m->tm_hour); ST16(p + 8, m->tm_min); ST16(p + 10, m->tm_sec); ST32(p + 12, us);
}
/* hari sejak 1970-01-01 (newlib Switch tidak punya timegm) */
static int64_t days_from_civil(int64_t y, int m, int d) {
    y -= m <= 2;
    int64_t era = (y >= 0 ? y : y - 399) / 400, yoe = y - era * 400;
    int64_t doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    return era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
}
static int64_t datetime_seconds(uint32_t p) {
    return days_from_civil(LD16(p), LD16(p + 2), LD16(p + 4)) * 86400 + LD16(p + 6) * 3600 + LD16(p + 8) * 60 + LD16(p + 10);
}
void hlen_sceRtcGetCurrentClock(CPU *c) {      /* (SceDateTime*, zona dalam menit) */
    if (!c->r[0]) RET(RTC_ERR_POINTER);
    struct timespec t; clock_gettime(CLOCK_REALTIME, &t);
    time_t s = t.tv_sec + (time_t)(int32_t)c->r[1] * 60; struct tm m;
    if (!gmtime_r(&s, &m)) RET(RTC_ERR_VALUE);
    put_datetime(c->r[0], &m, (uint32_t)(t.tv_nsec / 1000)); RET(0);
}
void hlen_sceRtcSetTime64_t(CPU *c) {          /* (SceDateTime*, u64 detik di r2:r3) */
    if (!c->r[0]) RET(RTC_ERR_POINTER);
    time_t s = (time_t)((uint64_t)c->r[2] | (uint64_t)c->r[3] << 32); struct tm m;
    if (!gmtime_r(&s, &m)) RET(RTC_ERR_VALUE);
    put_datetime(c->r[0], &m, 0); RET(0);
}
void hlen_sceRtcGetTime64_t(CPU *c) {          /* (const SceDateTime*, u64*) */
    if (!c->r[0] || !c->r[1]) RET(RTC_ERR_POINTER);
    int64_t s = datetime_seconds(c->r[0]);
    st64(c->r[1], s < 0 ? 0 : (uint64_t)s); RET(0);
}
void hlen_sceRtcTickAddSeconds(CPU *c) {       /* (tick*, const tick*, s64 detik di r2:r3) */
    if (!c->r[0] || !c->r[1]) RET(RTC_ERR_POINTER);
    uint64_t add = (uint64_t)c->r[2] | (uint64_t)c->r[3] << 32;
    st64(c->r[0], ld64(c->r[1]) + add * 1000000u); RET(0);
}
void hlen_sceRtcParseRFC3339(CPU *c);
void hlen_sceRtcParseDateTime(CPU *c) { hlen_sceRtcParseRFC3339(c); }   /* hanya format RFC 3339 */
void hlen_sceRtcFormatRFC3339LocalTime(CPU *c) {   /* (char*, const tick UTC*) */
    if (!c->r[0] || !c->r[1]) RET(RTC_ERR_POINTER);
    int64_t us = (int64_t)(ld64(c->r[1]) - RTC_UNIX_EPOCH);
    time_t s = (time_t)(us / 1000000); struct tm m;
    if (us < 0 || !localtime_r(&s, &m)) RET(RTC_ERR_VALUE);
    int64_t local = days_from_civil(m.tm_year + 1900, m.tm_mon + 1, m.tm_mday) * 86400 + m.tm_hour * 3600 + m.tm_min * 60 + m.tm_sec;
    int off = (int)((local - (int64_t)s) / 60);
    snprintf((char *)MEM + c->r[0], 32, "%04d-%02d-%02dT%02d:%02d:%02d.%02d%c%02d:%02d",
             m.tm_year + 1900, m.tm_mon + 1, m.tm_mday, m.tm_hour, m.tm_min, m.tm_sec, (int)(us % 1000000 / 10000),
             off < 0 ? '-' : '+', abs(off) / 60, abs(off) % 60);
    RET(0);
}

/* ------------------------------------------------------------- sceClib* */
void hlen_sceClibTolower(CPU *c) { c->r[0] = (uint32_t)tolower((unsigned char)c->r[0]); }
void hlen_sceClibStrncmp(CPU *c) { int r = c->r[2] ? strncmp(GSTR(c->r[0]), GSTR(c->r[1]), c->r[2]) : 0; RET(r); }
void hlen_sceClibStrrchr(CPU *c) {
    const char *s = GSTR(c->r[0]), *p = strrchr(s, (int)(unsigned char)c->r[1]);
    RET(p ? c->r[0] + (uint32_t)(p - s) : 0);
}
void hlen_sceClibStrncat(CPU *c) { strncat((char *)MEM + c->r[0], GSTR(c->r[1]), c->r[2]); }   /* r0 = dst tetap */
void hlen_sceClibStrlcpy(CPU *c) {             /* (dst, src, ukuran) → strlen(src) */
    const char *s = GSTR(c->r[1]); size_t n = strlen(s), cap = c->r[2];
    if (cap) { size_t k = n < cap ? n : cap - 1; memmove(MEM + c->r[0], s, k); MEM[c->r[0] + k] = 0; }
    RET(n);
}
void hlen_sceClibStrlcat(CPU *c) {
    const char *s = GSTR(c->r[1]); size_t n = strlen(s), cap = c->r[2], d = strnlen(GSTR(c->r[0]), cap);
    if (d < cap) { size_t room = cap - d - 1, k = n < room ? n : room; memmove(MEM + c->r[0] + d, s, k); MEM[c->r[0] + d + k] = 0; }
    RET(d + n);
}

/* ------------------------------------------------------------- SceIofilemgr */
#define MAX_DIR 64
static struct { DIR *d; char path[1024]; } dirs[MAX_DIR];
#define DIR_BASE 0x20100u
/* SceIoStat 0x58 byte: mode @0, size @8 */
static void put_stat(uint32_t p, const struct stat *st) {
    memset(MEM + p, 0, 0x58);
    ST32(p, (S_ISDIR(st->st_mode) ? 0x1000u : 0x2000u) | 0x01FFu);
    st64(p + 8, (uint64_t)st->st_size);
}
void hlen_sceIoDopen(CPU *c) {
    char p[1024]; hle_map_path(GSTR(c->r[0]), p, sizeof p);
    DIR *d = opendir(p);
    if (!d) RET(io_err(errno));
    for (uint32_t i = 0; i < MAX_DIR; i++) if (__sync_bool_compare_and_swap(&dirs[i].d, NULL, d)) {
        snprintf(dirs[i].path, sizeof dirs[i].path, "%s", p); RET(DIR_BASE + i);
    }
    closedir(d); RET(io_err(EMFILE));
}
void hlen_sceIoDread(CPU *c) {                 /* (fd, SceIoDirent 0x160: stat @0, nama[256] @0x58) → 1 ada, 0 habis */
    uint32_t i = c->r[0] - DIR_BASE, p = c->r[1];
    if (i >= MAX_DIR || !dirs[i].d) RET(io_err(EBADF));
    struct dirent *e;
    do e = readdir(dirs[i].d); while (e && (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")));
    if (!e) RET(0);
    char full[1300]; struct stat st;
    snprintf(full, sizeof full, "%s/%s", dirs[i].path, e->d_name);
    if (stat(full, &st)) RET(io_err(errno));
    memset(MEM + p, 0, 0x160);
    put_stat(p, &st);
    snprintf((char *)MEM + p + 0x58, 256, "%s", e->d_name);
    RET(1);
}
void hlen_sceIoDclose(CPU *c) {
    uint32_t i = c->r[0] - DIR_BASE;
    if (i >= MAX_DIR || !dirs[i].d) RET(io_err(EBADF));
    closedir(dirs[i].d); dirs[i].d = NULL; RET(0);
}
void hlen_sceIoRename(CPU *c) {
    char a[1024], b[1024];
    hle_map_path(GSTR(c->r[0]), a, sizeof a); hle_map_path(GSTR(c->r[1]), b, sizeof b);
    RET(rename(a, b) ? io_err(errno) : 0);
}
void hlen_sceIoPwrite(CPU *c) {                /* (fd, buf, size, SceOff di [sp]) */
    int fd = hle_host_fd(c->r[0]); if (fd < 0) RET(io_err(EBADF));
    uint64_t off = (uint64_t)STACK_ARG(c, 0) | (uint64_t)STACK_ARG(c, 1) << 32;
    off_t old = lseek(fd, 0, SEEK_CUR);
    if (old < 0 || lseek(fd, (off_t)off, SEEK_SET) < 0) RET(io_err(errno));
    ssize_t n = guest_write(fd, MEM + c->r[1], c->r[2]); int e = errno;
    lseek(fd, old, SEEK_SET);
    RET(n < 0 ? io_err(e) : (uint32_t)n);
}
void hlen_sceIoSync(CPU *c) { RET(0); }
void hlen_sceIoSyncByFd(CPU *c) { int fd = hle_host_fd(c->r[0]); if (fd < 0) RET(io_err(EBADF)); fsync(fd); RET(0); }
void hlen_sceIoGetstatByFd(CPU *c) {
    int fd = hle_host_fd(c->r[0]); struct stat st;
    if (fd < 0) RET(io_err(EBADF));
    if (fstat(fd, &st)) RET(io_err(errno));
    put_stat(c->r[1], &st); RET(0);
}
void hlen_sceIoChstat(CPU *c) { RET(0); }      /* waktu/izin berkas tidak diubah */

/* ------------------------------------------------------------- lain-lain */
void hlen_sceKernelGetSystemSwVersion(CPU *c) {   /* {size, char[0x1C], u32 versi, u32} */
    uint32_t p = c->r[0];
    snprintf((char *)MEM + p + 4, 0x1C, "3.60");
    ST32(p + 0x20, 0x03600000u); RET(0);
}

/* ------------------------------------------------------------- thread/proses */
/* Eboot tidak mengimpor sceKernelNotifyCallback dkk., jadi callback cukup diberi UID dan tidak pernah dipanggil. */
void hlen_sceKernelCreateCallback(CPU *c) { static uint32_t n; RET(0x40F00001u + __atomic_fetch_add(&n, 2, __ATOMIC_RELAXED)); }
void hlen_sceKernelCheckWaitableStatus(CPU *c) { RET(0); }
void hlen_sceKernelRegisterThreadEventHandler(CPU *c) { static uint32_t n; RET(0x40E00001u + __atomic_fetch_add(&n, 2, __ATOMIC_RELAXED)); }
void hlen_sceKernelUnregisterThreadEventHandler(CPU *c) { RET(0); }
void hlen_sceKernelGetThreadCpuAffinityMask2(CPU *c) { RET(0x70000); }   /* semua inti pengguna */
void hlen_ksceKernelGetSystemTimeLow(CPU *c) {
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    RET((uint32_t)((uint64_t)t.tv_sec * 1000000u + (uint64_t)t.tv_nsec / 1000u));
}
void hlen_sceKernelIsCalledFromSysModule(CPU *c) { RET(0); }
void hlen_sceKernelCallModuleExit(CPU *c) { RET(0); }
void hlen_ksceRegMgrSystemParamGetInt(CPU *c) { if (c->r[1]) ST32(c->r[1], 0); RET(0); }
void hlen_sceKernelExitProcess(CPU *c) {
    fprintf(stderr, "[guest] sceKernelExitProcess(%d)\n", (int)c->r[0]);
    fsync(fileno(stderr));
    _Exit((int)c->r[0]);
}
void hlen_sceDbgAssertionHandler(CPU *c) {     /* (berkas, baris, berhenti, komponen, pesan, ...) */
    fprintf(stderr, "[assert] %s:%d %s\n", c->r[0] ? GSTR(c->r[0]) : "?", (int)c->r[1], c->r[3] ? GSTR(c->r[3]) : "");
    if (c->r[2]) abort();
    RET(0);
}
/* belum ditiru: kembalikan galat (bukan crash) dan catat */
static void unsupported(CPU *c, const char *name, uint32_t err) { fprintf(stderr, "[stub] %s belum ditiru\n", name); c->r[0] = err; }
void hlen_sceIoDevctl(CPU *c) { unsupported(c, "sceIoDevctl", io_err(EINVAL)); }
void hlen_sceIoIoctl(CPU *c) { unsupported(c, "sceIoIoctl", io_err(EINVAL)); }
void hlen_sceKernelFindMemBlockByAddr(CPU *c) { unsupported(c, "sceKernelFindMemBlockByAddr", 0x80020006u); }
