#!/bin/sh
# Dump ELF terdekripsi -> kode C + runtime siap build.
# Pakai: tools/ci/recompile.sh <folder_dump> <folder_kerja_baru>
# Hasil adalah turunan kode game: jangan di-commit atau diunggah ke tempat publik.
set -eu
R=$(cd "$(dirname "$0")/../.." && pwd); DUMP=$1; W=$2
REF=$R/vendor/senran
[ -e "$W/gen" ] && { echo "$W/gen sudah ada; pakai folder baru"; exit 1; }
mkdir -p "$W/gen"
python3 "$R/tools/patch_armrecomp.py" "$REF/TOOLS/recomp" "$W/tools"
# urutan = urutan module_start; eboot terakhir
# struktur dump/ = struktur game: dump/eboot.elf, dump/sce_module/<lib>.elf, dump/40msc/prx/release/<grup>/m2c_mot_*.elf,
# dump/50ai/unit/prx/release/<grup>/m2c_ai_*.elf, dump/50ai/rts/prx/release/<bab>/m2c_rts_ai_*.elf
# Folder kerja ELFDIR hanya berisi tautan (nama m2c_* unik) agar alat rebase membaca satu daftar; file di dump/ tidak dipindah.
ELFDIR=$W/m2c_src; mkdir -p "$ELFDIR"
find "$DUMP" -name 'm2c_*.elf' -exec ln -sf {} "$ELFDIR/" \;
LIBS=$R/tools/ci/lib_bases.txt   # pustaka di dump/sce_module yang digeser ke alamat tetap
for l in $(grep -v '^#' "$LIBS" | cut -d' ' -f1); do ln -sf "$DUMP/sce_module/$l.elf" "$ELFDIR/"; done
M2C=$(cd "$ELFDIR" && ls m2c_*.elf | sed 's/\.elf$//')
# hanya modul yang tercantum di m2c_aktif.txt yang direkompilasi (alamat dasar tiap modul tetap, tidak bergantung pilihan)
LIST=${M2C_AKTIF:-$R/tools/ci/m2c_aktif.txt}; case $LIST in /*) ;; *) LIST=$R/$LIST ;; esac
if [ -f "$LIST" ]; then
    PICK=""
    for m in $M2C; do
        ok=""
        for pat in $(grep -v '^#' "$LIST"); do
            case $pat in
                !*) case $m in ${pat#!}) ok=""; break ;; esac ;;   # pola dengan awalan ! = kecualikan
                *) case $m in $pat) ok=1 ;; esac ;;
            esac
        done
        [ -n "$ok" ] && PICK="$PICK $m"
    done
    M2C=$PICK
fi
# modul m2c semuanya berbasis 0x81000000: beri alamat unik (0x82100000 ke atas, di atas akhir eboot 0x8207CF30); pemuat runtime melakukan hal yang sama
python3 -I "$R/tools/m2c_rebase.py" "$ELFDIR" "$W/rb" "$LIBS"
elf_of() { case $1 in m2c_*) echo "$W/rb/$1.elf" ;; eboot) echo "$DUMP/eboot.elf" ;; *) if [ -f "$W/rb/$1.elf" ]; then echo "$W/rb/$1.elf"; else echo "$DUMP/sce_module/$1.elf"; fi ;; esac; }
# libSceFt2 belum bisa diproses vita_elf_prep (format relokasi 3), jadi belum ikut
MODS="libc libfiber libult libfios2 libSceJson libface libsmart $M2C eboot"
ARGS=""
for m in $MODS; do
    echo "== $m"
    if ! python3 "$REF/TOOLS/vita_elf_prep.py" "$(elf_of $m)" "$W/w_$m" --nid-db "$REF/THIRD_PARTY/vita-headers/db" > /dev/null 2>&1; then
        case $m in
            m2c_*) echo "LEWAT $m: ELF belum terdekripsi atau rusak"; continue ;;
            *) echo "GAGAL $m"; exit 1 ;;
        esac
    fi
    stop=""; extra=""; flag=""
    case $m in
        eboot) sed -i 's/^name\tmain$/name\teboot/' "$W/w_$m/module.txt"
               stop="--stop-address=0x$(sort "$W/w_$m/imports.tsv" | head -n 1 | cut -f 1)"
               ;;
        libc) extra="--override 8032BA18,8032BA28,8032BA38,8032BA48,8032BA58"; flag=":fallback:nostart" ;;
        libfiber) extra="--override 80481000,80481064,80481098,804810B0,804810E4 --setjmp 80481098" ;;
    esac
    llvm-objdump -d --triple=thumbv7a-none-eabi --mcpu=cortex-a9 --mattr=+neon,+vfp3,+fp16 $stop "$W/w_$m/linked.elf" > "$W/w_$m/raw.s"
    python3 "$W/tools/armrecomp.py" "$W/w_$m" "$W/o_$m" $extra > /dev/null
    cp "$W/o_$m"/recomp_*_[0-9]*.c "$W/gen/"
    ARGS="$ARGS $W/w_$m:$W/o_$m$flag"
done
python3 "$REF/TOOLS/recomp/recomp_link.py" "$W/link" $ARGS
python3 "$R/tools/port_runtime.py" "$REF" "$W/rt" "$W/link"
cp "$W"/link/* "$W/gen/"
