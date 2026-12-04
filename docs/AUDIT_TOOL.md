# Menjalankan audit executable, modul, dan PSARC

Di Termux:

```sh
pkg install python git
termux-setup-storage
cd Gundam-Vita
python tools/vita_audit.py /storage/emulated/0/AGUNDAM/PCSE00915 reports
```

Keluaran:

- `reports/SUMMARY.md` — ringkasan.
- `reports/modules.json` — header, hash, import/export (nama library dan NID) tiap modul.
- `reports/psarc.json` — header dan daftar nama/ukuran file PSARC.

Laporan hanya berisi metadata, tanpa kode atau aset game.

## Batasan

- Skrip tidak mendekripsi apa pun. SELF atau TOC terenkripsi hanya dilaporkan.
- Baru diuji dengan data sintetis, belum dengan dump asli. Tata letak struktur
  perlu divalidasi terhadap hasil nyata (referensi: `self.h` vita-toolchain,
  UVLoader; tata letak import dan PSARC belum dicocokkan ulang dengan referensi).
- NID belum diterjemahkan menjadi nama fungsi.
