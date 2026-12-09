
/* ---- cheat buka-kunci di memori: dipasang pada isi data0000.bin SESUDAH dibaca ke memori game; berkas di SD tidak disentuh.
   Baru masuk ke SD bila pemain menyimpan game (kondisi memori itulah yang ditulis).
   Peta save (docs/PCSE00915_save_map.txt): unit = 0x25C + id*0x4C (+0 status: 2 = tersedia), 256 slot;
   misi = 0x4E5C + id*0x45 (+0 status: 7 = clear; +2..+4 bintang: 2 = sudah didapat), 256 slot. */
extern int switch_config(const char *key);
static void gc_set(uint8_t *buf, uint64_t off, size_t n, uint64_t pos, uint8_t v) {
    if (pos >= off && pos < off + n) buf[pos - off] = v;
}
void gundam_cheat_apply(uint8_t *buf, uint64_t off, size_t n) {
    static int logged;
    int unit = switch_config("unlock_all_gundam"), stage = switch_config("unlock_all_stage");
    if (!unit && !stage) return;
    if (unit)
        /* hanya id 0..107: id tertinggi yang terisi di save Vita yang lengkap; slot di atasnya tidak punya data master */
        for (uint32_t id = 0; id <= 107; id++) gc_set(buf, off, n, 0x25Cu + 0x4Cu * id, 2);
    if (stage)
        for (uint32_t id = 1; id < 256; id++) {   /* meniru save Vita lengkap: slot 0 tetap 0, slot 55 tetap 15 (nilai khusus) */
            if (id == 55) continue;
            uint64_t b = 0x4E5Cu + 0x45u * id;
            gc_set(buf, off, n, b, 7);
            for (uint32_t s = 2; s <= 4; s++) gc_set(buf, off, n, b + s, 2);
        }
    if (!logged) { logged = 1; fprintf(stderr, "[cheat] data0000.bin: unlock_all_gundam=%d unlock_all_stage=%d dipasang di memori (berkas SD tidak diubah)\n", unit, stage); }
}
