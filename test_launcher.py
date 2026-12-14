import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from database import Library
from launcher import launch, pythoncom, shell
from scanner import scan
from ui import Window

class Tests(unittest.TestCase):
    def test_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"Mi juego"
            folder.mkdir()
            for name in ["unins000","UnityCrashHandler64","vc_redist","dxsetup","Arcade"]:
                (folder/(name+".exe")).touch()
            with patch("scanner.registry",return_value=[]),patch("scanner.DEFAULTS",[]):
                self.assertEqual(scan([tmp,tmp]),[("Mi juego",str(folder/"Arcade.exe"),"Carpeta")])

    def test_shortcut(self):
        with tempfile.TemporaryDirectory() as tmp:
            link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink,None,pythoncom.CLSCTX_INPROC_SERVER,shell.IID_IShellLink)
            link.SetPath(sys.executable)
            link.SetWorkingDirectory(tmp)
            link.SetArguments("""-c "import pathlib,sys; pathlib.Path('check').write_text(sys.argv[1])" """)
            path = str(Path(tmp)/"game.lnk")
            link.QueryInterface(pythoncom.IID_IPersistFile).Save(path,1)
            self.assertEqual(launch(path,'"dos palabras"',grace=.2).wait(timeout=8),0)
            self.assertEqual((Path(tmp)/"check").read_text(),"dos palabras")

    def test_live_details(self):
        from PySide6.QtWidgets import QLabel
        app = QApplication.instance() or QApplication([])
        lib = Library(":memory:")
        lib.add([("Temporal",sys.executable)])
        lib.execute("UPDATE games SET grace=0.35,args=?",'-c "import time; time.sleep(1.8)"')
        w = Window(lib,QIcon("assets/orbit.ico"))
        w.minimize = False
        w.show()
        snapshots = []
        def snapshot():
            dialog = app.activeModalWidget()
            snapshots.append([x.text() for x in dialog.findChildren(QLabel)] if dialog else [])
        QTimer.singleShot(1350,snapshot)
        QTimer.singleShot(3100,snapshot)
        QTimer.singleShot(3250,lambda:app.activeModalWidget().reject() if app.activeModalWidget() else None)
        QTimer.singleShot(5500,w,w.close)
        w.details(w.grid.item(0),True)
        self.assertIn("●   Jugando ahora",snapshots[0])
        self.assertTrue(any("Esta partida" in x and "00:00:01" in x for x in snapshots[0]))
        self.assertIn("●   Instalado",snapshots[1])
        self.assertIsNone(w.proc)
        self.assertGreater(lib.rows()[0]["seconds"],1.7)
        w.close()
        lib.db.close()

    def test_ui(self):
        app = QApplication.instance() or QApplication([])
        lib = Library(":memory:")
        lib.add([("Prueba",sys.executable),("Duplicado",sys.executable.upper())])
        lib.execute("UPDATE games SET grace=0.35,args=?,category=?,favorite=1",'-c "import time; time.sleep(1.4)"',"Indie")
        w = Window(lib,QIcon("assets/orbit.ico"))
        w.show()
        w.categories.setCurrentRow(0)
        self.assertEqual(w.grid.count(),1)
        w.search.setText("zzz")
        self.assertEqual(w.grid.count(),0)
        w.search.clear()
        w.filters.setCurrentRow(1)
        def play():
            for b in app.activeModalWidget().findChildren(QPushButton):
                if "JUGAR" in b.text():
                    b.click()
                    break
        QTimer.singleShot(50,play)
        QTimer.singleShot(6000,w,w.close)
        w.details(w.grid.item(0))
        self.assertIsNotNone(w.proc)
        w.proc.wait(timeout=5)
        w.tick()
        self.assertTrue(w.isVisible())
        self.assertGreater(lib.rows()[0]["seconds"],.25)
        w.filters.setCurrentRow(2)
        self.assertEqual(w.grid.count(),1)
        w.close()
        lib.db.close()

if __name__=="__main__":
    unittest.main()
