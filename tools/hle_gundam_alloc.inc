
/* ---- tambahan Gundam: disisipkan ke hle_libc_alloc.c oleh tools/port_runtime.py */
void hlen_sceClibMspaceRealloc(CPU *c) {   /* (mspace, ptr, size) */
    GHeap *h = mspace_find(c->r[0]); const uint32_t p = c->r[1], n = c->r[2];
    c->r[0] = 0;
    if (!h) return;
    if (!p) { c->r[0] = gheap_malloc(h, n); return; }
    if (!n) { gheap_free(h, p); return; }
    const uint32_t old = gheap_usable(h, p), q = gheap_malloc(h, n);
    if (q) { memcpy(MEM + q, MEM + p, old < n ? old : n); gheap_free(h, p); }
    c->r[0] = q;
}
