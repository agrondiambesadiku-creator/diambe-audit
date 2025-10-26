import sqlite3

con = sqlite3.connect('audit.db')
cur = con.cursor()

def table_exists(name):
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,))
    return cur.fetchone() is not None

def columns(table):
    cur.execute(f"PRAGMA table_info({table})")
    return [r[1] for r in cur.fetchall()]

# 1) Shto kolonën e re te upload.category_id nëse mungon
if table_exists('upload'):
    cols = columns('upload')
    if 'category_id' not in cols:
        cur.execute("ALTER TABLE upload ADD COLUMN category_id INTEGER")
        print("➡️  Shtova upload.category_id")
else:
    print("⚠️  Tabela 'upload' nuk u gjet (do krijohet kur të ketë ngarkesa).")

# 2) Krijo tabelën section_note nëse mungon
if not table_exists('section_note'):
    cur.execute("""
        CREATE TABLE section_note (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            response_id INTEGER NOT NULL,
            category_id INTEGER NOT NULL,
            comment TEXT
        )
    """)
    print("➡️  Krijova tabelën section_note")

con.commit()
con.close()
print("✅ Migrimi u krye.")
