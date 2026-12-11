# Project Progress

## Status terakhir

**Tahap aktif berikutnya: Executable & module audit.**

| Area | Status | Bukti/catatan |
|---|---|---|
| Dump inventory | selesai | `gundam_inventory.txt` |
| Executable audit | berlangsung | Skrip `tools/vita_audit.py` siap; belum dijalankan pada dump |
| Module audit | berlangsung | 253 `.suprx` terdata; menunggu hasil skrip |
| PSARC audit | berlangsung | Pembaca indeks siap; belum dijalankan pada dump |
| Asset audit | belum dikerjakan | Belum ada ekstraksi/validasi |
| Gameplay mapping | belum dikerjakan | Belum ada function map |
| Switch runtime | belum dikerjakan | Belum ada implementasi |
| Gameplay NRO | belum dikerjakan | Belum ada build |

## Hasil terverifikasi

### 1. Inventory dump — selesai

Sumber laporan: [gundam_inventory.txt](../gundam_inventory.txt)

- Jumlah file: **557**
- Total ukuran: **1,494,277,064 byte**
- `eboot.bin`: **3,337,984 byte**
- `data_01.00.psarc`: **667,766,777 byte**
- `movie/demo.usm`: **28,074,624 byte**
- `sce_module` berisi beberapa modul sistem Vita.
- `40msc` berisi banyak modul dengan nama pola motion/unit.
- `50ai` berisi kelompok modul AI RTS dan unit.
- `80snd` berisi data audio, termasuk pasangan `.acb/.awb` dan file `.acf`.

## Interpretasi awal — belum dikonfirmasi

- Penamaan `40msc` dan `50ai` mengindikasikan pengelompokan motion dan AI, tetapi fungsi setiap modul belum diverifikasi.
- Kehadiran `.suprx` menunjukkan modul spesifik platform Vita yang perlu dianalisis sebelum menentukan strategi port.
- File PSARC besar kemungkinan menjadi kontainer data utama, tetapi struktur dan format internalnya belum diperiksa.
- Audio CRI dan video USM perlu diuji dengan parser/decoder yang sesuai.

## Langkah berikutnya

1. Analisis header dan struktur `eboot.bin`.
2. Identifikasi header, tipe, import/export, dan dependency modul `.suprx`.
3. Tentukan relasi executable dengan modul dan resource.
4. Arsipkan laporan hasil analisis ke repo.
5. Lanjutkan audit PSARC dan aset setelah executable map tersedia.

## Catatan pembaruan

Setiap tahap berikutnya akan ditambahkan di sini dengan tanggal, perintah/tool, file input, artefak output, hasil, dan keterbatasan. Status roadmap hanya dinaikkan berdasarkan hasil yang benar-benar tersedia.

### 2026-12-04 — Alat audit

- Tool: `tools/vita_audit.py` (lihat [AUDIT_TOOL.md](AUDIT_TOOL.md)).
- Verifikasi: unit test data sintetis (`python -m unittest discover -s tests`).
- Inventaris dicek ulang: 557 file, 1.494.277.064 byte, cocok.
- Keterbatasan: belum ada hasil dari dump asli.

### 2026-12-04 — Referensi SenranEV dan MesaBO2

- Arah port diubah ke rekompilasi statis: [ARCHITECTURE.md](ARCHITECTURE.md).
- `tools/rebase_modules.py`: diuji sintetis, termasuk relokasi oleh `vita_elf_prep.py` SenranEV.
- NRO uji renderer dan workflow `renderer-check`: belum dibangun, belum diuji.

### 2026-12-04 — Rekompilasi dan boot pertama di host

- Input: ELF terdekripsi dari dump pengguna (tidak ada di repo). Skrip: `tools/ci/recompile.sh`.
- 32.568 fungsi ditautkan; eboot 99,19% tanpa instruksi UNIMPL (223 fungsi parsial, terutama `vshr.u64` dan `vcgt.u32`).
- Boot host (x86_64, tanpa grafis): semua `module_start`, `main` eboot mencetak info build, berhenti di `sceGxmInitialize`.
- Belum saat itu: build NRO, uji di Switch, aset/PSARC, audio, input.
- Hanya modul unit rx78, czak, zak2 dan satu RTS AI yang tersedia; modul lain akan berhenti bila dipanggil.
- Relokasi format 3 belum didukung (libssl, libpvf, libSceFt2 dilewati).

### 2026-12-04 — Uji pertama di Switch

- NRO berjalan: NVK/GXM siap, semua `module_start`, eboot mencetak info build.
- Crash: tulis ke alamat guest 0 di `f_810226F4` (init heap). Penyebab: `sceKernelGetFreeMemorySize` melaporkan nilai bukan kelipatan halaman, alokasi `cmn_common` ditolak.
- Perbaikan di `tools/port_runtime.py`; direproduksi dan diverifikasi di host. Belum diuji ulang di Switch.
- Tambah HLE di `tools/hle_gundam.c`. Masih belum ada antara lain: Audiodec, sceIoDopen/Dread, beberapa dialog.

### 2026-12-04 — Uji kedua di Switch: `__tls_get_addr`

- Crash di `f_810226F4` berlanjut walau heap sudah teralokasi: `__tls_get_addr` (LLE libc) mengembalikan 0 karena tls_index bernilai -1.
- Perbaikan: HLE di `tools/hle_gundam.c`. SenranEV tidak memiliki penanganan TLS.
- Direproduksi di host dengan halaman nol dilindungi (`mprotect`), lalu lolos. Belum diuji di Switch.
- Host berikutnya berhenti di `f_81055088` dengan stub GXM kosong; belum diketahui apakah terjadi juga di Switch.

### 2026-12-04 — Uji ketiga di Switch: `_Ctype`

- Crash di `f_81055088` (thread `SceFiosIO host0:`, alamat 0xE6): variabel impor `_Ctype` (SceLibc 3CE6109D) tidak diisi. Diisi dari penunjuk tabel milik libc dump (`tools/port_runtime.py`).
- `sceAppMgrIsGameProgram`/`IsNonGameProgram` ternyata tidak ada di build Switch (hanya tiruan di uji host); ditambahkan.
- Host lolos sampai `PrxManager::Initialize`, lalu berhenti karena PC tidak punya `data_*.psarc`. Uji host berhenti di situ; belum diuji di Switch.
- Data game dibaca dari `sdmc:/switch/Gundam-Switch/PCSE00915/`.
- Modul unit `m2c_*` lain belum ada di `dump/` (hanya rx78, czak, zak2, dan satu rts).

### 2026-12-04 — Uji keempat di Switch: `sceRtcGetTime64_t`

- Perbaikan `_Ctype` berhasil di Switch: game berjalan sampai membaca arsip data, lalu berhenti pada HLE yang belum ada.
- Ditambah (`tools/hle_gundam_extra.c`, `tools/hle_gundam_kernel.inc`): SceRtc, sceClib string, sceIo direktori/rename/pwrite/stat, PollSema/CloseSema/CloseMutex, versi sistem.
- Fungsi RTC, direktori, dan strlcpy/strlcat diuji kecil di host. Sisanya hanya dikompilasi. Belum diuji di Switch.
- Masih belum ada antara lain: SceAudiodec (5), SceSslInternal, CancelSema, CreateCallback, sceClibMspaceRealloc.
- `data_00.01.psarc` tidak ditemukan di kartu SD pengguna (belum diketahui apakah memang ada).

### 2026-12-04 — Uji kelima di Switch: layar hitam lalu crash

- Game sampai membuat thread grafis dan CRI; belum ada frame yang ditampilkan.
- Laporan Atmosphère menunjukkan pencatat crash lama berulang crash saat menulis lewat stdio, sehingga lokasi asli hilang.
- Pencatat diganti (`tools/switch_crash.c`): menulis `sdmc:/switch/Gundam-Switch/crash.txt` lewat libnx fs. Penyebab crash asli belum diketahui. Pencatat baru belum diuji di Switch.

### 2026-12-04 — Uji keenam di Switch: `sceAudiodecInitLibrary`

- Dibaca dari crash report + `symbols.txt` NRO (Module Id cocok): thread utama memanggil `sceAudiodecInitLibrary` yang belum ada; thread lain lalu crash saat menulis log di tengah pembongkaran proses.
- Acuan dinaikkan ke SenranEV `5cb4708` (`hle_cheat_ninpou.c` dibuang karena khusus Senran).
- Ditambah SceAudiodec ATRAC9 (libatrac9); codec lain ditolak dan dicatat di log.
- `abort()` diganti: menyimpan `debug.log`, menulis jejak ke `crash.txt`, lalu keluar.
- Belum di-build saat catatan ini ditulis dan belum diuji di Switch. Decoder audio belum diuji dengan data nyata.

### 2026-12-04 — Uji ketujuh di Switch: `UNIMPL @0x810FE138`

- Build `6e25090` teruji: audio aktif, pengecekan DLC, sampai `PrxManager::Initialize`; `crash.txt` baru bekerja.
- Penyebab: instruksi NEON belum diterjemahkan. Ditambah `vshr/vshl .u64/.s64`, `vcgt.u32`, `uqsub8` (`tools/patch_armrecomp.py`); Adler-32 NEON di libhttp diganti C (override `804A1CD0`).
- Rekompilasi dari nol: semua modul di `dump/` tanpa UNIMPL (fungsi Thumb). Semantik NEON baru diuji kecil di host; link host berhasil. Belum diuji di Switch.

### 2026-12-05 — Uji kedelapan di Switch: `sceKernelCreateCallback`

