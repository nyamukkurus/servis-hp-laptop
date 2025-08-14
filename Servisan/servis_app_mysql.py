# ===============================================================
# Aplikasi Pendataan Servis HP & Laptop (GUI Tkinter + MySQL Online)
# File : servis_app_mysql.py
# Deskripsi : CRUD lengkap, filter/cari, hitung otomatis "sisa",
#             terhubung ke database **MySQL online** (bisa diakses dari mana saja),
#             serta komentar/penjelasan pada baris-baris penting.
# ===============================================================

# --- Cara pakai singkat ---
# 1) Install dependency:  pip install mysql-connector-python
# 2) Siapkan database MySQL online (Railway/Planetscale/hosting/VPS).
# 3) Isi kredensial di bagian KONFIGURASI_DB di bawah.
# 4) Jalankan: python servis_app_mysql.py

# --- Import modul standar Python untuk GUI dan DB ---
import tkinter as tk                               # tk: modul inti Tkinter untuk GUI
from tkinter import ttk, messagebox, filedialog    # ttk: widget modern, messagebox: dialog popup, filedialog: dialog file
import mysql.connector                             # mysql-connector: driver resmi MySQL untuk Python
from mysql.connector import Error                  # Error: kelas error spesifik untuk MySQL
from datetime import datetime                      # datetime: untuk tanggal/waktu otomatis dan format
import csv                                         # csv: untuk ekspor data ke file CSV
import os                                          # os: utilitas sistem (cek file, path, dsb)

# --- Konstanta aplikasi & konfigurasi DB ---
APP_TITLE = "Pendataan Servis HP & Laptop (Online)"             # Judul window
APP_WIDTH, APP_HEIGHT = 1200, 720                                # Ukuran default window
TABLE_NAME = "servis"                                           # Nama tabel MySQL

# >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
# KONFIGURASI_DB: GANTI sesuai kredensial MySQL online Anda
# Atau isi lewat ENV VAR: DB_HOST, DB_USER, DB_PASS, DB_NAME, DB_PORT
# <<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<
KONFIGURASI_DB = {
    "host": os.getenv("DB_HOST", "your-db-host"),           # contoh: "containers-us-west-12.railway.app"
    "user": os.getenv("DB_USER", "your-username"),         # contoh: "root" atau username dari provider
    "password": os.getenv("DB_PASS", "your-password"),     # password MySQL Anda
    "database": os.getenv("DB_NAME", "your-database"),     # nama database
    "port": int(os.getenv("DB_PORT", "3306")),             # port MySQL (default 3306 / dari provider)
}

# --- Pilihan status pekerjaan servis yang umum ---
STATUS_OPTIONS = [
    "Masuk",
    "Diperiksa",
    "Diperbaiki",
    "Menunggu Sparepart",
    "Selesai",
    "Diambil"
]

# --- Pilihan tipe perangkat ---
TIPE_OPTIONS = [
    "HP",
    "Laptop"
]

# --- Definisi kolom data yang disimpan dan ditampilkan ---
# Urutan kolom penting untuk Treeview dan CSV
COLUMNS = [
    "id",              # primary key (INT AUTO_INCREMENT)
    "tanggal",         # tanggal masuk / dibuat (YYYY-MM-DD)
    "nama",            # nama pelanggan
    "kontak",          # no telp/WA
    "tipe",            # HP/Laptop
    "merek_model",     # merek dan model perangkat
    "keluhan",         # deskripsi masalah
    "status",          # status pengerjaan
    "estimasi_biaya",  # estimasi biaya servis
    "biaya_real",      # biaya real setelah selesai
    "dp",              # down payment / uang muka
    "sisa",            # sisa pembayaran = (biaya_real atau estimasi) - dp
    "catatan"          # catatan tambahan (serial number, kelengkapan, dsb)
]

