"""Detector híbrido. Solo el hilo de observación enumera procesos."""
import re
import threading
import time
from pathlib import Path
import psutil
import win32job
import win32api
import win32process
import pywintypes
from targets import is_launcher

AUX = re.compile(r"crash(?:handler|pad|report|sender)|redist|updat|unins|reporter|webhelper|cefsubprocess|"
                 r"overlay|service\.exe|anticheat|vc_runtime|dxsetup|setup\.exe|"
                 r"conhost\.exe|werfault\.exe|msedgewebview2|gamebar|helper\.exe",re.I)
ERRORS = (psutil.Error,OSError,ValueError,pywintypes.error)

def image_path(proc):
    path = Path(proc.exe())
    if path.is_absolute():
        return path
    # En Windows aislado psutil puede devolver una ruta sin letra de unidad.
    handle = win32api.OpenProcess(0x0410,False,proc.pid)
    try:
        return Path(win32process.GetModuleFileNameEx(handle,0))
    finally:
        handle.Close()

def identity(proc):
    return proc.pid,proc.create_time()

class Detector:
    def __init__(self,root,job,baseline,watch,folder,minecraft,store=False):
        self.root,self.job = root,job
        self.baseline = baseline[0]
        self.created = baseline[1]
        self.watch = Path(watch) if watch else None
        self.store = store
        self.folder = folder if folder and folder.parent!=folder else None
        self.minecraft = minecraft
        self.tracked = {}
        self.seen = {}
        self.descendants = set()
        if root:
            try:
                p = psutil.Process(root.pid)
                self.tracked[identity(p)] = p
            except ERRORS:
                pass

    def matches(self,exe):
        if self.watch:
            if not self.watch.is_absolute():
                return exe.name.casefold()==self.watch.name.casefold()
            return exe==self.watch or self.watch in exe.parents
        if self.minecraft:
            if exe.name.lower()=="minecraft.windows.exe":
                return True
            if exe.name.lower() in ("javaw.exe","java.exe") and "minecraft" in str(exe).lower():
                return True
        return bool(self.folder and self.folder in exe.parents)

    def scan(self):
        # PID + fecha de creación evita adoptar un PID reciclado.
        members = {}
        if self.job:
            try:
                for pid in win32job.QueryInformationJobObject(self.job,win32job.JobObjectBasicProcessIdList):
                    try:
                        p = psutil.Process(pid)
                        members[identity(p)] = p
                    except ERRORS:
                        continue
            except (pywintypes.error,NotImplementedError,ValueError):
                pass
        for key,p in list(self.tracked.items()):
            try:
                if not p.is_running() or key!=identity(p):
                    continue
                members[key] = p
                for child in p.children(recursive=True):
                    try:
                        child_id = identity(child)
                        members[child_id] = child
                        if self.seen.get(p.pid)==key:
                            self.descendants.add(child_id)
                    except ERRORS:
                        continue
            except ERRORS:
                continue

        # Se excluyen procesos anteriores a JUGAR. No se leen argumentos ajenos.
        if self.watch or self.folder or self.minecraft:
            self.baseline.intersection_update(psutil.pids())
            for p in psutil.process_iter():
                if p.pid in self.baseline:
                    continue
                try:
                    key = identity(p)
                    if key[1]<self.created:
                        continue
                    if key not in members and self.matches(image_path(p)):
                        members[key] = p
                except ERRORS:
                    continue
        self.tracked = members
        active = False
        for key,p in members.items():
            try:
                exe = image_path(p)
            except ERRORS:
                # Acceso restringido: conservar solo una identidad ya validada.
                if self.seen.get(p.pid)==key:
                    active = True
                continue
            if AUX.search(exe.name):
                continue
            match = self.matches(exe)
            if (self.watch or self.store and self.folder) and not match and key not in self.descendants:
                continue
            if is_launcher(exe) and not (self.watch and match and self.watch.suffix.lower()==".exe"):
                continue
            if self.minecraft and not match and exe.name.lower() not in ("javaw.exe","java.exe"):
                continue
            self.seen[p.pid] = key
            active = True
        return active

class Observer:
    """Publica una instantánea inmutable. El hilo nunca toca Qt ni SQLite."""
    def __init__(self,detector,direct,grace):
        self.detector = detector
        self.cancel = threading.Event()
        self.grace = max(0.,float(grace))
        now = time.monotonic()
        self.state = ("playing",now,now,None) if direct else ("waiting",None,now,None)
        self.direct = direct
        self.worker = threading.Thread(target=self.observe,name="OrbitMonitor",daemon=True)
        self.worker.start()

    def observe(self):
        try:
            self.loop()
        finally:
            if self.detector.job:
                self.detector.job.Close()
                self.detector.job = None
            if not self.cancel.is_set() and self.state[0]!="done":
                _,start,latest,_ = self.state
                self.state = ("done",start,latest,1)

    def loop(self):
        phase,start,created,_ = self.state
        gap = None
        while not self.cancel.is_set():
            try:
                active = self.detector.scan()
            except ERRORS:
                active = False
            root = self.detector.root
            code = root.poll() if root else None
            now = time.monotonic()
            if self.direct and code is None:
                active = True
            if active:
                start = start or now
                gap = None
                self.state = ("playing",start,now,None)
            elif start is None and ((root is None or code is None) and now-created<180):
                # El cliente puede quedar abierto mientras se elige perfil o versión.
                self.state = ("waiting",None,created,None)
            else:
                gap = gap or now
                if now-gap>=self.grace:
                    self.state = ("done",start,gap,code or 0)
                    break
                self.state = ("grace" if start is not None else "waiting",start,gap,None)
            self.cancel.wait(.25)