- Build `ea6ab5a` teruji: UNIMPL teratasi; game memuat `shader.fhm` dan cubemap stage, lalu berhenti pada `sceKernelCreateCallback`.
- Ditambah: callback, event handler thread, CancelSema, MspaceRealloc, ExitProcess, assert, dan beberapa fungsi kecil. Link host berhasil; fungsi baru belum diuji terpisah maupun di Switch.
- Eboot mengimpor 234 modul `m2c_*` yang belum ada di `dump/` (7 sudah ada). Memanggilnya akan menghentikan game.
- Masih sengaja belum ada: SceSslInternal, sebagian SceNet, FIOS ResolveWithRange, Mspace stats, sceClibLookCtypeTable, sceKernelGetModuleInfoByAddr.

### 2026-12-05 — Uji kesembilan di Switch: Story berhenti dengan `__stack_chk_fail`

- Build `2ddab92` teruji: video pembuka tampil, ±100 detik berjalan (±28 fps di menu), Story memuat stage dan modul `m2c_*`, lalu berhenti saat membaca `..._pattern01_event.tbb`.
- Penyebab: `setjmp`/`longjmp` libc guest (dipakai skrip gerak & AI) tidak melompat di C hasil rekompilasi; eksekusi lanjut setelah `longjmp` dengan register/stack yang sudah diganti.
- Perbaikan: pemanggil `setjmp` dibungkus `setjmp` host (`patch_armrecomp.py`); `longjmp` memulihkan register lewat libc guest lalu `longjmp` host (`hle_gundam.c`). Uji kecil di host lolos (3 putaran). Belum diuji di Switch.

### 2026-12-05 — Uji kesepuluh di Switch: Story memuat stage lalu macet

- Build `e8522da` teruji: `__stack_chk_fail` teratasi; stage dan tekstur termuat, shader adegan dikompilasi, lalu tiap swap 500 ms dengan 0 draw (game berhenti mengirim frame; tidak ada crash).
- Titik macet belum diketahui. Ditambah pendeteksi macet (`tools/switch_hang.inc`): 12 detik tanpa flip → posisi semua thread ditulis ke `debug.log`. Hanya dicek sintaks; belum di-build lokal maupun diuji di Switch.

### 2026-12-05 — Pengembangan pindah ke `main`; uji kesebelas: macet di Story terlacak

- `main` di-fast-forward dari `audit-dan-rekompilasi`; workflow kini berjalan pada push ke `main`.
- Log `[macet]` (build `b953153`): thread utama menunggu semaphore "pekerjaan selesai"; thread pekerja tidur di `sceKernelWaitLwCond`.
- Cacat di HLE referensi: `WaitLwCond` melepas lwmutex sebelum terdaftar sebagai penunggu, sehingga sinyal bisa hilang. Diperbaiki di `port_runtime.py`; `CancelSema(-1)` juga kini mengembalikan nilai awal.
- Uji host pola job system: versi lama macet 3/3, versi baru lolos 200000 putaran 3/3. Belum diuji di Switch.
- Build CI sejak commit pindah `main` gagal: `tools/fetch_reference.sh` tidak bisa mengambil `SenranEV-Vita` tanpa login.

### 2026-12-05 — Referensi disalin ke `vendor/senran`

- Referensi berganti nama menjadi `Senran-Switch` (privat); CI tidak bisa mengambilnya, jadi `TOOLS`, `SOURCE`, `THIRD_PARTY` disalin ke `vendor/senran` (tanpa `dump/` dan ikon game itu).
- Pengecekan wajib-privat di `gundam-nro.yml` dipasang lagi. Penyesuaian runtime kena semua dan boot host sampai `PrxManager::Initialize`; NRO belum di-build saat catatan ini ditulis.

- Menu cheat bawaan Senran (max_zeni, unlock_everything, unlimited_ultimate, health_regen, cheat_dump) dibuang lewat port_runtime.py; config.ini lama ditulis ulang tanpa bagian cheat. [B] diuji di host untuk config saja, belum di konsol.
- Terbuka: karakter tidak kelihatan di battle; penyebab belum diketahui.

- [T] Video 5 Des: battle jalan ~30 fps, HUD, stage, dan BAYANGAN mobile suit tampil; badan mobile suit (pemain dan Zaku) tidak. Tetap terjadi dengan parallel/scene_stream/async_pipeline=false. Ditambah pencatat sementara [draw] (tools/gundam_drawdump.inc) untuk mencocokkan draw pass bayangan dan pass utama.

- Opsi parallel dan scene_stream dibuang (selalu mati) atas permintaan pemilik: mengatasi layar berkedip. [B]

- Profiler PC (config profil_pc) dari referensi disesuaikan ke thread Gundam: utama, renderer, MainWorker, AiThread, NU::Draw::RequestManager, CRI Server Manager. [B] belum diuji di konsol.

- [T] debug.log 5 Des 09:40: badan mobile suit (vs 36d74155, fs cf7b917d) dikirim di frame awal (sebagian dilewati karena pipeline belum jadi), tidak ada di dua cuplikan berikutnya; pass bayangan tetap ada. Penyebab belum diketahui. Cuplikan sebagian rusak karena penulisan log saling timpa.
- [B] Kunci penulisan debug.log (--wrap=_write_r), LOG_INFO_ONCE benar-benar sekali, profiler mengabaikan thread yang sudah selesai (galat 0xe401), pencatat asal draw [gxm].

## Diagnostik penyusun gambar model + profiler 0xFA01
- [T] Log e1e7b3d4: pada dump 2 dan 3 draw bayangan karakter ada, tetapi tidak ada satu pun draw pass utama dengan
  alamat indeks yang sama. Game sendiri tidak mengirimnya (di dump 1 masih dikirim).
- [D] Dugaan: syarat tampil di sisi game salah hasilnya. Terjemahan float/NEON diperiksa dengan membaca kode,
  tidak ditemukan kesalahan yang jelas (belum diuji diferensial).
- tools/gundam_modeltrace.c: baris [model]/[part]/[mesh] selama satu frame setelah tiap dump [gxm] (--wrap).
- Profiler: hasil 0xFA01 tidak lagi dianggap kegagalan.
- Status: ter-push; belum di-build; belum diuji di konsol.

## Cache shader dimuat dari SD (6 Des)
Referensi menulis `hashs-vk.dat`, `*.spv`, dan pipeline cache tetapi tidak pernah memuatnya (59 dari 59 shader di log terbaru sudah pernah dibuat di sesi lama).
`tools/gundam_shadercache.inc` memanggil pemuatnya setelah `late_init`. Cache dibuang otomatis bila sumber penerjemah shader berubah.
Status: lolos cek sintaks di host; belum di-build, belum diuji di konsol. Bukti di log: `[shader] cache SD: dimuat, N entri` pada sesi kedua.

## Perekam manual L3+R3 (6 Des)
Dump draw ([draw], [gxm], [model]/[part]/[mesh]) kini dipicu tombol L3+R3 (maks 6 per sesi, 800 draw), bukan otomatis.
Tiap tekan menulis `[rekam] permintaan N` di debug.log; frame battle berikutnya dengan >120 draw dicatat sebagai dump N.
Pemakaian: tekan saat badan TERLIHAT (dump 1), lalu saat HILANG (dump 2). Pembanding: tutorial bandingkan_draw.py.
Status: lolos cek sintaks gxmtrace dan penerapan patch; belum di-build. Sementara, hapus setelah bug selesai.

## Temuan log 35578f1a dan pelacak model (6 Des)
Sesi 1 (cache kosong). Dump 1 = badan hilang, dump 2 = badan terlihat (dikonfirmasi pengguna).
Pass utama 1080x612: draw badan (fs cf7b917ddacc5592, vs 36d74155833c5242) 0 saat hilang, 34 saat terlihat; bayangan 1536x1536 selalu ada (62 / 35). Tanpa draw `pipa=0`. Pemanggil guest sama (lr=81073c1f).
=> game tidak mengirim draw pass utama badan; bukan bug renderer/pipeline.
`gundam_modeltrace.c` kini merekam 3 flip sejak tekanan L3+R3 (sebelumnya satu frame yang meleset, hanya 1 panggilan terekam).
Status: lolos cek sintaks; belum di-build.

## Log 118c5913 (6 Des)
Dump 1 = hilang (0 draw badan), dump 2 = terlihat (36). Pelacak model: model id 00024713 (parts=25, suit pemain) dipanggil hanya saat terlihat; model lain (00071df3, dst.) tetap dipanggil. Pemanggil: 810572D0 mencari objek penggambar lewat 81057898 (tabel id); hasil 0 -> model dilewati diam-diam.
Ditambah wrapper 81057898 (`[cari] n.i tabel id hasil`) untuk memeriksa apakah pencarian gagal saat hilang.
Cache shader dipindah ke sdmc:/switch/Gundam-Switch/shaders/PCSE00915/eboot.bin (env SENRAN_SHADERS); folder cache/shaders lama boleh dihapus.
Status: lolos cek sintaks; belum di-build.

## Perekaman otomatis (6 Des)
Pengguna sulit menekan tombol pada keadaan "satu bagian hilang". Rekaman kini juga otomatis tiap 12 detik selama battle (>120 draw/frame), maks 12 per sesi; L3+R3 tetap bisa. Baris `[rekam] permintaan N (otomatis|tombol)`. Keadaan tiap rekaman ditentukan dari jumlah draw badan (fs cf7b917ddacc5592) dan model/part yang dipanggil, tanpa label dari pengguna.
Status: lolos cek sintaks gxmtrace/modeltrace dan penerapan patch; belum di-build.

