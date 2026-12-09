
/* ---- cheat buka-kunci di memori: dipasang pada isi data0000.bin SESUDAH dibaca ke memori game; berkas di SD tidak disentuh.
   Baru masuk ke SD bila pemain menyimpan game (kondisi memori itulah yang ditulis). Letak data disimpulkan dari dua save
   (Vita3K lanjut vs Switch baru): 255 record stage per 0x45 byte mulai 0x4EA1 (byte flag: 05 awal, 07 = terbuka+selesai)
   dan flag bab di 0x0..0x172. */
extern int switch_config(const char *key);
static void gc_or(uint8_t *buf, uint64_t off, size_t n, uint64_t pos, uint8_t v) {
    if (pos >= off && pos < off + n) buf[pos - off] |= v;
}
void gundam_cheat_apply(uint8_t *buf, uint64_t off, size_t n) {
    static int logged;
    int stage = switch_config("unlock_stage"), bab = switch_config("unlock_bab");
    if (!stage && !bab) return;
    if (stage)
        for (uint32_t k = 0; k < 255; k++) gc_or(buf, off, n, 0x4EA1u + 0x45u * k, 0x07);
    if (bab) {
        static const uint16_t run[3][2] = { { 0x000, 0x00C }, { 0x104, 0x10F }, { 0x168, 0x172 } };
        for (int r = 0; r < 3; r++)
            for (uint32_t p = run[r][0]; p <= run[r][1]; p++) gc_or(buf, off, n, p, 0x01);
    }
    if (!logged) { logged = 1; fprintf(stderr, "[cheat] data0000.bin: unlock_stage=%d unlock_bab=%d dipasang di memori (berkas SD tidak diubah)\n", stage, bab); }
}
