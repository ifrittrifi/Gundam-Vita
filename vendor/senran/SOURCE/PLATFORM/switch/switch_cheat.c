/* switch_cheat.c — dump bahan riset cheat (membuka konten di dalam game). Tombol L3 + R3.
   Hasil di cache/cheat/NN/ (nomor lama tidak ditimpa):
     memori.bin.gz  "SKMEM1\n", lalu rekaman { u32 alamat_guest, u32 panjang, byte[panjang] }; halaman 4 KB yang
                    seluruhnya nol dilewati. Isi: image semua modul (0x80000000..heap) dan blok heap yang terpakai.
     savedata/      salinan folder savedata pada saat yang sama
     info.txt       ringkasan
   Isinya turunan data game: hanya untuk penyimpanan privat. */
#include <switch.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dirent.h>
#include <sys/stat.h>
#include <zlib.h>
#include "recomp_rt.h"
#include "guest_heap.h"

#define BASE "sdmc:/switch/Senran-Switch"
#define PAGE 4096u

typedef struct { uint32_t address, length; } Region;
typedef struct { gzFile file; uint64_t bytes; int failed; } Output;

static int page_is_zero(const uint8_t *p, uint32_t n) { return !p[0] && !memcmp(p, p + 1, n - 1); }

static void put(Output *out, const void *data, uint32_t n) {
    if (!out->failed && gzwrite(out->file, data, n) != (int)n) out->failed = 1;
}

/* satu rentang: gabungkan halaman bukan nol yang berurutan (maksimal 1 MB per rekaman) */
static void write_range(Output *out, uint32_t address, uint32_t length) {
    uint32_t at = 0;
    while (at < length && !out->failed) {
        uint32_t step = length - at < PAGE ? length - at : PAGE;
        if (page_is_zero(MEM + address + at, step)) { at += step; continue; }
        const uint32_t start = at;
        do {
            at += step;
            step = length - at < PAGE ? length - at : PAGE;
        } while (at < length && at - start < (1u << 20) && !page_is_zero(MEM + address + at, step));
        const uint32_t header[2] = { address + start, at - start };
        put(out, header, sizeof header);
        put(out, MEM + header[0], header[1]);
        out->bytes += header[1];
    }
}

/* daftar blok terpakai diambil di bawah kunci heap; penulisan dilakukan sesudah kunci dilepas */
static Region *used_blocks(size_t *count) {
    Region *list = NULL; size_t n = 0, capacity = 0;
    pthread_mutex_lock(&g_heap.lock);
    for (uint32_t b = g_heap.base; b && b + 16 <= g_heap.end; ) {
        const uint32_t word = LD32(b), size = word & ~1u;
        if (size < 16 || size > g_heap.end - b) break;
        if ((word & 1) && size > 16) {
            if (n == capacity) {
                capacity = capacity ? capacity * 2 : 4096;
                Region *grown = realloc(list, capacity * sizeof *list);
                if (!grown) break;
                list = grown;
            }
            list[n].address = b + 16; list[n].length = size - 16; n++;
        }
        b += size;
    }
    pthread_mutex_unlock(&g_heap.lock);
    *count = n;
    return list;
}

static unsigned copy_tree(const char *from, const char *to, int depth) {
    DIR *dir = opendir(from);
    if (!dir) return 0;
    mkdir(to, 0777);
    unsigned copied = 0;
    for (struct dirent *entry; (entry = readdir(dir)); ) {
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, "..")) continue;
        char source[768], target[768];
        snprintf(source, sizeof source, "%s/%s", from, entry->d_name);
        snprintf(target, sizeof target, "%s/%s", to, entry->d_name);
        struct stat info;
        if (stat(source, &info)) continue;
        if (S_ISDIR(info.st_mode)) {
            if (depth < 6) copied += copy_tree(source, target, depth + 1);
            continue;
        }
        FILE *in = fopen(source, "rb"), *out = in ? fopen(target, "wb") : NULL;
        if (out) {
            static char buffer[65536];
            size_t got; int ok = 1;
            while ((got = fread(buffer, 1, sizeof buffer, in)) > 0)
                if (fwrite(buffer, 1, got, out) != got) { ok = 0; break; }
            if (fclose(out)) ok = 0;
            copied += ok;
        }
        if (in) fclose(in);
    }
    closedir(dir);
    return copied;
}

static int copy_file(const char *source, const char *target) {
    FILE *in = fopen(source, "rb"), *out = in ? fopen(target, "wb") : NULL;
    int ok = out != NULL;
    if (out) {
        static char buffer[65536];
        size_t got;
        while ((got = fread(buffer, 1, sizeof buffer, in)) > 0)
            if (fwrite(buffer, 1, got, out) != got) { ok = 0; break; }
        if (ferror(in)) ok = 0;
        if (fclose(out)) ok = 0;
        if (!ok) remove(target);
    }
    if (in) fclose(in);
    return ok;
}

/* Cheat save (config.ini), dijalankan sebelum game membaca save.
   Tata letak: versi di 0x00 (0x00010006 = save baru dari port ini; 0x00010015 = dua save contoh), waktu main
   (float, hitungan 1/60 detik) di 0x04, Zeni (u32) di 0x08; cocok dengan teks info slot pada ketiganya.
   0x5E6AC..0x5EA40: dugaan penanda konten terbuka (bit). Pada save baru semua bit yang menyala juga menyala di
   save contoh. Arti tiap bit belum diketahui. Tidak ditemukan checksum; semua ini belum diuji di perangkat.
   Sebelum diubah, save disalin sekali ke <nama>.sebelum_cheat. */
