
/* ---- dump memori game untuk riset cheat (config dump_memori=true; L3 + R3 saat bermain).
   Ditulis ke sdmc:/switch/Gundam-Switch/cache/dump_memori/NN/memori.bin.gz, dibaca dengan tools/memdiff.py.
   Format: "GMEM1\n" lalu rekaman { u32 alamat, u32 panjang, data }; blok 64 KB yang seluruhnya nol dilewati.
   Rentang: 0x81000000-0x84000000 (eboot + modul + data/bss), 0x8F000000-0x8F100000 (variabel HLE), 0x90000000-0xB0000000 (heap). */
#include <zlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
extern uint8_t *MEM;
int switch_dump_combo(void) { return (hle_input_state.buttons & 0x0006) == 0x0006; }

static void gm_range(gzFile f, uint32_t base, uint32_t size, uint64_t *bytes, int *failed) {
    enum { CHUNK = 0x10000 };
    for (uint32_t o = 0; o < size && !*failed; o += CHUNK) {
        const uint32_t len = size - o < CHUNK ? size - o : CHUNK;
        const uint64_t *w = (const uint64_t *)(MEM + base + o);
        uint32_t i = 0;
        while (i < len / 8 && !w[i]) i++;
        if (i == len / 8) continue;                       /* seluruhnya nol */
        const uint32_t head[2] = { base + o, len };
        if (gzwrite(f, head, 8) != 8 || gzwrite(f, MEM + base + o, len) != (int)len) *failed = 1;
        *bytes += len;
    }
}

void switch_memdump(unsigned frame_no) {
    mkdir("sdmc:/switch/Gundam-Switch/cache", 0777);
    mkdir("sdmc:/switch/Gundam-Switch/cache/dump_memori", 0777);
    char folder[160], path[192]; int number = 1;
    for (; number <= 99; number++) {
        snprintf(folder, sizeof folder, "sdmc:/switch/Gundam-Switch/cache/dump_memori/%02d", number);
        if (!mkdir(folder, 0777)) break;
    }
    if (number > 99) { fprintf(stderr, "[dump] cache/dump_memori penuh (99), hapus dump lama\n"); return; }
    fprintf(stderr, "[dump] %02d dimulai pada frame %u, tunggu sampai selesai\n", number, frame_no);
    snprintf(path, sizeof path, "%s/memori.bin.gz", folder);
    gzFile f = gzopen(path, "wb1"); uint64_t bytes = 0; int failed = f == NULL;
    if (f) {
        gzwrite(f, "GMEM1\n", 6);
        gm_range(f, 0x81000000u, 0x03000000u, &bytes, &failed);
        gm_range(f, 0x8F000000u, 0x00100000u, &bytes, &failed);
        gm_range(f, 0x90000000u, 0x20000000u, &bytes, &failed);
        if (gzclose(f) != Z_OK) failed = 1;
    }
    fprintf(stderr, "[dump] %02d frame %u: %s, %llu KB bukan-nol\n", number, frame_no, failed ? "GAGAL (cek ruang kartu SD)" : "selesai", (unsigned long long)(bytes >> 10));
}
