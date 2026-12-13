from __future__ import annotations
import io
import re
import time
from dataclasses import dataclass, field
import numpy as np
import pandas as pd

METODE = ["NWC", "Least Cost", "VAM", "IVAM"]

# data
@dataclass  
class Masalah:  
    C: np.ndarray            # matriks biaya (m x n)
    S: np.ndarray            # supply (m)
    D: np.ndarray            # demand (n)
    src: list                # nama sumber
    dst: list                # nama tujuan
    catatan: str = ""        # info penyeimbangan (dummy)

    @property
    def m(self): return self.C.shape[0]  # jumlah sumber (baris) = jumlah baris matriks biaya

    @property
    def n(self): return self.C.shape[1]  # jumlah tujuan (kolom) = jumlah kolom matriks biaya


# keyword untuk mengenali label 'Supply' dan 'Demand' di file (dicocokkan dari awal kata, huruf kecil)
KATA_SUPPLY = ("supply", "penawaran", "kapasitas", "pasokan", "persediaan", "ketersediaan")
KATA_DEMAND = ("demand", "permintaan", "kebutuhan")

# pesan panduan format yang ditempel ke pesan kesalahan
PANDUAN_FORMAT = ("Format tabel: baris menunjukkan sumber, kolom menunjukkan tujuan, dan biaya berada di tengah tabel. ")


# normalisasi teks: huruf kecil dan hanya a-z, jadi 'Supply (Kg)' menjadi 'supplykg'
def _norm(x) -> str:
    return re.sub(r"[^a-z]", "", str(x).strip().lower()) 


# True bila teks sel diawali salah satu kata kunci (mis. 'Supply (kg)' cocok dengan 'supply')
def _cocok(x, kata) -> bool:
    n = _norm(x)  # teks bersih
    return bool(n) and any(n.startswith(k) for k in kata)  # False bila kosong; True bila diawali kata kunci mana pun

def _nama(x) -> str:
    if isinstance(x, (float, np.floating)) and float(x).is_integer():
        return str(int(x))
    return str(x).strip()  

def _angka(x) -> float:
    if isinstance(x, (int, float, np.number)) and not isinstance(x, bool):  
        return float(x)
    s = "" if x is None else str(x).strip()  # None dianggap teks kosong
    if s == "" or s.lower() in ("nan", "none", "-"):
        return float("nan") 
    s = re.sub(r"(?i)rp\.?|kg|\s", "", s)  
# ini untuk mengubah teks menjadi angka float, mendukung format Indonesia (titik ribuan, koma desimal) dan format internasional (koma ribuan, titik desimal)
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", s) else s.replace(",", ".")
    elif "." in s and re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return float(s) 
    except ValueError:
        raise ValueError(f"'{x}' bukan angka.")  # teks tidak bisa dibaca maka pesan kesalahan yang jelas


# karena ada beberapa pemisah CSV (koma, titik koma, tab, atau pipa), fungsi ini menebak pemisah yang paling konsisten di baris awal
def _pemisah(teks: str) -> str:
    baris = [b for b in teks.splitlines() if b.strip()][:10]  # maksimal 10 baris tidak kosong untuk dicek
    terbaik, skor = ",", None  # pemisah terbaik sementara dan skornya
    for c in [",", ";", "\t", "|"]:
        hitung = [b.count(c) for b in baris]  # jumlah pemisah c di tiap baris contoh
        # lewati pemisah yang tidak muncul di salah satu baris
        if not hitung or min(hitung) == 0:
            continue
        konsisten = len(set(hitung)) == 1  
        kunci = (konsisten, min(hitung))  
        if skor is None or kunci > skor:
            terbaik, skor = c, kunci
    return terbaik  


# baca file  csv atau excel jadi dataframe mentah (tanpa header, tanpa indeks, semua kolom teks dulu)
def _grid(data: bytes, nama: str) -> pd.DataFrame:
    if nama.lower().endswith((".xlsx", ".xlsm", ".xls")):
        g = pd.read_excel(io.BytesIO(data), header=None, dtype=object)  
    else:
        teks = None  
        for enc in ("utf-8-sig", "latin-1"):
            try:
                teks = data.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        g = pd.read_csv(io.StringIO(teks), sep=_pemisah(teks), header=None, dtype=object,
                        skip_blank_lines=True, engine="python")
    g = g.dropna(how="all").dropna(axis=1, how="all")  # buang baris dan kolom yang seluruhnya kosong
    g.columns = range(g.shape[1])  
    return g.reset_index(drop=True)

