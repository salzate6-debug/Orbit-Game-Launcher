"""ZIP portable. Solo se importan valores de las tablas de biblioteca."""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import re
import sqlite3
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED
from PySide6.QtGui import QImage
from database import Library
from targets import protocol

FIELDS = {
    "games": "id,name,path,args,cover,category,favorite,seconds,last,watch,grace",
    "categories": "name",
    "folders": "path",
    "library_options": "id,ordering,auto_scan",
}
LIMIT = 64 * 1024**2
IMAGE_LIMIT = 16 * 1024**2
TOTAL = 4 * 1024**3
FORMAT = b"Orbit Library 1"
COVER = re.compile(r"covers/(auto|local)-[a-f0-9]{64}\.png")


def snapshot(db):
    return {t:[list(r) for r in db.execute(f"SELECT {cols} FROM {t}")]
            for t,cols in FIELDS.items()}


def apply(db, rows):
    # La conexión y las tablas de perfiles se conservan. Cualquier fallo revierte todo.
    with db:
        for t,cols in FIELDS.items():
            db.execute(f"DELETE FROM {t}")
            marks = ",".join("?" for _ in cols.split(","))
            db.executemany(f"INSERT INTO {t}({cols}) VALUES({marks})",rows[t])


def require(ok):
    if not ok:
        raise ValueError("La copia de Orbit está incompleta, dañada o es incompatible.")


def valid_image(data):
    require(0 < len(data) <= IMAGE_LIMIT and data.startswith(b"\x89PNG\r\n\x1a\n"))
    width = int.from_bytes(data[16:20],"big")
    height = int.from_bytes(data[20:24],"big")
    require(0 < width*height <= 16_000_000 and not QImage.fromData(data,"PNG").isNull())


def validate(rows):
    require(len(rows["library_options"])==1)
    i,order,scan = rows["library_options"][0]
    require(i==1 and order in range(5) and scan in (0,1))
    for row in rows["games"]:
        key,name,path,args,cover,cat,fav,seconds,last,watch,grace = row
        require(type(key) is int and 0 < key < 2**31)
        require(all(isinstance(x,str) and len(x)<=32768 and "\0" not in x
                    for x in (name,path,args,cover,cat,watch)))
        require(name.strip() and (protocol(path) or
                (Path(path).is_absolute() and Path(path).suffix.lower() in (".exe",".lnk",".url"))))
        require(not cover or COVER.fullmatch(cover))
        require(fav in (0,1) and all(isinstance(x,(int,float)) and 0<=x<32503680000
                                    for x in (last,seconds)))
        require(type(grace) is int and 1<=grace<=120)
    for table in ("categories","folders"):
        for (text,) in rows[table]:
            require(isinstance(text,str) and text.strip() and "\0" not in text and len(text)<=32768)
            if table=="folders":
                require(Path(text).is_absolute())


def export_zip(dest, rows):
    dest = Path(dest)
    require(dest.suffix.lower()==".zip")
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        file = Path(tmp)/"orbit.zip"
        dbfile = Path(tmp)/"library.sqlite"
        total = 0
        saved = {}
        with ZipFile(file,"w") as archive:
            archive.comment = FORMAT
            for game in rows["games"]:
                path = game[4]
                if not path:
                    continue
                if path not in saved:
                    src = Path(path)
                    auto = src.name.startswith("auto-")
                    if auto and not src.is_file():
                        game[4] = ""
                        continue
                    with src.open("rb") as f:
                        data = f.read(IMAGE_LIMIT+1)
                    valid_image(data)
                    prefix = "auto-" if auto else "local-"
                    name = "covers/"+prefix+hashlib.sha256(data).hexdigest()+".png"
                    if name not in archive.NameToInfo:
                        total += len(data)
                        require(total <= TOTAL)
                        archive.writestr(name,data)
                    saved[path] = name
                game[4] = saved[path]
            validate(rows)
            with closing(Library(dbfile).db) as db:
                apply(db,rows)
            require(dbfile.stat().st_size<=LIMIT and len(archive.infolist())<=20000)
            archive.write(dbfile,"library.sqlite",compress_type=ZIP_DEFLATED)
        os.replace(file,dest)


def read_zip(src, stage, folder=None):
    """No extraer rutas del archivo ni ejecutar su esquema sobre la base real."""
    with ZipFile(src) as z:
        entries = z.infolist()
        names = set(z.namelist())
        require(z.comment==FORMAT and "library.sqlite" in names and
                len(entries)==len(names)<=20001 and sum(f.file_size for f in entries)<=TOTAL+LIMIT)
        for f in entries:
            require(f.file_size <= (LIMIT if f.filename=="library.sqlite" else IMAGE_LIMIT))
            require(f.filename=="library.sqlite" or COVER.fullmatch(f.filename))
        dbfile = stage/"library.sqlite"
        dbfile.write_bytes(z.read("library.sqlite"))
        with closing(sqlite3.connect(dbfile.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
            db.create_collation("FOLD",lambda a,b:(a.casefold()>b.casefold())-(a.casefold()<b.casefold()))
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,1024**2)
            with closing(Library(":memory:").db) as model:
                query = "SELECT type,name,sql FROM sqlite_schema ORDER BY type,name"
                require(db.execute(query).fetchall()==[tuple(row) for row in model.execute(query)])
            require(db.execute("PRAGMA integrity_check").fetchall()==[("ok",)])
            rows = snapshot(db)
        validate(rows)
        require(names=={"library.sqlite"} | {g[4] for g in rows["games"] if g[4]})
        for name in names-{"library.sqlite"}:
            data = z.read(name)
            require(name.endswith("-"+hashlib.sha256(data).hexdigest()+".png"))
            valid_image(data)
            if folder is not None and (folder/Path(name).name).is_file():
                with (folder/Path(name).name).open("rb") as current:
                    if current.read(IMAGE_LIMIT+1)==data:
                        continue
            (stage/Path(name).name).write_bytes(data)
        return rows


def restore(db, rows, stage, folder):
    # Los PNG se publican con nombres nuevos. No se pisan carátulas existentes.
    folder.mkdir(parents=True,exist_ok=True)
    moved = {}
    created = []
    try:
        for game in rows["games"]:
            name = game[4]
            if not name:
                continue
            if name not in moved:
                dest = folder/Path(name).name
                if dest.is_file() and not (stage/dest.name).exists():
                    moved[name] = dest
                    game[4] = str(dest)
                    continue
                if dest.exists():
                    # Un nombre de caché anterior podría corresponder al hash del original.
                    import uuid
                    dest = folder/(dest.name.split("-")[0]+"-"+uuid.uuid4().hex+".png")
                (stage/Path(name).name).rename(dest)
                created.append(dest)
                moved[name] = dest
            game[4] = str(moved[name])
        apply(db,rows)
    except Exception:
        for path in created:
            path.unlink(missing_ok=True)
        raise
