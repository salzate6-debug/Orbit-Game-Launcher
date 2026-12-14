import sqlite3
import time


class Library:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.create_collation("FOLD", lambda x,y: (x.casefold()>y.casefold())-(x.casefold()<y.casefold()))
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS games(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL,
            path TEXT COLLATE FOLD UNIQUE, args TEXT DEFAULT '',
            cover TEXT DEFAULT '', category TEXT DEFAULT '',
            favorite INTEGER DEFAULT 0, seconds REAL DEFAULT 0, last REAL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS categories(name TEXT COLLATE FOLD PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS library_options(id INTEGER PRIMARY KEY,ordering INTEGER,auto_scan INTEGER);
        INSERT OR IGNORE INTO library_options VALUES(1,0,0);
        CREATE TABLE IF NOT EXISTS folders(path TEXT COLLATE FOLD PRIMARY KEY);
        """)

        columns = {row[1] for row in self.db.execute("PRAGMA table_info(games)")}
        with self.db:
            if "watch" not in columns:
                self.db.execute("ALTER TABLE games ADD COLUMN watch TEXT NOT NULL DEFAULT ''")
            if "grace" not in columns:
                self.db.execute("ALTER TABLE games ADD COLUMN grace INTEGER NOT NULL DEFAULT 10")

    def groups(self):
        # Mantener categorías vacías e importar etiquetas de versiones anteriores.
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO categories SELECT category FROM games WHERE category<>''")
        return self.db.execute("""SELECT c.name,count(g.id) FROM categories c
            LEFT JOIN games g ON c.name=g.category GROUP BY c.name ORDER BY c.name""").fetchall()

    def category(self,name,old=None):
        name = name.strip()
        if not name or len(name)>48:
            raise ValueError("Escribe un nombre de 1 a 48 caracteres.")
        try:
            with self.db:
                if old is None:
                    self.db.execute("INSERT INTO categories VALUES(?)",(name,))
                else:
                    self.db.execute("UPDATE categories SET name=? WHERE name=?",(name,old))
                    self.db.execute("UPDATE games SET category=? WHERE category COLLATE FOLD=?",(name,old))
        except sqlite3.IntegrityError:
            raise ValueError("Ya existe una categoría con ese nombre.") from None
        return name

    def ungroup(self,name):
        with self.db:
            self.db.execute("UPDATE games SET category='' WHERE category COLLATE FOLD=?",(name,))
            self.db.execute("DELETE FROM categories WHERE name=?",(name,))

    def rows(self):
        return self.db.execute("SELECT * FROM games ORDER BY name COLLATE FOLD").fetchall()

    def folders(self):
        return [r[0] for r in self.db.execute("SELECT path FROM folders")]

    def execute(self, sql, *values):
        with self.db:
            self.db.execute(sql, values)

    def add(self, pairs):
        with self.db:
            self.db.executemany("INSERT OR IGNORE INTO games(name,path) VALUES(?,?)",pairs)

    def record(self, key, elapsed, last=None):
        # Un bloqueo externo se reintenta desde Qt sin esperar en el hilo gráfico.
        timeout = self.db.execute("PRAGMA busy_timeout").fetchone()[0]
        self.db.execute("PRAGMA busy_timeout=0")
        try:
            self.execute("UPDATE games SET seconds=seconds+?, last=? WHERE id=?",elapsed,time.time() if last is None else last,key)
        finally:
            self.db.execute(f"PRAGMA busy_timeout={timeout}")
