"""Marca vectorial rasterizada a cada tamaño sin dependencias adicionales."""
import struct
from pathlib import Path
from PySide6.QtCore import QBuffer, QIODevice, Qt, QRectF
from PySide6.QtGui import QImage, QPainter, QColor, QPen

from PySide6.QtGui import QPolygonF
from PySide6.QtCore import QPointF

def mark(size):
    img = QImage(size*4,size*4,QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    with QPainter(img) as p:
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(size/16,size/16)
        p.setPen(Qt.NoPen)
        # Dos bandas plegadas de anchura constante sobre una retícula de 64 unidades.
        for color,points in [
            ("#e9edff",[(3,20),(32,3),(61,20),(46,29),(32,21),(18,29),(18,45),(3,36)]),
            ("#a99cff",[(61,28),(61,44),(32,61),(3,44),(18,35),(32,43),(46,35),(46,19)]),
            ("#7565d9",[(46,19),(61,28),(46,37)]),
            ("#bcc6eb",[(3,36),(18,27),(18,45)])]:
            p.setBrush(QColor(color))
            p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in points]))
    return img.scaled(size,size,Qt.KeepAspectRatio,Qt.SmoothTransformation)

def generate():
    out = Path(__file__).parent/"assets"
    out.mkdir(exist_ok=True)
    mark(512).save(str(out/"orbit_logo.png"))
    sizes = (16,32,48,64,128,256)
    table = struct.pack("<HHH",0,1,len(sizes))
    data = bytearray()
    for n in sizes:
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        assert mark(n).save(buf,"PNG")
        png = bytes(buf.data())
        table += struct.pack("<BBBBHHII",n%256,n%256,0,0,1,32,len(png),6+16*len(sizes)+len(data))
        data.extend(png)
    (out/"orbit.ico").write_bytes(table+data)

if __name__=="__main__":
    generate()
