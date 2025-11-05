from flask import Flask, render_template, request, redirect, url_for, jsonify, session, flash
from werkzeug.utils import secure_filename
from flask.json.provider import DefaultJSONProvider
from collections import defaultdict
from datetime import datetime
from sqlite3 import Row
import sqlite3
import os
import json
import re


class CustomJSONProvider(DefaultJSONProvider):
    def default(self, obj):
        if isinstance(obj, datetime):
            return obj.strftime("%Y-%m-%d %H:%M:%S")
        return super().default(obj)
    
app = Flask(__name__)
app.secret_key = 'your_secret_key_here'
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.json = CustomJSONProvider(app)


# Database Functions
def get_db_connection():
    conn = sqlite3.connect('b13garmen.db')
    conn.row_factory = sqlite3.Row
    return conn

# --- INIT DB (tambah tabel baru) ---
def init_db():
    conn = get_db_connection()
    # Kain
    conn.execute('''
        CREATE TABLE IF NOT EXISTS bahan (
            id TEXT PRIMARY KEY,
            nama_toko TEXT NOT NULL,
            jenis TEXT NOT NULL,
            warna TEXT NOT NULL,
            harga REAL NOT NULL
        )''')
    # Produk
    conn.execute('''
        CREATE TABLE IF NOT EXISTS produk (
            id TEXT PRIMARY KEY,
            produk TEXT NOT NULL,
            jenis TEXT NOT NULL,
            model TEXT NOT NULL,
            tipe_desain TEXT
        )''')
    # Percetakan
    conn.execute('''
        CREATE TABLE IF NOT EXISTS percetakan (
            id TEXT PRIMARY KEY,
            jenis TEXT NOT NULL,
            model TEXT NOT NULL,
            tipe_ukuran TEXT NOT NULL,
            harga REAL NOT NULL
        )''')
    # Jasa
    conn.execute('''
        CREATE TABLE IF NOT EXISTS jasa (
            id TEXT PRIMARY KEY,
            jasa TEXT NOT NULL,
            jenis TEXT NOT NULL,
            tipe TEXT NOT NULL,
            harga REAL NOT NULL
        )''')
    
    # Tabel pendukung
    conn.execute('''
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        no_orderan TEXT UNIQUE NOT NULL,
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
        harga_satuan REAL NOT NULL,
        dp REAL NOT NULL,
        total_tagihan REAL NOT NULL,
        sisa REAL NOT NULL,
        tanggal_pesan TEXT NOT NULL,
        deadline TEXT NOT NULL,
        gambar_mockup TEXT
    )''')
    
    conn.execute('''
    CREATE TABLE IF NOT EXISTS pilihan (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kategori TEXT NOT NULL,
        nilai TEXT NOT NULL UNIQUE
    )''')
    
    conn.execute('''
    CREATE TABLE IF NOT EXISTS biaya_produksi (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL,
        kategori TEXT NOT NULL,
        jenis TEXT NOT NULL,
        harga REAL NOT NULL,
        jumlah REAL NOT NULL,
        total REAL NOT NULL,
        FOREIGN KEY (order_id) REFERENCES orders (id)
    )''')
    
    
    conn.commit()
    conn.close()

init_db()

def migrate_add_items_data():
    conn = get_db_connection()
    cur = conn.execute("PRAGMA table_info(orders);")
    columns = [row[1] for row in cur.fetchall()]
    if 'items_data' not in columns:
        conn.execute("ALTER TABLE orders ADD COLUMN items_data TEXT;")
        conn.commit()
    conn.close()

# Helper Functions
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in {'png', 'jpg', 'jpeg'}

def generate_no_orderan(nama, kode_produk):
    now = datetime.now()
    tahun = now.strftime('%y')
    bulan = now.strftime('%m')
    initials = ''.join([w[0].upper() for w in nama.split()])[:2].ljust(2, 'X')
    kode_produk = kode_produk.upper().ljust(2, 'X')[:2]

    conn = get_db_connection()
    count_row = conn.execute(
        "SELECT COUNT(*) as cnt FROM orders WHERE no_orderan LIKE ?",
        (tahun+bulan+'%',)).fetchone()
    count = count_row['cnt'] + 1
    conn.close()

    return tahun + bulan + initials + kode_produk + f"{count:02d}"

def parse_pesanan_form(form):
    pesanan_dict = defaultdict(dict)
    re_pesanan = re.compile(r'^pesanan\[(\d+)\]\[(.+?)\]$')
    for key in form:
        m = re_pesanan.match(key)
        if m:
            idx, field = m.groups()
            # Remove trailing '][', '[]'
            field_clean = field.replace('][', '').replace('[]', '')
            value = form.getlist(key)
            pesanan_dict[idx][field_clean] = value if len(value) > 1 else value[0]
    return list(pesanan_dict.values())

def process_ukuran_data(request_form):
    ukuran_data = {
        'pendek': {'standar': {}, 'custom': []},
        'panjang': {'standar': {}, 'custom': []}
    }
    
    # Proses ukuran standar
    for jenis in ['pendek', 'panjang']:
        for ukuran in ['XS', 'S', 'M', 'L', 'XL']:
            key = f'ukuran_{ukuran}_{jenis}'
            if key in request_form:
                try:
                    qty = int(request_form.get(key, 0))
                    if qty > 0:
                        ukuran_data[jenis]['standar'][ukuran] = qty
                except ValueError:
                    pass
    
    # Proses custom size
    for jenis in ['pendek', 'panjang']:
        custom_names = request_form.getlist(f'custom_size_name_{jenis}[]')
        custom_quantities = request_form.getlist(f'custom_size_qty_{jenis}[]')
        
        for name, qty in zip(custom_names, custom_quantities):
            try:
                qty_int = int(qty)
                if name.strip() and qty_int > 0:
                    ukuran_data[jenis]['custom'].append({
                        'nama': name.strip(),
                        'jumlah': qty_int
                    })
            except ValueError:
                continue
    
    return ukuran_data

def extract_initials(value):
    parts = value.strip().split()
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    elif len(parts) == 1:
        return (parts[0][0] + parts[0][-1]).upper()
    return "--"

def extract_two_first(value):
    parts = value.strip().split()
    if len(parts) == 1:
        return (parts[0][:2]).upper()
    elif len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    return "--"

def generate_kain_id(toko, jenis, warna):
    toko_in = extract_initials(toko)
    jenis_in = extract_initials(jenis)
    warna_in = extract_initials(warna)
    base = toko_in + jenis_in + warna_in
    conn = get_db_connection()
    rows = conn.execute('SELECT id FROM bahan WHERE id LIKE ?', (base + '%',)).fetchall()
    used_numbers = sorted([int(row['id'][-1]) for row in rows if row['id'][-1].isdigit()])
    nomor = next((str(i) for i in range(1, 10) if i not in used_numbers), str(len(used_numbers)+1))
    conn.close()
    return base + nomor

