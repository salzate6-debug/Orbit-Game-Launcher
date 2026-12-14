"""Regresión sin red ni cambios en los datos reales del usuario."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtGui import QIcon,QImage
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt,QTimer
import backup
from database import Library
from preferences import Settings
from ui import Window


class Polish(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.folder = self.root/"assets"/"covers"
        self.folder.mkdir(parents=True)
        image = QImage(320,480,QImage.Format_RGB32)
        image.fill(Qt.blue)
        self.png = self.folder/"local-demo.png"
        self.assertTrue(image.save(str(self.png)))
        self.db = Library(":memory:")
        self.db.add([("Demo",str(self.root/"missing.exe"))])
        self.db.execute("UPDATE games SET cover=?,category='Acción',favorite=1,seconds=72.5",str(self.png))
        self.w = Window(self.db,QIcon(),self.folder)
        self.zip = self.root/"backup.zip"

    def tearDown(self):
        self.w.close()
        self.w.covers.local.waitForDone()
        self.w.covers.pool.waitForDone()
        self.app.processEvents()
        self.db.db.close()
        self.temp.cleanup()

    def test_settings_roundtrip(self):
        panel = Settings(self.w)
        self.db.execute("CREATE TABLE private_data(secret TEXT)")
        self.db.execute("INSERT INTO private_data VALUES('session')")
        with patch("preferences.QFileDialog.getSaveFileName",return_value=(str(self.zip),"")), \
             patch("preferences.QFileDialog.getOpenFileName",return_value=(str(self.zip),"")), \
             patch.object(QMessageBox,"information"), patch.object(QMessageBox,"warning") as warning, \
             patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
            panel.transfer(False)
            warning.assert_not_called()
            with ZipFile(self.zip) as z:
                self.assertNotIn(b"private_data",z.read("library.sqlite"))
            self.db.execute("DELETE FROM games")
            self.png.unlink()
            self.w.reload()
            panel.transfer(True)
            warning.assert_not_called()
        self.assertEqual(self.w.grid.count(),1)
        self.assertEqual(self.w.games[0]["seconds"],72.5)
        self.assertEqual(self.w.games[0]["favorite"],1)
        self.assertTrue(Path(self.w.games[0]["cover"]).is_file())
        self.assertEqual(self.db.db.execute("SELECT secret FROM private_data").fetchone()[0],"session")

    def test_invalid_and_rollback(self):
        rows = backup.snapshot(self.db.db)
        backup.export_zip(self.zip,backup.snapshot(self.db.db))
        with ZipFile(self.zip,"a") as z:
            z.writestr("../unexpected",b"bad")
        with self.assertRaises(ValueError):
            backup.read_zip(self.zip,self.root)
        self.assertEqual(rows,backup.snapshot(self.db.db))
        rows["games"].append(rows["games"][0])
        with self.assertRaises(sqlite3.IntegrityError):
            backup.apply(self.db.db,rows)
        self.assertEqual(len(self.db.rows()),1)
        self.assertEqual(self.db.rows()[0]["seconds"],72.5)

    def test_lazy_and_shortcuts(self):
        w = self.w
        self.db.add([(f"Demo {i}",str(self.root/f"{i}.exe")) for i in range(1000)])
        self.db.execute("UPDATE games SET cover=? || id || '.png' WHERE id>1",str(self.folder))
        w.reload()
        self.assertFalse(w.covers.pending)
        with patch("covers.download",return_value=""):
            w.show()
            w.activateWindow()
            QTest.qWait(100)
            self.assertLess(len(w.covers.failed),60)
            self.assertTrue(w.covers.cache)
            QTest.keyClick(w,Qt.Key_F,Qt.ControlModifier)
            self.assertTrue(w.search.hasFocus())
            w.search.setText("Demo 900")
            self.assertEqual(w.grid.count(),1)
            with patch.object(w,"details") as details:
                QTest.keyClick(w.search,Qt.Key_Return)
                details.assert_called_once()
            QTest.keyClick(w.search,Qt.Key_Escape)
            self.assertEqual(w.search.text(),"")
            with patch.object(w.scan,"start") as scan:
                QTest.keyClick(w.grid,Qt.Key_F5)
                scan.assert_called_once()
            w.covers.pool.waitForDone()

    def test_relocate(self):
        def choose():
            box = self.app.activeModalWidget()
            next(b for b in box.buttons() if "Localizar" in b.text()).click()
        QTimer.singleShot(50,choose)
        with self.assertLogs("orbit",level="ERROR"), patch("ui.QFileDialog.getOpenFileName",return_value=(sys.executable,"")):
            self.w.details(self.w.grid.item(0),True)
        self.assertEqual(self.db.rows()[0]["path"],sys.executable)
        self.assertEqual(self.db.rows()[0]["seconds"],72.5)


    def test_enter_detail_and_escape(self):
        def enter():
            d = self.app.activeModalWidget()
            QTest.keyClick(d,Qt.Key_Enter)
            QTest.keyClick(d,Qt.Key_Escape)
        self.db.execute("UPDATE games SET path=?",sys.executable)
        self.w.reload()
        QTimer.singleShot(100,enter)
        with patch.object(self.w,"start_session") as launch:
            self.w.details(self.w.grid.item(0))
            launch.assert_called_once()

    def test_limits_and_bad_cover(self):
        rows = backup.snapshot(self.db.db)
        backup.export_zip(self.zip,rows)
        broken = self.root/"broken.zip"
        with ZipFile(self.zip) as src, ZipFile(broken,"w") as dst:
            dst.comment = src.comment
            for name in src.namelist():
                dst.writestr(name,src.read(name) if name=="library.sqlite" else b"bad")
        with self.assertRaises(ValueError):
            backup.read_zip(broken,self.root)
        self.assertEqual(self.db.rows()[0]["seconds"],72.5)
        self.w.covers.limit = 120000
        for width in (100,110,120):
            self.w.thumbnail(self.db.rows()[0],width)
            self.w.covers.local.waitForDone()
            self.app.processEvents()
        self.assertEqual(len(self.w.covers.cache),1)
        self.assertLessEqual(self.w.covers.bytes,self.w.covers.limit)
