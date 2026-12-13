import io
from pathlib import Path
import numpy as np
import pandas as pd
import streamlit as st

try:
    import plotly.graph_objects as go
except ImportError:         
    go = None

import transportasi as tp  

st.set_page_config(page_title="Optimasi Biaya Distribusi", page_icon="🌾", layout="wide")

DATA_CONTOH = Path(__file__).parent / "Data_uas_optimasi.csv"  

DESKRIPSI = {
    "NWC": ("**North West Corner.** Mulai dari pojok kiri-atas tabel, isi sebesar min(supply, demand), "
            "lalu geser ke kanan bila demand habis atau ke bawah bila supply habis. Biaya tidak dipertimbangkan."),
    "Least Cost": ("**Least Cost.** Pada tiap langkah pilih sel berbiaya terkecil di seluruh tabel yang tersisa, "
                   "isi sebesar min(supply, demand), lalu coret baris atau kolom yang habis."),
    "VAM": ("**Vogel's Approximation Method.** Hitung penalti tiap baris dan kolom (selisih dua biaya terkecil), "
            "pilih penalti terbesar, lalu isi sel berbiaya terkecil pada baris atau kolom itu."),
    "IVAM": ("**Improved VAM.** Hitung ROC dan COC, jumlahkan menjadi Total Opportunity Cost (TOC), lalu ambil "
             "tiga selisih TOC terbesar dan isi sel ber-TOC terkecil pada masing-masing, mulai dari yang terbesar."),
}

def rp(x):
    return f"{x:,.0f}".replace(",", ".") 

PLOTLY_CONFIG = {
    "scrollZoom": False,                   
    "displaylogo": False,  
    "doubleClick": "reset",                   # klik dua kali = kembali ke tampilan awal
    "modeBarButtonsToRemove": ["lasso2d", "select2d"],  # buang tombol lasso/select yang tidak dipakai
    "toImageButtonOptions": {"format": "png", "scale": 2},  # tombol unduh gambar: PNG, resolusi 2x
}
SIMBOL = ["circle", "square", "diamond", "triangle-up"]  
PETUNJUK_GRAFIK = ("Klik dua kali pada grafik untuk kembali ke tampilan awal.")

# rentang sumbu y
def _rentang_y(nilai, persen=False):
    lo, hi = min(nilai), max(nilai)  # nilai terkecil dan terbesar
    if hi - lo < 1e-9: # satu titik atau semua nilai sama
        pad = 0.05 if persen else max(abs(hi) * 0.0003, 1.0)  # margin tetap bila semua nilai sama
    else:
        pad = (hi - lo) * 0.12  # margin 12% dari lebar data
    return [lo - pad, hi + pad]  

# grafik konvergensi
def grafik_garis(seri: dict, judul_y: str, key: str, persen: bool = False, tinggi: int = 380, fokus=None):
    if go is None:                                          
        data = pd.DataFrame({k: pd.Series(v) for k, v in seri.items()})
        data.index.name = "Iterasi"
        st.line_chart(data)  
        return  
    fig = go.Figure()  
    for k, (nama, ys) in enumerate(seri.items()):
        fmt = ":.3f}%" if persen else ":,.0f}"  
        fig.add_trace(go.Scatter(
            x=list(range(len(ys))), y=list(ys), mode="lines+markers", name=nama,
            line=dict(width=3), marker=dict(size=10 + 2 * (len(seri) - 1 - k), symbol=SIMBOL[k % len(SIMBOL)]),
            hovertemplate=nama + "<br>Iterasi %{x}<br>%{y" + fmt + "<extra></extra>"))
    panjang = max(len(v) for v in seri.values())  # jumlah titik terpanjang (iterasi + 1)
    rentang_x = [-0.5, 0.5] if panjang == 1 else [-0.3, panjang - 1 + 0.3]  # rentang sumbu x: beri sedikit ruang di kiri-kanan
    # Atur tata letak: tinggi, margin, legenda, sumbu x (bilangan bulat), sumbu y (rentang rapat)
    fig.update_layout(
        height=tinggi, separators=",.", dragmode=False,
        margin=dict(l=10, r=10, t=30, b=10),
        showlegend=len(seri) > 1, legend=dict(orientation="h", y=1.12),
        hovermode="x unified" if len(seri) > 1 else "closest",
        xaxis=dict(title="Iterasi", tickmode="linear", tick0=0, dtick=1, tickformat="d", range=rentang_x),
        yaxis=dict(title=judul_y, tickformat=".2f" if persen else ",d", ticksuffix="%" if persen else "",
                   range=_rentang_y([v for n, ys in seri.items() if fokus in (None, n) for v in ys], persen)),
    )
    st.plotly_chart(fig, config=PLOTLY_CONFIG, key=key)  # tampilkan grafik di halaman
    st.caption(PETUNJUK_GRAFIK) 

