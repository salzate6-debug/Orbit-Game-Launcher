import os
import subprocess
from pathlib import Path
import pythoncom
import uuid
import win32api
import win32job
import psutil
import time
from monitor import Detector,Observer
from targets import protocol,shortcut,auto_folder,watch_value,is_launcher
import pywintypes
from win32com.shell import shell

def resolve(path):
    if protocol(path):
        return str(path),"",""
    p = Path(path)
    args = ""
    cwd = ""
    if not p.is_file():
        raise FileNotFoundError(path)
    if p.suffix.lower()==".lnk":
        link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink,None,
            pythoncom.CLSCTX_INPROC_SERVER,shell.IID_IShellLink)
        link.QueryInterface(pythoncom.IID_IPersistFile).Load(str(p))
        raw = os.path.expandvars(link.GetPath(0)[0])
        if protocol(raw):
            return raw,"",""
        p = Path(raw)
        args = link.GetArguments()
        cwd = os.path.expandvars(link.GetWorkingDirectory()).strip('"')
    if p.suffix.lower()==".url":
        return shortcut(p),"",""
    if protocol(str(p)):
        return str(p),"",""
    if not p.is_absolute() or not p.is_file() or p.suffix.lower()!=".exe":
        raise ValueError("Selecciona un ejecutable o un acceso directo a un .exe local.")
    return p,args,cwd if os.path.isdir(cwd) else str(p.parent)

class GameProcess:
    """Lanzamiento sin shell y grupo de Windows de apoyo al árbol de psutil."""
    def __init__(self,command,path,cwd,watch,folder,grace):
        self.job = None
        self.root = None
        self.command = command
        minecraft = "minecraft" in str(path).casefold()
        baseline = set(psutil.pids()),time.time()-.1
        if protocol(path):
            os.startfile(str(path))
        else:
            self.spawn(command,path,cwd)
        direct = self.root is not None and not is_launcher(path) and not watch
        store = Path(path).name.lower() in {"steam.exe","epicgameslauncher.exe"}
        detector = Detector(self.root,self.job,baseline,watch,folder,minecraft,store)
        self.observer = Observer(detector,direct,grace)

    def spawn(self,command,path,cwd):
        try:
            self.job = win32job.CreateJobObject(None,"Orbit-"+uuid.uuid4().hex)
        except pywintypes.error:
            pass
        try:
            self.root = subprocess.Popen(command,executable=str(path),cwd=cwd,shell=False)
        except Exception:
            if self.job:
                self.job.Close()
            raise
        if self.job:
            try:
                # Derechos que exige AssignProcessToJobObject.
                handle = win32api.OpenProcess(0x0101,False,self.root.pid)
                try:
                    win32job.AssignProcessToJobObject(self.job,handle)
                finally:
                    handle.Close()
            except pywintypes.error:
                self.job.Close()
                self.job = None

    @property
    def state(self):
        return self.observer.state

    def release(self):
        self.observer.cancel.set()
        self.job = None

    def poll(self):
        return self.state[3]

    def wait(self,timeout=None):
        # No usar en el bucle Qt.
        self.observer.worker.join(timeout)
        if self.observer.worker.is_alive():
            raise subprocess.TimeoutExpired(self.command,timeout)
        self.release()
        return self.poll()

def launch(path,params,watch="",grace=10):
    p,args,cwd = resolve(path)
    watch = watch_value(watch)
    folder = auto_folder(p,args+" "+params)
    if protocol(p):
        if not folder and not watch:
            raise ValueError("No se encontró la instalación. En Editar, elige el proceso o la carpeta a vigilar.")
        if params.strip():
            raise ValueError("El enlace de tienda no admite parámetros adicionales. Configúralos en la tienda.")
        command = str(p)
    else:
        command = subprocess.list2cmdline([str(p)])+" "+args+" "+params
    return GameProcess(command,p,cwd,watch,folder,grace)
