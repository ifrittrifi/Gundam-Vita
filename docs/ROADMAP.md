# Roadmap — Gundam Vita to Switch

Target akhir roadmap ini adalah **vertical slice gameplay yang dapat dimainkan di Nintendo Switch**, lalu memperluas cakupan menuju port yang lebih lengkap. Status hanya berubah setelah ada artefak atau pengujian yang mendukungnya.

| Tahap | Status | Kriteria selesai |
|---|---|---|
| 1. Dump inventory | selesai | Inventaris file dan ukuran tersimpan |
| 2. Executable & module audit | berlangsung | Format eboot, ELF/SELF, import/export, dependency dan modul dipetakan |
| 3. PSARC/container audit | belum dikerjakan | Struktur arsip, tabel file, kompresi dan ekstraksi tervalidasi |
| 4. Asset format audit | belum dikerjakan | Format model, tekstur, skeleton, motion, stage dan konfigurasi dikenali |
| 5. Asset extraction & validation | belum dikerjakan | Sampel aset diekstrak dan diverifikasi dengan tool/viewer |
| 6. Gameplay reverse engineering | belum dikerjakan | Peta fungsi dan state gameplay didukung bukti disassembly/data/runtime |
| 7. Switch runtime design | belum dikerjakan | Renderer, input, audio, resource dan game-loop target dirancang |
| 8. Gameplay vertical slice | belum dikerjakan | Satu unit dapat bergerak dan bertarung dalam arena sederhana |
| 9. Gameplay parity & content integration | belum dikerjakan | Sistem utama dan konten terintegrasi dengan hasil uji |
| 10. Optimization & NRO testing | belum dikerjakan | Build NRO diuji di hardware/lingkungan Switch yang sesuai |

## Tahap 1 — Dump inventory

**Status: selesai**

Bukti:
- File: [gundam_inventory.txt](../gundam_inventory.txt)
- Jumlah: 557 file
- Total ukuran: 1,494,277,064 byte
- File penting teridentifikasi: `eboot.bin`, `data_01.00.psarc`, modul `.suprx`, audio CRI `.acb/.awb`, video `.usm`, serta metadata `sce_sys`.

Catatan:
- Inventaris hanya membuktikan keberadaan file, ukuran, dan jalurnya.
- Belum ada kesimpulan tentang format internal, fungsi kode, atau kelayakan reuse.

## Tahap 2 — Executable dan modul

**Status: berlangsung** — alat audit siap, belum dijalankan pada dump.

Rencana:
- Identifikasi header `eboot.bin` dan jenis executable.
- Periksa apakah tersedia ELF/SELF dan bagaimana segment serta section disusun.
- Ekstrak metadata, import/export, relocation, symbol, dan dependency jika tersedia.
- Klasifikasikan modul `.suprx` berdasarkan header dan dependency.
- Petakan modul sistem Vita yang perlu diganti oleh implementasi Switch.

Kriteria keluar:
- Laporan executable dan module map tersimpan.
- Tidak menganggap binary Vita bisa langsung dieksekusi pada Switch.

## Tahap 3 — PSARC dan kontainer

**Status: belum dikerjakan**

Rencana:
- Identifikasi magic/header dan versi kontainer.
- Baca indeks, nama/path, ukuran terkompresi/tidak terkompresi, dan metode kompresi.
- Validasi ekstraksi sampel dengan ukuran/hash.
- Buat inventaris konten hasil ekstraksi tanpa mengubah sumber.

## Tahap 4–5 — Format dan ekstraksi aset

**Status: belum dikerjakan**

Kelompok yang perlu diteliti:
- Model unit dan objek.
- Skeleton, rig, motion, dan animasi.
- Tekstur/material/shader.
- Stage, collision, dan environment.
- UI, konfigurasi, dan data unit.
- Audio CRI dan video USM.

Jangan menyimpulkan format hanya dari ekstensi atau nama folder. Gunakan signature, struktur internal, dan validasi hasil ekstraksi.

## Tahap 6 — Gameplay reverse engineering

**Status: belum dikerjakan**

Sasaran pemetaan:
- Input dan command mapping.
- Gerakan darat/udara, akselerasi, boost, dash, jump, landing.
- Lock-on, target selection, kamera, dan orientasi unit.
- Serangan melee/ranged, projectile, cooldown, ammo, dan cancel.
- Hit detection, collision, damage, stagger, knockback, dan recovery.
- AI unit, navigation, behavior/state machine.
- Partner/support, mission flow, UI battle, pause, dan result.
- Timing, parameter, serta hubungan motion dengan gameplay state.

Arah terbaru: [ARCHITECTURE.md](ARCHITECTURE.md) (rekompilasi statis).

Prioritasnya adalah menemukan dan memahami implementasi asli sebanyak mungkin. Sistem tidak akan ditulis ulang satu per satu sebelum bukti menunjukkan bagian mana yang tidak dapat dipakai ulang atau perlu diganti.

Kriteria keluar:
- Function map dan data map dengan tingkat keyakinan serta bukti.
- Alur minimal satu skenario pertarungan terdokumentasi.

## Tahap 7 — Desain runtime Switch

**Status: belum dikerjakan**

Rencana:
- Tentukan framework homebrew, toolchain, dan renderer.
- Rancang input Switch, game loop, resource manager, audio, dan file loader.
- Tentukan format aset perantara hanya setelah format sumber dipahami.
- Pisahkan platform layer dari gameplay logic.

## Tahap 8 — Gameplay vertical slice

**Status: belum dikerjakan**

Kriteria minimum:
- Aplikasi NRO dapat dimulai.
- Arena uji dimuat.
- Satu unit pemain dan satu target tampil.
- Kamera dan kontrol dasar berfungsi.
- Gerakan dasar, lock-on, satu serangan, collision/hit, damage, dan feedback dapat diuji.
- Hasil pengujian dicatat; jangan menyatakan selesai hanya karena build berhasil.

## Tahap 9–10 — Integrasi, parity, dan pengujian

**Status: belum dikerjakan**

Perluas dari vertical slice ke sistem dan konten lain, lalu lakukan pengujian performa, stabilitas, memori, loading, audio, kontrol, dan kompatibilitas perangkat. Build NRO final hanya dinyatakan siap setelah pengujian nyata.

## Aturan perubahan status

- `selesai`: ada hasil dan bukti yang dapat diperiksa.
- `berlangsung`: pekerjaan sedang dilakukan dan artefak sementara dicatat.
- `ditunda`: ada alasan/ketergantungan yang terdokumentasi.
- `belum dikerjakan`: belum ada pekerjaan terverifikasi.
