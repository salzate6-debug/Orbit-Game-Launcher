"""Verificaciones de distribución. Este script no se incluye en el ejecutable."""
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import pefile
import win32gui
from PyInstaller.archive.readers import CArchiveReader

def check(exe):
    exe = Path(exe).resolve(strict=True)
    root = Path(__file__).resolve().parent
    archive = CArchiveReader(str(exe))
    if archive.extract("VERSION") != (root/"VERSION").read_bytes():
        raise ValueError("La versión empaquetada no coincide con VERSION.")
    for name in ("orbit.ico","orbit_logo.png","Inter.ttf","OFL.txt"):
        if archive.extract(os.path.join("assets",name)) != (root/"assets"/name).read_bytes():
            raise ValueError("Recurso distinto del original: "+name)
    with pefile.PE(str(exe),fast_load=True) as pe:
        if pe.OPTIONAL_HEADER.Subsystem!=2:
            raise ValueError("El ejecutable no usa el subsistema gráfico de Windows.")
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        groups = {entry.id:entry for entry in pe.DIRECTORY_ENTRY_RESOURCE.entries}
        image = groups[14].directory.entries[0].directory.entries[0].data.struct
        data = pe.get_data(image.OffsetToData,image.Size)
        sizes = {data[6+14*i] or 256 for i in range(struct.unpack_from("<H",data,4)[0])}
        if not {16,32,48,64,128,256}<=sizes:
            raise ValueError("Faltan tamaños del icono de Windows.")
    large,small = win32gui.ExtractIconEx(str(exe),0,1)
    if not large or not small:
        raise ValueError("Windows no pudo extraer el icono.")
    for icon in large+small:
        win32gui.DestroyIcon(icon)
    with tempfile.TemporaryDirectory(prefix="Orbit-check-") as temp:
        env = dict(os.environ,TEMP=temp,TMP=temp,LOCALAPPDATA=temp)
        env.pop("QT_PLUGIN_PATH",None)
        for backend in ("windows","offscreen"):
            env["QT_QPA_PLATFORM"] = backend
            subprocess.run([str(exe),"--smoke-test"],check=True,cwd=temp,env=env,timeout=40)
            if list(Path(temp).glob("_MEI*")):
                raise RuntimeError("Quedaron archivos temporales de PyInstaller.")
    print(f"Verificado: {exe.stat().st_size:,} bytes, sin consola, iconos {sorted(sizes)}, recursos y arranque correctos.")

if __name__=="__main__":
    check(sys.argv[1])
