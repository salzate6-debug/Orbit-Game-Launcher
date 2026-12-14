import secrets
import os
import unittest
from unittest.mock import patch
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtWidgets import QApplication, QInputDialog
from PySide6.QtGui import QIcon
from PySide6.QtCore import Qt
from database import Library
from ui import Window
from preferences import Settings
from signin import SignIn,identify,remember

class LibraryTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.lib = Library(":memory:")
        self.lib.add([("A","a.exe"),("B","b.exe"),("C","c.exe")])
        self.w = Window(self.lib,QIcon("assets/orbit.ico"))

    def tearDown(self):
        self.w.close()
        self.lib.db.close()

    def test_groups(self):
        w = self.w
        with patch.object(QInputDialog,"getText",return_value=("Aventura",True)):
            w.group_edit()
        self.assertIn("0",w.categories.item(0).text())
        w.assign(2,"Aventura")
        w.categories.setCurrentRow(0)
        self.assertEqual(w.grid.count(),1)
        self.assertIn("1",w.categories.item(0).text())
        with patch.object(QInputDialog,"getText",return_value=("Acción",True)):
            w.group_edit("Aventura")
        self.assertEqual(w.categories.currentItem().data(Qt.UserRole),"Acción")
        self.assertEqual(w.grid.count(),1)
        with self.assertRaises(ValueError):
            self.lib.category("ACCIÓN")
        self.lib.ungroup("Acción")
        w.reload()
        self.assertEqual(w.grid.count(),3)
        self.assertEqual(w.categories.count(),0)

    def test_order(self):
        self.lib.execute("UPDATE games SET seconds=100 WHERE id=2")
        self.lib.execute("UPDATE games SET last=100 WHERE id=3")
        self.lib.execute("UPDATE games SET favorite=1 WHERE id=2")
        self.w.reload()
        for idx,name in enumerate("ACBCB"):
            self.w.order.setCurrentIndex(idx)
            self.assertEqual(self.w.grid.item(0).text(),name)
        self.assertEqual(self.lib.db.execute("SELECT ordering FROM library_options").fetchone()[0],4)

    def test_options(self):
        panel = Settings(self.w)
        panel.pick("#456789")
        panel.size_box.setCurrentIndex(2)
        panel.auto.setChecked(True)
        self.assertEqual(self.lib.db.execute("SELECT color FROM preferences").fetchone()[0],"#456789")
        self.assertEqual(self.lib.db.execute("SELECT density FROM behavior").fetchone()[0],2)
        panel.reject()
        self.assertEqual(self.lib.db.execute("SELECT density FROM behavior").fetchone()[0],1)
        self.assertFalse(self.w.auto_scan)

    def test_saved_session(self):
        session = identify(self.lib,"Test",secrets.token_urlsafe(24),True)
        remember(self.lib,session)
        gate = SignIn(self.w,True)
        self.assertIn("Test",gate.resume.text())
        gate.resume.click()
        self.assertEqual(self.w.session,session)
        gate = SignIn(self.w,True)
        gate.finish(None)
        self.assertIsNone(self.w.session)