def generate_produk_id(produk, jenis, model, tipe_desain):
    produk_in = extract_two_first(produk)
    jenis_in = extract_two_first(jenis)
    model_in = model.strip()[0].upper() if model.strip() else '-'
    tipe_in = tipe_desain.strip()[0].upper() if tipe_desain.strip() else '-'
    base = produk_in + jenis_in + model_in + tipe_in
    conn = get_db_connection()
    rows = conn.execute('SELECT id FROM produk WHERE id LIKE ?', (base + '%',)).fetchall()
    used_numbers = sorted([int(row['id'][-1]) for row in rows if row['id'][-1].isdigit()])
    nomor = next((str(i) for i in range(1, 10) if i not in used_numbers), str(len(used_numbers)+1))
    conn.close()
    return base + nomor

def generate_percetakan_id(jenis, model, tipe_ukuran):
    jenis_in = extract_initials(jenis)
    model_in = extract_initials(model)
    tipe_in = tipe_ukuran.strip()[0].upper() if tipe_ukuran.strip() else '-'
    base = jenis_in + model_in + tipe_in
    conn = get_db_connection()
    rows = conn.execute('SELECT id FROM percetakan WHERE id LIKE ?', (base + '%',)).fetchall()
    used_numbers = sorted([int(row['id'][-1]) for row in rows if row['id'][-1].isdigit()])
    nomor = next((str(i) for i in range(1, 10) if i not in used_numbers), str(len(used_numbers)+1))
    conn.close()
    return base + nomor

def generate_jasa_id(jasa, jenis, tipe):
    jasa_in = extract_initials(jasa)
    jenis_in = extract_initials(jenis)
    tipe_in = tipe.strip()[0].upper() if tipe.strip() else '-'
    base = jasa_in + jenis_in + tipe_in
    conn = get_db_connection()
    rows = conn.execute('SELECT id FROM jasa WHERE id LIKE ?', (base + '%',)).fetchall()
    used_numbers = sorted([int(row['id'][-1]) for row in rows if row['id'][-1].isdigit()])
    nomor = next((str(i) for i in range(1, 10) if i not in used_numbers), str(len(used_numbers)+1))
    conn.close()
    return base + nomor

# API Endpoints
@app.route('/api/semua_pilihan')
def get_semua_pilihan():
    conn = get_db_connection()
    pilihan = conn.execute('SELECT kategori, nilai FROM pilihan').fetchall()
    conn.close()
    result = {}
    for item in pilihan:
        if item['kategori'] not in result:
            result[item['kategori']] = []
        result[item['kategori']].append(item['nilai'])
    return jsonify(result)

@app.route('/api/tambah_pilihan', methods=['POST'])
def tambah_pilihan():
    data = request.get_json()
    conn = get_db_connection()
    try:
        conn.execute(
            'INSERT OR IGNORE INTO pilihan (kategori, nilai) VALUES (?, ?)',
            (data['kategori'], data['nilai'])
        )
        conn.commit()
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    finally:
        conn.close()

# --- API untuk dropdown berjenjang ---
@app.route('/api/kain/jenis_by_toko/<toko>')
def kain_jenis_by_toko(toko):
    conn = get_db_connection()
    jenis = conn.execute(
        'SELECT DISTINCT jenis FROM bahan WHERE nama_toko = ? ORDER BY jenis',
        (toko,)
    ).fetchall()
    conn.close()
    return jsonify([row['jenis'] for row in jenis])

@app.route('/api/kain/warna_by_toko_jenis/<toko>/<jenis>')
def kain_warna_by_toko_jenis(toko, jenis):
    conn = get_db_connection()
    warna = conn.execute(
        'SELECT DISTINCT warna FROM bahan WHERE nama_toko = ? AND jenis = ? ORDER BY warna',
        (toko, jenis)
    ).fetchall()
    conn.close()
    return jsonify([row['warna'] for row in warna])

@app.route('/api/produk/jenis_by_produk/<produk>')
def produk_jenis_by_produk(produk):
    conn = get_db_connection()
    jenis = conn.execute(
        'SELECT DISTINCT jenis FROM produk WHERE produk = ? ORDER BY jenis',
        (produk,)
    ).fetchall()
    conn.close()
    return jsonify([row['jenis'] for row in jenis])

@app.route('/api/produk/model_by_jenis/<jenis>')
def produk_model_by_jenis(jenis):
    conn = get_db_connection()
    model = conn.execute(
        'SELECT DISTINCT model FROM produk WHERE jenis = ? ORDER BY model',
        (jenis,)
    ).fetchall()
    conn.close()
    return jsonify([row['model'] for row in model])

@app.route('/api/percetakan/model_by_jenis/<jenis>')
def percetakan_model_by_jenis(jenis):
    conn = get_db_connection()
    model = conn.execute(
        'SELECT DISTINCT model FROM percetakan WHERE jenis = ? ORDER BY model',
        (jenis,)
    ).fetchall()
    conn.close()
    return jsonify([row['model'] for row in model])

@app.route('/api/percetakan/tipe_by_model/<model>')
def percetakan_tipe_by_model(model):
    conn = get_db_connection()
    tipe = conn.execute(
        'SELECT DISTINCT tipe_ukuran FROM percetakan WHERE model = ? ORDER BY tipe_ukuran',
        (model,)
    ).fetchall()
    conn.close()
    return jsonify([row['tipe_ukuran'] for row in tipe])

@app.route('/api/jasa/jenis_by_jasa/<jasa>')
def jasa_jenis_by_jasa(jasa):
    conn = get_db_connection()
    jenis = conn.execute(
        'SELECT DISTINCT jenis FROM jasa WHERE jasa = ? ORDER BY jenis',
        (jasa,)
    ).fetchall()
    conn.close()
    return jsonify([row['jenis'] for row in jenis])

@app.route('/api/jasa/tipe_by_jenis/<jenis>')
def jasa_tipe_by_jenis(jenis):
    conn = get_db_connection()
    tipe = conn.execute(
        'SELECT DISTINCT tipe FROM jasa WHERE jenis = ? ORDER BY tipe',
        (jenis,)
    ).fetchall()
    conn.close()
    return jsonify([row['tipe'] for row in tipe])

# --- API untuk mendapatkan data berdasarkan ID ---
@app.route('/api/get_produk/<id>')
def get_produk(id):
    conn = get_db_connection()
    produk = conn.execute('SELECT * FROM produk WHERE id = ?', (id,)).fetchone()
    conn.close()
    if produk:
        return jsonify(dict(produk))
    return jsonify({"status": "error", "message": "Produk tidak ditemukan"}), 404

