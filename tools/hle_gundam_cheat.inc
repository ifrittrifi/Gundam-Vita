
/* ---- cheat buka-kunci di memori: dipasang pada isi data0000.bin SESUDAH dibaca ke memori game; berkas di SD tidak disentuh.
   Baru masuk ke SD bila pemain menyimpan game (kondisi memori itulah yang ditulis).
   Peta save (docs/PCSE00915_save_map.txt): unit = 0x25C + id*0x4C (+0 status: 2 = tersedia), 256 slot;
   misi = 0x4E5C + id*0x45 (+0 status: 5 = terbuka, 7 = clear), 256 slot. */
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
        /* hanya membuka: misi berstatus 0..4 (terkunci/baru) dijadikan 5 (terbuka). Misi yang sudah clear dan nilai khusus tidak disentuh,
           bintang tidak disentuh. Cara lama (semua misi 7 + bintang) membuat game crash di awal stage (log c26dd7ae). */
        for (uint32_t id = 1; id < 256; id++) {
            if (id == 55) continue;
            uint64_t b = 0x4E5Cu + 0x45u * id;
            if (b >= off && b < off + n && buf[b - off] <= 4) buf[b - off] = 5;
        }
    if (!logged) { logged = 1; fprintf(stderr, "[cheat] data0000.bin: unlock_all_gundam=%d unlock_all_stage=%d dipasang di memori (berkas SD tidak diubah)\n", unit, stage); }
}
