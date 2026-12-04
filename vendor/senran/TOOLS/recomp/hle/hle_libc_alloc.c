/* hle_libc_alloc.c — pembungkus alokator di dalam libc.suprx (override rekompilasi).
   Pembungkus asli memanggil tabel pointer di 0x8036D658.. yang diisi module_start libc; module_start itu dilewati,
   sehingga pointernya NULL (di perangkat: call_indirect target 0 dengan lr=0x8032A9F3, r0=1 r1=0x30 = calloc).
   Diarahkan ke heap guest yang sama dengan malloc/free milik game. */
#include "recomp_funcs.h"
#include "hle_util.h"
#include "guest_heap.h"
#include <string.h>

void f_8032A9C4(CPU *c) { c->r[0] = gheap_malloc(&g_heap, c->r[0]); }      /* malloc */
void f_8032A9D4(CPU *c) { if (c->r[0]) gheap_free(&g_heap, c->r[0]); }     /* free */
void f_8032A9E4(CPU *c) {                                                  /* calloc(n, size) */
    const uint64_t total = (uint64_t)c->r[0] * c->r[1];
    const uint32_t p = total > 0xFFFFFFFFu ? 0 : gheap_malloc(&g_heap, (uint32_t)total);
    if (p) memset(MEM + p, 0, (size_t)total);
    c->r[0] = p;
}
void f_8032A9F4(CPU *c) {                                                  /* realloc(p, size) */
    const uint32_t old = c->r[0], size = c->r[1];
    if (!old) { c->r[0] = gheap_malloc(&g_heap, size); return; }
    if (!size) { gheap_free(&g_heap, old); c->r[0] = 0; return; }
    const uint32_t p = gheap_malloc(&g_heap, size);
    if (p) {
        const uint32_t have = gheap_usable(&g_heap, old);
        memcpy(MEM + p, MEM + old, have < size ? have : size);
        gheap_free(&g_heap, old);
    }
    c->r[0] = p;
}
void f_8032AA04(CPU *c) { c->r[0] = gheap_memalign(&g_heap, c->r[0], c->r[1]); }   /* memalign(align, size) */

/* sceClibMspace* (dipakai librudp dan adhoc_matching): heap terpisah di dalam blok yang diberikan pemanggil.
   Handle = alamat blok. */
#define MAX_MSPACE 16
static struct { uint32_t base; GHeap heap; } mspaces[MAX_MSPACE];
static pthread_mutex_t mspace_lock = PTHREAD_MUTEX_INITIALIZER;
static GHeap *mspace_find(uint32_t handle) {
    for (int i = 0; handle && i < MAX_MSPACE; i++) if (mspaces[i].base == handle) return &mspaces[i].heap;
    return NULL;
}
void hlen_sceClibMspaceCreate(CPU *c) {        /* (memblock, size) */
    const uint32_t base = c->r[0], size = c->r[1];
    c->r[0] = 0;
    if (!base || size < 256) return;
    pthread_mutex_lock(&mspace_lock);
    int slot = -1;
    for (int i = 0; i < MAX_MSPACE; i++) {
        if (mspaces[i].base == base) { slot = i; break; }
        if (slot < 0 && !mspaces[i].base) slot = i;
    }
    if (slot >= 0) { gheap_init(&mspaces[slot].heap, base, size); mspaces[slot].base = base; c->r[0] = base; }
    pthread_mutex_unlock(&mspace_lock);
}
void hlen_sceClibMspaceDestroy(CPU *c) {
    pthread_mutex_lock(&mspace_lock);
    for (int i = 0; i < MAX_MSPACE; i++) if (c->r[0] && mspaces[i].base == c->r[0]) mspaces[i].base = 0;
    pthread_mutex_unlock(&mspace_lock);
}
void hlen_sceClibMspaceMalloc(CPU *c) { GHeap *h = mspace_find(c->r[0]); c->r[0] = h ? gheap_malloc(h, c->r[1]) : 0; }
void hlen_sceClibMspaceFree(CPU *c) { GHeap *h = mspace_find(c->r[0]); if (h && c->r[1]) gheap_free(h, c->r[1]); }
