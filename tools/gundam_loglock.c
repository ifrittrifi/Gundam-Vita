/* Semua penulisan ke Gundam-Switch.log (fd 1 dan 2) lewat satu kunci. Tanpa ini thread yang menulis bersamaan saling
   menimpa posisi file: baris log hilang dan celahnya berisi sisa data lama di kartu SD.
   Disambungkan dengan -Wl,--wrap=_write_r. */
#include <switch.h>
#include <sys/reent.h>
#include <sys/types.h>

ssize_t __real__write_r(struct _reent *r, int fd, const void *buf, size_t n);

ssize_t __wrap__write_r(struct _reent *r, int fd, const void *buf, size_t n) {
    static Mutex lock;
    if (fd != 1 && fd != 2) return __real__write_r(r, fd, buf, n);
    /* menunggu paling lama ~100 ms: pencatat crash tidak boleh macet bila kuncinya tertinggal terpegang */
    int held = 0;
    for (int i = 0; i < 100 && !(held = mutexTryLock(&lock)); i++) svcSleepThread(1000000ull);
    const ssize_t w = __real__write_r(r, fd, buf, n);
    if (held) mutexUnlock(&lock);
    return w;
}
