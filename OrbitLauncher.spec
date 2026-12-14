# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
root = Path(SPECPATH)
resources = ("orbit.ico","orbit_logo.png","Inter.ttf","OFL.txt")
data_files = [(str(root/"assets"/item),"assets") for item in resources]
data_files.append((str(root/"VERSION"),"."))
excluded = ["test","tests","unittest","doctest","pytest","tkinter","_tkinter",
            "idlelib","pydoc","IPython","jupyter","matplotlib","numpy","pandas",
            "PyQt5","PyQt6","PySide2","win32ui","pythonwin"]
excluded += ["PySide6."+m for m in (
    "QtWebEngineCore","QtWebEngineWidgets","QtWebEngineQuick","QtQuick","QtQml",
    "QtQuickWidgets","QtMultimedia","QtMultimediaWidgets","QtPdf","QtPdfWidgets",
    "QtOpenGL","QtOpenGLWidgets","QtDesigner","QtTest","QtSql","QtNetwork",
    "QtSvg","QtSvgWidgets","QtPrintSupport","QtBluetooth","QtCharts")]
a = Analysis([str(root/"main.py")],pathex=[str(root)],datas=data_files,
             binaries=[],hiddenimports=[],excludes=excluded,noarchive=False,optimize=1)

# Qt Widgets + Fusion en Windows. PNG está incorporado en QtGui.
plugins = {"platforms/qwindows.dll","platforms/qoffscreen.dll",
           "imageformats/qico.dll","imageformats/qjpeg.dll","imageformats/qwebp.dll"}
def keep(entry):
    path = entry[0].replace(chr(92),"/").lower()
    if not path.startswith("pyside6/"):
        return True
    if "/translations/" in path:
        return False
    if "/plugins/" in path:
        return path.split("/plugins/",1)[1] in plugins
    return path.rsplit("/",1)[-1] not in {"opengl32sw.dll","qt6svg.dll","qt6network.dll",
                                        "qt6opengl.dll","qt6qml.dll","qt6quick.dll"}
a.binaries = [entry for entry in a.binaries if keep(entry)]
a.datas = [entry for entry in a.datas if keep(entry)]
pyz = PYZ(a.pure)
exe = EXE(pyz,a.scripts,a.binaries,a.datas,[],name="OrbitLauncher",
          debug=False,strip=False,upx=False,console=False,runtime_tmpdir=None,
          icon=[str(root/"assets"/"orbit.ico")])
