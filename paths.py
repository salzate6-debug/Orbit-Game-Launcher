"""Recursos de solo lectura y datos de usuario de Orbit para Windows."""
from pathlib import Path
import os
import sys

APP_ID = "Orbit.GameLauncher.Desktop"
LINK_NAME = "Orbit Game Launcher.lnk"

def resource_path(relative):
    base = Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent)).resolve()
    file = (base/relative).resolve()
    if not file.is_relative_to(base) or not file.is_file():
        raise FileNotFoundError(f"No se encuentra el recurso de Orbit: {relative}")
    return file

APP_VERSION = resource_path("VERSION").read_text(encoding="ascii").strip()

def data_dir():
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        from win32com.shell import shell, shellcon
        local = shell.SHGetFolderPath(0,shellcon.CSIDL_LOCAL_APPDATA,None,0)
    if not Path(local).is_absolute():
        raise OSError("La ruta de datos locales de Windows no es absoluta.")
    folder = (Path(local)/"OrbitLauncher").resolve()
    if hasattr(sys,"_MEIPASS") and folder.is_relative_to(Path(sys._MEIPASS).resolve()):
        raise OSError("Windows ha indicado la carpeta temporal del programa para los datos de Orbit.")
    folder.mkdir(parents=True,exist_ok=True)
    return folder

def executable_path():
    if getattr(sys,"frozen",False):
        return Path(sys.executable).resolve()
    return Path(__file__).resolve().parent/"dist"/"OrbitLauncher.exe"
