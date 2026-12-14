"""Resolución local de destinos de Steam y Epic. No abre enlaces al escanear."""
import configparser
import json
import os
import re
import winreg
from pathlib import Path
from urllib.parse import unquote,urlsplit

STEAM = re.compile(r"steam://(?:rungameid|run|launch)/(\d+)(?:/[^\s]*)?",re.I)
EPIC = re.compile(r"com\.epicgames\.launcher://apps/[A-Za-z0-9._:%-]+/?(?:\?[^ \n]*)?",re.I)
STORE_EXES = {"steam.exe","epicgameslauncher.exe","minecraftlauncher.exe","minecraft.exe",
              "minecraftlauncherbeta.exe","gamelaunchhelper.exe","start_protected_game.exe"}

def protocol(value):
    text = str(value)
    return bool((STEAM.fullmatch(text) or EPIC.fullmatch(text)) and
                not any(c in text for c in '"<>\r\n\t\\') and
                not re.search(r"%0[ad]|%22|%00",text,re.I))

def shortcut(path):
    raw = Path(path).read_bytes()
    if len(raw)>65536:
        raise ValueError("Acceso de Internet demasiado grande.")
    enc = "utf-16" if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig"
    parser = configparser.ConfigParser(interpolation=None)
    try:
        try:
            parser.read_string(raw.decode(enc))
        except UnicodeError:
            parser.read_string(raw.decode("cp1252"))
        uri = parser.get("InternetShortcut","URL").strip()
    except (configparser.Error,UnicodeError):
        raise ValueError("El archivo .url no contiene un enlace válido.") from None
    if not protocol(uri):
        raise ValueError("Solo se admiten enlaces de juego de Steam y Epic.")
    return uri

def steam_dirs():
    roots = [Path(os.environ.get("ProgramFiles(x86)",r"C:\Program Files (x86)"))/"Steam"]
    for hive,key,value in [(winreg.HKEY_CURRENT_USER,r"SOFTWARE\Valve\Steam","SteamPath"),
                           (winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\WOW6432Node\Valve\Steam","InstallPath")]:
        try:
            with winreg.OpenKey(hive,key) as reg:
                roots.append(Path(winreg.QueryValueEx(reg,value)[0]))
        except OSError:
            pass
    for root in set(roots):
        yield root/"steamapps"
        try:
            text = (root/"steamapps"/"libraryfolders.vdf").read_text(encoding="utf-8-sig")
            for folder in re.findall(r'"path"\s+"([^"]+)"',text,re.I):
                yield Path(folder.replace("\\\\","\\"))/"steamapps"
        except (OSError,UnicodeError):
            continue

def store_folder(target,args=""):
    match = STEAM.fullmatch(str(target)) or re.search(r"-applaunch\s+(\d+)",args,re.I)
    if match:
        for folder in steam_dirs():
            try:
                data = (folder/f"appmanifest_{match[1]}.acf").read_text(encoding="utf-8-sig")
                sub = re.search(r'"installdir"\s+"([^"]+)"',data,re.I)
                if sub and Path(sub[1]).name==sub[1] and sub[1]!="..":
                    root = folder/"common"/sub[1]
                    if root.is_dir():
                        return root
            except (OSError,UnicodeError):
                continue
    if EPIC.fullmatch(str(target)):
        key = unquote(urlsplit(str(target)).path.rstrip("/").split("/")[-1]).split(":")[-1].casefold()
        folder = Path(os.environ.get("ProgramData",r"C:\ProgramData"))/"Epic/EpicGamesLauncher/Data/Manifests"
        for file in folder.glob("*.item"):
            try:
                entry = json.loads(file.read_text(encoding="utf-8-sig"))
                if key and key==entry["AppName"].casefold():
                    root = Path(entry["InstallLocation"])
                    if root.is_absolute() and root.is_dir():
                        return root
            except (ValueError,KeyError,OSError,TypeError,AttributeError):
                continue
    return None

def is_launcher(path):
    name = Path(path).name.casefold()
    return name in STORE_EXES or "launcher" in name or "bootstrap" in name or "anticheat" in name

def auto_folder(target,args=""):
    found = store_folder(target,args)
    if found or protocol(target):
        return found
    p = Path(target)
    if p.name.lower() in {"steam.exe","epicgameslauncher.exe"}:
        return None
    for folder in p.parents:
        if folder.parent.name.lower() in ("common","epic games","xboxgames","gog games"):
            return folder
    root = p.parent
    while root.name.lower() in {"binaries","bin","win64","win32","x64","x86"}:
        root = root.parent
    return root

def watch_value(text):
    text = os.path.expandvars(text.strip().strip('"'))
    if not text:
        return ""
    path = Path(text)
    if not path.is_absolute() and path.name==text and path.suffix.lower()==".exe":
        return text
    if path.is_absolute() and ((path.is_dir() and path.parent!=path) or
                               (path.is_file() and path.suffix.lower()==".exe")):
        return str(path)
    raise ValueError("Elige una carpeta de juego, un ejecutable o un nombre como javaw.exe.")
