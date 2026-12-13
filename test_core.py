from transportasi import *  
p = baca_csv("Data_uas_optimasi.csv")  # baca data contoh
print(p.catatan, p.m, p.n)  # cetak catatan penyeimbangan, jumlah sumber, jumlah tujuan
h = selesaikan(p, ulang_waktu=5)  # jalankan 4 metode + MODI (waktu diukur 5 kali agar cepat) -> {nama: Hasil}
lp = biaya_linprog(p)  # biaya optimal pembanding dari rujukan
print(tabel_perbandingan(h, lp).to_string())  # cetak tabel perbandingan metode
print("linprog", f"{lp:,.0f}")  # cetak biaya optimal linprog
# pengecekan nilai hasil perhitungan 
assert abs(h["IVAM"].biaya_awal - 124149070) < 1e-6  # biaya solusi awal IVAM = Rp124.149.070
assert abs(h["NWC"].biaya_awal - 126868230) < 1e-6  # biaya solusi awal NWC = Rp126.868.230
assert abs(h["Least Cost"].biaya_awal - 124257250) < 1e-6  # biaya solusi awal Least Cost = Rp124.257.250
assert all(abs(x.biaya_opt - lp) < 1e-3 for x in h.values())  # semua metode setelah MODI berakhir di biaya optimal yang sama dengan linprog
assert h["NWC"].iterasi_modi == 17 and h["Least Cost"].iterasi_modi == 2  # jumlah iterasi MODI: NWC = 17, Least Cost = 2
# Coba fungsi tampilan (hanya dicetak, tanpa pengecekan nilai)
print(tabel_modi(p, h["Least Cost"].hist).to_string())  # tabel iterasi MODI metode Least Cost
print(penjelasan_iterasi(p, h["Least Cost"].hist[0])[:600])  # 600 karakter pertama penjelasan iterasi pertama
print(tabel_alokasi(p, h["IVAM"].X0).tail(3).to_string())  # 3 baris terakhir tabel alokasi solusi awal IVAM
print(ringkasan_gudang(p, h["IVAM"].X0).to_string())  # pemakaian tiap gudang pada solusi awal IVAM
print(tabel_gabungan(p, h).head(3).to_string())  # 3 baris pertama tabel gabungan semua metode
print("OK")  