@st.cache_data(show_spinner="Menghitung semua metode...")  
def hitung(csv_bytes: bytes, nama_file: str, metode: tuple, ulang: int):
    p = tp.baca_tabel(csv_bytes, nama_file)  
    hasil = tp.selesaikan(p, list(metode), ulang)  
    try:
        optimum = tp.biaya_linprog(p)
    except Exception:
        optimum = None
    return p, hasil, optimum

def buat_excel(p, hasil, perbandingan) -> bytes:
    buf = io.BytesIO()  
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:  
        perbandingan.to_excel(xw, sheet_name="Perbandingan") 
        for nama, h in hasil.items():
            kode = nama.replace(" ", "")  
            tp.tabel_langkah(h.log).to_excel(xw, sheet_name=f"Langkah {kode}"[:31])
            tp.tabel_alokasi(p, h.Xopt).to_excel(xw, sheet_name=f"Optimal {kode}"[:31])
            tp.matriks_alokasi(p, h.Xopt).to_excel(xw, sheet_name=f"Matriks {kode}"[:31])
            tp.detail_pengiriman(p, h.Xopt).to_excel(xw, sheet_name=f"Detail {kode}"[:31], index=False)
            tp.tabel_modi(p, h.hist).to_excel(xw, sheet_name=f"MODI {kode}"[:31])
    return buf.getvalue()  

# tampilam matriks
def gaya_matriks(df):
    def warna(v):  
        if v > 0:
            return "background-color: #DCFCE7; color: #14532D; font-weight: 600"  
        return "color: #9AA5B1"
    sty = df.style  
    terapkan = getattr(sty, "map", None) or sty.applymap     
    return terapkan(warna).format(rp)  

def tampil_hasil(p, X, tinggi=360):
    st.markdown("#### A. Matriks Alokasi")  
    st.caption("Baris = sumber, kolom = tujuan, satuan kg. Sel hijau adalah jalur yang dipakai.")
    st.dataframe(gaya_matriks(tp.matriks_alokasi(p, X)))  

    st.markdown("#### B. Detail Pengiriman")  
    det = tp.detail_pengiriman(p, X)  
    st.dataframe(det.style.format({"Jumlah (kg)": rp, "Biaya per kg": rp, "Total Biaya": rp}),
                 height=tinggi, hide_index=True)
    st.caption(f"Total biaya Rp {rp(det['Total Biaya'].sum())} untuk {rp(det['Jumlah (kg)'].sum())} kg "
               f"melalui {len(det)} jalur.")

# metrik ringkas, supply tiap sumber, serta demand dan biaya tiap tujuan
def tampil_data(p):
    k1, k2, k3, k4 = st.columns(4)  # empat kolom metrik berdampingan
    k1.metric("Sumber", p.m)  # jumlah sumber
    k2.metric("Tujuan", p.n)  # jumlah tujuan
    k3.metric("Total supply (kg)", rp(p.S.sum()))  # total supply
    k4.metric("Total demand (kg)", rp(p.D.sum()))  # total demand
    st.info(p.catatan)  # catatan penyeimbangan (dummy atau sudah seimbang)

    st.subheader("Supply sumber")
    st.dataframe(pd.DataFrame({"Supply (kg)": p.S.astype(int)}, index=p.src))  # tabel supply per sumber

    st.subheader("Demand dan biaya pengiriman per tujuan")
    tabel = pd.DataFrame({"Demand (kg)": p.D.astype(int)}, index=p.dst)  # tabel dasar: demand tiap tujuan
    # tambah satu kolom biaya per sumber
    for i in range(p.m):
        tabel[f"Biaya dari {p.src[i]} (Rp/kg)"] = p.C[i, :].astype(int)
    tabel.index.name = "Tujuan"  # beri nama pada indeks tabel
    st.dataframe(tabel, height=420)  # tampilkan tabel (tinggi 420 piksel, bisa digulir)


