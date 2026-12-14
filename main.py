import sys
from paths import resource_path,data_dir,executable_path,APP_ID
from win32com.shell import shell
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtGui import QIcon
from PySide6.QtCore import QLockFile, QTimer
from database import Library
from ui import Window

def main():
    shell.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    from preferences import typography
    family = typography(app)
    icon = QIcon(str(resource_path("assets/orbit.ico")))
    app.setWindowIcon(icon)
    if "--desktop-shortcut" in sys.argv and getattr(sys,"frozen",False):
        from create_shortcut import shortcut
        try:
            QMessageBox.information(None,"Orbit",f"Acceso directo actualizado en {shortcut(executable_path())}")
        except Exception as exc:
            QMessageBox.warning(None,"Orbit",f"No se pudo crear el acceso directo. {exc}")
            return 1
        return 0
    test = "--smoke-test" in sys.argv
    if not test:
        folder = data_dir()
        lock = QLockFile(str(folder/"session.lock"))
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            QMessageBox.information(None,"Orbit","Orbit ya está abierto. Revisa la bandeja del sistema.")
            return 0
        from diagnostics import Reporter
        app.reporter = Reporter(app,folder/"logs")
    try:
        library = Library(":memory:" if test else folder/"library.sqlite")
    except Exception:
        if test:
            raise
        import logging
        logging.getLogger("orbit").exception("Error de apertura de la biblioteca")
        QMessageBox.warning(None,"Orbit","No se pudo abrir la biblioteca. Revisa los permisos y logs/orbit.log.")
        return 1
    if test:
        library.add([("Orbit",sys.executable)])
    window = Window(library,icon,None if test else folder/"assets"/"covers")
    if not test:
        from signin import SignIn
        app.setQuitOnLastWindowClosed(False)
        gate = SignIn(window,True)
        QTimer.singleShot(500,window,window.updates.check)
        if not gate.exec():
            gate.task.wait()
            window.updates.stop()
            library.db.close()
            return 0
        app.aboutToQuit.connect(lambda:gate.task.wait())
    if test:
        from PySide6.QtCore import Qt
        window.setAttribute(Qt.WA_DontShowOnScreen)
    window.show()
    app.setQuitOnLastWindowClosed(True)
    if test:
        if icon.isNull() or window.grid.count()!=1:
            return 2
        from PySide6.QtGui import QImage,QImageReader
        sizes = {16,32,48,64,128,256}
        for item in (app.windowIcon(),window.windowIcon(),window.tray.icon()):
            if not sizes.issubset({s.width() for s in item.availableSizes()}) or item.pixmap(32,32).isNull():
                return 3
        if QImage(str(resource_path("assets/orbit_logo.png"))).isNull() or family!="Inter":
            return 4
        if not {b"png",b"jpeg",b"webp",b"ico"} <= {bytes(f) for f in QImageReader.supportedImageFormats()}:
            return 5
        if shell.GetCurrentProcessExplicitAppUserModelID()!=APP_ID:
            return 6
        QTimer.singleShot(350,window.close)
    try:
        return app.exec()
    finally:
        window.updates.stop()
        library.db.close()
        if not test:
            lock.unlock()

if __name__=="__main__":
    sys.exit(main())
