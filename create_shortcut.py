"""Crea y valida un enlace de Windows sin depender del directorio de trabajo."""
import sys
import os
import uuid
from pathlib import Path
import pythoncom
from win32com.shell import shell, shellcon
from win32com.propsys import propsys, pscon
from paths import APP_ID, LINK_NAME, executable_path

def new_link():
    return pythoncom.CoCreateInstance(shell.CLSID_ShellLink,None,pythoncom.CLSCTX_INPROC_SERVER,shell.IID_IShellLink)

def read_link(path):
    link = new_link()
    link.QueryInterface(pythoncom.IID_IPersistFile).Load(str(path))
    props = link.QueryInterface(propsys.IID_IPropertyStore)
    return (Path(link.GetPath(0)[0]),Path(link.GetWorkingDirectory()),
            link.GetIconLocation(),props.GetValue(pscon.PKEY_AppUserModel_ID).GetValue())

def shortcut(exe=None,folder=None):
    exe = Path(exe or executable_path()).resolve()
    if not exe.is_file() or exe.suffix.lower()!=".exe":
        raise FileNotFoundError(f"No se encontró el ejecutable de Orbit en {exe}")
    desktop = Path(folder or shell.SHGetFolderPath(0,shellcon.CSIDL_DESKTOPDIRECTORY,None,0)).resolve()
    path = desktop/LINK_NAME
    staging = desktop/(".orbit-"+uuid.uuid4().hex+".lnk")
    link = new_link()
    link.SetPath(str(exe))
    link.SetWorkingDirectory(str(exe.parent))
    link.SetIconLocation(str(exe),0)
    link.SetDescription("Orbit • Game Launcher")
    props = link.QueryInterface(propsys.IID_IPropertyStore)
    props.SetValue(pscon.PKEY_AppUserModel_ID,propsys.PROPVARIANTType(APP_ID,pythoncom.VT_LPWSTR))
    props.Commit()
    try:
        link.QueryInterface(pythoncom.IID_IPersistFile).Save(str(staging),1)
        target,cwd,(icon,index),identity = read_link(staging)
        if (target,cwd,Path(icon),index,identity)!=(exe,exe.parent,exe,0,APP_ID):
            raise OSError("La verificación del destino o del icono del acceso directo falló.")
        os.replace(staging,path)
    finally:
        staging.unlink(missing_ok=True)
    shell.SHChangeNotify(shellcon.SHCNE_UPDATEITEM,shellcon.SHCNF_PATHW,str(path),None)
    return path

if __name__=="__main__":
    try:
        print("Acceso directo creado o actualizado en",shortcut(sys.argv[1] if len(sys.argv)>1 else None))
    except Exception as exc:
        print("No se pudo crear el acceso directo de Orbit.",exc,file=sys.stderr)
        sys.exit(1)