# mencari posisi label Supply dan Demand di tabel mentah
def _susun(g: pd.DataFrame):
    sup = [(r, c) for r in range(g.shape[0]) for c in range(g.shape[1]) if _cocok(g.iat[r, c], KATA_SUPPLY)]  # daftar posisi (baris, kolom) sel berisi 'supply' dan sinonimnya
    dem = [(r, c) for r in range(g.shape[0]) for c in range(g.shape[1]) if _cocok(g.iat[r, c], KATA_DEMAND)]  # daftar posisi sel berisi 'demand' dan sinonimnya
    for rs, cs in sup:
        for rd, cd in dem:
            if rs < rd and cd < cs - 1 and rd - rs >= 2:
                return rs, cs, rd, cd  
    return None 

# membaca tabel transportasi dari CSV atau Excel dengan beberapa variasi format
def baca_tabel(data: bytes, nama: str = "data.csv") -> Masalah:
    g = _grid(data, nama)  # tabel mentah dari file
    pos = _susun(g)  # posisi label Supply/Demand
    diputar = False  # penanda apakah tabel perlu ditranspose
    if pos is None:
        g = g.T.reset_index(drop=True)
        g.columns = range(g.shape[1])
        pos = _susun(g)
        diputar = pos is not None
    # jika masih tidak ketemu maka dihentikan dengan pesan panduan format
    if pos is None:
        raise ValueError("Label Supply dan Demand tidak ditemukan. " + PANDUAN_FORMAT)
    rs, cs, rd, cd = pos  # unpack posisi label
    dst = [_nama(g.iat[rs, c]) for c in range(cd + 1, cs)]  # nama tujuan
    src = [_nama(g.iat[r, cd]) for r in range(rs + 1, rd)]  # nama sumber
    try:
        C = np.array([[_angka(g.iat[r, c]) for c in range(cd + 1, cs)] for r in range(rs + 1, rd)])  # C: matriks biaya (m x n)
        S = np.array([_angka(g.iat[r, cs]) for r in range(rs + 1, rd)])  # S: vektor supply (m)
        D = np.array([_angka(g.iat[rd, c]) for c in range(cd + 1, cs)])  # D: vektor demand (n)
    except ValueError as e:
        raise ValueError(f"Isi tabel tidak valid: {e}") 
    if len(src) < 1 or len(dst) < 1:
        raise ValueError("Tabel harus punya minimal satu sumber dan satu tujuan. " + PANDUAN_FORMAT)
    for nama_arr, arr in (("biaya", C), ("supply", S), ("demand", D)):
        if np.isnan(arr).any():
            raise ValueError(f"Ada sel {nama_arr} yang kosong atau bukan angka.")
        if (arr < 0).any():
            raise ValueError(f"Ada nilai {nama_arr} yang negatif.")
    p = seimbangkan(Masalah(C, S, D, src, dst))  
    catatan = []  
    if diputar:
        catatan.append("Tabel terdeteksi dalam format diputar dan sudah disesuaikan.")
    if any(not np.allclose(a, np.round(a)) for a in (C, S, D)):
        catatan.append("Ada nilai desimal: tampilan tabel dibulatkan, perhitungan memakai nilai asli.")
    if catatan:
        p.catatan = p.catatan + " " + " ".join(catatan)
    return p 

# membaca file CSV atau Excel menjadi objek Masalah
def baca_csv(sumber) -> Masalah:
    if hasattr(sumber, "read"):
        data, nama = sumber.read(), getattr(sumber, "name", "data.csv")
    else:
        with open(sumber, "rb") as f:
            data = f.read()
        nama = str(sumber)
    return baca_tabel(data, nama)  

