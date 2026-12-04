#!/bin/sh
# Ambil referensi pada commit yang dipin ke third_party/ref (diabaikan git).
# Folder dump/ milik referensi sengaja TIDAK di-checkout.
set -eu
D=$(cd "$(dirname "$0")/.." && pwd)/third_party/ref
get() { # nama url commit
    [ -d "$D/$1" ] && { echo "sudah ada: $D/$1"; return; }
    git init -q "$D/$1"
    git -C "$D/$1" remote add origin "$2"
    git -C "$D/$1" sparse-checkout set --no-cone '/*' '!/dump/'
    git -C "$D/$1" fetch -q --depth 1 --filter=blob:none origin "$3"
    git -C "$D/$1" checkout -q FETCH_HEAD
    echo "siap: $D/$1"
}
get senranev https://github.com/ifrittrifi/SenranEV-Vita 2192e5e9e08f2f22d695528307660734f242f246
get mesabo2 https://github.com/ifrittrifi/MesaBO2-Switch 39cdbe147eee9a29358e19f314d29b9f1cd9356b
