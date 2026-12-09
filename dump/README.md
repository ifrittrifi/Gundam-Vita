# dump/

ELF terdekripsi dari dump milik sendiri, hanya untuk build CI. Berisi kode berhak cipta:
repo ini harus tetap privat.

Struktur folder sama dengan game (jangan digabung):

- `eboot.elf`
- `sce_module/` : eboot.elf (salinan), libc, libfiber, libfios2, libult, libSceJson, libSceFt2, libface, libsmart
- `40msc/prx/release/<grup>/m2c_mot_*.elf`
- `50ai/unit/prx/release/<grup>/m2c_ai_*.elf`
- `50ai/rts/prx/release/<bab>/m2c_rts_ai_*.elf`
- `sce_sys/about/right.elf`

Di SD, folder `Gundam-Switch/PCSE00915/elf/` harus berisi struktur yang sama persis (hanya jalur ini yang dibaca game).
