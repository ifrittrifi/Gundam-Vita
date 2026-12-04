/* HLE tambahan khusus Gundam (PCSE00915), dipakai bersama HLE referensi SenranEV.
   Sebagian besar stub minimal untuk melewati startup; perilaku asli belum diverifikasi. */
#include "recomp_funcs.h"
#include "hle_util.h"
#include <stdio.h>
#include <string.h>

#define OK(name) void hlen_##name(CPU *c) { c->r[0] = 0; }
void hlen_sceKernelGetProcessId(CPU *c) { c->r[0] = 0x10005u; }
OK(sceKernelChangeThreadVfpException)
OK(sceKernelChangeThreadPriority2)
/* overlay FIOS di kernel: belum ada overlay */
OK(sceFiosOverlayAddForProcess02)
OK(sceFiosOverlayRemoveForProcess02)
OK(sceFiosOverlayModifyForProcess02)
OK(sceFiosOverlayThreadSetDisabled02)
OK(sceFiosOverlayGetRecommendedScheduler02)
/* GetList: tulis jumlah overlay = 0 bila pointer keluaran valid */
void hlen_sceFiosOverlayGetList02(CPU *c) { c->r[0] = 0; }
void hlen_sceFiosOverlayGetInfoForProcess02(CPU *c) { c->r[0] = 0x80820000u; }
/* fungsi ARM di SceLibHttp yang tidak diterjemahkan rekompiler */
#include <stdlib.h>
void f_804A2198(CPU *c) { (void)c; fprintf(stderr, "[stub] fn 804A2198 (SceLibHttp) tidak diterjemahkan\n"); abort(); }

/* Modul unit (40msc/50ai) sudah ditautkan statis dan di-start saat boot, jadi muat/lepas cukup mengembalikan UID.
   Batasan: segmen data tidak direset saat modul "dimuat ulang". (path, args, argp, flags, option, status*) */
void hlen_sceKernelLoadStartModule(CPU *c) {
    static uint32_t uid = 0x40010000u;
    uint32_t status = STACK_ARG(c, 1);
    fprintf(stderr, "[modul] muat %s\n", GSTR(c->r[0]));
    if (status) ST32(status, 0);
    c->r[0] = ++uid;
}
void hlen_sceKernelStopUnloadModule(CPU *c) {
    uint32_t status = STACK_ARG(c, 1);
    if (status) ST32(status, 0);
    c->r[0] = 0;
}