# menyeimbangkan masalah transportasi bila total supply tidak sama dengan total demand
def seimbangkan(p: Masalah) -> Masalah:
    selisih = p.S.sum() - p.D.sum()  # selisih > 0: supply lebih besar; < 0: demand lebih besar; 0: seimbang
    # supply > demand: tambah kolom (tujuan) dummy berbiaya 0 dengan demand sebesar selisih
    if selisih > 0:
        C = np.hstack([p.C, np.zeros((p.m, 1))])  # tambah kolom nol di kanan matriks biaya
        return Masalah(C, p.S, np.append(p.D, selisih), p.src, p.dst + ["Dummy"],
                       f"Supply lebih besar dari demand: ditambah tujuan dummy sebesar {selisih:,.0f}.")
    # demand > supply: tambah baris (sumber) dummy berbiaya 0 dengan supply sebesar selisih
    if selisih < 0:
        C = np.vstack([p.C, np.zeros((1, p.n))])  # tambah baris nol di bawah matriks biaya
        return Masalah(C, np.append(p.S, -selisih), p.D, p.src + ["Dummy"], p.dst,
                       f"Demand lebih besar dari supply: ditambah sumber dummy sebesar {-selisih:,.0f}.")
    p.catatan = "Masalah sudah seimbang (total supply = total demand)." 
    return p

# menghitung total biaya transportasi dari alokasi X (jumlah kiriman per sel) dan biaya per kg
def biaya_total(p: Masalah, X: np.ndarray) -> float:
    return float((X * p.C).sum()) 


# pengisian sel (i, j) dengan jumlah kiriman q = min(sisa supply, sisa demand), menandai sel itu sebagai basis, dan mengurangi sisa supply/demand
def _isi(p, X, basis, s, d, i, j, rows, cols, alasan, log):
    q = min(s[i], d[j])  # jumlah kiriman = yang lebih kecil antara sisa supply dan sisa demand
    X[i, j] = q  # simpan jumlah kiriman di matriks alokasi
    basis.add((i, j))  # tandai (i, j) sebagai sel basis
    if log is not None:
        log.append({"Langkah": len(log) + 1, "Sel": f"{p.src[i]} → {p.dst[j]}",
                    "Biaya/kg": int(p.C[i, j]),
                    "Supply awal": int(p.S[i]), "Demand awal": int(p.D[j]),
                    "Supply sblm": int(s[i]), "Demand sblm": int(d[j]),
                    "Alokasi": int(q),
                    "Supply ssdh": int(s[i] - q), "Demand ssdh": int(d[j] - q),
                    "Alasan": alasan})
    s[i] -= q  # kurangi sisa supply
    d[j] -= q  # kurangi sisa demand
    if abs(s[i]) < 1e-9: s[i] = 0.0  # sisa yang nyaris 0 (galat desimal) dibulatkan jadi tepat 0
    if abs(d[j]) < 1e-9: d[j] = 0.0  # idem untuk demand
    if s[i] == 0 and d[j] == 0:          # degenerasi: coret satu garis saja
        # keduanya habis: coret baris (selama masih ada lebih dari satu baris), kalau tidak coret kolom;
        # sel bernilai 0 tetap bisa masuk basis
        if len(rows) > 1: rows.discard(i)
        else:             cols.discard(j)
    elif s[i] == 0: rows.discard(i)  # supply habis: coret baris
    else:           cols.discard(j)  # demand habis: coret kolom


# keadaan awal tiap metode: salinan supply (s), salinan demand (d), matriks alokasi nol (X), basis kosong, serta himpunan baris dan kolom yang masih aktif
def _siap(p):
    return p.S.copy(), p.D.copy(), np.zeros((p.m, p.n)), set(), set(range(p.m)), set(range(p.n))  

# selisih dua nilai terkecil pada v (dasar penalti VAM dan selisih TOC IVAM); bila hanya ada satu nilai, maka yang digunakan adalah nilai itu sendiri
def two_smallest_diff(v):
    v = np.sort(v)  # urutkan dari kecil ke besar
    return v[1] - v[0] if len(v) > 1 else v[0]  

# North-West Corner: isi sel aktif paling kiri-atas (pojok kiri-atas) tiap langkah, lalu coret baris/kolom bila habis
def north_west_corner(p: Masalah, log=None):
    s, d, X, basis, rows, cols = _siap(p)  
    while rows and cols:  # ulangi selama masih ada baris dan kolom aktif
        i, j = min(rows), min(cols)  # baris dan kolom aktif bernomor terkecil = pojok kiri-atas
        _isi(p, X, basis, s, d, i, j, rows, cols, "pojok kiri-atas", log)  
    return X, basis