# ringkasan, solusi awal, uji MODI, konvergensi, penjelasan tiap iterasi, hasil optimal
def tampil_metode(p, h, optimum):
    nama = h.nama
    opt = optimum if optimum is not None else h.biaya_opt  
    selisih = h.biaya_awal - opt  # selisih biaya solusi awal terhadap optimum
    st.markdown(DESKRIPSI[nama])  # deskripsi singkat metode
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Biaya solusi awal (Rp)", rp(h.biaya_awal))
    k2.metric("Selisih dari optimum (Rp)", rp(selisih), delta=f"{selisih / opt * 100:.3f}%", delta_color="off")
    k3.metric("Iterasi MODI", h.iterasi_modi)
    k4.metric("Waktu total (ms)", f"{h.t_awal_ms + h.t_modi_ms:.3f}")

    st.subheader("1. Solusi awal")
    st.markdown("Tabel langkah: sel yang dipilih, sisa supply dan demand sebelum dan sesudah, serta alasan pemilihannya.")
    st.dataframe(tp.tabel_langkah(h.log), height=420)  # tabel langkah pengisian solusi awal

    with st.expander("Matriks alokasi dan detail pengiriman solusi awal"):
        tampil_hasil(p, h.X0)
    with st.expander("Ringkasan per tujuan dan penggunaan supply gudang"):
        st.dataframe(tp.tabel_alokasi(p, h.X0), height=420)
        st.dataframe(tp.ringkasan_gudang(p, h.X0))

    st.subheader("2. Uji optimal dengan MODI")
    # bila 0 iterasi: solusi awal sudah optimal
    if h.iterasi_modi == 0:
        st.success("Solusi awal langsung optimal: semua d_ij ≥ 0 pada iterasi pertama, sehingga MODI hanya memverifikasi.")
    st.dataframe(tp.tabel_modi(p, h.hist))  # tabel ringkasan iterasi MODI

    st.markdown("**Konvergensi biaya:** total biaya setelah tiap iterasi MODI (satu titik = satu iterasi).")
    grafik_garis({nama: [x["cost"] for x in h.hist]}, "Total Biaya Transportasi (Rp)", key=f"konv_{nama}")  # grafik biaya tiap iterasi untuk metode ini
    # keterangan bila hanya ada satu titik
    if h.iterasi_modi == 0:
        st.caption("Solusi awal sudah optimal, jadi grafik hanya memiliki satu titik (iterasi 0).")

    st.markdown("Penjelasan per iterasi:")
    # satu bagian lipat per iterasi: judul menyebut sel masuk dan perubahan biaya; isi = penjelasan langkah demi langkah
    for x in h.hist:
        if x["optimal"]:
            judul = f"Iterasi {x['it']}: uji optimal, biaya {rp(x['cost'])}"
        else:
            i0, j0 = x["entering"]
            judul = (f"Iterasi {x['it']}: sel masuk {p.src[i0]} → {p.dst[j0]}, "
                     f"biaya {rp(x['cost'])} → {rp(x['cost_after'])}")
        with st.expander(judul, expanded=(x["it"] == 1 or x["optimal"])):  # iterasi pertama dan iterasi optimal terbuka otomatis
            st.markdown(tp.penjelasan_iterasi(p, x))  # teks penjelasan iterasi (markdown)

    st.subheader("3. Hasil akhir (optimal)")
    # keterangan apakah MODI mengubah alokasi
    if np.array_equal(h.X0, h.Xopt):
        st.caption("Alokasi optimal sama dengan solusi awal karena MODI tidak mengubah apa pun.")
    else:
        st.caption(f"Alokasi setelah {h.iterasi_modi} iterasi MODI.")
    tampil_hasil(p, h.Xopt)  # matriks dan detail pengiriman optimal