## Rekam otomatis berdasarkan perubahan keadaan (6 Des)
Pemicu waktu 12 detik diganti: renderer menghitung draw badan (fs cf7b917ddacc5592) per frame; tiap nilai baru yang belum pernah direkam memicu satu rekaman penuh (maks 12; 16 nilai berbeda). Baris `[badan] flip N: draw badan X (sebelumnya Y)` mencatat tiap perubahan (maks 300), sehingga seluruh sesi bisa dibaca sebagai garis waktu keadaan badan.
Status: scene.cpp lolos cek sintaks (host, dengan dan tanpa __SWITCH__); belum di-build.

## Log eb367096 (6 Des): keadaan badan sepanjang sesi
Garis waktu `[badan]`: draw badan berubah 0 -> 1/2/3 -> 33 -> 34/36 dalam beberapa flip (dan sebaliknya), yaitu hilang total, sebagian, penuh bergantian. Pencarian objek (81057898) tidak pernah gagal (333 panggilan, 0 hasil nol) -> dugaan pencarian gugur.
Model 00024713 (25 part) tidak dipanggil sama sekali pada rekaman berjumlah draw badan 1/3/7; ada pada 33-36. Jadi penentuan ada di atas 810572D0 (game-side, mungkin LOD/visibilitas/thread).
Ditambah wrapper `[rantai]` untuk 812F9C16 (pemilih LOD per drawable), 812F43EE, 81076ADE, 812F8E56, 8122AE4C.
Status: lolos cek sintaks; belum di-build.

## Surface sync tidak bisa bekerja di port ini (7 Des)
`compat.cpp` memaksa memory_mapping=disabled dan `add_protect` dikosongkan; seluruh jalur surface sync (context.cpp, transfer.cpp, surface_cache.cpp) hanya jalan bila enable_memory_mapping, dan double-buffer memakai buffer_trapping (proteksi halaman). Jadi `surface_sync=true` tidak berefek. Mengaktifkan pemetaan memori tidak aman tanpa proteksi halaman.
Diagnostik baru `[surf]`: tiap render target warna (target) dan yang dipakai sebagai tekstur (sampled): alamat, ukuran, format, tiling, dukungan sync. Maks 200 baris. Tujuan: lihat apakah target yang relevan linear (surface sync hanya mendukung linear).
Status: surface_cache.cpp lolos cek sintaks; belum di-build. Sementara.

## Log 1f75b4a3: render target (7 Des)
`[surf]`: 5 target. Scene utama 720x408 (1080x612) = a5160180 LINEAR stride 2944 (sync_fmt=true); layar a4138000/a4000000 720x408 swizzled; a53c2180 768x384 LINEAR (HUD/offscreen, draw kecil blend) ; a53c0180 32x32. Jadi target scene utama linear -> surface sync secara prinsip bisa mencakupnya. Baris `sampled` tidak muncul karena bug kunci (what[1] sama untuk 'target'/'sampled'); diperbaiki (what[0]=='s').
Cache shader: dimuat 62 entri, 0 dibuat. dilewati 0,0. [badan] masih 0..88 bergantian.

## Log 4c6dca68 (7 Des)
Cache shader dimuat 64 entri; `[surf] sampled`: target scene a5160180 (linear) dan HUD a53c2180 (linear) dipakai GPU sebagai tekstur normal -> tidak ada bukti game membaca target dengan CPU; hipotesis surface sync melemah.
[badan]: 99 perubahan; pola 0 -> 3 -> 33 (muncul) dan 33 -> 3 -> 0 (hilang) bertahap beberapa flip.
Ditambah `[prod] flip=N mode4 mode0 lain model`: hitungan panggilan pemilih LOD (812F9C16, mode r2&0xF) dan model per flip game-thread, kontinu (maks 4000 baris), untuk dicocokkan dengan [badan] per nomor flip.
Status: lolos cek sintaks; belum di-build.

## Surface sync tanpa pemetaan memori (opt-in)
- `add_surface_sync` di tools/port_runtime.py: dengan `surface_sync=true` di config.ini, setiap target linear (scene utama a5160180 dan a53c2180) disalin dari GPU ke buffer sementara lalu ke memori game, tanpa proteksi halaman. Log `[sync]` tiap 600 salinan.
- Default tetap mati (biaya sekitar 1,2 MB per target per scene). Status: lolos cek sintaks, belum ter-build/teruji.

## Pembaca config.ini diperkeras
- Sebelumnya hanya `kunci=nilai` huruf kecil persis yang terbaca; BOM di awal berkas, huruf besar, `kunci: nilai`, dan tanda kutip membuat baris dilewati diam-diam (diuji di host).
- Kini BOM dibuang, huruf dikecilkan, `:` dianggap `=`, kutip diabaikan. Log `[config] build sync-v1`, berkas, dan baris mentah surface_sync tetap ada.

## Audit pembangunan command list (812F9C16)
- 812F9C16 hanya memilih slot LOD (r3 dijepit ke 2, mundur ke slot lebih rendah bila kosong) lalu memanggil 810572D0 / 81057224. Keduanya: cari objek di tabel 81EBAB80+0x80 (81057898), kunci mutex, lalu panggilan virtual [vtable+0x44] / [vtable+0x40] dengan r2 = nilai TLS 815E202C (offset 0x28).
- Variabel TLS itu hanya dibaca (9 tempat, semua di 81057xxx); HLE __tls_get_addr mengembalikan blok nol per thread, sama seperti Vita asli.
- Kesimpulan: keputusan menggambar atau tidak ada di dalam fungsi virtual itu. `[cari]` kini mencatat vt, f40, f44 supaya fungsi tujuannya diketahui.

## Uji sync pertama (build 9ef4b80+)
- Config terbaca benar (`surface_sync=true`); tetapi tidak ada baris `[sync]` sama sekali, jadi salinan ke memori game belum pernah jalan.
- `[cari]` menunjukkan satu vtable (814e8d54): f40=81071417, f44=8107148b; keduanya pembungkus tipis ke 8107215E / 81072474 (sudah dijejak, selesai normal).
- Ditambah log `[sync] panggilan N: tanpa-target / tidak-perlu / mprotect` di perform_surface_sync untuk melihat di mana jalur terputus.

## Penyebab sync tidak menyalin (log f753ea1b)
- `[sync] panggilan` muncul (perform_surface_sync dipanggil, target ada, mprotect=0), tetapi `disalin` tidak pernah: permintaan FenceWait/PostSurfaceSync hanya dikirim di dalam `if (enable_memory_mapping)` dan thread penunggu fence hanya dibuat saat pemetaan memori aktif. Jadi hasil GPU tidak pernah disalin.
- Perbaikan: thread penunggu dibuat juga bila `surface_sync` aktif tanpa pemetaan (creation.cpp), dan permintaan dikirim di luar blok pemetaan (context.cpp).
- Catatan: di log ini draw badan sempat bertahan >50 flip (1663-1720) berbeda dari sebelumnya yang 1-3 flip; belum bisa dipastikan penyebabnya.

## Selesai: badan hilang acak (terkonfirmasi di konsol)
- Dengan `surface_sync=true` dan perbaikan thread penunggu + PostSurfaceSync (69297c1), badan Mobile Suit tidak lagi hilang acak (dilaporkan pengguna). Log: `[sync] surface a4138000 720x408 disalin ke memori game`.
- Surface sync kini hidup secara default (config baru). fps battle sekitar 29 di resolution 1.5.
- Pembersihan: semua diagnostik sementara dibuang (`[draw]`, `[gxm]`, `[model]/[part]/[mesh]`, `[cari]`, `[rantai]`, `[prod]`, `[badan]`, `[surf]`, perekam L3+R3/otomatis, daftar --wrap eboot). Berkas gundam_gxmtrace.c, gundam_modeltrace.c, gundam_drawdump.inc dihapus. Pembaca config yang lebih tangguh dipertahankan.
- Penyebab "macet-macet": perekam otomatis ([badan] memicu hingga 12 dump, fps turun ke 10-17 saat itu). Sudah hilang bersama pembersihan; perlu dikonfirmasi di build berikutnya.

## Nama log
- Berkas log sekarang `Gundam-Switch.log` (sebelumnya debug.log), di folder switch/Gundam-Switch.

## surface_sync dikunci hidup
- Kunci surface_sync dihapus dari config.ini; compat.cpp memaksa disable_surface_sync=false. Baris lama di config pengguna diabaikan.

## Pemangkasan pemborosan (log 7c57d03c)
- `[vk-tex]` (160 baris, baca memori per sinkronisasi tekstur) dimatikan; `[vk-up]` (24 berkas TGA ke SD, lonjakan 848 ms di swap 1668) dimatikan.
- Pipeline cache: lonjakan 150-170 ms tepat setelah "Saving pipeline cache" (swap 2944, 3806, 4460). Isi berkas kini dirakit di thread swap tetapi ditulis ke SD di thread latar (saat keluar tetap sinkron).
- Lonjakan 270-850 ms lain terjadi saat pemuatan stage/movie (draw<=3); itu pemuatan aset, belum dipangkas.
- Battle: GPU 8-9.5 ms/frame, thread renderer 12-14 ms, frame 33.8 ms (batas 30 fps game): render bukan penghambat.
- Crash di akhir log: stage berikut memuat m2c_rts_ai_04_01_01.suprx yang belum disediakan ("HLE belum ada: ... 0xD02369D4"); bukan bug render. Perlu ELF modul itu di dump/.