# Least Cost: pilih sel aktif berbiaya terkecil; bila seri, pilih yang bisa diisi paling besar
def least_cost(p: Masalah, log=None):
    s, d, X, basis, rows, cols = _siap(p)  
    while rows and cols:
        best = None  # sel terbaik sementara
        for i in sorted(rows):
            for j in sorted(cols):
                key = (p.C[i, j], -min(s[i], d[j]))  
                if best is None or key < best[0]:
                    best = (key, i, j) 
        _, i, j = best  # ambil baris i dan kolom j dari sel terbaik
        _isi(p, X, basis, s, d, i, j, rows, cols, "biaya terkecil tersisa", log)  # isi sel terpilih
    return X, basis  

# VAM: pilih baris/kolom dengan penalti terbesar (selisih dua biaya terkecil), lalu isi sel berbiaya terkecil pada garis itu
def vam(p: Masalah, log=None):
    s, d, X, basis, rows, cols = _siap(p)  
    C = p.C 
    while rows and cols:
        R, K = sorted(rows), sorted(cols)  # R, K = baris dan kolom yang masih aktif (terurut)
        pen_r = {i: two_smallest_diff(C[i, K]) for i in R}  # penalti tiap baris aktif
        pen_c = {j: two_smallest_diff(C[R, j]) for j in K}  # penalti tiap kolom aktif
        max_r = max(pen_r, key=pen_r.get)  # baris dengan penalti terbesar
        max_c = max(pen_c, key=pen_c.get)  # kolom dengan penalti terbesar
        if pen_r[max_r] >= pen_c[max_c]:
            i = max_r  # garis terpilih = baris
            j = min(K, key=lambda jj: (C[i, jj], -min(s[i], d[jj])))
            alasan = f"penalti baris {p.src[i]} = {pen_r[max_r]:g} (terbesar)" 
        else:
            j = max_c  # garis terpilih = kolom
            i = min(R, key=lambda ii: (C[ii, j], -min(s[ii], d[j]))) 
            alasan = f"penalti kolom {p.dst[j]} = {pen_c[max_c]:g} (terbesar)"  
        _isi(p, X, basis, s, d, i, j, rows, cols, alasan, log) 
    return X, basis  

# IVAM: membuat penalti berbasis Total Opportunity Cost (TOC = ROC + COC), pilih baris/kolom dengan selisih TOC terbesar, lalu isi sel dengan TOC terkecil pada garis itu
def ivam(p: Masalah, log=None):
    s, d, X, basis, rows, cols = _siap(p) 
    C = p.C
    it = 0
    while rows and cols:
        it += 1
        R, K = sorted(rows), sorted(cols)  # baris dan kolom yang masih aktif
        sub = C[np.ix_(R, K)]  # submatriks biaya yang masih aktif
        roc = sub - sub.min(axis=1, keepdims=True)  # ROC: biaya dikurangi biaya terkecil pada barisnya
        coc = sub - sub.min(axis=0, keepdims=True)  # COC: biaya dikurangi biaya terkecil pada kolomnya
        toc = roc + coc  # TOC = ROC + COC
        TOC = {(R[a], K[b]): toc[a, b] for a in range(len(R)) for b in range(len(K))}  # kamus TOC per sel dengan kunci (baris asli, kolom asli)
        cand = [(two_smallest_diff(toc[a, :]), "row", i) for a, i in enumerate(R)]  # selisih dua TOC terkecil tiap baris
        cand += [(two_smallest_diff(toc[:, b]), "col", j) for b, j in enumerate(K)]  # selisih dua TOC terkecil tiap kolom
        cand = sorted(cand, key=lambda t: -t[0])[:3]           # tiga selisih terbesar
        # Proses tiga garis terbesar satu per satu; garis yang sudah habis saat putaran berjalan dilewati
        for diff, kind, idx in cand:
            if kind == "row" and idx not in rows: continue  # baris sudah dicoret -> lewati
            if kind == "col" and idx not in cols: continue  # kolom sudah dicoret -> lewati
            if not rows or not cols: break  # semua habis -> berhenti
            if kind == "row":
                i = idx  # garis terpilih = baris
                j = min(cols, key=lambda jj: (TOC[(i, jj)], C[i, jj]))  # kolom dengan TOC terkecil
            else:
                j = idx  # garis terpilih = kolom
                i = min(rows, key=lambda ii: (TOC[(ii, j)], C[ii, j]))  # baris dengan TOC terkecil
            nama = p.src[idx] if kind == "row" else p.dst[idx]  # nama garis untuk keterangan alasan
            _isi(p, X, basis, s, d, i, j, rows, cols,
                 f"iter {it}: selisih TOC {diff:g} ({'baris' if kind == 'row' else 'kolom'} {nama})", log)
    return X, basis

