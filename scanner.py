import os
import re
import winreg
from targets import shortcut
from pathlib import Path
from PySide6.QtCore import QThread, Signal

DEFAULTS = [r"C:\Program Files (x86)\Steam\steamapps\common",
            r"C:\Program Files\Epic Games", r"C:\XboxGames", r"C:\GOG Games"]
JUNK = re.compile(r"unins|crash|vc_?redist|dxsetup|setup|install|update|reporter|"
                  r"cefsubprocess|webhelper|anticheat|prereq|benchmark|gamelauncher\.exe|"
                  r"dotnet|helper|configurator|repair|service\.exe", re.I)
SKIP = {"_commonredist","redist","engine","support","extras","directx","__installer","tools"}

def registry():
    base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            flags = winreg.KEY_READ | view
            try:
                with winreg.OpenKey(hive,base,0,flags) as root:
                    for i in range(winreg.QueryInfoKey(root)[0]):
                        try:
                            sub = winreg.EnumKey(root,i)
                            with winreg.OpenKey(root,sub,0,flags) as k:
                                def read(field):
                                    try:
                                        return os.path.expandvars(str(winreg.QueryValueEx(k,field)[0])).strip()
                                    except OSError:
                                        return ""
                                yield sub, read("DisplayName"), read("InstallLocation").strip('"'), read("DisplayIcon")
                        except OSError:
                            continue
            except OSError:
                continue

def candidates(root, stop, depth=6):
    # Limitar el recorrido y evitar ciclos por uniones NTFS.
    for folder, dirs, files in os.walk(root):
        if stop():
            return
        p = Path(folder)
        def valid(d):
            try:
                return d.lower() not in SKIP and not ((p/d).stat(follow_symlinks=False).st_file_attributes & 1024)
            except OSError:
                return False
        dirs[:] = [d for d in dirs if valid(d)] if len(p.relative_to(root).parts)<depth else []
        for f in files:
            if f.lower().endswith((".lnk",".url")):
                yield p/f
            elif f.lower().endswith(".exe") and not JUNK.search(f):
                yield p/f

def best(paths, title):
    def score(p):
        stem = p.stem.lower()
        try:
            return ("launcher" not in stem, stem == title.lower(), "shipping" in stem, p.stat().st_size)
        except OSError:
            return (False,False,False,0)
    return max(paths,key=score,default=None)

def scan(extra, stop=lambda:False):
    found = {}
    def put(name,p,source):
        if p and p.is_file() and p.suffix.lower() in (".url",".lnk"):
            if p.suffix.lower()==".url":
                try:
                    shortcut(p)
                except (ValueError,OSError):
                    return
            found.setdefault(str(p.absolute()).casefold(),(name,str(p.absolute()),"Acceso directo"))
            return
        if p and p.suffix.lower()==".exe" and not JUNK.search(p.name) and p.is_file():
            found.setdefault(str(p.absolute()).casefold(),(name,str(p.absolute()),source))

    def pick(root,title,depth=6):
        files = []
        for p in candidates(root,stop,depth):
            if p.suffix.lower()==".exe":
                files.append(p)
            elif not JUNK.search(p.name):
                put(p.stem,p,"Acceso directo")
        return best(files,title)

    for sub,name,loc,icon in registry():
        if stop():
            return []
        if not name:
            continue
        likely = re.search(r"steam app|gog|ubisoft|\\(?:games|juegos|steamapps|xboxgames|epic games|gog games)\\",sub+" "+loc+" "+icon,re.I)
        p = Path(re.sub(r",\s*-?\d+$","",icon).strip('"'))
        if likely and loc and Path(loc).is_absolute() and len(Path(loc).parts)>2:
            target = pick(Path(loc),name,4)
            if target:
                put(name,target,"Registro")
                continue
        if p.is_absolute():
            put(name,p,"Registro" if likely else "Verificar aplicación")

    for folder in DEFAULTS + extra:
        root = Path(folder)
        try:
            for child in root.iterdir():
                if stop():
                    return []
                if child.is_dir():
                    if child.name.lower() not in SKIP and not child.stat(follow_symlinks=False).st_file_attributes & 1024:
                        put(child.name,pick(child,child.name),"Carpeta")
                else:
                    put(child.stem,child,"Carpeta")
        except OSError:
            continue
    return sorted(found.values(),key=lambda x:(x[2],x[0].casefold()))

class Scanner(QThread):
    ready = Signal(list)
    failed = Signal(str)

    def run(self):
        try:
            self.ready.emit(scan(self.extra,self.isInterruptionRequested))
        except Exception as exc:
            import logging
            logging.getLogger("orbit").exception("Escaneo incompleto")
            self.failed.emit("No se pudo completar el escaneo. Revisa las carpetas y vuelve a intentarlo.")
