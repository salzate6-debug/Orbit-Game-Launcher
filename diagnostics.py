"""Registro local acotado y aviso recuperable para callbacks de Qt."""
import logging
from logging.handlers import RotatingFileHandler
import sys
import threading
from PySide6.QtCore import QObject, Signal, Qt
from PySide6.QtWidgets import QMessageBox, QApplication

log = logging.getLogger("orbit")


class Reporter(QObject):
    unexpected = Signal()

    def __init__(self, app, folder):
        super().__init__(app)
        self.alert = None
        self.unexpected.connect(self.notify, Qt.QueuedConnection)
        log.setLevel(logging.INFO)
        try:
            folder.mkdir(parents=True,exist_ok=True)
            handler = RotatingFileHandler(folder/"orbit.log",maxBytes=1024**2,
                                           backupCount=3,encoding="utf8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            log.addHandler(handler)
        except OSError:
            log.addHandler(logging.NullHandler())
        sys.excepthook = self.report
        threading.excepthook = lambda args:self.report(args.exc_type,args.exc_value,args.exc_traceback)

    def report(self,kind,error,trace):
        if issubclass(kind,(KeyboardInterrupt,SystemExit)):
            return sys.__excepthook__(kind,error,trace)
        log.error("Excepción inesperada",exc_info=(kind,error,trace))
        if not QApplication.closingDown():
            self.unexpected.emit()

    def notify(self):
        if self.alert is not None:
            return
        self.alert = QMessageBox(QMessageBox.Warning,"Orbit",
            "No se pudo completar la operación. Vuelve a intentarlo. "
            "Si se repite, revisa logs\\orbit.log.",parent=QApplication.activeWindow())
        self.alert.setAttribute(Qt.WA_DeleteOnClose)
        self.alert.destroyed.connect(self.clear)
        self.alert.open()

    def clear(self):
        self.alert = None