FUNGSI = {"NWC": north_west_corner, "Least Cost": least_cost, "VAM": vam, "IVAM": ivam}


# MODI: perbaikan solusi transportasi dengan metode Modified Distribution (MODI)
def perbaiki_basis(basis, m, n):
# memastikan basis berisi m+n-1 sel (tidak membentuk siklus) dengan menambahkan sel bernilai 0 bila perlu
    parent = list(range(m + n)) 
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x  
    basis = set(basis)  # salin basis agar aslinya tidak berubah
    # gabungkan simpul tiap sel basis yang sudah ada
    for (i, j) in basis:
        parent[find(i)] = find(m + j)
    # basis kurang dari m+n-1: tambahkan sel bernilai 0 yang tidak membentuk siklus (menghubungkan dua komponen berbeda)
    if len(basis) < m + n - 1:
        for i in range(m):
            for j in range(n):
                if (i, j) not in basis and find(i) != find(m + j):  # belum di basis dan menghubungkan dua komponen berbeda
                    parent[find(i)] = find(m + j)
                    basis.add((i, j))  
                    if len(basis) == m + n - 1:
                        return basis  
    return basis 


# cari loop tertutup (jalur bergantian mendatar-tegak) dari sel masuk lewat sel basis, untuk MODI.
def cari_loop(basis, start):
    sel = set(basis) | {start}  # sel yang boleh dilewati = basis + sel masuk

    # dfs: telusuri jalur; horizontal = apakah langkah berikutnya bergerak sepanjang baris
    def dfs(path, horizontal):
        i, j = path[-1]  # sel terakhir di jalur
        if horizontal: nxt = [(i, jj) for (ii, jj) in sel if ii == i and jj != j]  # langkah mendatar: sel lain di baris yang sama
        else:          nxt = [(ii, j) for (ii, jj) in sel if jj == j and ii != i]  # langkah tegak: sel lain di kolom yang sama
        for c in nxt:
            # kembali ke sel awal setelah minimal 4 sel = loop lengkap
            if c == start and len(path) >= 4:
                return path
            # lanjutkan penelusuran dengan arah berganti
            if c not in path:
                r = dfs(path + [c], not horizontal)
                if r: return r
        return None  # jalur buntu

    return dfs([start], True) or dfs([start], False)  # coba mulai mendatar; kalau gagal, mulai tegak

def modi(p: Masalah, X0, basis0, max_iter=1000, tol=1e-9):
    m, n, C = p.m, p.n, p.C  # ukuran dan matriks biaya
    X = X0.copy()  # salin alokasi agar X0 tidak berubah
    basis = perbaiki_basis(basis0, m, n)  # lengkapi basis menjadi m+n-1 sel
    hist = []  # riwayat iterasi
    for it in range(1, max_iter + 1):  # satu putaran = satu iterasi MODI
        u = [None] * m  # nilai baris (m_i)
        v = [None] * n  # nilai kolom (n_j)
        u[0] = 0.0  
        # menghitung semua u dan v dari persamaan c_ij = u_i + v_j pada sel basis; ulangi sampai tidak ada yang bertambah
        berubah = True
        while berubah:
            berubah = False
            for (i, j) in basis:
                if u[i] is not None and v[j] is None:
                    v[j] = C[i, j] - u[i]; berubah = True  # nilai kolom j = c_ij - u_i
                elif u[i] is None and v[j] is not None:
                    u[i] = C[i, j] - v[j]; berubah = True  # nilai baris i = c_ij - v_j
        d = np.full((m, n), np.nan)  # matriks indeks perbaikan d_ij (NaN untuk sel basis)
        # d_ij = c_ij - u_i - v_j untuk setiap sel non-basis
        for i in range(m):
            for j in range(n):
                if (i, j) not in basis:
                    d[i, j] = C[i, j] - u[i] - v[j]
        dmin = np.nanmin(d)  # d terkecil (paling negatif)
        # rec = catatan iterasi ini: biaya saat ini, u, v, d, d terkecil, jumlah d negatif, dan apakah sudah optimal
        rec = dict(it=it, cost=biaya_total(p, X), u=list(u), v=list(v), d=d, dmin=float(dmin),
                   n_neg=int((d < -tol).sum()), optimal=bool(dmin >= -tol))
        hist.append(rec) 
        # semua d >= 0: solusi optimal maka selesai
        if rec["optimal"]:
            return X, basis, hist
        i0, j0 = np.unravel_index(np.nanargmin(d), d.shape)  # sel masuk = sel dengan d paling negatif
        loop = cari_loop(basis, (i0, j0))  # loop tertutup dari sel masuk
        minus = loop[1::2]  # sel bertanda minus (posisi ganjil di loop)
        theta = min(X[c] for c in minus)  # theta = alokasi terkecil pada sel bertanda minus
        leaving = [c for c in minus if abs(X[c] - theta) < 1e-9][0]  # sel keluar = sel minus pertama yang nilainya sama dengan theta
        # simpan detail iterasi (sel masuk/keluar, loop, theta) untuk tabel dan penjelasan
        rec.update(entering=(int(i0), int(j0)), loop=loop, loop_x=[float(X[c]) for c in loop],
                   theta=float(theta), leaving=leaving)
        # geser alokasi: sel plus ditambah theta, sel minus dikurangi theta
        for k, c in enumerate(loop):
            X[c] += theta if k % 2 == 0 else -theta
            if abs(X[c]) < 1e-9: X[c] = 0.0  # sisa nyaris 0 dibulatkan jadi 0
        basis.add((int(i0), int(j0)))  # sel masuk menjadi basis
        basis.discard(leaving)  # sel keluar dilepas dari basis
        rec["cost_after"] = biaya_total(p, X)  # biaya setelah perbaikan
    raise RuntimeError("MODI tidak konvergen")  # batas pengaman: tidak optimal dalam max_iter iterasi


