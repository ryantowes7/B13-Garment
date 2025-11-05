import sqlite3

DB_PATH = "b13garmen.db"

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# Hapus orders_old jika masih ada
cursor.execute("DROP TABLE IF EXISTS orders_old;")

# Rename tabel lama
cursor.execute("ALTER TABLE orders RENAME TO orders_old;")

# CREATE TABLE baru, harga_satuan boleh NULL
cursor.execute("""
CREATE TABLE orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    no_orderan TEXT NOT NULL,
    nama TEXT NOT NULL,
    nohp TEXT NOT NULL,
    alamat TEXT NOT NULL,
    jenis_produk TEXT NOT NULL,
    desain TEXT NOT NULL,
    subdesain TEXT,
    toko TEXT NOT NULL,
    jenis_kain TEXT NOT NULL,
    warna TEXT NOT NULL,
    lengan_pendek BOOLEAN DEFAULT 0,
    lengan_panjang BOOLEAN DEFAULT 0,
    ukuran_data TEXT,
    harga_satuan REAL, -- sekarang boleh NULL
    dp REAL NOT NULL,
    total_tagihan REAL NOT NULL,
    sisa REAL NOT NULL,
    tanggal_pesan TEXT NOT NULL,
    deadline TEXT NOT NULL,
    gambar_mockup TEXT,
    harga_satuan_pendek REAL DEFAULT 0,
    harga_satuan_panjang REAL DEFAULT 0
);
""")

# Copy data persis urutan dan nama kolomnya
cursor.execute("""
INSERT INTO orders (
    id, no_orderan, nama, nohp, alamat, jenis_produk, desain, subdesain, toko, jenis_kain, warna,
    lengan_pendek, lengan_panjang, ukuran_data, harga_satuan, dp, total_tagihan, sisa,
    tanggal_pesan, deadline, gambar_mockup, harga_satuan_pendek, harga_satuan_panjang
)
SELECT
    id, no_orderan, nama, nohp, alamat, jenis_produk, desain, subdesain, toko, jenis_kain, warna,
    lengan_pendek, lengan_panjang, ukuran_data, harga_satuan, dp, total_tagihan, sisa,
    tanggal_pesan, deadline, gambar_mockup, harga_satuan_pendek, harga_satuan_panjang
FROM orders_old;
""")

cursor.execute("DROP TABLE orders_old;")
conn.commit()
conn.close()
print("Migrasi sukses! Kolom harga_satuan sekarang boleh kosong (nullable).")