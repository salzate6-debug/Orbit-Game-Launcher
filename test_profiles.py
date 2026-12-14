import secrets
import os
import sys
import unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon
from database import Library
from ui import Window
from signin import SignIn,read,identify
from preferences import Settings

class Profiles(unittest.TestCase):
    def test_sessions(self):
        app = QApplication.instance() or QApplication([])
        lib = Library(":memory:")
        lib.add([("Demo",sys.executable)])
        w = Window(lib,QIcon("assets/orbit.ico"))
        gate = SignIn(w)
        gate.tabs.setCurrentIndex(1)
        gate.name.setText("Demo")
        password = secrets.token_urlsafe(24)
        gate.password.setText(password)
        gate.confirm.setText(password+"!")
        gate.login()
        self.assertIn("no coinciden",gate.status.text())
        self.assertIsNone(read(lib))
        gate.confirm.setText(gate.password.text())
        gate.login()
        self.assertEqual(read(lib),{"local":"Demo"})
        self.assertEqual(identify(lib,"Demo",password,False),read(lib))
        with self.assertRaises(ValueError):
            identify(lib,"Demo",secrets.token_urlsafe(24),False)
        pane = Settings(w,True)
        pane.size_box.setCurrentIndex(2)
        w.minimize = False
        pane.save()
        other = Window(lib,QIcon("assets/orbit.ico"))
        self.assertEqual(other.session,{"local":"Demo"})
        self.assertEqual(other.density,2)
        self.assertFalse(other.minimize)
        panel = Settings(other,True)
        panel.start("logout",None)
        self.assertIsNone(read(lib))
        panel.size_box.setCurrentIndex(0)
        panel.reject()
        self.assertEqual(other.density,2)
        w.close()
        other.close()
        lib.db.close()

if __name__=="__main__":
    unittest.main()