# tabel hasil akhir: alokasi, biaya, dan ringkasan tiap tujuan
def tabel_langkah(log) -> pd.DataFrame:
    return pd.DataFrame(log).set_index("Langkah")  # log langkah -> tabel dengan indeks Langkah


def tabel_alokasi(p: Masalah, X) -> pd.DataFrame:
    df = pd.DataFrame({"Demand awal": p.D}, index=p.dst)  # tabel per tujuan; kolom awal = demand
    # satu kolom per sumber berisi jumlah kirimannya
    for i in range(p.m):
        df[p.src[i]] = X[i, :]
    df["Terkirim"] = X.sum(axis=0)  # total terkirim per tujuan
    df["Sisa demand"] = p.D - X.sum(axis=0)  # sisa demand (0 bila terpenuhi)
    df["Biaya"] = (X * p.C).sum(axis=0)  # biaya per tujuan
    return df.astype(int)  

# matriks sumber x tujuan berisi jumlah kiriman (kg)
def matriks_alokasi(p: Masalah, X) -> pd.DataFrame:
    return pd.DataFrame(X, index=p.src, columns=p.dst)  

# daftar jalur yang dipakai: pemasok, tujuan, jumlah, biaya per kg, total biaya
def detail_pengiriman(p: Masalah, X) -> pd.DataFrame:
    baris = []  # kumpulan jalur yang dipakai
    for i in range(p.m):
        for j in range(p.n):
            # hanya sel yang dipakai (kiriman > 0)
            if X[i, j] > 0:
                baris.append({"Pemasok": p.src[i], "Tujuan": p.dst[j], "Jumlah (kg)": float(X[i, j]),
                              "Biaya per kg": float(p.C[i, j]), "Total Biaya": float(X[i, j] * p.C[i, j])})
    return pd.DataFrame(baris, columns=["Pemasok", "Tujuan", "Jumlah (kg)", "Biaya per kg", "Total Biaya"])  

# penggunaan supply tiap sumber: supply awal, terpakai, dan sisa
def ringkasan_gudang(p: Masalah, X) -> pd.DataFrame:
    return pd.DataFrame({"Supply awal": p.S.astype(int), "Terpakai": X.sum(axis=1).astype(int),
                         "Sisa supply": (p.S - X.sum(axis=1)).astype(int)}, index=p.src)