def tampil_perbandingan(p, hasil, optimum):
    perb = tp.tabel_perbandingan(hasil, optimum)  # tabel perbandingan semua metode
    opt = optimum if optimum is not None else min(h.biaya_opt for h in hasil.values())  # optimum acuan

    # bandingkan biaya optimal tiap metode dengan linprog: semuanya sama = sukses; ada beda = peringatan
    if optimum is not None:
        sama = all(abs(h.biaya_opt - optimum) < 1e-3 for h in hasil.values())
        if sama:
            st.success(f"Semua hasil MODI sama dengan program linear (linprog): Rp {rp(optimum)}.")
        else:
            st.warning(f"Ada hasil MODI yang berbeda dari linprog (Rp {rp(optimum)}). Periksa data.")

    # salin tabel lalu format kolom rupiah untuk tampilan
    tampil = perb.copy()
    for kol in ["Biaya solusi awal", "Selisih dari optimum", "Biaya optimal (MODI)"]:
        tampil[kol] = tampil[kol].map(rp)
    st.dataframe(tampil)

    urut = sorted(hasil.values(), key=lambda h: (round(h.biaya_awal - opt, 6), h.iterasi_modi, h.t_awal_ms + h.t_modi_ms)) 
    st.info("Urutan terbaik (selisih solusi awal, lalu iterasi MODI, lalu waktu total): "
            + " > ".join(h.nama for h in urut) + ". Selisih waktu hanya milidetik dan bergantung pada perangkat.")
    st.subheader("Selisih biaya solusi awal dari optimum (Rp)")
    st.bar_chart(perb[["Selisih dari optimum"]])

    st.subheader("Iterasi MODI")
    st.bar_chart(perb[["Iterasi MODI"]])

    st.subheader("Waktu komputasi (ms)")
    st.bar_chart(perb[["Waktu solusi awal (ms)", "Waktu MODI (ms)"]])

    st.subheader("Konvergensi tiap iterasi MODI")
    # pilihan tampilan grafik konvergensi: selisih (%) atau total biaya
    tampil_y = st.radio("Tampilkan", ["Selisih dari optimum (%)", "Total biaya (Rp)"], horizontal=True,
                        key="mode_konvergensi")
    pilih_fokus = st.selectbox("Fokus rentang sumbu y", ["Semua metode"] + list(hasil.keys()), key="fokus_konv",  # pilih satu metode agar rentang sumbu y lebih rapat
                               help="Pilih satu metode agar sumbu y merapat ke rentang biaya metode itu dan perubahannya terlihat jelas.")
    fokus = None if pilih_fokus == "Semua metode" else pilih_fokus  # None = semua metode ikut menentukan rentang
    # susun data tiap metode lalu gambar garisnya
    if tampil_y.startswith("Selisih"):
        seri = {n: [(x["cost"] - opt) / opt * 100 for x in h.hist] for n, h in hasil.items()}
        grafik_garis(seri, "Selisih dari optimum (%)", key="konv_banding", persen=True, tinggi=420, fokus=fokus)
    else:
        seri = {n: [x["cost"] for x in h.hist] for n, h in hasil.items()}
        grafik_garis(seri, "Total Biaya Transportasi (Rp)", key="konv_banding", tinggi=420, fokus=fokus)
    st.caption("Garis tiap metode berhenti di iterasi terakhirnya. Metode yang langsung optimal hanya punya satu titik di iterasi 0. "
               "Saat satu metode difokuskan, bagian metode lain yang berada di luar rentang terpotong di tepi grafik.")

    st.subheader("Siapa melayani tujuan mana")
    pilih = st.radio("Tampilkan", ["Solusi awal", "Solusi optimal"], horizontal=True)  # pilih solusi awal atau optimal
    st.dataframe(tp.tabel_gabungan(p, hasil, "awal" if pilih == "Solusi awal" else "optimal"), height=420)  # tabel siapa melayani tujuan mana

    st.subheader("Unduh hasil")
    # dua tombol unduh: Excel (semua tabel) dan CSV (perbandingan)
    c1, c2 = st.columns(2)
    c1.download_button("Unduh Excel (semua tabel)", data=buat_excel(p, hasil, perb),
                       file_name="hasil_transportasi.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    c2.download_button("Unduh perbandingan (CSV)", data=perb.to_csv().encode("utf-8"),
                       file_name="perbandingan_metode.csv", mime="text/csv")