# ===============================================================
# KELAS DATABASE: koneksi & query MySQL online
# ===============================================================
class Database:
    def __init__(self, cfg: dict):
        self.cfg = cfg                                           # simpan konfigurasi koneksi
        self.conn = None                                         # placeholder koneksi
        self._connect()                                          # coba konek ke MySQL
        self._create_table_if_not_exists()                       # pastikan tabel tersedia

    def _connect(self):
        """Membuat koneksi ke MySQL dengan opsi dictionary cursor."""
        try:
            # Buat koneksi; gunakan auth & port sesuai provider
            self.conn = mysql.connector.connect(
                host=self.cfg["host"],
                user=self.cfg["user"],
                password=self.cfg["password"],
                database=self.cfg["database"],
                port=self.cfg["port"],
                autocommit=False,           # kita commit manual agar konsisten
                connection_timeout=10,      # timeout koneksi biar cepat gagal kalau salah kredensial
            )
        except Error as e:
            raise RuntimeError(f"Gagal konek ke MySQL: {e}")

    def _cursor(self):
        """Dapatkan cursor dictionary; auto-reconnect jika perlu."""
        try:
            if self.conn is None or not self.conn.is_connected():
                self._connect()
            return self.conn.cursor(dictionary=True, buffered=True)
        except Error as e:
            self._connect()
            return self.conn.cursor(dictionary=True, buffered=True)

    def _create_table_if_not_exists(self):
        # Buat tabel jika belum ada dengan skema kolom sesuai COLUMNS
        sql = f"""
        CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
            id INT AUTO_INCREMENT PRIMARY KEY,
            tanggal DATE NOT NULL,
            nama VARCHAR(120) NOT NULL,
            kontak VARCHAR(120),
            tipe VARCHAR(20),
            merek_model VARCHAR(160),
            keluhan TEXT,
            status VARCHAR(50),
            estimasi_biaya DECIMAL(12,2) DEFAULT 0,
            biaya_real DECIMAL(12,2) DEFAULT 0,
            dp DECIMAL(12,2) DEFAULT 0,
            sisa DECIMAL(12,2) DEFAULT 0,
            catatan VARCHAR(255)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """
        cur = self._cursor()
        cur.execute(sql)
        self.conn.commit()
        cur.close()

    def insert(self, data: dict) -> int:
        """Insert baris baru; mengembalikan ID baris."""
        # Pastikan kolom 'id' tidak ikut saat insert
        if "id" in data:
            data = {k: v for k, v in data.items() if k != "id"}

        columns = ", ".join(data.keys())                        # contoh: tanggal, nama, kontak, ...
        placeholders = ", ".join(["%s" for _ in data])         # MySQL pakai %s sebagai placeholder
        values = list(data.values())                              # nilai sesuai urutan kolom

        sql = f"INSERT INTO {TABLE_NAME} ({columns}) VALUES ({placeholders})"
        cur = self._cursor()
        cur.execute(sql, values)
        self.conn.commit()
        last_id = cur.lastrowid
        cur.close()
        return last_id

    def update(self, row_id: int, data: dict):
        """Update baris berdasarkan ID."""
        if "id" in data:
            data = {k: v for k, v in data.items() if k != "id"}
        set_clause = ", ".join([f"{k}=%s" for k in data.keys()])
        values = list(data.values()) + [row_id]
        sql = f"UPDATE {TABLE_NAME} SET {set_clause} WHERE id=%s"
        cur = self._cursor()
        cur.execute(sql, values)
        self.conn.commit()
        cur.close()

    def delete(self, row_id: int):
        """Hapus baris berdasarkan ID."""
        cur = self._cursor()
        cur.execute(f"DELETE FROM {TABLE_NAME} WHERE id=%s", (row_id,))
        self.conn.commit()
        cur.close()

    def fetch(self, filters: dict | None = None):
        """Ambil data dengan opsi filter (keyword, tipe, status)."""
        base = f"SELECT * FROM {TABLE_NAME}"
        where = []
        params = []

        if filters:
            keyword = (filters.get("keyword") or "").strip()
            tipe = filters.get("tipe")
            status = filters.get("status")

            if keyword:
                like = f"%{keyword}%"
                where.append("(nama LIKE %s OR kontak LIKE %s OR merek_model LIKE %s OR keluhan LIKE %s OR catatan LIKE %s)")
                params.extend([like, like, like, like, like])

            if tipe and tipe != "Semua":
                where.append("tipe = %s")
                params.append(tipe)

            if status and status != "Semua":
                where.append("status = %s")
                params.append(status)

        if where:
            base += " WHERE " + " AND ".join(where)

        base += " ORDER BY id DESC"

        cur = self._cursor()
        cur.execute(base, tuple(params))
        rows = cur.fetchall() or []
        cur.close()
        # Kembalikan list of dict; pastikan kolom numeric dalam bentuk primitive
        normalized = []
        for r in rows:
            r["estimasi_biaya"] = float(r.get("estimasi_biaya") or 0)
            r["biaya_real"] = float(r.get("biaya_real") or 0)
            r["dp"] = float(r.get("dp") or 0)
            r["sisa"] = float(r.get("sisa") or 0)
            normalized.append(r)
        return normalized

    def close(self):
        try:
            if self.conn and self.conn.is_connected():
                self.conn.close()
        except Exception:
            pass