# tabel ringkasan iterasi MODI: biaya, d terkecil, sel masuk, theta, sel keluar, biaya baru
def tabel_modi(p: Masalah, hist) -> pd.DataFrame:
    baris = []
    for h in hist:
        # iterasi terakhir (sudah optimal): tidak ada sel masuk/keluar
        if h["optimal"]:
            baris.append({"Iterasi": h["it"], "Biaya": int(h["cost"]), "min d_ij": h["dmin"],
                          "Sel masuk": "-", "Theta (kg)": None, "Sel keluar": "-",
                          "Biaya baru": int(h["cost"])})
        else:
            # iterasi perbaikan: tampilkan sel masuk, theta, sel keluar, dan biaya baru
            i0, j0 = h["entering"]
            l0, l1 = h["leaving"]
            baris.append({"Iterasi": h["it"], "Biaya": int(h["cost"]), "min d_ij": h["dmin"],
                          "Sel masuk": f"{p.src[i0]} → {p.dst[j0]}", "Theta (kg)": int(h["theta"]),
                          "Sel keluar": f"{p.src[l0]} → {p.dst[l1]}", "Biaya baru": int(h["cost_after"])})
    return pd.DataFrame(baris).set_index("Iterasi")  # hasil: tabel dengan indeks Iterasi


def penjelasan_iterasi(p: Masalah, h) -> str:
    mi = ", ".join(f"m({p.src[i]}) = {h['u'][i]:g}" for i in range(p.m))  # daftar nilai m_i, mis. 'm(G. Ratim) = 0'
    # awal teks: biaya saat ini dan langkah 1 (hitung m_i dan n_j)
    teks = [f"**Biaya saat ini:** {h['cost']:,.0f}",
            f"1. Dari sel basis (c_ij = m_i + n_j, m_1 = 0): {mi}."]
    # iterasi optimal: cukup jelaskan bahwa semua d >= 0
    if h["optimal"]:
        teks.append(f"2. Hitung d_ij = c_ij − m_i − n_j: semua d_ij ≥ 0 (terkecil = {h['dmin']:g}).")
        teks.append("3. Tidak ada sel yang bisa menurunkan biaya, jadi **solusi sudah optimal**.")
    else:
        # iterasi perbaikan: jelaskan sel masuk, loop, theta, sel keluar, dan perubahan biaya
        i0, j0 = h["entering"]
        l0, l1 = h["leaving"]
        tanda = []  # daftar sel loop dengan tanda + atau -
        # beri tanda plus/minus bergantian; sel bertanda minus ditampilkan beserta alokasinya
        for k, (c, x) in enumerate(zip(h["loop"], h["loop_x"])):
            sg = "+" if k % 2 == 0 else "−"
            tanda.append(f"({p.src[c[0]]}, {p.dst[c[1]]}){sg}" + (f" [x = {x:,.0f}]" if sg == "−" else ""))
        teks += [
            f"2. Ada {h['n_neg']} sel non-basis dengan d_ij < 0. Paling negatif: "
            f"({p.src[i0]} → {p.dst[j0]}) dengan d = {h['dmin']:g}, jadi sel ini masuk basis.",
            "3. Loop tertutup: " + " → ".join(tanda) + ".",
            f"4. theta = min x pada sel bertanda − = {h['theta']:,.0f}; sel keluar = ({p.src[l0]} → {p.dst[l1]}). "
            f"Sel + ditambah {h['theta']:,.0f}, sel − dikurangi {h['theta']:,.0f}.",
            f"5. Perubahan biaya = theta × d = {h['theta']:,.0f} × {h['dmin']:g} = {h['theta'] * h['dmin']:,.0f}, "
            f"jadi biaya baru = **{h['cost_after']:,.0f}**.",
        ]
    return "\n\n".join(teks)  # gabungkan langkah dengan baris kosong (format markdown)

# Ukur waktu: jalankan fungsi sebanyak 'ulang' kali. Hasil: (median waktu dalam ms, hasil terakhir fungsi)
def ukur(fungsi, ulang=20):
    waktu = []  # daftar lama jalan tiap ulangan (detik)
    hasil = None  # hasil fungsi terakhir
    for _ in range(ulang):
        t0 = time.perf_counter()  # catat waktu mulai (jam beresolusi tinggi)
        hasil = fungsi()  # jalankan fungsi yang diukur
        waktu.append(time.perf_counter() - t0)  # simpan lama jalan
    return float(np.median(waktu) * 1000), hasil  # median x 1000 = milidetik, plus hasil fungsi