def tampil_tentang():
    st.markdown("Ringkasan langkah tiap metode. Aturan umum: sel yang terpilih diisi min(sisa supply, sisa demand), "
                "lalu baris atau kolom yang habis dicoret.")
    # satu bagian lipat per metode
    for nama, teks in DESKRIPSI.items():
        with st.expander(nama):
            st.markdown(teks)
    # MODI
    with st.expander("MODI"):
        st.markdown(
            "1. Dari sel basis tetapkan c_ij = m_i + n_j dengan m_1 = 0.\n"
            "2. Untuk sel non-basis hitung d_ij = c_ij − m_i − n_j.\n"
            "3. Jika semua d_ij ≥ 0, solusi optimal.\n"
            "4. Jika tidak, sel dengan d_ij paling negatif masuk basis; bentuk loop tertutup bertanda +, −, +, −.\n"
            "5. theta = nilai terkecil pada sel bertanda −; tambahkan ke sel + dan kurangkan dari sel −.\n"
            "6. Biaya berubah sebesar theta × d_ij. Ulangi dari langkah 1.")
    st.markdown("**Rujukan:** Bahri dkk. (2024), *Jurnal Matematika UNAND* 13(3): 208–221; "
                "Korukoğlu & Ballı (2011), *Mathematical and Computational Applications* 16(2): 370–381; "
                "Reinfeld & Vogel (1958), *Mathematical Programming*, Prentice-Hall.")

st.title("Optimasi Biaya Distribusi Beras")  
st.caption("Perbandingan NWC, Least Cost, VAM, dan IVAM dengan uji optimal MODI. "
           "Replikasi Bahri dkk. (2024), Perum Bulog Divre Sumatera Barat.")

with st.sidebar:
    st.header("Data")
    sumber = st.radio("Sumber data", ["Data contoh (Bulog Sumbar)", "Unggah file"]) 
    csv_bytes, nama_file = None, "data.csv" 
    if sumber == "Unggah file":
        berkas = st.file_uploader("File CSV atau Excel", type=["csv", "xlsx", "xls"])
        if berkas is not None:
            csv_bytes, nama_file = berkas.getvalue(), berkas.name
        with st.expander("Format file yang dibaca"):
            st.markdown(tp.PANDUAN_FORMAT)
            st.markdown("Pemisah koma, titik koma, atau tab dikenali otomatis. Angka boleh ditulis `12.825` "
                        "(ribuan) atau `12,5` (desimal). Masalah yang tidak seimbang otomatis diberi dummy.")
        st.download_button("Unduh template CSV", data=DATA_CONTOH.read_bytes(),
                           file_name="template_transportasi.csv", mime="text/csv")
    else:
        csv_bytes = DATA_CONTOH.read_bytes()
        nama_file = DATA_CONTOH.name
    st.header("Metode")
    metode = st.multiselect("Pilih metode", tp.METODE, default=tp.METODE)
    st.header("Waktu komputasi")
    ulang = st.slider("Pengulangan pengukuran", 5, 50, 20,  # jumlah pengulangan untuk median waktu (5-50, defaultnya 20)
                      help="Waktu dilaporkan sebagai median dari beberapa kali jalan.")

# berhenti dengan pesan bila belum ada data atau belum ada metode terpilih
if csv_bytes is None:
    st.info("Unggah file CSV atau Excel di panel samping untuk memulai.")
    st.stop()
if not metode:
    st.warning("Pilih minimal satu metode di panel samping.")
    st.stop()

try:
    p, hasil, optimum = hitung(csv_bytes, nama_file, tuple(metode), ulang)  
except Exception as e:
    st.error(f"Data tidak bisa dibaca. {e}")
    with st.expander("Format yang diharapkan"):
        st.markdown(tp.PANDUAN_FORMAT)
    st.stop()

nama_tab = ["Data"] + list(hasil.keys()) + ["Perbandingan", "Tentang"]  
tab = st.tabs(nama_tab)  # buat tab

with tab[0]:
    tampil_data(p)
for k, (nama, h) in enumerate(hasil.items(), start=1):
    with tab[k]:
        tampil_metode(p, h, optimum)
with tab[len(hasil) + 1]:
    tampil_perbandingan(p, hasil, optimum)
with tab[len(hasil) + 2]:
    tampil_tentang()
