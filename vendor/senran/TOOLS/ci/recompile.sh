#!/bin/sh
# recompile.sh — dump modul terdekripsi → kode C siap build.
# Pakai: TOOLS/ci/recompile.sh <folder_dump> <folder_kerja> <folder_vita-headers>
#   Hasil di <folder_kerja>/gen adalah turunan kode game: jangan di-commit atau diunggah ke tempat publik.
set -eu
R=$(cd "$(dirname "$0")/../.." && pwd); DUMP=$1; W=$2; VH=$3
mkdir -p "$W/gen"
# GLSL hasil dump perangkat (opsional, folder shaders/ di repo dump) untuk uji kompilasi uam (port deko3d)
[ -d "$DUMP/shaders" ] && cp -r "$DUMP/shaders" "$W/shaders"
# libSceJson: dimuat game saat masuk menu online (Shinobi Dojo); ditautkan bila ada di dump
JSON=""
if [ -f "$DUMP/libSceJson.elf" ]; then JSON=libSceJson; else echo "peringatan: $DUMP/libSceJson.elf tidak ada; fungsi SceLibJson tidak tersedia (menu online akan berhenti)"; fi
# librudp + adhoc_matching: modul firmware untuk lobi Local Wireless; dipakai hanya bila keduanya ada di dump
ADHOC=""
if [ -f "$DUMP/librudp.elf" ] && [ -f "$DUMP/adhoc_matching.elf" ]; then ADHOC="librudp adhoc_matching"; else echo "peringatan: $DUMP/librudp.elf atau adhoc_matching.elf tidak ada; dipakai stub bawaan"; fi
for m in libc libfiber libult $JSON $ADHOC eboot; do
    [ -f "$DUMP/$m.elf" ] || { echo "tidak ada: $DUMP/$m.elf"; exit 1; }
    echo "== $m"
    python3 "$R/TOOLS/vita_elf_prep.py" "$DUMP/$m.elf" "$W/w_$m" --nid-db "$VH/db"
    stop=""
    # kode eboot berakhir di stub import pertama; alamatnya berbeda tiap versi game
    [ "$m" = eboot ] && stop="--stop-address=0x$(sort "$W/w_$m/imports.tsv" | head -n 1 | cut -f 1)"
    llvm-objdump -d --triple=thumbv7a-none-eabi --mcpu=cortex-a9 --mattr=+neon,+vfp3,+fp16 $stop "$W/w_$m/linked.elf" > "$W/w_$m/raw.s"
    if [ "$m" = libfiber ]; then
        python3 "$R/TOOLS/recomp/armrecomp.py" "$W/w_$m" "$W/o_$m" --override 80445000,80445064,80445098,804450B0,804450E4 --setjmp 80445098
    elif [ "$m" = libc ]; then
        python3 "$R/TOOLS/recomp/armrecomp.py" "$W/w_$m" "$W/o_$m" --override 8032A9C4,8032A9D4,8032A9E4,8032A9F4,8032AA04
    elif [ "$m" = eboot ]; then
        # 810BF528 (init gauge) dan 810C02E4 (ubah stok ninpou) (dibungkus untuk cheat infinite_ninpou, hle_cheat_ninpou.c)
        python3 "$R/TOOLS/recomp/armrecomp.py" "$W/w_$m" "$W/o_$m" --wrap 810BF528,810C02E4
    else
        python3 "$R/TOOLS/recomp/armrecomp.py" "$W/w_$m" "$W/o_$m"
    fi
done
# urutan = urutan module_start
python3 "$R/TOOLS/recomp/recomp_link.py" "$W/link" "$W/w_libc:$W/o_libc:fallback:nostart" "$W/w_libfiber:$W/o_libfiber" "$W/w_libult:$W/o_libult" ${JSON:+"$W/w_libSceJson:$W/o_libSceJson"} ${ADHOC:+"$W/w_librudp:$W/o_librudp" "$W/w_adhoc_matching:$W/o_adhoc_matching"} "$W/w_eboot:$W/o_eboot"
cp "$W"/o_*/recomp_*_[0-9]*.c "$W"/link/* "$W/gen/"