@app.route('/api/get_bahan/<id>')
def get_bahan(id):
    conn = get_db_connection()
    bahan = conn.execute('SELECT * FROM bahan WHERE id = ?', (id,)).fetchone()
    conn.close()
    if bahan:
        # Sesuaikan nama field untuk konsistensi dengan frontend
        return jsonify({
            "id": bahan["id"],
            "nama_toko": bahan["nama_toko"],
            "jenis": bahan["jenis"],
            "warna": bahan["warna"],
            "harga": bahan["harga"]
        })
    return jsonify({"status": "error", "message": "Bahan tidak ditemukan"}), 404

@app.route('/api/get_percetakan/<id>')
def get_percetakan(id):
    conn = get_db_connection()
    percetakan = conn.execute('SELECT * FROM percetakan WHERE id = ?', (id,)).fetchone()
    conn.close()
    if percetakan:
        return jsonify(dict(percetakan))
    return jsonify({"status": "error", "message": "Percetakan tidak ditemukan"}), 404

@app.route('/api/get_jasa/<id>')
def get_jasa(id):
    conn = get_db_connection()
    jasa = conn.execute('SELECT * FROM jasa WHERE id = ?', (id,)).fetchone()
    conn.close()
    if jasa:
        return jsonify(dict(jasa))
    return jsonify({"status": "error", "message": "Jasa tidak ditemukan"}), 404

# --- ROUTE: Dashboard ---
@app.route('/')
def dashboard():
    conn = get_db_connection()
    orders = conn.execute('SELECT * FROM orders ORDER BY id DESC').fetchall()
    conn.close()
    processed_orders = []
    for order in orders:
        order_dict = dict(order)
        # Parse items_data (multi-pesanan)
        try:
            items_data = json.loads(order_dict.get('items_data') or '[]')
        except Exception:
            items_data = []
        order_dict['items_data'] = items_data

        # Ambil produk utama untuk dashboard
        if items_data and isinstance(items_data, list):
            main = items_data[0]
            order_dict['jenis_produk'] = main.get('jenis_produk', '')
            order_dict['ukuran_obj'] = {
                'jenis': main.get('jenis', ''),
                'model': main.get('model', ''),
                'tipe_desain': main.get('tipe_desain', '')
            }
        else:
            order_dict['jenis_produk'] = ''
            order_dict['ukuran_obj'] = {'jenis':'', 'model':'', 'tipe_desain':''}
        processed_orders.append(order_dict)
    return render_template(
        'dashboard.html',
        orders=processed_orders,
        current_date=datetime.now().strftime('%Y-%m-%d')
    )

