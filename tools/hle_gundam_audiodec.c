/* HLE SceAudiodec (hanya ATRAC9, lewat libatrac9). SenranEV tidak memakainya.
   Layout SceAudiodecCtrl/InfoAt9 dari vita-headers psp2/audiodec.h. Satu panggilan Decode = satu frame
   (pola Vita3K): setelah frame terakhir superframe, sisa isian superframe ikut dihitung terpakai. */
#include "recomp_funcs.h"
#include "hle_util.h"
#include <stdio.h>
#include "libatrac9.h"

#define RET(v) do { c->r[0] = (uint32_t)(v); return; } while (0)
#define ERR_FAIL 0x807F0000u
#define TYPE_AT9 0x1003u
#define MAX_DEC 64
static struct { void *h; int channels, frame_samples, superframe, frames, index, left; } dec[MAX_DEC];

void hlen_sceAudiodecInitLibrary(CPU *c) { RET(0); }
void hlen_sceAudiodecTermLibrary(CPU *c) { RET(0); }

void hlen_sceAudiodecCreateDecoder(CPU *c) {      /* (SceAudiodecCtrl*, codecType) */
    const uint32_t ctrl = c->r[0], type = c->r[1];
    if (type != TYPE_AT9) { fprintf(stderr, "[audiodec] codec 0x%x belum didukung\n", type); RET(ERR_FAIL); }
    const uint32_t info = LD32(ctrl + 0x24);
    void *h = Atrac9GetHandle();
    Atrac9CodecInfo ci;
    if (!h || Atrac9InitDecoder(h, MEM + info + 4) || Atrac9GetCodecInfo(h, &ci)) {
        fprintf(stderr, "[audiodec] config ATRAC9 %02x%02x%02x%02x ditolak\n", MEM[info + 4], MEM[info + 5], MEM[info + 6], MEM[info + 7]);
        if (h) Atrac9ReleaseHandle(h);
        RET(ERR_FAIL);
    }
    for (int i = 0; i < MAX_DEC; i++) {
        if (!__sync_bool_compare_and_swap(&dec[i].h, NULL, h)) continue;
        dec[i].channels = ci.channels; dec[i].frame_samples = ci.frameSamples; dec[i].superframe = ci.superframeSize;
        dec[i].frames = ci.framesInSuperframe; dec[i].index = 0; dec[i].left = ci.superframeSize;
        ST32(info + 0x08, ci.channels);
        ST32(info + 0x0C, (uint32_t)((uint64_t)ci.superframeSize * 8u * ci.samplingRate / (ci.frameSamples * ci.framesInSuperframe)));
        ST32(info + 0x10, ci.samplingRate); ST32(info + 0x14, ci.superframeSize); ST32(info + 0x18, ci.framesInSuperframe);
        ST32(ctrl + 0x04, i + 1);
        ST32(ctrl + 0x10, ci.superframeSize);                          /* maxEsSize */
        ST32(ctrl + 0x1C, ci.frameSamples * ci.channels * 2);          /* maxPcmSize */
        RET(0);
    }
    Atrac9ReleaseHandle(h); RET(ERR_FAIL);
}

void hlen_sceAudiodecDecode(CPU *c) {
    const uint32_t ctrl = c->r[0], i = LD32(ctrl + 0x04) - 1;
    if (i >= MAX_DEC || !dec[i].h) RET(ERR_FAIL);
    const uint32_t es = LD32(ctrl + 0x08), pcm = LD32(ctrl + 0x14);
    int used = 0;
    if (Atrac9Decode(dec[i].h, MEM + es, (short *)(MEM + pcm), &used)) {
        dec[i].index = 0; dec[i].left = dec[i].superframe; RET(ERR_FAIL);
    }
    dec[i].left -= used;
    if (++dec[i].index == dec[i].frames) { used += dec[i].left; dec[i].index = 0; dec[i].left = dec[i].superframe; }
    ST32(ctrl + 0x0C, used);                                            /* inputEsSize */
    ST32(ctrl + 0x18, dec[i].frame_samples * dec[i].channels * 2);      /* outputPcmSize */
    RET(0);
}

void hlen_sceAudiodecDeleteDecoder(CPU *c) {
    const uint32_t i = LD32(c->r[0] + 0x04) - 1;
    if (i >= MAX_DEC || !dec[i].h) RET(ERR_FAIL);
    Atrac9ReleaseHandle(dec[i].h); dec[i].h = NULL; RET(0);
}