## Modul m2c di subfolder elf
- recompile.sh membaca m2c_*.elf dari dump/elf/ bila ada (cadangan: dump/). Runtime memuat modul m2c dari <aset game>/elf/ (Gundam-Switch/PCSE00915/elf), cadangan <aset game>/.
- Zip 850a37fb (247 ELF) diperiksa: SEMUA masih terenkripsi (isi segmen acak, 78 berkas bahkan header program nol), hasil vita-unmake-fself pada SELF NPDRM. Tidak dimasukkan ke repo dan tidak dipakai untuk menggantikan 7 modul dump yang sudah terdekripsi (isinya berbeda; yang di dump valid dan sudah boot).
- Hal berikut yang perlu diselesaikan saat ELF terdekripsi ada: semua modul berbasis vaddr 0x81000000 (sama dengan eboot), jadi perlu rencana alamat unik per modul sebelum direkompilasi.
- recompile.sh kini melewati modul m2c yang gagal disiapkan (belum terdekripsi) alih-alih menghentikan build; modul inti tetap menghentikan build. dump/m2c_rts_ai_04_01_01.elf yang diunggah juga masih terenkripsi (header sama dengan zip).

## 247 modul m2c (zip PCSE00915dump)
- Semua 247 ELF terdekripsi dan terbaca vita_elf_prep (60.940 fungsi); semuanya berbasis 0x81000000 sehingga saling bertumpukan dan menimpa eboot.
- dump/elf/ berisi 247 ELF mentah; duplikat lama di dump/ dihapus (dump runtime lama berbeda alamat, ELF terenkripsi lama diganti).
- tools/m2c_rebase.py: alamat unik per modul (0x82100000-0x870D0000, urut nama, stabil). Dipakai recompile.sh sebelum vita_elf_prep.
- Runtime (rt_host.c, patch add_m2c_rebase): bila vaddr ELF != seg0_vaddr tabel modul dan ELF punya PT_SCE_RELA, segmen digeser dan relokasi diterapkan di C. Diuji: identik byte-per-byte dengan keluaran vita_elf_prep pada 8 modul.
- Ukuran: semua 247 modul = 1,8 GB C (ai 377 MB, mot 1,39 GB, rts 14 MB; eboot 98 MB) dan rekompilasi lokal 7 menit; kompilasi devkitA64 tidak muat satu build. tools/ci/m2c_aktif.txt memilih modul yang direkompilasi (default: 7 lama + semua rts, 188 MB C, 1 menit).
- Menambah Mobile Suit = tambah baris di m2c_aktif.txt (ai + mot); ELF-nya harus ada di Gundam-Switch/PCSE00915/elf di SD.

## Cache objek kompilasi (gundam-nro_no_cache.yml)
- Workflow baru .github/workflows/gundam-nro_no_cache.yml (meniru build-nro-skip-cache.yml di Pes2017-Switch): cache objek dipulihkan sebelum dan disimpan sesudah build (juga bila build gagal).
- tools/port_runtime.py add_obj_cache: bila CC_CACHE di-set, kunci tiap objek = sha256(flag + keluaran preprocessor); berkas yang isinya sama dipakai ulang walau waktu berkasnya baru; entri tak terpakai dibuang tiap build. Diuji tiruan di host (hit, miss, pruning).
- gundam-nro.yml tetap membangun penuh.

## Semua 247 modul m2c aktif
- tools/ci/m2c_aktif.txt = `m2c_*`. Perkiraan: 1,8 GB C; build pertama berjam-jam (belum terukur di CI).
- gundam-nro_no_cache.yml: timeout 600 menit (GitHub membatasi runner hosted 360 menit) dan CC_BUDGET=19200 detik (320 menit); bila waktu habis, kompilasi berhenti rapi, cache disimpan, skrip keluar "BELUM SELESAI" tanpa link; jalankan lagi untuk melanjutkan.

## Cheat buka-kunci (di memori)
- Peta save dari pengguna: docs/PCSE00915_save_map.txt (unit 0x25C+id*0x4C, misi 0x4E5C+id*0x45). Offset pertama saya sebelumnya (0x4EA1) meleset satu slot dan ikut menimpa byte versi header; diganti.
- Temuan: 255 record stage x 0x45 B mulai 0x4EA1 (byte flag 05 awal -> 07 di save lanjut) dan 36 flag bab di 0x0-0xC, 0x104-0x10F, 0x168-0x172.
- hle_io.c (patch add_unlock_cheat, tools/hle_gundam_cheat.inc): setelah data0000.bin dibaca ke memori game (sceIoRead/Pread), flag di atas dipatch di buffer memori; berkas SD tidak diubah, baru tertulis bila pemain menyimpan.
- config.ini grup CHEAT: unlock_all_gundam (256 unit status 2), unlock_all_stage (256 misi status 7, bintang 2); default false.

## gundam-nro-no-cache-2.yml (dump2)
- Workflow kedua dengan cache terpisah (obj2-): m2c diambil dari dump2/ (zip PCSE00915dump2: 50ai/unit/prx 86 ai + 50ai/rts/prx 75 rts, isinya identik dengan dump/elf); eboot dan pustaka tetap dari dump/.
- recompile.sh sekarang mengumpulkan m2c_*.elf secara rekursif dari folder dump yang diberikan (subfolder boleh) dan jatuh ke dump/ bila eboot/pustaka tidak ada di folder itu. Uji lokal dump2: 161 modul terhubung.
- dump2 tidak memuat modul mot, jadi hanya 161 modul (ai + rts) yang direkompilasi.
- dump2/50ai/unit (86 modul ai) dihapus atas permintaan; dump2 kini hanya modul rts (75). dump/elf tidak diubah.

## Crash simpan pipeline cache
- crash.txt: std::thread::detach melempar std::system_error di save_pipeline_cache (thread latar gagal dibuat; memori Switch terpakai 3185 dari 3189 MB). Perbaikan: blob dibagi lewat shared_ptr, pembuatan thread dibungkus try/catch dan jatuh ke penulisan langsung.
- Perbaikan try/catch tidak cukup (crash ke-2 di save_pipeline_cache+0x1184, exception tidak tertangkap). Thread latar dibuang: pipeline cache ditulis langsung (perilaku asli Vita3K).
- Baris [mem] di log (tiap 600 frame, bersama [cpu]): malloc dipakai/heap/bebas + angka pesanan heap proses. 'terpakai 3185 MB' saat boot = pesanan heap libnx, bukan pemakaian nyata.

## Dump memori untuk riset cheat bar/angka
- config dump_memori (grup CHEAT, default false): L3+R3 menulis sdmc:/switch/Gundam-Switch/cache/dump_memori/NN/memori.bin.gz (0x81000000-0x84000000, 0x8F000000-0x8F100000, heap 0x90000000-0xB0000000; blok 64 KB nol dilewati; layar berhenti beberapa detik).
- tools/memdiff.py (PC): cari nilai, ubah (dua dump), saring (beberapa dump dengan pola turun/naik/tetap), baca alamat. Diuji dengan dump tiruan.

## Tanpa modul mot
- m2c_aktif.txt: `m2c_*` dan `!m2c_mot_*` (awalan ! = kecualikan). Build dari dump/ = 86 ai + 75 rts, dari dump2/ = 75 rts; tidak ada m2c_mot dalam tabel modul maupun saat boot, jadi m2c_mot_*.elf tidak perlu ada di SD. Uji rekompilasi lokal kedua jalur: sukses.

## Koreksi: pengecualian mot hanya untuk dump2
- m2c_aktif.txt (dump/) kembali semua modul termasuk mot; tools/ci/m2c_aktif_dump2.txt (m2c_* minus m2c_mot_*) dipakai gundam-nro-no-cache-2.yml lewat env M2C_AKTIF. Pemilihan: dump = 247 modul, dump2 = 75 modul.

## dump2 dihapus
- dump2/, gundam-nro-no-cache-2.yml dan m2c_aktif_dump2.txt dihapus atas permintaan. recompile.sh tetap mendukung M2C_AKTIF (opsional) dan pencarian m2c rekursif.

## ELF ai dan mot dihapus dari dump/elf
- dump/elf hanya berisi 75 m2c_rts_ai_*. Eboot memiliki 241 impor ke pustaka bernama m2c_* (tiap modul satu ekspor NID 3F512C21); nama modul tidak tertanam di kode port, tabel modul dibentuk dari ELF yang ada. Panggilan ke modul yang tidak ada dulu memanggil hle_missing (abort); kini rt_host.c mencatat `[m2c] modul X tidak ada` sekali dan mengembalikan 0 (add_m2c_missing_stub). Perilaku game saat menerima 0 belum diketahui.

## Kembali ke keadaan sebelum ai dan mot
Penahan panggilan modul m2c yang tidak ada (add_m2c_missing_stub) dicabut. Daftar modul hanya dari ELF di dump/elf (75 m2c_rts_ai_*); tidak ada kode khusus ai/mot. Rebase alamat tetap dipakai karena 75 modul rts sama-sama berbasis 0x81000000. Belum di-build.

## gundam-nro berbagi cache objek
gundam-nro.yml kini memulihkan dan menyimpan cache objek yang sama dengan gundam-nro_no_cache.yml (kunci obj-<image>-), timeout 600 menit, CC_BUDGET 19200. Meniru build-nro dan build-nro-skip-cache di Pes2017-Switch. Belum di-build.

## gundam-nro = build penuh
gundam-nro.yml tidak lagi memulihkan cache (selalu kompilasi dari awal) tetapi tetap menyimpan cache objek untuk gundam-nro_no_cache.yml. Belum di-build.

