# Mobile Suit Gundam: Extreme VS-Force — Vita to Switch

Proyek reverse engineering dan native-porting untuk mempelajari kemungkinan membawa **Mobile Suit Gundam: Extreme VS-Force (PCSE00915)** dari PS Vita ke Nintendo Switch Homebrew.

> Status saat ini: **Audit struktur dump selesai; analisis executable dan format data belum dimulai.** Belum ada port yang dapat dijalankan dan belum ada klaim kompatibilitas gameplay.

## Lingkungan kerja

- Sumber: dump PS Vita milik pengguna, Title ID `PCSE00915`
- Lokasi kerja Android/Termux: `/storage/emulated/0/AGUNDAM/PCSE00915`
- Target: Nintendo Switch Homebrew (`.nro`)
- Metode: rekompilasi statis + HLE, renderer Vulkan MesaBO2 (lihat [ARCHITECTURE.md](docs/ARCHITECTURE.md)); executable Vita tidak dijalankan langsung di Switch.

## Temuan awal

Berdasarkan [inventaris dump](gundam_inventory.txt):

- 557 file, total 1,494,277,064 byte (sekitar 1.49 GB).
- `eboot.bin`: 3,337,984 byte.
- `data_01.00.psarc`: 667,766,777 byte.
- Banyak modul `.suprx` dalam kelompok `40msc` (motion), `50ai` (AI RTS dan unit).
- Audio menggunakan pasangan `.acb/.awb` dan terdapat file proyek audio `.acf`.
- Video `movie/demo.usm`.
- Modul sistem Vita berada di `sce_module/`; metadata aplikasi berada di `sce_sys/`.

Nama folder dan file memberi petunjuk pengelompokan fungsi, tetapi belum membuktikan format internal, ABI, atau fungsi runtime. Semua kesimpulan lanjutan harus didukung hasil analisis.

## Roadmap sampai gameplay

Lihat [ROADMAP.md](docs/ROADMAP.md) untuk tahapan lengkap dan [PROGRESS.md](docs/PROGRESS.md) untuk status kerja terakhir.

1. Inventarisasi dan validasi dump.
2. Analisis ELF/SELF, import, export, modul, dan dependency executable.
3. Audit kontainer PSARC serta format aset.
4. Pemetaan model, tekstur, animasi/motion, audio, stage, dan data unit.
5. Reverse engineering sistem gameplay: input, gerak, lock-on, kamera, boost, serangan, hit detection, AI, damage, dan state machine.
6. Rancang runtime native Switch dan lapisan kompatibilitas data.
7. Implementasi vertical slice gameplay.
8. Integrasi konten, optimasi, pengujian, dan build `.nro`.

## Aturan dokumentasi

- Dump asli bersifat read-only; semua ekstraksi dan hasil analisis disimpan terpisah.
- Simpan laporan, skrip, dan arsip penting di repo dengan kategori yang jelas.
- Jangan mengarsipkan dump game lengkap atau konten berhak cipta ke repo publik.
- Setiap hasil analisis harus mencatat metode, tool, input, output, dan batasan.
- Perbarui `docs/PROGRESS.md` dan roadmap saat milestone benar-benar didukung bukti.

## Laporan awal

- [gundam_inventory.txt](gundam_inventory.txt)
