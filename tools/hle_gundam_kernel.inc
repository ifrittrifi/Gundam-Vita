
/* ---- tambahan Gundam: disisipkan ke hle_kernel.c oleh tools/port_runtime.py */
void hlen_sceKernelPollSema(CPU *c) {     /* (semaid, need) */
    KObj *o = kget(c->r[0], K_SEMA); if (!o) { c->r[0] = ERR_UNKNOWN_UID; return; }
    const int need = (int)c->r[1]; uint32_t r = 0;
    pthread_mutex_lock(&o->m);
    if (o->count >= need) o->count -= need; else r = 0x80028102u;   /* SEMA_ZERO */
    pthread_mutex_unlock(&o->m);
    c->r[0] = r;
}
/* Close hanya melepas handle; objeknya dibiarkan sampai Delete. */
void hlen_sceKernelCloseSema(CPU *c) { c->r[0] = kget(c->r[0], K_SEMA) ? 0 : ERR_UNKNOWN_UID; }
void hlen_sceKernelCloseMutex(CPU *c) { c->r[0] = kget(c->r[0], K_MUTEX) ? 0 : ERR_UNKNOWN_UID; }
/* penunggu tidak dibatalkan dengan galat; hitungan diset dan semua dibangunkan untuk memeriksa ulang */
void hlen_sceKernelCancelSema(CPU *c) {   /* (semaid, setCount, int *numWait) */
    KObj *o = kget(c->r[0], K_SEMA); if (!o) { c->r[0] = ERR_UNKNOWN_UID; return; }
    pthread_mutex_lock(&o->m);
    o->count = (int)c->r[1] >= 0 ? (int)c->r[1] : o->sem_init;
    pthread_cond_broadcast(&o->cv);
    pthread_mutex_unlock(&o->m);
    if (c->r[2]) ST32(c->r[2], 0);
    c->r[0] = 0;
}
