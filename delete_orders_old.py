import sqlite3

conn = sqlite3.connect('b13garmen.db')
cursor = conn.cursor()

cursor.execute("DROP TABLE IF EXISTS orders_old;")
conn.commit()
conn.close()
print("Tabel orders_old sudah dihapus.")