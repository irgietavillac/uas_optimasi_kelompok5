# Optimasi Biaya Distribusi Beras (NWC, Least Cost, VAM, IVAM + MODI)

Aplikasi Streamlit untuk membandingkan empat metode solusi awal masalah transportasi dan
menguji optimalitasnya dengan MODI. Replikasi Bahri dkk. (2024), Perum Bulog Divre Sumatera Barat.

## Menjalankan di komputer

    pip install -r requirements.txt
    streamlit run app.py

## Deploy ke Streamlit Community Cloud

1. Unggah semua file di folder ini ke repositori GitHub (letakkan di root repositori).
2. Di share.streamlit.io pilih repositori tersebut, file utama `app.py`.

## Berkas

- `app.py`: tampilan (tab Data, tiap metode, Perbandingan, Tentang)
- `transportasi.py`: perhitungan NWC, Least Cost, VAM, IVAM, MODI, dan pengukuran waktu
- `Data_uas_optimasi.csv`: data contoh (2 gudang x 31 kecamatan)
- `.streamlit/config.toml`: tema warna

Format file sendiri (CSV atau Excel): baris = sumber, kolom = tujuan, satu kolom berlabel `Supply`
(atau Penawaran, Kapasitas, Pasokan) dan satu baris berlabel `Demand` (atau Permintaan, Kebutuhan).
Pemisah koma, titik koma, atau tab dikenali otomatis; angka boleh `12.825` atau `12,5`; tabel yang diputar
juga dikenali. Masalah yang tidak seimbang otomatis diberi sumber atau tujuan dummy.
