import os
import subprocess
import sys
import unittest
from unittest.mock import patch
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtGui import QIcon
from database import Library
from launcher import launch
from playtime import Playtime,hms
from ui import Window

def args(code):
    return subprocess.list2cmdline(["-c",code])

class Sessions(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.lib = Library(":memory:")
        self.lib.add([("Prueba",sys.executable)])
        self.lib.execute("UPDATE games SET grace=0.35,args=?,seconds=30",args("import time;time.sleep(.4)"))
        self.w = Window(self.lib,QIcon("assets/orbit.ico"))
        self.w.show()

    def tearDown(self):
        if self.w.proc:
            self.w.proc.wait(timeout=6)
            self.w.tick()
        self.w.close()
        self.lib.db.close()

    def test_intermediate_and_abnormal_exit(self):
        child = "import time,sys;time.sleep(.85);sys.exit(3)"
        code = f"import subprocess,sys;subprocess.Popen([sys.executable,'-c',{child!r}])"
        proc = launch(sys.executable,args(code),grace=.2)
        proc.root.wait(timeout=4)
        self.assertIsNone(proc.poll())
        proc.wait(timeout=5)
        self.assertIsNone(proc.job)
        self.assertEqual(launch(sys.executable,args("import sys;sys.exit(9)"),grace=.2).wait(timeout=5),9)

    def test_checkpoints(self):
        run = Playtime(self.lib.rows()[0])
        self.assertEqual(hms(872), "00:14:32")
        with patch("playtime.time.monotonic",side_effect=[run.started+n for n in (9,11,24,29)]):
            run.save(self.lib)
            for delta in (0,11,24):
                run.sample()
                run.save(self.lib)
                self.assertEqual(self.lib.rows()[0]["seconds"],30+delta)
            run.sample(True)
            run.save(self.lib,True)
            run.save(self.lib,True)
        row = self.lib.rows()[0]
        self.assertEqual(row["seconds"],59)
        self.assertGreater(row["last"],0)

    def test_card_tray_and_repeat(self):
        w = self.w
        row = self.lib.rows()[0]
        w.start_session(row)
        first = w.proc
        w.start_session(row)
        self.assertIs(w.proc,first)
        self.assertTrue(w.tray_clock.isVisible())
        self.assertIn("Prueba",w.tray.toolTip())
        self.assertIn("Jugando ahora",w.items[row["id"]].toolTip())
        w.grid.grab()
        with patch("ui.QSystemTrayIcon.isSystemTrayAvailable",return_value=False):
            w.close()
            self.assertTrue(w.isMinimized())
            w.restore()
            self.assertTrue(w.isVisible())
        first.wait(timeout=5)
        w.tick()
        self.assertIsNone(w.run)
        self.assertFalse(w.tray_clock.isVisible())
        self.assertEqual(w.items[row["id"]].toolTip(),"")
        self.assertGreater(self.lib.rows()[0]["seconds"],30)

    def test_cancel_exit_no_auto_restore(self):
        w = self.w
        w.return_after = False
        w.start_session(self.lib.rows()[0])
        with patch.object(QMessageBox,"exec",return_value=0):
            w.request_exit()
        self.assertTrue(w.proc)
        w.minimize_session()
        w.proc.wait(timeout=5)
        w.tick()
        self.assertTrue(w.isMinimized() or not w.isVisible())
        w.restore()
        self.assertTrue(w.isVisible())

    def test_retry_keeps_final_time(self):
        import sqlite3
        w = self.w
        w.start_session(self.lib.rows()[0])
        w.proc.wait(timeout=5)
        with patch.object(self.lib,"record",side_effect=sqlite3.OperationalError("busy")):
            w.tick()
        elapsed = w.run.elapsed
        self.assertIsNotNone(w.run.stopped)
        w.tick()
        w.tick()
        self.assertIsNone(w.run)
        self.assertAlmostEqual(self.lib.rows()[0]["seconds"],30+elapsed)

    def test_job_fallback(self):
        import pywintypes
        with patch("launcher.win32job.AssignProcessToJobObject",side_effect=pywintypes.error(5,"job","denied")):
            proc = launch(sys.executable,args("pass"),grace=.2)
            self.assertIsNone(proc.job)
            self.assertEqual(proc.wait(timeout=5),0)

if __name__=="__main__":
    unittest.main()
