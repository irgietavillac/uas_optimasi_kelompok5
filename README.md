# Optimasi Biaya Distribusi Beras (NWC, Least Cost, VAM, IVAM + MODI)

Aplikasi Streamlit untuk membandingkan empat metode solusi awal masalah transportasi dan
menguji optimalitasnya dengan MODI. Replikasi Bahri dkk. (2024), Perum Bulog Divre Sumatera Barat.

## Menjalankan di komputer

    pip install -r requirements.txt
    streamlit run app.py

## Files

- `app.py`: tampilan (tab Data, tiap metode, Perbandingan, Tentang)
- `transportasi.py`: perhitungan NWC, Least Cost, VAM, IVAM, MODI, dan pengukuran waktu
- `Data_uas_optimasi.csv`: data contoh (2 gudang x 31 kecamatan)
- `.streamlit/config.toml`: tema warna

Format file sendiri (CSV atau Excel): baris = sumber, kolom = tujuan