#define SAVE_SIZE 524288
#include "switch_cheat_profile.h"
#define ZENI_MAX 9999999u
#define FLAGS_BEGIN 0x5E6AC
#define FLAGS_SIZE (0x5EA40 - FLAGS_BEGIN)

static int known_version(uint32_t v) { return v == 0x00010006u || v == 0x00010015u; }

/* baca kepala save dan blok penanda; 0 bila ukuran atau versinya tidak dikenali */
static int read_save(const char *path, uint32_t head[3], uint8_t *flags) {
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    const int ok = !fseek(f, 0, SEEK_END) && ftell(f) == SAVE_SIZE && !fseek(f, 0, SEEK_SET) && fread(head, 4, 3, f) == 3
        && known_version(head[0]) && !fseek(f, FLAGS_BEGIN, SEEK_SET) && fread(flags, 1, FLAGS_SIZE, f) == FLAGS_SIZE;
    fclose(f);
    return ok;
}

/* zeni: isi Zeni. buka: gabungkan (OR) bit penanda dari profil bawaan (switch_cheat_profile.h). Save yang punya bit di
   luar profil tidak diubah (tanda susunannya berbeda). */
void switch_cheat_save(int zeni, int buka) {
    uint32_t head[3];
    uint8_t flags[FLAGS_SIZE];
    for (unsigned slot = 0; slot < 10 && (zeni || buka); slot++) {   /* nomor 10 = system save */
        char path[160], backup[192];
        snprintf(path, sizeof path, BASE "/savedata/savedata%03u.dat", slot);
        struct stat info;
        if (stat(path, &info)) continue;
        if (!read_save(path, head, flags)) {
            fprintf(stderr, "[cheat] slot %u dilewati (bentuk save tidak dikenali)\n", slot);
            continue;
        }
        const int set_zeni = zeni && head[2] < ZENI_MAX;
        unsigned added = 0, outside = 0;
        if (buka) {
            for (unsigned i = 0; i < FLAGS_SIZE; i++) outside += __builtin_popcount(flags[i] & ~PROFILE_FLAGS[i] & 255);
            if (outside) fprintf(stderr, "[cheat] unlock_everything: slot %u tidak diubah, %u bit tidak ada di profil\n", slot, outside);
            else for (unsigned i = 0; i < FLAGS_SIZE; i++) {
                added += __builtin_popcount(PROFILE_FLAGS[i] & ~flags[i] & 255);
                flags[i] |= PROFILE_FLAGS[i];
            }
        }
        if (!set_zeni && !added) continue;
        snprintf(backup, sizeof backup, "%s.sebelum_cheat", path);
        if (stat(backup, &info) && !copy_file(path, backup)) {
            fprintf(stderr, "[cheat] slot %u tidak diubah, cadangan gagal dibuat\n", slot);
            continue;
        }
        FILE *f = fopen(path, "r+b");
        const uint32_t maximum = ZENI_MAX;
        int ok = f != NULL;
        if (ok && set_zeni) ok = !fseek(f, 8, SEEK_SET) && fwrite(&maximum, 4, 1, f) == 1;
        if (ok && added) ok = !fseek(f, FLAGS_BEGIN, SEEK_SET) && fwrite(flags, 1, FLAGS_SIZE, f) == FLAGS_SIZE;
        if (f && fclose(f)) ok = 0;
        fprintf(stderr, "[cheat] slot %u: Zeni %s, %u bit ditambahkan, %s\n", slot,
            set_zeni ? "diisi" : "tetap", added, ok ? "berhasil" : "GAGAL (pulihkan dari cadangan)");
    }
}

/* dipanggil dari thread renderer: layar berhenti sampai selesai */
void switch_cheat_dump(unsigned frame_no) {
    mkdir(BASE "/cache/cheat", 0777);
    char folder[128], path[192];
    int number = 1;
    for (; number <= 99; number++) {
        snprintf(folder, sizeof folder, BASE "/cache/cheat/%02d", number);
        if (!mkdir(folder, 0777)) break;
    }
    if (number > 99) { fprintf(stderr, "[cheat] cache/cheat penuh (99), hapus dump lama\n"); return; }
    fprintf(stderr, "[cheat] dump %02d dimulai pada frame %u, tunggu sampai selesai\n", number, frame_no);
    const u64 began = armGetSystemTick();

    snprintf(path, sizeof path, "%s/savedata", folder);
    const unsigned saves = copy_tree(BASE "/savedata", path, 0);

    snprintf(path, sizeof path, "%s/memori.bin.gz", folder);
    Output out = { gzopen(path, "wb1"), 0, 0 };
    size_t blocks = 0;
    if (out.file) {
        put(&out, "SKMEM1\n", 7);
        write_range(&out, GUEST_WINDOW_BASE, GUEST_HEAP_BASE - GUEST_WINDOW_BASE);
        Region *list = used_blocks(&blocks);
        for (size_t i = 0; i < blocks; i++) write_range(&out, list[i].address, list[i].length);
        free(list);
        if (gzclose(out.file) != Z_OK) out.failed = 1;
    } else out.failed = 1;

    const unsigned seconds = (unsigned)(armTicksToNs(armGetSystemTick() - began) / 1000000000ull);
    char summary[256];
    snprintf(summary, sizeof summary, "dump %02d, frame %u: %s, memori %llu MB sebelum kompresi, %zu blok heap, %u file savedata, %u detik\n",
        number, frame_no, out.failed ? "GAGAL (cek ruang kartu SD)" : "selesai",
        (unsigned long long)(out.bytes >> 20), blocks, saves, seconds);
    fprintf(stderr, "[cheat] %s", summary);
    snprintf(path, sizeof path, "%s/info.txt", folder);
    FILE *info = fopen(path, "w");
    if (info) { fputs(summary, info); fclose(info); }
}
