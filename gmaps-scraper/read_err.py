import sqlite3
conn = sqlite3.connect('scraper.db')
cursor = conn.cursor()
cursor.execute("SELECT error_msg FROM runs WHERE status='error' ORDER BY created_at DESC LIMIT 1")
row = cursor.fetchone()
with open('error.txt', 'w', encoding='utf-8') as f:
    if row:
        f.write(row[0])
    else:
        f.write("No error found")