## Penahan modul m2c dikembalikan
Log build terbaru: game memuat .suprx mot/ai tiap unit di stage (07gunx_01gndx, 60ship, 61ship, 21sdes_03desg, 01gund_08czak, 70zako_05zak2) lalu memanggil impornya; tanpa penahan hle_missing abort ("HLE belum ada: m2c_mot_07gunx_01gndx_1"). Penahan (kembalikan 0 + log sekali) dipasang lagi. Belum di-build.

## Enam modul asli dikembalikan
Log 1fab0db6: stage 02-01-01 memuat mot/ai untuk 01rx78, 08czak, 70zako_05zak2 lalu abort "HLE belum ada: m2c_mot_01gund_01rx78_1". Keenam ELF itu ada di repo sejak awal dan terkompilasi di build lama yang jalan; dikembalikan ke dump/elf (3 ai + 3 mot). 75 rts tetap. Penahan modul m2c untuk unit lain tetap terpasang. Belum di-build.

## Enam modul ai/mot dihapus lagi
Atas permintaan pengguna: m2c_ai_* dan m2c_mot_* dihapus lagi dari dump/elf (tinggal 75 rts). Penahan modul m2c tetap terpasang. Belum di-build.

## Penahan modul m2c dicabut lagi
Atas permintaan pengguna. Panggilan ke modul m2c yang tidak ada kembali abort ("HLE belum ada"). Belum di-build.

## Crash.txt memuat register guest
Saat crash, switch_crash.c kini mencatat [guest] register (r0..r15) dan 16 kata stack guest dari rt_current_cpu(), agar pointer guest yang 0 terlihat. Dipicu log 910d3ba4: akses alamat guest 0x18 di f_81021D08 (eboot) pada stage 01-16-03, build memuat semua 247 modul. Belum di-build.

## Analisis crash f_81021D08 (log 3165b745)
r8=0x90440000 (blok pool allocator game), kepala free-list di [r8+8] bernilai 0x18 lalu dibaca [0x18] -> NULL deref. Crash selalu sesaat setelah *_event.tbb dibaca di awal stage, dengan atau tanpa modul ai/mot. crash.txt kini juga mencatat 8 kata memori guest di tiap register yang menunjuk 0x80000000-0xBFFFFFFF. Belum di-build.

## Cheat disesuaikan dengan save lengkap
Log 66c9385e (cheat mati) melewati awal stage tanpa crash (165 draw/frame, 27 fps); cheat tersangka. Save Vita lengkap hanya punya 18 unit berstatus 2 (id <= 107) dan 254 misi berstatus 7 (slot 0 = 0, slot 55 = 15). Cheat lama menandai 256 unit dan semua 256 misi. Kini unit hanya id 0..107 dan misi id 1..255 kecuali 55. Belum di-build.

## Cheat unlock_all_stage dipersempit
Log c26dd7ae: dengan unlock_all_stage=true (unit mati) stage bab 5 01dublin tetap crash di f_81021D08; dengan kedua cheat mati normal (dikonfirmasi pengguna). Cheat kini hanya mengubah misi berstatus 0..4 menjadi 5 (terbuka); misi clear, nilai khusus dan bintang tidak disentuh. Belum di-build, belum diuji di konsol.

## Cheat unlimited_boost (default mati)
Dump boost (Gundam-Switch_1.zip): penuh 10000, setengah 4620, kosong 0 di u32 0x9296b9a0 (salinan kedua 0x964809f0); keduanya struct bertanda tangan tetap (w[2]=0x40258200, w[4]=0x3f666666, w[5]=0x3f800000, w[7]=0x3c003300, w[9]=0x3c00bb00, w[11]=0x24000100), hanya 2 kecocokan di seluruh heap sehingga musuh tidak ikut. Alamat di heap berubah tiap battle: thread latar mencari tanda tangan (0x90000000-0xA0000000, tiap 2 detik hanya bila alamat tersimpan tak cocok), switch_boost_tick() dipanggil tiap frame dari swap_window dan mengisi ulang ke 10000. Config unlimited_boost. Deskripsi unlock_all_stage diperbarui. Belum di-build, belum diuji di konsol; tanda tangan bisa berbeda untuk unit lain.

## Cheat unlock_all_star (default mati)
Analisis save (misi 1 sebelum/sesudah clear) + eboot (bintang di [0x815E2080]+0x4E5E+id*0x45+idx; ditulis 1 saat menang di 0x812C2332/0x812C25BC, jadi 2 setelah tampil): cheat terpisah mengisi bintang +2..+4 = 2 hanya untuk misi yang di save sudah berstatus != 0, sebelum cheat stage membuka misi lain. Terpisah supaya jika crash kembali penyebabnya jelas. Belum di-build, belum diuji di konsol.