@app.route('/orderan', methods=['GET', 'POST'])
def orderan():
    conn = get_db_connection()
    # Contoh pengambilan data untuk dropdown pada form, sesuaikan jika perlu
    daftar_toko = [row['nama_toko'] for row in conn.execute('SELECT DISTINCT nama_toko FROM bahan').fetchall()]
    bahan_by_toko_jenis = {}
    for row in conn.execute('SELECT nama_toko, jenis, warna FROM bahan ORDER BY nama_toko, jenis, warna').fetchall():
        toko, jenis, warna = row['nama_toko'], row['jenis'], row['warna']
        bahan_by_toko_jenis.setdefault(toko, {}).setdefault(jenis, []).append(warna)
    katalog_produk = [dict(row) for row in conn.execute('SELECT * FROM produk ORDER BY produk, jenis, model, tipe_desain').fetchall()]
    katalog_percetakan = [dict(row) for row in conn.execute('SELECT * FROM percetakan ORDER BY jenis, model, tipe_ukuran').fetchall()]
    katalog_jasa = [dict(row) for row in conn.execute('SELECT * FROM jasa ORDER BY jasa, jenis, tipe').fetchall()]
    daftar_produk = sorted(list(set([row['produk'] for row in katalog_produk])))

    

    if request.method == 'POST':
        try:
            nama = request.form.get('nama')
            nohp = request.form.get('nohp')
            alamat = request.form.get('alamat')
            tanggal_pesan = request.form.get('tanggal_pesan')
            deadline = request.form.get('deadline')
            dp = float(request.form.get('dp') or 0)

            # --- Parsing pesanan ---
            all_pesanan = parse_pesanan_form(request.form)
            

            # --- Biaya Produksi ---
            biaya_produksi = []
            percetakan_jenis = request.form.getlist('percetakan_jenis[]')
            percetakan_model = request.form.getlist('percetakan_model[]')
            percetakan_tipe = request.form.getlist('percetakan_tipe[]')
            percetakan_harga = request.form.getlist('percetakan_harga[]')
            percetakan_jumlah = request.form.getlist('percetakan_jumlah[]')
            
            for j, m, t, h, q in zip(percetakan_jenis, percetakan_model, percetakan_tipe, percetakan_harga, percetakan_jumlah):
                if j:
                    biaya_produksi.append({
                        'kategori': 'Percetakan',
                        'jenis': j,
                        'model': m,
                        'tipe': t,
                        'harga': float(h or 0),
                        'jumlah': float(q or 0)
                    })
            
            jasa_jasa = request.form.getlist('jasa_jasa[]')
            jasa_jenis = request.form.getlist('jasa_jenis[]')
            jasa_tipe = request.form.getlist('jasa_tipe[]')
            jasa_harga = request.form.getlist('jasa_harga[]')
            jasa_jumlah = request.form.getlist('jasa_jumlah[]')
            
            for js, jn, tp, h, q in zip(jasa_jasa, jasa_jenis, jasa_tipe, jasa_harga, jasa_jumlah):
                if js:
                    biaya_produksi.append({
                        'kategori': 'Jasa',
                        'jasa': js,
                        'jenis': jn,
                        'tipe': tp,
                        'harga': float(h or 0),
                        'jumlah': float(q or 0)
                    })

            # --- Perhitungan total_tagihan ---
            total_tagihan = 0
            for pesanan in all_pesanan:
                jenis_produk = pesanan.get('jenis_produk')
                if jenis_produk == 'Advertising':
                    harga_list = pesanan.get('advertising_harga', [])
                    jumlah_list = pesanan.get('advertising_jumlah', [])
                    dimensi_list = pesanan.get('advertising_dimensi', [])
                    if not isinstance(harga_list, list): harga_list = [harga_list]
                    if not isinstance(jumlah_list, list): jumlah_list = [jumlah_list]
                    if not isinstance(dimensi_list, list): dimensi_list = [dimensi_list]
                    for harga, jumlah, dimensi in zip(harga_list, jumlah_list, dimensi_list):
                        try:
                            total_tagihan += float(harga) * int(jumlah) * float(dimensi)
                        except Exception as e:
                            print(f'Err adv: {e}')
                elif jenis_produk == 'Jasa':
                    harga_list = pesanan.get('jasa_harga', [])
                    jumlah_list = pesanan.get('jasa_jumlah', [])
                    if not isinstance(harga_list, list): harga_list = [harga_list]
                    if not isinstance(jumlah_list, list): jumlah_list = [jumlah_list]
                    for harga, jumlah in zip(harga_list, jumlah_list):
                        try:
                            total_tagihan += float(harga) * int(jumlah)
                        except Exception as e:
                            print(f'Err jasa: {e}')
                elif jenis_produk == 'Garment':
                    total_pendek = sum(int(pesanan.get(f'ukuran_pendek_{ukr}', 0) or 0) for ukr in ['XS','S','M','L','XL'])
                    custom_qty = int(pesanan.get('custom_size_qty_pendek', 0) or 0)
                    custom_harga = float(pesanan.get('custom_size_harga_pendek', 0) or 0)
                    harga_satuan_pendek = float(pesanan.get('harga_satuan_pendek', 0) or 0)
                    total_tagihan += total_pendek * harga_satuan_pendek
                    total_tagihan += custom_qty * custom_harga
                    total_panjang = sum(int(pesanan.get(f'ukuran_panjang_{ukr}', 0) or 0) for ukr in ['XS','S','M','L','XL'])
                    harga_satuan_panjang = float(pesanan.get('harga_satuan_panjang', 0) or 0)
                    total_tagihan += total_panjang * harga_satuan_panjang

            sisa = total_tagihan - dp

            # --- Kalkulasi total biaya produksi ---
            total_biaya_produksi = sum(
                bp['harga'] * bp['jumlah']
                for bp in biaya_produksi
            )


            # --- Simpan gambar mockup jika ada ---
            gambar_mockup = ''
            if 'gambar_mockup' in request.files and request.files['gambar_mockup'].filename != '':
                file = request.files['gambar_mockup']
                filename = f"mockup_{nama}_{tanggal_pesan}.{file.filename.rsplit('.', 1)[-1].lower()}"
                filepath = os.path.join('static/uploads', filename)
                file.save(filepath)
                gambar_mockup = filename

            # --- Simpan ke database ---
            cursor = conn.cursor()
            cursor.execute('''INSERT INTO orders
                (no_orderan, nama, nohp, alamat, dp, total_tagihan, sisa, 
                 tanggal_pesan, deadline, gambar_mockup, items_data)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                (
                    generate_no_orderan(nama, 'ML'),
                    nama, nohp, alamat,
                    dp, total_tagihan, sisa,
                    tanggal_pesan, deadline,
                    gambar_mockup,
                    json.dumps(all_pesanan)
                ))
            
            order_id = cursor.lastrowid
            # Debug: Cetak data yang disimpan
            saved_order = conn.execute('SELECT items_data FROM orders WHERE id = ?', 
                                     (cursor.lastrowid,)).fetchone()
            # Insert biaya produksi
            for bp in biaya_produksi:
                if bp['kategori'] == 'Percetakan':
                    label = f"{bp['jenis']} - {bp['model']} - {bp['tipe']}"
                elif bp['kategori'] == 'Jasa':
                    label = f"{bp['jasa']} - {bp['jenis']} - {bp['tipe']}"
                else:
                    label = str(bp)
                
                cursor.execute(
                    '''INSERT INTO biaya_produksi (order_id, kategori, jenis, harga, jumlah, total)
                    VALUES (?, ?, ?, ?, ?, ?)''',
                    (order_id, bp['kategori'], label, bp['harga'], bp['jumlah'], bp['harga'] * bp['jumlah'])
                )

            conn.commit()
            conn.close()
            flash('Order berhasil disimpan.', 'success')
            return redirect(url_for('dashboard'))
        except Exception as e:
            conn.rollback()
            conn.close()
            flash(f'Gagal menyimpan order: {str(e)}', 'error')
            return redirect(url_for('orderan'))

    conn.close()
    return render_template('orderan.html',
        daftar_toko=daftar_toko,
        bahan_by_toko_jenis=bahan_by_toko_jenis,
        katalog_produk=katalog_produk,
        katalog_percetakan=katalog_percetakan,
        katalog_jasa=katalog_jasa,
        daftar_produk=daftar_produk
    )

@app.route('/katalog_bahan')
def katalog_bahan():
    conn = get_db_connection()

    # --- Ambil parameter halaman dari URL ---
    page_produk = int(request.args.get('page_produk', 1))
    page_kain = int(request.args.get('page_kain', 1))
    page_percetakan = int(request.args.get('page_percetakan', 1))
    page_jasa = int(request.args.get('page_jasa', 1))

    search_produk = request.args.get('search_produk', '').strip()
    search_kain = request.args.get('search_kain', '').strip()
    search_percetakan = request.args.get('search_percetakan', '').strip()
    search_jasa = request.args.get('search_jasa', '').strip()

    per_page = 25  # jumlah baris per halaman

    # --- Produk ---
    offset = (page_produk - 1) * per_page
    query_produk = "SELECT * FROM produk WHERE 1=1"
    params_produk = []
    if search_produk:
        query_produk += " AND (id LIKE ? OR produk LIKE ? OR jenis LIKE ? OR model LIKE ? OR tipe_desain LIKE ?)"
        like = f"%{search_produk}%"
        params_produk.extend([like, like, like, like, like])
    query_produk += " ORDER BY produk, jenis, model, tipe_desain LIMIT ? OFFSET ?"
    params_produk.extend([per_page, offset])
    daftar_produk = conn.execute(query_produk, params_produk).fetchall()
    total_produk = conn.execute(
        "SELECT COUNT(*) as total FROM produk WHERE 1=1" +
        (" AND (id LIKE ? OR produk LIKE ? OR jenis LIKE ? OR model LIKE ? OR tipe_desain LIKE ?)" if search_produk else ""),
        [like]*5 if search_produk else []
    ).fetchone()['total']
    total_pages_produk = (total_produk + per_page - 1) // per_page

    # --- Kain ---
    offset = (page_kain - 1) * per_page
    query_kain = "SELECT * FROM bahan WHERE 1=1"
    params_kain = []
    if search_kain:
        query_kain += " AND (id LIKE ? OR nama_toko LIKE ? OR jenis LIKE ? OR warna LIKE ? OR harga LIKE ?)"
        like = f"%{search_kain}%"
        params_kain.extend([like, like, like, like, like])
    query_kain += " ORDER BY nama_toko, jenis, warna LIMIT ? OFFSET ?"
    params_kain.extend([per_page, offset])
    daftar_bahan = conn.execute(query_kain, params_kain).fetchall()
    total_bahan = conn.execute(
        "SELECT COUNT(*) as total FROM bahan WHERE 1=1" +
        (" AND (id LIKE ? OR nama_toko LIKE ? OR jenis LIKE ? OR warna LIKE ? OR harga LIKE ?)" if search_kain else ""),
        [like]*5 if search_kain else []
    ).fetchone()['total']
    total_pages_bahan = (total_bahan + per_page - 1) // per_page

    # --- Percetakan ---
    offset = (page_percetakan - 1) * per_page
    query_percetakan = "SELECT * FROM percetakan WHERE 1=1"
    params_percetakan = []
    if search_percetakan:
        query_percetakan += " AND (id LIKE ? OR jenis LIKE ? OR model LIKE ? OR tipe_ukuran LIKE ? OR harga LIKE ?)"
        like = f"%{search_percetakan}%"
        params_percetakan.extend([like, like, like, like, like])
    query_percetakan += " ORDER BY jenis, model, tipe_ukuran LIMIT ? OFFSET ?"
    params_percetakan.extend([per_page, offset])
    daftar_percetakan = conn.execute(query_percetakan, params_percetakan).fetchall()
    total_percetakan = conn.execute(
        "SELECT COUNT(*) as total FROM percetakan WHERE 1=1" +
        (" AND (id LIKE ? OR jenis LIKE ? OR model LIKE ? OR tipe_ukuran LIKE ? OR harga LIKE ?)" if search_percetakan else ""),
        [like]*5 if search_percetakan else []
    ).fetchone()['total']
    total_pages_percetakan = (total_percetakan + per_page - 1) // per_page

    # --- Jasa ---
    offset = (page_jasa - 1) * per_page
    query_jasa = "SELECT * FROM jasa WHERE 1=1"
    params_jasa = []
    if search_jasa:
        query_jasa += " AND (id LIKE ? OR jasa LIKE ? OR jenis LIKE ? OR tipe LIKE ? OR harga LIKE ?)"
        like = f"%{search_jasa}%"
        params_jasa.extend([like, like, like, like, like])
    query_jasa += " ORDER BY jasa, jenis, tipe LIMIT ? OFFSET ?"
    params_jasa.extend([per_page, offset])
    daftar_jasa = conn.execute(query_jasa, params_jasa).fetchall()
    total_jasa = conn.execute(
        "SELECT COUNT(*) as total FROM jasa WHERE 1=1" +
        (" AND (id LIKE ? OR jasa LIKE ? OR jenis LIKE ? OR tipe LIKE ? OR harga LIKE ?)" if search_jasa else ""),
        [like]*5 if search_jasa else []
    ).fetchone()['total']
    total_pages_jasa = (total_jasa + per_page - 1) // per_page

    # --- Data tambahan untuk dropdown ---
    daftar_toko = [row['nama_toko'] for row in conn.execute('SELECT DISTINCT nama_toko FROM bahan').fetchall()]
    daftar_produk_list = [row['produk'] for row in conn.execute('SELECT DISTINCT produk FROM produk').fetchall()]
    daftar_jenis_percetakan = [row['jenis'] for row in conn.execute('SELECT DISTINCT jenis FROM percetakan').fetchall()]
    daftar_jasa_list = [row['jasa'] for row in conn.execute('SELECT DISTINCT jasa FROM jasa').fetchall()]
    
    conn.close()
    return render_template(
        'katalog.html',
        daftar_bahan=daftar_bahan,
        daftar_produk=daftar_produk,
        daftar_percetakan=daftar_percetakan,
        daftar_jasa=daftar_jasa,
        daftar_toko=daftar_toko,
        daftar_produk_list=daftar_produk_list,
        daftar_jenis_percetakan=daftar_jenis_percetakan,
        daftar_jasa_list=daftar_jasa_list,
        # pagination context
        page_produk=page_produk, total_pages_produk=total_pages_produk,
        page_kain=page_kain, total_pages_bahan=total_pages_bahan,
        page_percetakan=page_percetakan, total_pages_percetakan=total_pages_percetakan,
        page_jasa=page_jasa, total_pages_jasa=total_pages_jasa,
        search_produk=search_produk, search_kain=search_kain,
        search_percetakan=search_percetakan, search_jasa=search_jasa
    )


# --- CRUD ENDPOINT ---
@app.route('/tambah_bahan', methods=['POST'])
def tambah_bahan():
    try:
        nama_toko = request.form['nama_toko']
        jenis = request.form['jenis']
        warna = request.form['warna']
        harga = float(request.form['harga'])
        id_kain = generate_kain_id(nama_toko, jenis, warna)
        conn = get_db_connection()
        conn.execute(
            'INSERT INTO bahan (id, nama_toko, jenis, warna, harga) VALUES (?, ?, ?, ?, ?)',
            (id_kain, nama_toko, jenis, warna, harga)
        )
        conn.commit()
        conn.close()
        return jsonify({"status": "success", "tab": "bahan"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route('/update_bahan/<id>', methods=['POST'])
def update_bahan(id):
    try:
        nama_toko = request.form['nama_toko']
        jenis = request.form['jenis']
        warna = request.form['warna']
        harga = float(request.form['harga'])
        conn = get_db_connection()
        conn.execute(
            'UPDATE bahan SET nama_toko=?, jenis=?, warna=?, harga=? WHERE id=?',
            (nama_toko, jenis, warna, harga, id)
        )
        conn.commit()
        conn.close()
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route('/hapus_bahan/<id>', methods=['POST'])
def hapus_bahan(id):
    try:
        conn = get_db_connection()
        conn.execute('DELETE FROM bahan WHERE id=?', (id,))
        conn.commit()
        conn.close()
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route('/tambah_produk', methods=['POST'])
def tambah_produk():
    try:
        # Ambil field dari form, termasuk ID yang sudah di-generate oleh JS
        id_produk = request.form.get('id')
        produk = request.form.get('produk')
        jenis = request.form.get('jenis')
        model = request.form.get('model')
        tipe_desain = request.form.get('tipe_desain', '')

        conn = get_db_connection()
        conn.execute(
            'INSERT INTO produk (id, produk, jenis, model, tipe_desain) VALUES (?, ?, ?, ?, ?)',
            (id_produk, produk, jenis, model, tipe_desain)
        )
        conn.commit()
        conn.close()
        return jsonify({"status": "success", "tab": "produk"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route('/update_produk/<old_id>', methods=['POST'])
def update_produk(old_id):
    try:
        # Ambil semua field dari form, termasuk ID baru jika berubah!
        new_id = request.form.get('id')
        produk = request.form.get('produk')
        jenis = request.form.get('jenis')
        model = request.form.get('model')
        tipe_desain = request.form.get('tipe_desain', '')

        conn = get_db_connection()
        # Update semua kolom, termasuk ID jika berubah
        conn.execute(
            'UPDATE produk SET id=?, produk=?, jenis=?, model=?, tipe_desain=? WHERE id=?',
            (new_id, produk, jenis, model, tipe_desain, old_id)
        )
        conn.commit()
        conn.close()
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route('/hapus_produk/<id>', methods=['POST'])
def hapus_produk(id):
    try:
        conn = get_db_connection()
        conn.execute('DELETE FROM produk WHERE id=?', (id,))
        conn.commit()
        conn.close()
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route('/tambah_percetakan', methods=['POST'])
def tambah_percetakan():
    try:
        jenis = request.form['jenis']
        model = request.form['model']
        tipe_ukuran = request.form['tipe_ukuran']
        harga = float(request.form['harga'])
        id_percetakan = generate_percetakan_id(jenis, model, tipe_ukuran)
        conn = get_db_connection()
        conn.execute(
            'INSERT INTO percetakan (id, jenis, model, tipe_ukuran, harga) VALUES (?, ?, ?, ?, ?)',
            (id_percetakan, jenis, model, tipe_ukuran, harga)
        )
        conn.commit()
        conn.close()
        return jsonify({"status": "success", "tab": "percetakan"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route('/update_percetakan/<id>', methods=['POST'])
def update_percetakan(id):
    try:
        jenis = request.form['jenis']
        model = request.form['model']
        tipe_ukuran = request.form['tipe_ukuran']
        harga = float(request.form['harga'])
        conn = get_db_connection()
        conn.execute(
            'UPDATE percetakan SET jenis=?, model=?, tipe_ukuran=?, harga=? WHERE id=?',
            (jenis, model, tipe_ukuran, harga, id)
        )
        conn.commit()
        conn.close()
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route('/hapus_percetakan/<id>', methods=['POST'])
def hapus_percetakan(id):
    try:
        conn = get_db_connection()
        conn.execute('DELETE FROM percetakan WHERE id=?', (id,))
        conn.commit()
        conn.close()
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route('/tambah_jasa', methods=['POST'])
def tambah_jasa():
    try:
        jasa = request.form['jasa']
        jenis = request.form['jenis']
        tipe = request.form['tipe']
        harga = float(request.form['harga'])
        id_jasa = generate_jasa_id(jasa, jenis, tipe)
        conn = get_db_connection()
        conn.execute(
            'INSERT INTO jasa (id, jasa, jenis, tipe, harga) VALUES (?, ?, ?, ?, ?)',
            (id_jasa, jasa, jenis, tipe, harga)
        )
        conn.commit()
        conn.close()
        return jsonify({"status": "success", "tab": "jasa"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route('/update_jasa/<id>', methods=['POST'])
def update_jasa(id):
    try:
        jasa = request.form['jasa']
        jenis = request.form['jenis']
        tipe = request.form['tipe']
        harga = float(request.form['harga'])
        conn = get_db_connection()
        conn.execute(
            'UPDATE jasa SET jasa=?, jenis=?, tipe=?, harga=? WHERE id=?',
            (jasa, jenis, tipe, harga, id)
        )
        conn.commit()
        conn.close()
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

@app.route('/hapus_jasa/<id>', methods=['POST'])
def hapus_jasa(id):
    try:
        conn = get_db_connection()
        conn.execute('DELETE FROM jasa WHERE id=?', (id,))
        conn.commit()
        conn.close()
        return jsonify({"status": "success"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    
@app.route('/history')
def history():
    conn = get_db_connection()
    orders = conn.execute('''
        SELECT o.*, SUM(b.total) as total_biaya 
        FROM orders o
        LEFT JOIN biaya_produksi b ON o.id = b.order_id
        GROUP BY o.id
        ORDER BY o.id DESC
    ''').fetchall()
    total_order = len(orders)
    total_tagihan = sum([o['total_tagihan'] for o in orders])
    total_biaya = sum([o['total_biaya'] or 0 for o in orders])
    total_laba = total_tagihan - total_biaya

    processed_orders = []
    for order in orders:
        order_dict = dict(order)
        # PARSE items_data untuk multi-produk
        try:
            order_dict['items_data'] = json.loads(order_dict.get('items_data') or "[]")
        except Exception:
            order_dict['items_data'] = []
        # Backward compat: parse ukuran_obj jika ada (single produk legacy)
        try:
            order_dict['ukuran_obj'] = json.loads(order_dict.get('ukuran_data') or '{}')
        except Exception:
            order_dict['ukuran_obj'] = {}
        processed_orders.append(order_dict)
    conn.close()
    return render_template('history.html',
        orders=processed_orders,
        total_order=total_order,
        total_tagihan=total_tagihan,
        total_biaya=total_biaya,
        total_laba=total_laba
    )

@app.route('/order/<int:order_id>')
def order_detail(order_id):
    conn = get_db_connection()
    try:
        order = conn.execute('''
            SELECT o.*, SUM(b.total) as total_biaya 
            FROM orders o
            LEFT JOIN biaya_produksi b ON o.id = b.order_id
            WHERE o.id=?
            GROUP BY o.id
        ''', (order_id,)).fetchone()
        biaya_produksi = conn.execute('SELECT * FROM biaya_produksi WHERE order_id=?', (order_id,)).fetchall()
        if not order:
            flash("Order tidak ditemukan", "error")
            return redirect(url_for('dashboard'))

        order = dict(order)
        
        # Parse items_data
        try:
            items_data = json.loads(order.get('items_data', '[]'))
            if not isinstance(items_data, list):
                items_data = [items_data]
        except:
            items_data = []
            flash("Gagal memproses data pesanan", "warning")
        
        # Transformasi data ukuran
        processed_items = []
        for item in items_data:
            if isinstance(item, str):
                try:
                    item = json.loads(item)
                except:
                    continue
            
            if item.get('jenis_produk') == 'Garment':
                # Bangun struktur ukuran yang konsisten
                ukuran_data = {
                    'pendek': {
                        'standar': {
                            'XS': int(item.get('ukuran_pendek_XS', 0)),
                            'S': int(item.get('ukuran_pendek_S', 0)),
                            'M': int(item.get('ukuran_pendek_M', 0)),
                            'L': int(item.get('ukuran_pendek_L', 0)),
                            'XL': int(item.get('ukuran_pendek_XL', 0))
                        },
                        'custom': []
                    },
                    'panjang': {
                        'standar': {
                            'XS': int(item.get('ukuran_panjang_XS', 0)),
                            'S': int(item.get('ukuran_panjang_S', 0)),
                            'M': int(item.get('ukuran_panjang_M', 0)),
                            'L': int(item.get('ukuran_panjang_L', 0)),
                            'XL': int(item.get('ukuran_panjang_XL', 0))
                        },
                        'custom': []
                    }
                }
                
                # Handle custom size pendek (baik array maupun string biasa)
                custom_name = item.get('custom_size_name_pendek', '')
                custom_qty = item.get('custom_size_qty_pendek', '0')
                custom_harga = item.get('custom_size_harga_pendek', '0')
                
                if custom_name:
                    if isinstance(custom_name, list):
                        # Jika berupa array
                        for i in range(len(custom_name)):
                            ukuran_data['pendek']['custom'].append({
                                'nama': custom_name[i],
                                'jumlah': int(custom_qty[i] if i < len(custom_qty) else 0),
                                'harga': float(custom_harga[i] if i < len(custom_harga) else 0)
                            })
                    else:
                        # Jika string biasa
                        ukuran_data['pendek']['custom'].append({
                            'nama': custom_name,
                            'jumlah': int(custom_qty),
                            'harga': float(custom_harga)
                        })
                
                # Handle custom size panjang (sama seperti pendek)
                custom_name_pjg = item.get('custom_size_name_panjang', '')
                custom_qty_pjg = item.get('custom_size_qty_panjang', '0')
                custom_harga_pjg = item.get('custom_size_harga_panjang', '0')
                
                if custom_name_pjg:
                    if isinstance(custom_name_pjg, list):
                        for i in range(len(custom_name_pjg)):
                            ukuran_data['panjang']['custom'].append({
                                'nama': custom_name_pjg[i],
                                'jumlah': int(custom_qty_pjg[i] if i < len(custom_qty_pjg) else 0),
                                'harga': float(custom_harga_pjg[i] if i < len(custom_harga_pjg) else 0)
                            })
                    else:
                        ukuran_data['panjang']['custom'].append({
                            'nama': custom_name_pjg,
                            'jumlah': int(custom_qty_pjg),
                            'harga': float(custom_harga_pjg)
                        })
                
                item['ukuran'] = ukuran_data
            
            processed_items.append(item)
        
        order['items_data'] = processed_items
        
        biaya_produksi = conn.execute('SELECT * FROM biaya_produksi WHERE order_id=?', 
                                    (order_id,)).fetchall()
        
        return render_template('order_detail.html',
                            order=order,
                            biaya_produksi=biaya_produksi)
    
    except Exception as e:
        print("Error in order_detail:", str(e))
        flash("Terjadi kesalahan saat memproses data", "error")
        return redirect(url_for('dashboard'))
    finally:
        conn.close()
        
# --- ROUTE: Edit Order ---
@app.route('/edit_order/<int:order_id>', methods=['GET', 'POST'])
def edit_order(order_id):
    conn = get_db_connection()
    order = conn.execute('SELECT * FROM orders WHERE id=?', (order_id,)).fetchone()

    if not order:
        conn.close()
        flash("Order tidak ditemukan", "error")
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        try:
            nama = request.form.get('nama')
            nohp = request.form.get('nohp')
            alamat = request.form.get('alamat')
            tanggal_pesan = request.form.get('tanggal_pesan')
            deadline = request.form.get('deadline')
            dp = float(request.form.get('dp') or 0)

            # --- Parsing pesanan (multi item)
            all_pesanan = parse_pesanan_form(request.form)

            # --- Biaya Produksi
            biaya_produksi = []
            percetakan_jenis = request.form.getlist('percetakan_jenis[]')
            percetakan_model = request.form.getlist('percetakan_model[]')
            percetakan_tipe = request.form.getlist('percetakan_tipe[]')
            percetakan_harga = request.form.getlist('percetakan_harga[]')
            percetakan_jumlah = request.form.getlist('percetakan_jumlah[]')
            for j, m, t, h, q in zip(percetakan_jenis, percetakan_model, percetakan_tipe, percetakan_harga, percetakan_jumlah):
                if j:
                    biaya_produksi.append({
                        'kategori': 'Percetakan',
                        'jenis': j, 'model': m, 'tipe': t,
                        'harga': float(h or 0), 'jumlah': float(q or 0)
                    })

            jasa_jasa = request.form.getlist('jasa_jasa[]')
            jasa_jenis = request.form.getlist('jasa_jenis[]')
            jasa_tipe = request.form.getlist('jasa_tipe[]')
            jasa_harga = request.form.getlist('jasa_harga[]')
            jasa_jumlah = request.form.getlist('jasa_jumlah[]')
            for js, jn, tp, h, q in zip(jasa_jasa, jasa_jenis, jasa_tipe, jasa_harga, jasa_jumlah):
                if js:
                    biaya_produksi.append({
                        'kategori': 'Jasa',
                        'jasa': js, 'jenis': jn, 'tipe': tp,
                        'harga': float(h or 0), 'jumlah': float(q or 0)
                    })

            # --- Hitung total tagihan
            total_tagihan = 0
            for pesanan in all_pesanan:
                jenis_produk = pesanan.get('jenis_produk')
                if jenis_produk == 'Advertising':
                    harga_list = pesanan.get('advertising_harga', [])
                    jumlah_list = pesanan.get('advertising_jumlah', [])
                    dimensi_list = pesanan.get('advertising_dimensi', [])
                    if not isinstance(harga_list, list): harga_list = [harga_list]
                    if not isinstance(jumlah_list, list): jumlah_list = [jumlah_list]
                    if not isinstance(dimensi_list, list): dimensi_list = [dimensi_list]
                    for harga, jumlah, dimensi in zip(harga_list, jumlah_list, dimensi_list):
                        try:
                            total_tagihan += float(harga) * int(jumlah) * float(dimensi)
                        except: pass
                elif jenis_produk == 'Jasa':
                    harga_list = pesanan.get('jasa_harga', [])
                    jumlah_list = pesanan.get('jasa_jumlah', [])
                    if not isinstance(harga_list, list): harga_list = [harga_list]
                    if not isinstance(jumlah_list, list): jumlah_list = [jumlah_list]
                    for harga, jumlah in zip(harga_list, jumlah_list):
                        try:
                            total_tagihan += float(harga) * int(jumlah)
                        except: pass
                elif jenis_produk == 'Garment':
                    total_pendek = sum(int(pesanan.get(f'ukuran_pendek_{ukr}', 0) or 0) for ukr in ['XS','S','M','L','XL'])
                    harga_satuan_pendek = float(pesanan.get('harga_satuan_pendek', 0) or 0)
                    total_tagihan += total_pendek * harga_satuan_pendek
                    total_panjang = sum(int(pesanan.get(f'ukuran_panjang_{ukr}', 0) or 0) for ukr in ['XS','S','M','L','XL'])
                    harga_satuan_panjang = float(pesanan.get('harga_satuan_panjang', 0) or 0)
                    total_tagihan += total_panjang * harga_satuan_panjang

            sisa = total_tagihan - dp

            # --- Update gambar
            gambar_mockup = order['gambar_mockup']
            if 'gambar_mockup' in request.files and request.files['gambar_mockup'].filename != '':
                file = request.files['gambar_mockup']
                filename = f"mockup_{nama}_{tanggal_pesan}.{file.filename.rsplit('.', 1)[-1].lower()}"
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)
                gambar_mockup = filename

            # --- UPDATE ke database
            conn.execute('''
                UPDATE orders SET
                  nama=?, nohp=?, alamat=?, dp=?, total_tagihan=?, sisa=?,
                  tanggal_pesan=?, deadline=?, gambar_mockup=?, items_data=?
                WHERE id=?
            ''', (nama, nohp, alamat, dp, total_tagihan, sisa,
                  tanggal_pesan, deadline, gambar_mockup, json.dumps(all_pesanan), order_id))

            # hapus biaya produksi lama lalu simpan ulang
            conn.execute('DELETE FROM biaya_produksi WHERE order_id=?', (order_id,))
            for bp in biaya_produksi:
                if bp['kategori'] == 'Percetakan':
                    label = f"{bp['jenis']} - {bp['model']} - {bp['tipe']}"
                elif bp['kategori'] == 'Jasa':
                    label = f"{bp['jasa']} - {bp['jenis']} - {bp['tipe']}"
                else:
                    label = str(bp)
                conn.execute(
                    '''INSERT INTO biaya_produksi (order_id, kategori, jenis, harga, jumlah, total)
                       VALUES (?, ?, ?, ?, ?, ?)''',
                    (order_id, bp['kategori'], label, bp['harga'], bp['jumlah'], bp['harga']*bp['jumlah'])
                )

            conn.commit()
            conn.close()
            flash('Order berhasil diperbarui.', 'success')
            return redirect(url_for('order_detail', order_id=order_id))

        except Exception as e:
            conn.rollback()
            conn.close()
            flash(f'Gagal update order: {str(e)}', 'error')
            return redirect(url_for('edit_order', order_id=order_id))

    # --- GET: render form
    order_dict = dict(order)
    # Pastikan items_data dalam bentuk list, bukan string
    items_raw = order_dict.get('items_data')
    if items_raw:
        try:
            order_dict['items_data'] = json.loads(items_raw)
        except Exception:
            order_dict['items_data'] = []
    else:
        order_dict['items_data'] = []

    biaya_produksi = [dict(row) for row in conn.execute('SELECT * FROM biaya_produksi WHERE order_id=?', (order_id,)).fetchall()]

    # Data referensi untuk dropdown
    daftar_toko = [row['nama_toko'] for row in conn.execute('SELECT DISTINCT nama_toko FROM bahan').fetchall()]
    bahan_by_toko_jenis = {}
    for row in conn.execute('SELECT nama_toko, jenis, warna FROM bahan ORDER BY nama_toko, jenis, warna').fetchall():
        toko, jenis, warna = row['nama_toko'], row['jenis'], row['warna']
        bahan_by_toko_jenis.setdefault(toko, {}).setdefault(jenis, []).append(warna)
    katalog_produk = [dict(row) for row in conn.execute('SELECT * FROM produk ORDER BY produk, jenis, model, tipe_desain').fetchall()]
    katalog_percetakan = [dict(row) for row in conn.execute('SELECT * FROM percetakan ORDER BY jenis, model, tipe_ukuran').fetchall()]
    katalog_jasa = [dict(row) for row in conn.execute('SELECT * FROM jasa ORDER BY jasa, jenis, tipe').fetchall()]
    conn.close()

    return render_template('edit_order.html',
        order=order_dict,
        biaya_produksi=biaya_produksi,
        daftar_toko=daftar_toko,
        bahan_by_toko_jenis=bahan_by_toko_jenis,
        katalog_produk=katalog_produk,
        katalog_percetakan=katalog_percetakan,
        katalog_jasa=katalog_jasa
    )

@app.route('/hapus_order/<int:order_id>', methods=['POST'])
def hapus_order(order_id):
    conn = get_db_connection()
    try:
        conn.execute('DELETE FROM biaya_produksi WHERE order_id=?', (order_id,))
        conn.execute('DELETE FROM orders WHERE id=?', (order_id,))
        conn.commit()
        return jsonify({'status':'success'})
    except Exception as e:
        return jsonify({'status':'error','message':str(e)})
    finally:
        conn.close()

@app.route('/neraca')
def neraca():
    filter_start = request.args.get('start', '')
    filter_end = request.args.get('end', '')
    page = int(request.args.get('page', '1'))
    PAGE_SIZE = 25
    conn = get_db_connection()
    query = '''
        SELECT o.*, SUM(b.total) as total_biaya 
        FROM orders o
        LEFT JOIN biaya_produksi b ON o.id = b.order_id
    '''
    params = []
    where = []
    if filter_start:
        where.append("date(tanggal_pesan) >= ?")
        params.append(filter_start)
    if filter_end:
        where.append("date(tanggal_pesan) <= ?")
        params.append(filter_end)
    if where:
        query += " WHERE " + " AND ".join(where)
    query += " GROUP BY o.id ORDER BY o.tanggal_pesan DESC, o.id DESC"
    orders = conn.execute(query, params).fetchall()
    # Pagination
    total_orders = len(orders)
    total_pages = (total_orders + PAGE_SIZE - 1) // PAGE_SIZE
    current_page = max(1, min(page, total_pages)) if total_pages else 1
    start_idx = (current_page-1)*PAGE_SIZE
    end_idx = start_idx + PAGE_SIZE
    paged_orders = orders[start_idx:end_idx]
    total_pemasukan = sum([o['total_tagihan'] for o in orders])
    total_pengeluaran = sum([o['total_biaya'] or 0 for o in orders])
    total_laba = total_pemasukan - total_pengeluaran
    total_dp = sum([o['dp'] or 0 for o in orders])
    processed_orders = []
    for order in paged_orders:
        order_dict = dict(order)
        try:
            order_dict['items_data'] = json.loads(order_dict.get('items_data') or "[]")
        except Exception:
            order_dict['items_data'] = []
        try:
            order_dict['ukuran_obj'] = json.loads(order_dict.get('ukuran_data') or '{}')
        except Exception:
            order_dict['ukuran_obj'] = {}
        processed_orders.append(order_dict)
    conn.close()
    return render_template('neraca.html',
        paged_orders=processed_orders,
        total_pemasukan=total_pemasukan,
        total_pengeluaran=total_pengeluaran,
        total_laba=total_laba,
        total_dp=total_dp,
        filter_start=filter_start,
        filter_end=filter_end,
        total_pages=total_pages,
        current_page=current_page
    )

@app.route('/pelunasan/<int:order_id>', methods=['POST'])
def pelunasan_order(order_id):
    conn = get_db_connection()
    order = conn.execute('SELECT * FROM orders WHERE id=?', (order_id,)).fetchone()
    try:
        jumlah_pelunasan = float(request.form.get('jumlah_pelunasan', 0))
        sisa = float(order['sisa'])
        dp = float(order['dp'])
        if jumlah_pelunasan > 0 and jumlah_pelunasan <= sisa:
            dp_baru = dp + jumlah_pelunasan
            sisa_baru = sisa - jumlah_pelunasan
            conn.execute('UPDATE orders SET dp=?, sisa=? WHERE id=?', (dp_baru, sisa_baru, order_id))
            conn.commit()
            flash('Pelunasan berhasil.', 'success')
        else:
            flash('Jumlah pelunasan tidak valid.', 'error')
    except Exception as e:
        flash('Gagal pelunasan: {}'.format(e), 'error')
    finally:
        conn.close()
    return redirect(url_for('order_detail', order_id=order_id))


if __name__ == '__main__':
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    app.run(debug=True)