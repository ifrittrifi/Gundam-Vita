# Arah port: rekompilasi statis (referensi SenranEV-Vita)

Kode ARMv7 diterjemahkan ke C lalu dikompilasi untuk AArch64; import Sce* diganti HLE;
grafis GXM lewat kode Vita3K di atas Vulkan (NVK, MesaBO2-Switch). Logika game tidak ditulis ulang.
Ini menggantikan rencana "native reimplementation" di awal. Kelayakan untuk Gundam belum terbukti.

| Bagian | Sumber | Status untuk Gundam |
|---|---|---|
| Persiapan ELF, rekompiler, penaut | SenranEV `TOOLS/` | belum dijalankan pada dump |
| HLE Sce* | SenranEV `TOOLS/recomp/hle` | import Gundam belum diketahui |
| GXM → Vulkan | SenranEV `THIRD_PARTY/vita3k`, `SOURCE/PLATFORM` | belum diadaptasi |
| Driver dan runtime Vulkan | MesaBO2-Switch | NRO uji disiapkan, belum dibangun |

Ambil referensi: `sh tools/fetch_reference.sh`.

## Perbedaan utama: modul dinamis

Analisis SenranEV tidak menemukan kode game di luar eboot. Gundam punya ratusan `.suprx`
di `40msc` dan `50ai`. Yang dibutuhkan:

1. Alamat dasar unik per modul — `tools/rebase_modules.py` (teruji sintetis).
2. HLE `sceKernelLoadStartModule`/`StopUnload`: salin ulang segmen data, panggil `module_start`. Belum ada.
3. Penautan ratusan modul: periksa bentrok nama modul/berkas keluaran di rekompiler dan penaut. Belum diperiksa.
4. Pastikan rentang 0x84000000–0x8F000000 tidak dipakai heap runtime. Belum diperiksa.

## Syarat masukan

Rekompiler butuh ELF polos (terdekripsi) dari dump milik sendiri. Repo ini tidak menyediakan dekripsi.
Jangan commit ELF, SELF, atau kode hasil rekompilasi.

## Lisensi

SenranEV: GPL-2.0 (kode Vita3K). MesaBO2: MIT, dengan `elf_stubs.c` dan SDK berasal dari proyek GPL-3.0.
Periksa kecocokan lisensi sebelum membagikan NRO.