# ===============================================================
# KELAS APLIKASI GUI
# ===============================================================
class ServisApp:
    def __init__(self, root: tk.Tk):
        self.root = root                                          # simpan referensi root window
        self.root.title(APP_TITLE)                                # set judul window
        self.root.geometry(f"{APP_WIDTH}x{APP_HEIGHT}")           # set ukuran window
        self.root.minsize(1000, 650)                              # batas minimal biar layout nggak pecah

        # Inisialisasi database MySQL; jika gagal, tampilkan pesan jelas
        try:
            self.db = Database(KONFIGURASI_DB)
        except Exception as e:
            messagebox.showerror("Koneksi DB Gagal", f"Tidak bisa terhubung ke MySQL online.

Cek konfigurasi di bagian KONFIGURASI_DB.

Detail: {e}")
            raise

        self._build_vars()                                        # siapkan variabel-variabel Tkinter (StringVar, DoubleVar)
        self._build_layout()                                      # bangun layout GUI (frame, form, table, toolbar)
        self._load_table()                                        # muat data awal ke tabel

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)     # hook ketika window ditutup

    # ---------------------
    # Variabel Form
    # ---------------------
    def _build_vars(self):
        self.var_id = tk.StringVar(value="")                      # id baris yang sedang diedit (kosong = mode tambah)
        self.var_tanggal = tk.StringVar(value=datetime.now().strftime("%Y-%m-%d"))  # tanggal default hari ini
        self.var_nama = tk.StringVar(value="")                    # nama pelanggan
        self.var_kontak = tk.StringVar(value="")                  # no telp/WA
        self.var_tipe = tk.StringVar(value=TIPE_OPTIONS[0])        # tipe perangkat default = HP
        self.var_merek_model = tk.StringVar(value="")             # merek & model
        self.var_status = tk.StringVar(value=STATUS_OPTIONS[0])    # status default = Masuk
        self.var_estimasi = tk.StringVar(value="0")               # estimasi biaya (StringVar agar mudah validasi kosong)
        self.var_biaya_real = tk.StringVar(value="0")            # biaya real
        self.var_dp = tk.StringVar(value="0")                    # down payment
        self.var_sisa = tk.StringVar(value="0")                  # sisa pembayaran (auto)
        self.var_catatan = tk.StringVar(value="")                 # catatan singkat

        # Variabel filter/cari
        self.var_keyword = tk.StringVar(value="")                 # kata kunci pencarian
        self.var_filter_tipe = tk.StringVar(value="Semua")        # filter tipe default = Semua
        self.var_filter_status = tk.StringVar(value="Semua")      # filter status default = Semua

    # ---------------------
    # Layout Utama
    # ---------------------
    def _build_layout(self):
        # Frame filter/search (atas)
        top = ttk.Frame(self.root, padding=10)                     # frame atas untuk filter/cari
        top.pack(fill=tk.X)                                        # isi horizontal penuh

        # Entry kata kunci
        ttk.Label(top, text="Cari (nama/kontak/merek/keluhan)").pack(side=tk.LEFT)
        ent_search = ttk.Entry(top, textvariable=self.var_keyword, width=40)
        ent_search.pack(side=tk.LEFT, padx=8)
        ent_search.bind("<KeyRelease>", lambda e: self._load_table())  # refresh tabel tiap ketik

        # Combobox filter tipe
        ttk.Label(top, text="Tipe").pack(side=tk.LEFT)
        cb_tipe = ttk.Combobox(top, state="readonly", values=["Semua"] + TIPE_OPTIONS, textvariable=self.var_filter_tipe, width=10)
        cb_tipe.pack(side=tk.LEFT, padx=8)
        cb_tipe.bind("<<ComboboxSelected>>", lambda e: self._load_table())

        # Combobox filter status
        ttk.Label(top, text="Status").pack(side=tk.LEFT)
        cb_status = ttk.Combobox(top, state="readonly", values=["Semua"] + STATUS_OPTIONS, textvariable=self.var_filter_status, width=20)
        cb_status.pack(side=tk.LEFT, padx=8)
        cb_status.bind("<<ComboboxSelected>>", lambda e: self._load_table())

        # Tombol reset filter
        ttk.Button(top, text="Reset Filter", command=self._reset_filter).pack(side=tk.LEFT, padx=8)

        # Frame utama berisi Form kiri dan Tabel kanan
        main = ttk.Frame(self.root, padding=(10, 0, 10, 10))       # frame utama
        main.pack(fill=tk.BOTH, expand=True)

        # Kolom kiri: Form input
        left = ttk.LabelFrame(main, text="Form Servis", padding=10)
        left.pack(side=tk.LEFT, fill=tk.Y)

        # Baris 1: tanggal, nama
        row1 = ttk.Frame(left)
        row1.pack(fill=tk.X, pady=2)
        ttk.Label(row1, text="Tanggal").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(row1, textvariable=self.var_tanggal, width=15).grid(row=1, column=0, sticky=tk.W)
        ttk.Label(row1, text="Nama").grid(row=0, column=1, sticky=tk.W, padx=(10,0))
        ttk.Entry(row1, textvariable=self.var_nama, width=28).grid(row=1, column=1, sticky=tk.W)

        # Baris 2: kontak, tipe
        row2 = ttk.Frame(left)
        row2.pack(fill=tk.X, pady=2)
        ttk.Label(row2, text="Kontak").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(row2, textvariable=self.var_kontak, width=20).grid(row=1, column=0, sticky=tk.W)
        ttk.Label(row2, text="Tipe").grid(row=0, column=1, sticky=tk.W, padx=(10,0))
        ttk.Combobox(row2, state="readonly", values=TIPE_OPTIONS, textvariable=self.var_tipe, width=10).grid(row=1, column=1, sticky=tk.W)

        # Baris 3: merek_model, status
        row3 = ttk.Frame(left)
        row3.pack(fill=tk.X, pady=2)
        ttk.Label(row3, text="Merek/Model").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(row3, textvariable=self.var_merek_model, width=28).grid(row=1, column=0, sticky=tk.W)
        ttk.Label(row3, text="Status").grid(row=0, column=1, sticky=tk.W, padx=(10,0))
        ttk.Combobox(row3, state="readonly", values=STATUS_OPTIONS, textvariable=self.var_status, width=18).grid(row=1, column=1, sticky=tk.W)

        # Baris 4: keluhan (multiline)
        row4 = ttk.Frame(left)
        row4.pack(fill=tk.X, pady=2)
        ttk.Label(row4, text="Keluhan").grid(row=0, column=0, sticky=tk.W)
        self.txt_keluhan = tk.Text(row4, height=4, width=46)       # Text widget untuk input multi-baris
        self.txt_keluhan.grid(row=1, column=0, columnspan=2, sticky=tk.W)

        # Baris 5: biaya
        row5 = ttk.Frame(left)
        row5.pack(fill=tk.X, pady=2)
        ttk.Label(row5, text="Estimasi").grid(row=0, column=0, sticky=tk.W)
        ent_estimasi = ttk.Entry(row5, textvariable=self.var_estimasi, width=12)
        ent_estimasi.grid(row=1, column=0, sticky=tk.W)
        ent_estimasi.bind("<KeyRelease>", lambda e: self._recalc_sisa())

        ttk.Label(row5, text="Biaya Real").grid(row=0, column=1, sticky=tk.W, padx=(10,0))
        ent_real = ttk.Entry(row5, textvariable=self.var_biaya_real, width=12)
        ent_real.grid(row=1, column=1, sticky=tk.W)
        ent_real.bind("<KeyRelease>", lambda e: self._recalc_sisa())

        ttk.Label(row5, text="DP").grid(row=0, column=2, sticky=tk.W, padx=(10,0))
        ent_dp = ttk.Entry(row5, textvariable=self.var_dp, width=10)
        ent_dp.grid(row=1, column=2, sticky=tk.W)
        ent_dp.bind("<KeyRelease>", lambda e: self._recalc_sisa())

        ttk.Label(row5, text="Sisa").grid(row=0, column=3, sticky=tk.W, padx=(10,0))
        ttk.Entry(row5, textvariable=self.var_sisa, width=12, state="readonly").grid(row=1, column=3, sticky=tk.W)

        # Baris 6: catatan (single line biar ringkas)
        row6 = ttk.Frame(left)
        row6.pack(fill=tk.X, pady=2)
        ttk.Label(row6, text="Catatan").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(row6, textvariable=self.var_catatan, width=46).grid(row=1, column=0, columnspan=2, sticky=tk.W)

        # Tombol aksi (Clear, Simpan, Update, Hapus, Ekspor)
        actions = ttk.Frame(left)
        actions.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(actions, text="Baru/Clear", command=self._clear_form).grid(row=0, column=0, padx=4, pady=4)
        ttk.Button(actions, text="Simpan/Tambah", command=self._save_new).grid(row=0, column=1, padx=4, pady=4)
        ttk.Button(actions, text="Update", command=self._update_selected).grid(row=0, column=2, padx=4, pady=4)
        ttk.Button(actions, text="Hapus", command=self._delete_selected).grid(row=0, column=3, padx=4, pady=4)
        ttk.Button(actions, text="Ekspor CSV", command=self._export_csv).grid(row=0, column=4, padx=4, pady=4)

        # Kolom kanan: Tabel/Treeview
        right = ttk.LabelFrame(main, text="Data Servis", padding=10)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(10,0))

        # Scrollbar untuk tabel
        self.tree = ttk.Treeview(right, columns=COLUMNS, show="headings", selectmode="browse")
        vsb = ttk.Scrollbar(right, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(right, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        # Definisikan heading dan lebar kolom
        for col in COLUMNS:
            self.tree.heading(col, text=col.capitalize())          # set judul kolom
            # atur lebar default berdasarkan nama kolom
            width = 80
            if col in ("id",):
                width = 50
            elif col in ("tanggal", "status", "tipe"):
                width = 110
            elif col in ("nama", "merek_model"):
                width = 160
            elif col in ("keluhan", "catatan"):
                width = 220
            elif col in ("estimasi_biaya", "biaya_real", "dp", "sisa"):
                width = 110
            elif col in ("kontak",):
                width = 130
            self.tree.column(col, width=width, anchor=tk.W, stretch=True)

        # Letakkan tabel dan scrollbars
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        right.rowconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)

        # Double click untuk load data ke form
        self.tree.bind("<Double-1>", self._on_tree_double_click)

        # Toolbar bawah: muat ulang
        bottom = ttk.Frame(self.root, padding=10)
        bottom.pack(fill=tk.X)
        ttk.Button(bottom, text="Muat Ulang", command=self._load_table).pack(side=tk.RIGHT)

    # ---------------------
    # Utilitas validasi & kalkulasi
    # ---------------------
    def _to_float(self, s: str) -> float:
        # Konversi string ke float aman (kosong/invalid jadi 0.0)
        try:
            return float(str(s).strip().replace(",", ""))       # buang koma pemisah ribuan kalau ada
        except Exception:
            return 0.0

    def _recalc_sisa(self):
        # Hitung sisa = (biaya_real jika >0 else estimasi) - dp
        estimasi = self._to_float(self.var_estimasi.get())         # ambil estimasi sebagai float
        real = self._to_float(self.var_biaya_real.get())           # ambil biaya real
        dp = self._to_float(self.var_dp.get())                     # ambil DP
        dasar = real if real > 0 else estimasi                     # pilih dasar perhitungan
        sisa = max(dasar - dp, 0.0)                                # sisa minimal 0
        self.var_sisa.set(f"{sisa:.2f}")                          # tampilkan dengan 2 desimal

    def _read_keluhan(self) -> str:
        # Ambil teks dari widget Text (keluhan)
        return self.txt_keluhan.get("1.0", tk.END).strip()

    def _set_keluhan(self, text: str):
        # Set teks ke widget Text (keluhan)
        self.txt_keluhan.delete("1.0", tk.END)
        self.txt_keluhan.insert("1.0", text or "")

    # ---------------------
    # Aksi Form
    # ---------------------
    def _clear_form(self):
        # Reset semua field ke default
        self.var_id.set("")
        self.var_tanggal.set(datetime.now().strftime("%Y-%m-%d"))
        self.var_nama.set("")
        self.var_kontak.set("")
        self.var_tipe.set(TIPE_OPTIONS[0])
        self.var_merek_model.set("")
        self.var_status.set(STATUS_OPTIONS[0])
        self.var_estimasi.set("0")
        self.var_biaya_real.set("0")
        self.var_dp.set("0")
        self.var_sisa.set("0")
        self.var_catatan.set("")
        self._set_keluhan("")
        self.tree.selection_remove(self.tree.selection())          # hilangkan seleksi di tabel

    def _validate_required(self) -> bool:
        # Validasi field wajib: nama tidak boleh kosong
        if not self.var_nama.get().strip():
            messagebox.showwarning("Validasi", "Nama pelanggan tidak boleh kosong.")
            return False
        # Validasi tanggal format sederhana (YYYY-MM-DD)
        try:
            datetime.strptime(self.var_tanggal.get().strip(), "%Y-%m-%d")
        except ValueError:
            messagebox.showwarning("Validasi", "Format tanggal harus YYYY-MM-DD.")
            return False
        return True

    def _collect_form_data(self) -> dict:
        # Kumpulkan data dari form, hitung sisa dulu biar konsisten
        self._recalc_sisa()
        data = {
            "tanggal": self.var_tanggal.get().strip(),
            "nama": self.var_nama.get().strip(),
            "kontak": self.var_kontak.get().strip(),
            "tipe": self.var_tipe.get().strip(),
            "merek_model": self.var_merek_model.get().strip(),
            "keluhan": self._read_keluhan(),
            "status": self.var_status.get().strip(),
            "estimasi_biaya": self._to_float(self.var_estimasi.get()),
            "biaya_real": self._to_float(self.var_biaya_real.get()),
            "dp": self._to_float(self.var_dp.get()),
            "sisa": self._to_float(self.var_sisa.get()),
            "catatan": self.var_catatan.get().strip(),
        }
        return data

    def _save_new(self):
        # Simpan data baru ke DB
        if not self._validate_required():                          # cek validasi minimal
            return
        data = self._collect_form_data()                           # kumpulkan data
        try:
            new_id = self.db.insert(data)                          # insert dan dapatkan id baru
            messagebox.showinfo("Sukses", f"Data tersimpan dengan ID: {new_id}")
            self._load_table()                                     # refresh tabel
            self._clear_form()                                     # kosongkan form
        except Exception as e:
            messagebox.showerror("Error", f"Gagal menyimpan data: {e}")

    def _update_selected(self):
        # Update baris terpilih menggunakan id
        if not self.var_id.get():                                  # pastikan ada id terpilih
            messagebox.showwarning("Info", "Pilih data di tabel lalu klik Update.")
            return
        if not self._validate_required():                          # validasi minimal
            return
        data = self._collect_form_data()                           # kumpulkan data
        try:
            self.db.update(int(self.var_id.get()), data)           # update berdasarkan id
            messagebox.showinfo("Sukses", "Data berhasil diupdate.")
            self._load_table()                                     # refresh tabel
        except Exception as e:
            messagebox.showerror("Error", f"Gagal update data: {e}")

    def _delete_selected(self):
        # Hapus baris terpilih
        if not self.var_id.get():                                  # pastikan ada id di form
            messagebox.showwarning("Info", "Pilih data di tabel lalu klik Hapus.")
            return
        if not messagebox.askyesno("Konfirmasi", "Yakin ingin menghapus data ini?"):
            return
        try:
            self.db.delete(int(self.var_id.get()))                 # hapus berdasarkan id
            messagebox.showinfo("Sukses", "Data berhasil dihapus.")
            self._load_table()                                     # refresh tabel
            self._clear_form()                                     # kosongkan form
        except Exception as e:
            messagebox.showerror("Error", f"Gagal menghapus data: {e}")

    def _export_csv(self):
        # Ekspor data hasil filter saat ini ke CSV melalui dialog file
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV Files", "*.csv")],
            initialfile=f"export_servis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        )
        if not path:                                              # batal jika user tutup dialog
            return
        try:
            # Ambil data sesuai filter aktif
            filters = {
                "keyword": self.var_keyword.get().strip(),
                "tipe": self.var_filter_tipe.get(),
                "status": self.var_filter_status.get(),
            }
            rows = self.db.fetch(filters)
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(COLUMNS)                           # tulis header kolom
                for r in rows:
                    writer.writerow([r.get(col, "") for col in COLUMNS])
            messagebox.showinfo("Sukses", f"Data diekspor ke: {path}")
        except Exception as e:
            messagebox.showerror("Error", f"Gagal ekspor CSV: {e}")

    # ---------------------
    # Tabel / Treeview
    # ---------------------
    def _load_table(self):
        # Muat data dari DB sesuai filter ke Treeview
        filters = {
            "keyword": self.var_keyword.get().strip(),
            "tipe": self.var_filter_tipe.get(),
            "status": self.var_filter_status.get(),
        }
        try:
            rows = self.db.fetch(filters)                         # ambil data dari DB online
        except Exception as e:
            messagebox.showerror("Error", f"Gagal mengambil data: {e}")
            return

        # Hapus semua baris lama di Treeview
        for item in self.tree.get_children():
            self.tree.delete(item)

        # Masukkan baris baru
        for r in rows:
            values = [r.get(col, "") for col in COLUMNS]         # susun sesuai urutan kolom
            self.tree.insert("", tk.END, values=values)

    def _on_tree_double_click(self, event):
        # Ambil item yang di-double click dan muat ke form untuk diedit
        sel = self.tree.selection()
        if not sel:
            return
        values = self.tree.item(sel[0], "values")                 # ambil tuple sesuai COLUMNS
        # Map ke variabel form sesuai urutan
        data_map = dict(zip(COLUMNS, values))
        # Isi form
        self.var_id.set(data_map.get("id", ""))
        self.var_tanggal.set(data_map.get("tanggal", ""))
        self.var_nama.set(data_map.get("nama", ""))
        self.var_kontak.set(data_map.get("kontak", ""))
        self.var_tipe.set(data_map.get("tipe", TIPE_OPTIONS[0]))
        self.var_merek_model.set(data_map.get("merek_model", ""))
        self.var_status.set(data_map.get("status", STATUS_OPTIONS[0]))
        self.var_estimasi.set(str(data_map.get("estimasi_biaya", "0")))
        self.var_biaya_real.set(str(data_map.get("biaya_real", "0")))
        self.var_dp.set(str(data_map.get("dp", "0")))
        self.var_sisa.set(str(data_map.get("sisa", "0")))
        self.var_catatan.set(data_map.get("catatan", ""))
        self._set_keluhan(data_map.get("keluhan", ""))

    def _reset_filter(self):
        # Reset filter dan keyword, lalu muat ulang data
        self.var_keyword.set("")
        self.var_filter_tipe.set("Semua")
        self.var_filter_status.set("Semua")
        self._load_table()

    def on_close(self):
        # Tutup koneksi DB sebelum keluar aplikasi
        try:
            self.db.close()
        except Exception:
            pass
        self.root.destroy()                                       # tutup window

# ===============================================================
# ENTRY POINT PROGRAM
# ===============================================================
if __name__ == "__main__":
    # Inisialisasi Tkinter root dan jalankan aplikasi
    root = tk.Tk()                                               # buat root window

    # (Opsional) Terapkan style ttk yang lebih modern jika tersedia
    try:
        from tkinter import font
        style = ttk.Style()
        # Gunakan tema bawaan yang terlihat rapi; 'clam' biasanya stabil
        style.theme_use('clam')
        # Sedikit perbaikan tampilan heading
        style.configure('Treeview.Heading', font=('Segoe UI', 10, 'bold'))
        style.configure('TLabel', font=('Segoe UI', 10))
        style.configure('TButton', font=('Segoe UI', 10))
        style.configure('TEntry', font=('Segoe UI', 10))
        default_font = font.nametofont("TkDefaultFont")
        default_font.configure(size=10, family='Segoe UI')
    except Exception:
        pass                                                      # kalau gagal, abaikan

    try:
        app = ServisApp(root)                                    # buat instance aplikasi
        root.mainloop()                                          # jalankan event loop GUI
    except Exception as e:
        # Jika gagal start (misal kredensial salah), tutup window bersih
        try:
            messagebox.showerror("Gagal Memulai Aplikasi", str(e))
        except Exception:
            print("Gagal Memulai Aplikasi:", e)
        finally:
            try:
                root.destroy()
            except Exception:
                pass