@dataclass
class Hasil:  
    nama: str  # nama metode
    X0: np.ndarray  # alokasi solusi awal
    basis0: set  # sel basis solusi awal
    log: list  # log langkah solusi awal
    Xopt: np.ndarray  # alokasi setelah MODI (optimal)
    hist: list  # riwayat iterasi MODI
    biaya_awal: float  # total biaya solusi awal
    biaya_opt: float  # total biaya optimal (hasil MODI)
    t_awal_ms: float = 0.0  # median waktu solusi awal (ms)
    t_modi_ms: float = 0.0  # median waktu MODI (ms)

    @property
    def iterasi_modi(self): return len(self.hist) - 1  # jumlah iterasi perbaikan = jumlah catatan - 1 (catatan terakhir hanya uji optimal)

# jalankan metode terpilih (atau semua) + MODI + ukur waktu
def selesaikan(p: Masalah, metode=None, ulang_waktu=20) -> dict:
    metode = metode or METODE  # bila tidak dipilih, pakai keempat metode
    out = {}  # kamus hasil: nama -> Hasil
    for nama in metode:
        f = FUNGSI[nama]  # fungsi metode (mis. vam)
        log = []  # wadah log langkah
        X0, B0 = f(p, log)  # solusi awal + sel basis, sambil mengisi log
        Xo, _, hist = modi(p, X0, B0)  # MODI dari solusi awal -> alokasi optimal dan riwayat
        t_awal, _ = ukur(lambda: f(p), ulang_waktu)  # waktu solusi awal (median, tanpa log)
        t_modi, _ = ukur(lambda: modi(p, X0, B0), ulang_waktu)  # waktu MODI (median)
        out[nama] = Hasil(nama, X0, B0, log, Xo, hist, biaya_total(p, X0), biaya_total(p, Xo),
                          t_awal, t_modi)
    return out 


# tabel perbandingan metode (biaya awal, selisih dari optimum, iterasi, waktu); biaya_lp = optimum dari linprog bila ada
def tabel_perbandingan(hasil: dict, biaya_lp: float | None = None) -> pd.DataFrame:
    rows = []  
    for nama, h in hasil.items():
        opt = biaya_lp if biaya_lp is not None else h.biaya_opt  
        rows.append({"Metode": nama, "Biaya solusi awal": h.biaya_awal,
                     "Selisih dari optimum": h.biaya_awal - opt,
                     "Selisih (%)": round((h.biaya_awal - opt) / opt * 100, 3),
                     "Iterasi MODI": h.iterasi_modi, "Biaya optimal (MODI)": h.biaya_opt,
                     "Waktu solusi awal (ms)": round(h.t_awal_ms, 3),
                     "Waktu MODI (ms)": round(h.t_modi_ms, 3),
                     "Waktu total (ms)": round(h.t_awal_ms + h.t_modi_ms, 3)})
    return pd.DataFrame(rows).set_index("Metode")  

def biaya_linprog(p: Masalah) -> float:
    from scipy.optimize import linprog 
    A, b = [], []  # A = koefisien kendala, b = ruas kanan
    # kendala supply: total kiriman dari sumber i = S[i]
    for i in range(p.m):
        r = np.zeros((p.m, p.n)); r[i, :] = 1; A.append(r.ravel()); b.append(p.S[i])  # 1 pada semua sel sumber i, 0 di tempat lain (diratakan jadi satu baris kendala)
    # kendala demand: total kiriman ke tujuan j = D[j]
    for j in range(p.n):
        c = np.zeros((p.m, p.n)); c[:, j] = 1; A.append(c.ravel()); b.append(p.D[j])
    res = linprog(p.C.ravel(), A_eq=np.array(A), b_eq=np.array(b), bounds=(0, None), method="highs")  # minimalkan jumlah (c_ij * x_ij) dengan x >= 0, memakai solver HiGHS
    return float(res.fun)  # hasil: biaya optimal program linear


# tabel gabungan
def tabel_gabungan(p: Masalah, hasil: dict, solusi="awal") -> pd.DataFrame:
    # isi(X, j): teks 'Sumber jumlah + Sumber jumlah' untuk tujuan j
    def isi(X, j):
        return " + ".join(f"{p.src[i]} {X[i, j]:,.0f}" for i in range(p.m) if X[i, j] > 0)
    df = pd.DataFrame({"Demand": p.D.astype(int)}, index=p.dst)  # tabel dengan kolom Demand
    for nama, h in hasil.items():
        X = h.X0 if solusi == "awal" else h.Xopt  # pilih alokasi awal atau optimal
        df[nama] = [isi(X, j) for j in range(p.n)]  # satu kolom per metode
    df.index.name = "Tujuan"  # beri nama indeks
    return df  # hasil: tabel gabungan
