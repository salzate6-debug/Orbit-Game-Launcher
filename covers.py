"""Descarga, validación y caché de portadas. SQLite solo se toca desde la GUI."""
import json
import hashlib
import os
import re
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlencode, urlparse
from PySide6.QtGui import QImage
from PySide6.QtCore import Qt, QObject, Signal, QRunnable, QThreadPool

MS = {"minecraftforwindows":"9NBLGGH2JHXJ","minecraftlauncher":"9PGW18NPBZV5"}
STEAM = {"counterstrikeglobaloffensive":730,"counterstrike2":730,"csgo":730,
         "godofwar":1593500,"theforest":242760}

def normalized(name):
    return re.sub(r"[\W_]+","",name.lower())

def get(url):
    with urlopen(Request(url,headers={"User-Agent":"OrbitLauncher/2.0"}),timeout=6) as reply:
        data = reply.read(8_000_001)
    if len(data)>8_000_000:
        raise ValueError("Imagen demasiado grande")
    return data

def urls(name):
    key = normalized(name)
    if key in MS:
        url = f"https://displaycatalog.mp.microsoft.com/v7.0/products/{MS[key]}?market=US&languages=en-US"
        images = json.loads(get(url))["Product"]["LocalizedProperties"][0]["Images"]
        for i in images:
            if i["ImagePurpose"]=="Poster":
                src = i["Uri"]
                src = "https:"+src if src.startswith("//") else src
                host = urlparse(src).hostname or ""
                if src.startswith("https://") and host.endswith((".s-microsoft.com",".microsoft.com",".xboxlive.com",".msftstatic.com")):
                    yield src
        return
    app = STEAM.get(key)
    if not app:
        query = urlencode({"term":name,"l":"english","cc":"us"})
        entries = json.loads(get("https://store.steampowered.com/api/storesearch/?"+query))["items"]
        app = next((int(e["id"]) for e in entries if e["type"]=="app" and normalized(e["name"])==key),None)
    if app:
        for base in ("shared.fastly.steamstatic.com/store_item_assets","cdn.cloudflare.steamstatic.com"):
            yield f"https://{base}/steam/apps/{app}/library_600x900.jpg"

def save_image(img,dest):
    if img.isNull():
        raise ValueError("No se pudo leer la imagen.")
    dest.parent.mkdir(parents=True,exist_ok=True)
    if max(img.width(),img.height())>1350:
        img = img.scaled(900,1350,Qt.KeepAspectRatio,Qt.SmoothTransformation)
    with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as tmp:
        path = Path(tmp.name)
    try:
        if not img.save(str(path),"PNG"):
            raise OSError("Error al guardar la portada.")
        os.replace(path,dest)
    finally:
        path.unlink(missing_ok=True)
    return str(dest)

def manual(folder,path):
    source = Path(path)
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    return save_image(QImage(str(source)),folder/("local-"+digest+".png"))

def download(folder,name):
    dest = folder/("auto-"+hashlib.sha256(name.encode()).hexdigest()+".png")
    if dest.is_file() and not QImage(str(dest)).isNull():
        return str(dest)
    for url in urls(name):
        try:
            img = QImage.fromData(get(url))
            if img.width()>=200 and 0.54<img.width()/img.height()<0.81:
                return save_image(img,dest)
        except (ValueError,OSError):
            continue
    return ""

from collections import OrderedDict
import logging
from PySide6.QtGui import QImageReader, QPixmap
from PySide6.QtCore import QSize, Slot

log = logging.getLogger("orbit")


class Job(QRunnable):
    def __init__(self, manager, token):
        super().__init__()
        self.manager, self.token = manager, token

    def run(self):
        epoch, key, name, path, width = self.token
        image = QImage()
        try:
            if not width:
                path = download(self.manager.folder, name)
            else:
                reader = QImageReader(path)
                size = reader.size()
                if size.isValid() and not size.isEmpty():
                    height = round(width * 1.5)
                    scaled = size.scaled(QSize(width,height), Qt.KeepAspectRatioByExpanding)
                    if scaled.width()*scaled.height() <= 8_000_000:
                        reader.setScaledSize(scaled)
                        image = reader.read()
                        if not image.isNull():
                            image = image.copy((image.width()-width)//2,
                                               (image.height()-height)//2,width,height)
        except Exception:
            log.warning("No se pudo procesar una portada", exc_info=True)
        self.manager.completed.emit(self.token, path, image)


class Covers(QObject):
    # Los trabajadores solo producen QImage. Los QPixmap se crean en el hilo Qt.
    completed = Signal(tuple, str, QImage)
    ready = Signal(tuple, str)
    updated = Signal(int)
    progress = Signal(int)

    def __init__(self, parent, folder):
        super().__init__(parent)
        self.folder = folder
        self.pool = QThreadPool(self)
        self.local = QThreadPool(self)
        self.pool.setMaxThreadCount(3)
        self.local.setMaxThreadCount(2)
        self.completed.connect(self.finish)
        self.epoch = 0
        self.pending = set()
        self.requested = set()
        self.failed = set()
        self.cache = OrderedDict()
        self.bytes = 0
        self.limit = 64 * 1024 * 1024
        self.downloads = 0
        self.priority = 0

    def reset(self):
        self.epoch += 1
        self.local.clear()
        self.pool.clear()
        self.pending.clear()
        self.requested.clear()
        self.failed.clear()
        self.cache.clear()
        self.bytes = self.downloads = 0
        self.progress.emit(0)

    def request(self, g):
        token = (g["id"],g["name"],g["cover"])
        if token in self.requested:
            return
        self.requested.add(token)
        self.downloads += 1
        if self.downloads == 1:
            self.progress.emit(1)
        self.pool.start(Job(self,(self.epoch,*token,0)))

    def thumbnail(self, g, width):
        path = g["cover"]
        if not path:
            return None
        width = max(1,min(1024,round(width)))
        entry = (path,width)
        if entry in self.cache:
            self.cache.move_to_end(entry)
            return self.cache[entry][0]
        if path in self.failed:
            self.request(g)
            return None
        token = (self.epoch,g["id"],g["name"],path,width)
        if token not in self.pending:
            self.pending.add(token)
            self.priority += 1
            self.local.start(Job(self,token),self.priority)
        return None

    @Slot(tuple,str,QImage)
    def finish(self, token, result, image):
        epoch,key,name,path,width = token
        if epoch != self.epoch:
            return
        if not width:
            self.downloads -= 1
            self.progress.emit(self.downloads)
            if result:
                self.failed.discard(result)
                self.ready.emit((key,name,path),result)
            return
        self.pending.discard(token)
        if image.isNull():
            self.failed.add(path)
        else:
            entry = (path,width)
            if entry not in self.cache:
                cost = image.width()*image.height()*4
                self.cache[entry] = QPixmap.fromImage(image),cost
                self.bytes += cost
                while self.bytes > self.limit and len(self.cache)>1:
                    self.bytes -= self.cache.popitem(last=False)[1][1]
        self.updated.emit(key)