## Game diperbarui: dump/ diganti, jalur ELF mengikuti struktur game
- dump/ dikosongkan lalu diisi 284 ELF dari PCSE00915.zip dengan struktur folder asli (eboot.elf, sce_module/, 40msc/prx/release/<grup>/, 50ai/unit/prx/release/<grup>/, 50ai/rts/prx/release/<bab>/, sce_sys/about/right.elf). Eboot baru berbeda (7.882.404 byte, lama 7.407.828); eboot.elf di root dan sce_module/ identik.
- Runtime membaca SEMUA ELF hanya dari <aset>/Gundam-Switch/PCSE00915/elf/ dengan struktur yang sama (elf/eboot.elf, elf/sce_module/<lib>.elf, elf/40msc/prx/release/<grup>/..., elf/50ai/unit/..., elf/50ai/rts/...). Jalur cadangan (langsung di folder aset, dump/elf, dump/*.elf datar) dihapus. Fungsi jalur diuji terhadap semua nama di dump: 282 nama, 0 tidak ada.
- Pustaka baru berbasis 0x81000000 (bertumpuk eboot). tools/ci/lib_bases.txt memberi alamat tetap: libc 0x8031C000, libfios2 0x80371000, libfiber 0x80481000, libult 0x804A8000, libface 0x804C0000, libsmart 0x805A0000 (alamat libc/libfiber sama dengan yang lama sehingga override tetap valid; disassembly libc di 0x8032BA18 identik). libSceJson sudah berbasis unik. 273 modul m2c: 0x82100000-0x87E00000.
- libhttp dan adhoc_matching tidak ada di game baru: dihapus dari daftar modul. libSceFt2 belum bisa diproses vita_elf_prep (format relokasi 3), belum ikut. libface dan libsmart ikut dan module_start-nya akan jalan saat boot: belum diuji.
- Belum di-build; belum diuji di konsol. Alamat HLE lain yang tertanam di eboot lama (hle_gundam*.c, port_runtime.py) belum diperiksa terhadap eboot baru.

## Crash saat memuat libc (delta negatif)
crash.txt: memmove di rt_load_image_checked menyalin ke 0x18031C000 (di luar MEM). Penyebab: libc digeser turun (0x81000000 -> 0x8031C000, delta negatif 0xFF31C000), dan `MEM + p[2] + rebase_delta` dihitung 64-bit tanpa membungkus 32-bit. Perbaikan: alamat tujuan di-cast uint32_t. Modul m2c selalu digeser naik sehingga sebelumnya tidak terlihat. Belum di-build, belum diuji di konsol.

## Boot eboot baru: HLE sceCtrlPeekBufferPositive2
Log 0dcd0195: semua lib dan 273 modul m2c termuat dan module_start-nya selesai (SceFace, SceSmart ikut, hasil 0), eboot baru berjalan (build 2016/06/17, SvnRev 13234) sampai abort "HLE belum ada: SceCtrl sceCtrlPeekBufferPositive2 (0x15F81E8C)". Ditambahkan hlen_sceCtrlPeekBufferPositive2 dan hlen_sceCtrlReadBufferPositive2 (alias ke ReadBufferPositive). Belum di-build, belum diuji di konsol; HLE baru lain mungkin muncul satu per satu.

## Boost (versi update) dan log autosave
- Dump boost versi update (Gundam-Switch_2.zip): gauge 10000/3320/0 di 0x92acb9a0 dan salinan 0x953909f0; tanda tangan lama tidak ada lagi. Tanda tangan baru (w[1]=w[3]=0, w[5]=1.0f, w[7]=0xaaaaaa00, w[8..10]=0, w[11]=0xaa000101, w[12..15]=1.0f) cocok tepat 2 tempat di tiap dump. gb_sig/thread pencari diperbarui.
- Autosave tidak tersimpan di versi update: log_io=true tidak mencatat panggilan save (thread SaveDataThreadWorker(Save) jalan berulang, tidak ada baris [save]). add_save_log menambah log [save] pada sceAppUtilSaveDataDataSave (slot, jalur, ukuran, offset, mode, kegagalan open/tulis/jalur ditolak) untuk diagnosis. Belum di-build, belum diuji di konsol.

## Cheat unlock_stage_full (default mati)
Permintaan: buka semua stage seperti save lengkap. Cheat terpisah: status 7 + bintang +2..+4 = 2 pada id 1..255 kecuali 55 (pola save Vita lengkap: 254 misi 7, slot 0 = 0, slot 55 = 15). Versi ini dulu crash di eboot lama (kecurigaan: save versi update dibaca eboot lama); perlu diuji ulang di eboot update. unlock_all_stage (hanya buka misi terkunci) tetap ada. Belum di-build, belum diuji di konsol.

## Autosave gagal (errno 5) dan crash unlock_stage_full di eboot update
- Log 5c77a51f: [save] gagal buka sdmc:/switch/Gundam-Switch/savedata/data0000.bin (errno 5) pada tiap DataSave (ukuran 596872). Dugaan: fd baca data0000.bin (open savedata0:data0000.bin -> 11) masih terbuka; FAT Switch menolak buka tulis. Perbaikan: bila buka tulis gagal, gundam_release_save_fds() menutup fd baca savedata milik HLE lalu mencoba lagi sekali. Belum di-build, belum diuji.
- Crash NULL deref di f_81046198 (alokator, [r8+8]=0x18) kembali muncul di eboot update dengan unlock_stage_full=true: jadi bukan soal versi eboot lama. Pola status 7 + bintang saja tidak cukup meniru save lengkap (area koleksi 0x49EC4.., record 0x4A204.., flag event 0x4A564.. juga berbeda di save lengkap). Cheat tetap default mati.

## Boost tidak bekerja (log a8ba30b0)
unlimited_boost=true, battle stage 11sea dan 02colony, tidak berefek. Tanda tangan dilonggarkan (hanya w[1]=w[3]=0, w[7]=0xaaaaaa00, w[8..10]=0, w[11]=0xaa000101; tetap 2 kecocokan di ketiga dump), area pindai diperluas ke 0x90000000-0xB0000000, dan log "[boost] struct gauge ditemukan: n" ditambahkan saat jumlah kecocokan berubah, agar log berikutnya menunjukkan apakah struct ditemukan. Belum di-build, belum diuji di konsol.

## Boost, log e9540422
Battle terjadi (stage 04broken, >9900 swap), tidak ada baris [boost]. Ditambahkan diagnostik: "[boost] thread pindai aktif", "[boost] pindai selesai: tidak ada struct gauge" dan "[boost] kandidat <addr>: 16 kata" (maks 12 baris) agar tanda tangan bisa dikoreksi dari log. Autosave: retry b7411b7 tampak berhasil (tidak ada "gagal buka" setelah retry). Belum di-build.

## Boost, log 462edd16
Build 171f59e (run 48495403426) seharusnya sudah memuat log diagnostik, tetapi log tidak berisi satu pun baris [boost] (termasuk "thread pindai aktif"). Kemungkinan: NRO yang dijalankan bukan dari run itu, atau hook swap_window tidak terpanggil. Ditambahkan log "[boost] hook swap aktif, unlimited_boost=N" pada tick pertama agar tiga kemungkinan bisa dibedakan.

## Log 86747864 (save semua stage + crash battle)
Hook boost berjalan (hook swap aktif, thread aktif). Batas 12 baris log habis oleh pesan "pindai selesai" di menu sebelum battle, sehingga tidak ada informasi dari battle; pesan itu dihapus, hanya "kandidat" (maks 12) yang tersisa. Crash saat masuk battle stage 01space/05zedan: f_81046198+0x84c, akses guest 0x18, r8=0x90480000 (blok [r8]=0x902100c0,[r8+4]=0x10,[r8+8]=0x18, isi 0xfefefefe) -> pola alokator sama dengan crash cheat unlock_stage_full; belum dipastikan terkait save atau stage.

## Boost, log 885ad878 (build d54100b)
Struct gauge DITEMUKAN (92acb9a0 dan 966a09f0) tetapi bergantian ditemukan/hilang tiap ~2 detik: tanda tangan ketat (w[7], w[11] bendera) berubah saat gauge dipakai, sehingga tick berhenti mengisi tepat ketika boost dipakai. Perbaikan: tick dan verifikasi thread memakai gb_loose (w[0]<=10000, w[1]=w[3]=w[8..10]=0); log "[boost] struct hilang <addr>: 16 kata" (maks 8) untuk melihat field yang berubah. Belum di-build.

## Boost, log 3dbeb5e7
Log kandidat: w[7]/w[11] BERBEDA antar unit (pemain kali ini 5555ff00/7f000101, sebelumnya aaaaaa00/aa000101), jadi tanda tangan lama gagal. Struct pemain tetap di 0x92acb9a0 (+ salinan heap); unit AI memakai w[12..15]=0.15f (3e19999a) sedangkan pemain 1.0f. Tanda tangan baru: w0<=10000,w1=w3=0,w4 float 0.5..1,w5=1.0f,w6<=3,w8..10=0,w12..15=1.0f; diuji pada 3 dump update: tepat 2 kecocokan (0x92acb9a0, 0x953909f0) dengan nilai 10000/3320/0. Belum di-build.

## Boost: isi ulang cepat
Pengguna melaporkan pengurangan gauge terlihat. Ditambah thread isi-ulang tiap 0,5 ms (selain tick per frame) agar pengurangan tidak sempat tampil. Belum di-build.

## Boost: pelacak nilai turun-terus
Dump memori tidak bisa dipakai saat boost ditahan (proses dump menjeda game). Ditambah thread pelacak (hanya saat unlimited_boost=true): tiap 50 ms menyalin jendela +-1 MB di sekitar struct pemain, menghitung kata (<=10000) yang terus turun selama ~3 detik, dan mencatat "[boost] turun-terus <addr> nilai=.. turun=.. naik=.." (maks 8 laporan). Dipakai untuk menemukan gauge "hidup" bila refill struct lama tidak terlihat saat boost ditahan. Belum di-build.

## Boost, log abb6b633 (stage 04broken, tanpa crash)
Struct ditemukan 8 (95ecce00 95ecda10, jarak 0xC10 = satu per unit); battle berjalan ~50 detik tanpa crash, tetapi tidak ada baris pelacak sehingga tidak jelas apakah build memuat pelacak/isi-ulang cepat. Ditambah log "[boost] pelacak aktif", "[boost] isi-ulang 0,5 ms aktif", "[boost] pelacak hidup: ..." dan kriteria turun-terus dilonggarkan (dec>=6, dec>2*inc). Dugaan: w[0] pada struct hanya menyimpan nilai saat boost tidak dipakai (cocok dengan pengamatan pengguna: isi ulang tertunda saat boost dipakai); gauge hidup ada di tempat lain. Belum di-build.

## Crash alokator (status 7 pada save)
Uji pengguna: save X (253 misi status 7) crash, Y (status 5 + bintang penuh) normal, Z (45 misi status 7) tetap crash; unit yang sama tetap crash -> bukan unit, bukan ambang 50 clear. Crash selalu di pool 16-byte halaman 0x90480000 (kepala daftar blok kosong +8 = 0x18, jumlah kosong 0x746-0x748), pemanggil berbeda-beda -> korupsi terjadi lebih awal. Ditambah thread pemantau "[pool]" yang mencatat saat header halaman itu pertama kali tidak valid (log berurutan dengan langkah loading). Belum di-build.

### Log pool (save X, build 1bd91b3)
Header 90480000 pertama kali rusak (kepala daftar kosong=0x18) pada 238018 ms, beberapa frame setelah game memuat `sim:01stg/04broken/01newyark/pattern01/01stg_04broken_01newyark_pattern01_event.tbb`; crash segera setelahnya (f_81046198+0x84c, pemanggil f_813BE2E4 <- f_812A6B8C). Pemantau v2 menelusuri seluruh daftar blok kosong tiap 0,1 ms dan mencatat blok terakhir yang valid + isi sekitarnya, serta apakah blok itu ada di daftar sebelumnya. Belum di-build.

### Log pool v2 (save X, build 1712cbf)
Daftar blok kosong pool 90480000 rusak pada 136614 ms (bukan saat memuat tbb), dekat DataSave ke-3 (swap#3669). Blok 90488b80 (kosong, diisi fefefefe) tertimpa 24 byte: 0x18 lalu 5 word nol -> next=0x18. Penanda "[pool] ... DataSave mulai/selesai daftar=N blok ok/RUSAK" ditambah di HLE DataSave untuk melihat apakah rusak sebelum/sesudah panggilan HLE. Belum di-build.

### Log pool v3 (save X, build ae6760e)
DataSave mulai/selesai pada 151018/151071 ms: daftar 2562 blok "ok" di keduanya; kerusakan baru tercatat pada 151627 ms (sekitar 0,5 detik setelah DataSave selesai, saat layar ADV/cerita). Jadi bukan HLE DataSave. Kerusakan identik tiap run (blok 90488b80, 768 blok terjangkau, header 90486220/0a48) -> bug deterministik di logika game (tulis 24 byte {0x18,0,0,0,0,0} ke blok yang sudah dibebaskan), bukan balapan. Penyebab asli (mengapa blok itu sudah bebas dibanding Vita) belum ditemukan. Penanggulangan: pool_watch_thread memotong daftar di blok valid terakhir dan menyesuaikan jumlah kosong (margin 8), hingga 50 kali; log "[pool] diperbaiki". Belum di-build, belum teruji.

### Log battle (save X, build 28326ed) — crash alokator teratasi dengan perbaikan pool
Pool rusak pada 131247 ms (blok 90488b90 tertimpa {0x18,0,0,0,0,0}), pemantau mencatat "[pool] diperbaiki: daftar dipotong di 90488b90, 770 blok, jumlah kosong=762" dan "daftar valid lagi"; game lalu masuk battle (stage 05zedan), selesai battle (PrxManager::Pop) dan menyimpan lagi tanpa crash. Penyebab asli kerusakan (blok bebas tertimpa game) tetap belum diketahui; ini penanggulangan.
Boost: struct hasil signature hanya 1 (92c7ef40/96313780, hilang) = salah deteksi. Pelacak menemukan kata yang terus turun di alamat tetap 92c73920 pada dua run (nilai 104->10->0 dan 28->0). Ditambah: log nilai maks + 12 kata sekitar dan pengisian ulang kandidat (maks 4) ke nilai maks. Belum di-build.

### Startup lambat
Belum ada data waktu per tahap. Ditambah log "[waktu]" di main_boot.c: lama memuat semua image ELF, init GXM, dan tiap module_start yang >=200 ms (serta eboot). Belum di-build.

### Tombol L/R
Laporan pengguna: L dan R tidak berfungsi. Pemetaan di switch_input.c tidak diubah sejak awal (L/ZL=0x100, R/ZR=0x200). Ditambah log "[input] L/R" (maks 30) saat bit L/R berubah untuk melihat apakah tombol sampai ke lapisan input. Belum di-build.

### Boost: akar masalah (log 9b0143d5)
Struct pemain 92ae4130 saat boost ditahan: w0=0x2094 (8340, turun), w1=5, w5=0x3fa00000 (1,25). Pelacak juga melihat w0 turun 6140->0 (turun=45 naik=0), jadi w0 ADALAH gauge hidup (dugaan "salinan tersimpan" salah). gb_loose/gb_sig mensyaratkan w1==0 dan w5==1,0 (nilai saat diam) sehingga struct gagal pemeriksaan tepat saat boost dipakai dan isi-ulang tidak jalan. Syarat w1/w5 (dan w6) dibuang. Belum di-build.
L/R: log [input] menunjukkan tombol L (vita=100) dan R (vita=200) sampai ke lapisan input; masalah L/R ada di sisi game.

### L/R tidak berfungsi — akar masalah
Eboot memakai sceCtrlPeekBufferPositive2, yang (vita-headers) mengikat tombol L/R ke SCE_CTRL_L1/R1 (0x400/0x800), bukan LTRIGGER/RTRIGGER (0x100/0x200). HLE lama mengirim 0x100/0x200 saja, jadi game tidak melihat L/R (menu sort, spesial L+segitiga/kotak). Perbaikan: varian "2" menambah bit 0x400/0x800 saat L/R (0x100/0x200) ditekan. Belum di-build.

### Cheat digabung: unlock_everything
unlock_all_gundam/unlock_all_stage/unlock_all_star/unlock_stage_full diganti satu kunci `unlock_everything` (sempat bernama unlock_all; kunci lama Senran "unlock_everything" dibuang dari daftar kunci usang loader config). Analisis: save Vita lengkap (data0000.bin 566884 B) = misi id 1..255 status 7 (id 55 = 15), bintang 2/2/2, flag event 0x4A564 id {1,5,8,12,13,15,18}=1, unit hanya 18 berstatus (0,1,38,41-44,52,81,99-107) -> status unit bukan satu-satunya penentu. Eboot: loop 0x81001E00 / 0x81001F38 membaca master unit di [0x8156B144] (+0xC jumlah, +8 array, entri 0x8C, kondisi buka halfword di entri+0x1C: 1 awal, 2 misi clear, 3 bintang) dan menulis status unit 1 bila kondisi 1; getter/setter unit sebenarnya 0x81001816/0x8100182C (alamat di peta save lama sedikit meleset). Cheat: saat berkas dibaca -> misi/bintang/flag + unit 0..107; thread latar tiap 2 detik membaca jumlah unit master di memori guest dan membuka semua unit (status 0 -> 2, koleksi 0x49EC4+id 1 -> 2). Belum di-build, belum teruji.

### Log 4 (Gundam-Switch_4.zip, build 596b1ab)
- unlock_everything jalan: "[cheat] unit master=108, 0 unit dibuka" (108 unit, id 0..107 sudah dibuka saat berkas dibaca).
- Boost: gauge nyata punya layout {maks=0x1000, nilai, 0, maks} (9027ea24: 3589->2876->2139, turun=60 naik=0). 4 slot kandidat sebelumnya terisi nilai lain (0x1333/0x333 dst, bukan boost). Kini kandidat hanya didaftarkan bila w[-1]==w[2]==maks (0x800..10000) dan nilai<=maks; slot 32; diisi ulang ke w[-1]; daftar direset tiap battle baru. Belum di-build.
- Startup: [waktu] muat 281 ELF 2254 ms, GXM 2524 ms; sisanya di dalam eboot (module_start eboot tidak kembali). Ditambah "[waktu] frame game N: ms sejak main" (N=1,30,60,...,900). Belum di-build.
- Bug visual (screenshot Force-Command/Area Search: panel UI hilang): terjadi pada adegan ADV yang sama dengan kerusakan pool (daftar rusak 403316 ms, setelah DataSave 403040 ms); dugaan: objek UI dibebaskan terlalu dini (use-after-free) -> panel tidak tergambar; penyebab asli belum diketahui. dump_memori=true aktif saat itu (L3+R3 menjeda renderer).

### Jejak thread saat pool rusak
- Dump log 4: tulisan 24 byte {0x18,0,0,0,0,0} di 0x9048f840 (melintasi 2 blok 16-byte), tidak ada penunjuk ke blok itu di heap; hanya satu halaman pool dengan header 0x902100c0. Fungsi free pool tidak ketemu di eboot lewat pola memset 0xfe / header halaman / konstruktor 0x18.
- Ditambah gundam_stack_snapshot (switch_hang.inc): saat pemantau pool mendeteksi daftar rusak, semua thread dijeda sebentar dan jejak fungsi guest (f_XXXXXXXX+off) ditulis ke log dengan awalan "[pool-jejak]". Fungsi di jejak itu = kandidat penulis. Belum di-build.

### Startup: rincian waktu muat ELF
- Ditambah log "[waktu] image pertama ... ms (termasuk alokasi+nol 896 MB memori guest)" dan "[waktu] image lambat <nama>: N ms" (>=40 ms) di main_boot.c, supaya terlihat apakah 2,25 s itu dari memset jendela guest 896 MB (rt_load_image_checked), baca file SD (281 berkas), atau relokasi m2c. Optimasi menunggu angka ini; memset tidak dibuang karena memori guest harus nol dan belum terbukti aman.

### Log 0267ab4d (build 368bebf)
- Boost: selama battle (137-445 s) tidak ada baris [boost] sama sekali. Penyebab: pelacak hanya jalan bila gb_count>0 (struct acuan lama {10000,0,0,0,...}); di battle struct itu tidak ditemukan -> gb_count=0 -> pelacak diam. Gauge baru terisi di luar battle (9027e624, 9027ea24, 9027d024...). Perbaikan: gb_scan2 memindai heap langsung untuk layout {ffffffff,0,0,maks,NILAI,0,maks,0,ffffffff x4} (maks 0x800..10000) tiap 2 s (6 s bila sudah ada), gb_fill_thread memverifikasi layout lagi sebelum menulis, lokasi tercatat "[boost] pola gauge ditemukan".
- Pool: deteksi di 69102 ms ternyata transien (thread utama sedang di f_810467F6 = alokator, daftar valid lagi segera). Pemantau kini membaca ulang setelah 300 us; hanya kerusakan yang bertahan yang dijejak/diperbaiki. Penghitung laporan direset tiap kerusakan sehingga kejadian asli (445 s, 458 s: "diperbaiki") ikut dijejak (maks 6 jejak).
- Startup: 8535 ms sampai frame 1 (ELF 2238 ms, GXM 2511 ms sejak main, sisa ±6 s inisialisasi game); memset 896 MB tidak masalah (image pertama 167 ms). Frame 1->300 = 11 s dengan 30 fps tetap: urutan logo dibatasi waktu game, bukan CPU. Pemuatan 281 ELF = 8 ms/berkas (latensi per berkas).

### Pelacak amunisi
- Config baru trace_ammo (DIAGNOSTICS, bawaan false): ammo_trace_thread menyalin jendela +-1 MB di sekitar gauge boost (gb2_addr[0]) tiap 50 ms dan mencatat "[amunisi] kandidat" untuk kata 16-bit 0..999 yang turun tepat 1 (2..40 kali per ~3 detik), hampir tanpa perubahan lain; naik = isi ulang. Cheat unlimited_ammo menunggu alamat yang terbukti.
- Garis tipis di wajah (layar ADV, resolution=1.50): dugaan: tepi bilinear potongan sprite yang bertumpuk saat render diperbesar non-bulat (surface_sync juga hanya untuk resolution bulat). Belum diperbaiki; menunggu uji resolution=1.0 untuk memastikan.

### Garis tipis sprite (resolution != 1.0)
- Dikonfirmasi pengguna: normal di resolution 1.0. Dua percobaan lewat config (bawaan mati), berlaku hanya bila resolution != 1.0 dan hanya untuk tekstur berformat beralfa, tanpa mipmap, filter linear (texture.cpp configure_sampler): sprite_clamp = clamp-to-edge (cegah bilinear wrap ke sisi seberang potongan); sprite_nearest = filter point (cegah campuran dengan texel luar potongan). Belum teruji; hasil menentukan perbaikan permanen.

- Permintaan pengguna: sprite_nearest dihapus permanen; sprite_clamp dihapus dari config.ini dan clamp-to-edge kini selalu aktif (hanya saat resolution != 1.0, tekstur beralfa tanpa mipmap berfilter linear).

### Garis sprite masih ada (build 90a4223)
- Bug di perbaikan clamp: kunci cache sampler (compact_repr, texture/cache.cpp) tidak memuat format tekstur, jadi sampler hasil perbaikan dipakai bersama tekstur lain berkeadaan sama dan sebaliknya. Ditambah bit 25 "format beralfa" ke kunci (compact_repr dibuat |=).
- Ditambah log "[sampler] fmt=.. mips=.. mag=.. min=.. u=a->b v=a->b" (maks 60 baris, hanya resolution != 1.0) untuk melihat format/keadaan sampler yang tidak tercakup.

### Log 67d11e82 (build lama 368bebf/f7f7659, tanpa [sampler])
- Pemindai gauge menemukan 22-64 lokasi (semua unit memakai layout yang sama); batas 64 sempat tercapai (line "64 lokasi"), jadi gauge pemain bisa terpotong. Batas dinaikkan ke 512. Pengisian terbukti jalan: 9027ea24 terbaca 3186/4096 lalu 4096/4096 di pindai berikutnya.
- Log ini hanya sampai ±70 detik (menu), belum ada adegan ADV/battle; garis sprite belum bisa dinilai.

### Build gagal (logs_131592359596.zip, commit 82b30f5)
- texture.cpp:649 "missing terminating \" character": fprintf [sampler] memakai "\n" di string Python non-raw sehingga jadi baris baru sungguhan di C++. Diperbaiki jadi "\\n" di port_runtime.py; hasil patch diperiksa: baris fprintf utuh.

- Permintaan pengguna (build 8330965): garis sprite tetap ada, jadi add_sprite_fix dihapus total (clamp, bit format di cache sampler, log [sampler]). cache.cpp dan texture.cpp hanya memuat patch lama (dump TGA dan log tekstur dimatikan); tidak ada sisa kode sprite. Garis hanya hilang di resolution=1.0; penyebab belum diketahui.

- Log 1ccadf5d: trace_ammo=false (tidak ada [amunisi]). Pelacak boost kini berjangkar di pola gauge (gb2), bukan struct lama yang tidak ada di battle; daftar kandidat tidak direset saat jendela pindah. Jejak pool: thread utama di f_8105F166/f_8100AE5C/f_8100B0DC, thread NU::Draw::RequestManager di f_8109743E/f_8108B014 (belum dianalisis lebih jauh, belum terbukti penulis).

- Log 2fb94053 (trace_ammo=true): gauge boost hidup di 91d7585c berpola {15,fffffe91,0,1000,VALUE,0,1000,0,ffffffff*4}; gb_sig2 lama menuntut w[-4]==ffffffff dan w[-3]==0 sehingga tidak cocok -> tidak diisi. Syarat itu dibuang. Kandidat [amunisi] 16-bit hanya header pool/penghitung kecil (bukan amunisi); jendela pelacak amunisi dibuat tetap 0x90200000..0x90400000 (tidak lagi berpindah mengikuti gb2).

- Video battle: HUD senjata menampilkan angka 4 (rifle, maks 5), 1 (saber), 100 (senjata ke-3), tiap angka dengan bar. Ditambah pelacak [amunisi3]: cari tripel kata {X(1..5),1,100} (jarak 1..4 kata) di heap tiap 10 s, lapor tiap X yang berubah (maks 400 baris). Pelacak 16-bit lama tetap.
- [amunisi3]: batas X dilonggarkan 1..99 (maks amunisi berbeda tiap unit), cap 20000 tripel, 600 baris.

## Link skill / level unit (analisis eboot, belum ada perubahan kode)
- Level unit = fungsi dari EXP di slot unit save: offset 0x25C + id*0x4C + 0x04 (s32). Getter 0x81001842, setter 0x81001858, tambah 0x8100186E. Maks EXP 1000 (0x3E8).
- Fungsi hitung level: 0x81005378(master, tipe_pertumbuhan, exp) -> 1..6; tipe diambil dari byte master unit (+0x29 pada rekaman 0x8C). 6 = MAX.
  tipe 1: batas level 2..6 = exp 200/400/600/800/1000; tipe 2: 100/200/300/400/1000; tipe 3: 600/700/800/900/1000; tipe 0: selalu level 1.
- 5 link skill = level 2,3,4,5,MAX(6) sesuai keterangan pengguna. Data efek ada di Common/CharacterLinkEffect.mbb (indeks master 21; file ada di psarc, tidak ada di repo/eboot), aset visual chr/Unit/%s/Link/link.gtx|g3pt.
- Semua tipe mencapai MAX pada exp 1000 -> menulis exp=1000 pada unit membuka seluruh link skill (belum diuji; hubungan level->link skill belum dibuktikan lewat kode pemakai CharacterLinkEffect).
- Save contoh: unit 0 exp=0x51 (81), unit 4 exp=5, lainnya 0.
- Cheat max_unit_level (CHEAT, default false): EXP semua unit master = 1000 (saat save dibaca id 0..107 + thread tiap 2 s) -> level MAX, link skill terbuka; belum ter-build/teruji.
- Cheat max_gp: dua nilai mata uang di save: +0x228 (maks 999999999, add 0x81001652) dan +0x4A4F0 (maks 1000000000, add 0x81001C58); mana yang berlabel GP di UI belum dipastikan, keduanya diisi penuh. Belum ter-build/teruji.
- max_gp kini numerik: false = mati, angka = jumlah GP yang dijaga (maks 999999999); parser kunci numerik di switch_setup.c (cfg_numeric/parse_cfg/cfg_text), diuji terpisah di host.
- max_gp diganti nama menjadi unlimited_gp (config.ini lama dengan max_gp diabaikan; kunci baru ditambahkan otomatis).

## Persiapan pemangkasan beban CPU renderer
- Log 2fb94053 (battle, 30 fps terkunci): thread renderer 14-17 ms/frame dari 33,8; rinci: draw=5,9 state=8,9 sync-surface=1,3 (draw/frame 289-416, ~21 us state per draw). Thread game jalur draw hanya 2,3 ms. CPU: renderer 58-61%, NU::Draw::RequestManager 25%, CRI Atom 5-16%.
- Terbesar = perintah SetState (handle_set_state, state_set.cpp). Ditambahkan add_state_perf (diagnostik saja): log "[perf-state]" tiap 20 s (ms/detik dan jumlah/detik per jenis state: program, texture, uniform_buffer, ...) bila perf_report aktif. Langkah berikut: pangkas state yang terbukti dominan (mis. lewati state identik berulang) berdasarkan log ini.
- Memori hampir habis (proses terpesan 3185/3189 MB, malloc 2091 MB) dicatat sebagai risiko terpisah.
- Label pemangkasan ditambahkan di kode dan docs/KODE_DILINDUNGI.md (FIX-BUG / CHEAT dilindungi; diagnostik boleh dipangkas).
- trace_ammo dan seluruh pelacak amunisi (ammo_trace_thread, at3_*) dihapus dari source atas perintah pemilik; cheat amunisi dibatalkan.

- ATURAN PENGUKURAN (perintah pemilik): semua pengukuran performa dan optimasi dilakukan pada resolusi 1.5 (bawaan). Dilarang menyarankan menurunkan resolusi untuk meringankan beban GPU/CPU; itu bukan optimasi. Opsi resolution tetap ada dan tetap ditulis di config.ini (bukan terkunci). Pengunci resolusi (d101750) dibatalkan lewat revert.

## Log 59f6181b (resolusi 1.5, profil_pc=true, max_unit_level=true)
- [perf-state] pada battle: SEMUA beban SetState berasal dari texture = 200-233 ms/detik (4000-5500 set/detik, ~44 us per set); program/uniform/vertex/cull/depth masing-masing <= 8 ms/detik. Profil renderer: XXH3_hashLong 6,4% sampel (hash data tekstur). Penyebab: pemetaan memori "Disabled" -> tiap tekstur di-hash ulang tiap generasi hash; generasi dinaikkan oleh hampir semua perintah non-draw/non-state (SetContext dll; 14 render pass per frame di battle).
- Tambahan add_hash_lazy: config texture_hash_hemat (PERFORMANCE, bawaan true): perintah yang pasti tidak menulis memori guest tidak menaikkan generasi. [perf-state] kini menampilkan "invalidasi-hash: jalan/lewat per detik". Belum ter-build/teruji. Pembanding: texture=... ms/detik dengan true vs false.
- Catatan lain: profil_pc=true menyala di log ini (memperlambat; ukuran perf tidak murni); "[save] buka data0000.bin gagal (errno 5)" sekali saat startup lalu pulih; frame game 1 pada 8613 ms sejak main.

## Pemborosan non-grafis (log 59f6181b)
- Log boot: 281 modul x 2 baris ("[boot] module_start ...") ditulis satu per satu ke SD (stderr tanpa buffer) oleh thread utama; profil 30 detik pertama: utama 7,8% sampel di fsFileWrite (~2,3 s) dan 5% di fsFileRead. Baris sukses dibuang; dicatat hanya modul gagal, modul >= 200 ms dan "[boot] module_start eboot (game mulai: N ms sejak main)". Hasil bisa dibandingkan lewat "frame game 1" (8613 ms sebelumnya) dan [prof-tunggu] fsFileWrite.
- Lonjakan frame dengan draw sangat sedikit (draw <= 60: 13 lonjakan, 2083 ms; contoh 460 ms di swap#2808 bertepatan dengan 20 baris "[modul] muat ...suprx") = sisi game/pemuatan modul, bukan renderer (panduan bagian 4E). Belum ditangani.
- panduan_psvita.zip (2803b1cf) identik byte-per-byte dengan panduan_psvita.zip sebelumnya (364bab7d): tiga berkas, tidak ada isi baru.
- texture_hash_hemat (add_hash_lazy) DIHAPUS atas perintah pemilik; perf-state kembali tanpa hitungan invalidasi.

- unlimited_boost dan seluruh kodenya dihapus atas perintah pemilik (gb_sig/gb_sig2/gb_scan2/gb_thread/gb_fill_thread/gb_trace_thread, entri config, hook di tick). Tidak ada pelacak lain yang dipakai cheat lain. switch_boost_tick diganti nama menjadi gundam_frame_tick (hook swap yang memulai pool_watch dan thread cheat). resolution ditulis/dilog dengan %g (1.5).
