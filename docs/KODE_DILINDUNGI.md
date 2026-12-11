# Kode yang dilindungi dari pemangkasan

Aturan: sebelum membuang kode demi performa/kebersihan, cek label di sumber dan daftar ini.
Label di kode: `[PROTEKSI: FIX-BUG]`, `[PROTEKSI: CHEAT]`, `[PROTEKSI: CHEAT-RISET]`, `[BOLEH-DIPANGKAS: ...]`, `[PEMANGKASAN: boleh diperluas]`.
Hanya yang berlabel BOLEH-DIPANGKAS atau PEMANGKASAN yang boleh disentuh pemangkasan.

## FIX BUG (jangan dipangkas)
| Item | Lokasi | Fungsi |
|---|---|---|
| pool_walk, pool_watch_thread | tools/hle_gundam_cheat.inc | perbaiki daftar bebas pool 0x90480000 yang rusak (use-after-free game) |
| remove_cheats, remove_parallel | tools/port_runtime.py | buang menu cheat Senran dan opsi parallel (layar berkedip) |
| fix_logging | tools/port_runtime.py | satu kunci log; LOG_*_ONCE benar-benar sekali |
| lock_surface_sync, add_surface_sync | tools/port_runtime.py | surface sync permanen (badan Mobile Suit hilang acak) |
| add_config_log | tools/port_runtime.py | pembaca config.ini tangguh (BOM, huruf besar, kutip) |
| add_m2c_rebase | tools/port_runtime.py | modul m2c_* dengan alamat unik |
| move_shaders, load_shader_cache | tools/port_runtime.py | cache shader di folder yang benar |
| switch_boost_tick | tools/hle_gundam_cheat.inc | memulai pool_watch (fix) dan thread cheat tiap frame |
| pemetaan tombol L/R (varian "2") | tools/hle_gundam.c | L/R fisik -> SCE_CTRL_L1/R1 |
| HLE lain (kernel, io, alokator, audio, memdump) | tools/hle_gundam*.c/.inc | seluruh isi dianggap fix; jangan dipangkas tanpa analisis |
| penghapusan ELF stub ai/mot dan jalur ELF `<aset>/Gundam-Switch/PCSE00915/elf/` | tools/port_runtime.py, hle_gundam.c | perintah pemilik, tetap berlaku |

## CHEAT (jangan dipangkas)
| Config | Lokasi | Catatan |
|---|---|---|
| unlock_everything | gundam_cheat_apply, gundam_unlock_units_thread | stage clear, bintang, unit terbuka |
| max_unit_level | gundam_cheat_apply, gundam_maxlevel_thread | EXP unit 1000 (level MAX, link skill) |
| unlimited_gp | gundam_cheat_apply, gundam_gp_thread, parser numerik (cfg_numeric/parse_cfg/cfg_text di add_unlock_cheat) | false = mati, angka = jumlah GP |
| unlimited_boost | gb_sig/gb_sig2/gb_scan2/gb_thread/gb_fill_thread | pemindai pola gauge + pengisi 0,5 ms |
| dump_memori | add_mem_dump, hle_gundam_memdump.inc | alat riset cheat; L3+R3 |

## BOLEH DIPANGKAS (diagnostik)
gb_trace_thread, gundam_stack_snapshot dan pemanggilnya ([pool-jejak]) setelah bug pool selesai,
add_state_perf ([perf-state]), add_input_log, add_save_log, add_mem_report, adapt_profiler, add_obj_cache, log [waktu] di switch_boost_tick.
Pelacak amunisi (trace_ammo) sudah dihapus dari source atas perintah pemilik; cheat amunisi tidak dikerjakan.

## Aturan pengukuran
Pengukuran dan optimasi performa selalu pada resolusi 1.5. Jangan pernah menyarankan menurunkan resolusi sebagai cara meringankan beban; resolusi tetap bisa diatur pemain di config.ini.
Pemain bebas menaikkan resolusi. Targetnya: game tetap ringan di resolusi berapa pun. Jangan protes atau menyarankan menurunkan resolusi; bila beban naik, optimalkan kodenya.
