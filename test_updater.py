import hashlib
from io import BytesIO
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from database import Library
from ui import Window
from updater import (APP_VERSION, INSTALLER, REPOSITORY, Worker, UpdateDialog,
                     GitHubRedirects, UpdateError, parse_release, download, discard)


DATA = b"MZ" + b"x"*600000


def sample(tag="v1.10.0"):
    return dict(tag_name=tag, draft=False, prerelease=False, body="Novedades del juego",
                assets=[dict(name=INSTALLER, state="uploaded", size=len(DATA),
                             browser_download_url=f"https://github.com/{REPOSITORY}/releases/download/{tag}/{INSTALLER}",
                             digest="sha256:"+hashlib.sha256(DATA).hexdigest())])


class UpdateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_versions(self):
        self.assertEqual(Path("VERSION").read_text().strip(),APP_VERSION)
        self.assertIsNone(parse_release(sample("v1.0.0"),"1.0.0"))
        self.assertIsNone(parse_release(sample("v1.0.0"),"1.1.0"))
        self.assertEqual(parse_release(sample(),"1.9.9").version,"1.10.0")
        self.assertEqual(parse_release(sample("2.0.0"),"1.10.0").version,"2.0.0")

    def test_invalid_release(self):
        for obj in [sample("v2.0.0-rc1"),dict(sample(),draft=True),dict(sample(),prerelease=True),
                    dict(sample(),assets=[]),dict(sample(),assets=sample()["assets"]*2)]:
            with self.assertRaises(UpdateError):
                parse_release(obj,"1.0.0")
        for changes in (dict(digest=None),dict(size=-1),dict(state="new"),
                        dict(browser_download_url="https://example.com/setup.exe")):
            obj=sample()
            obj["assets"][0].update(changes)
            with self.assertRaises(UpdateError):
                parse_release(obj,"1.0.0")
        with self.assertRaises(UpdateError):
            GitHubRedirects().redirect_request(None,None,302,"",{},"http://github.com/bad")

    def test_verified_download_and_progress(self):
        values=[]
        with patch("updater.request",return_value=BytesIO(DATA)):
            exe=download(parse_release(sample(),"1.0.0"),lambda n,t:values.append((n,t)),lambda:False)
        try:
            self.assertEqual(exe.read_bytes(),DATA)
            self.assertGreater(len(values),1)
            self.assertEqual(values[-1],(len(DATA),len(DATA)))
        finally:
            discard(exe)

    def test_failed_download_cleanup(self):
        release=parse_release(sample(),"1.0.0")
        for data,cancel in [(DATA[:-3],False),(DATA+b"!",False),(DATA[:-1]+b"z",False),(DATA,True)]:
            with tempfile.TemporaryDirectory() as base:
                dest=Path(base)/"download"
                dest.mkdir()
                with patch("updater.tempfile.mkdtemp",return_value=str(dest)), \
                     patch("updater.request",return_value=BytesIO(data)),self.assertRaises(UpdateError):
                    download(release,lambda n,t:None,lambda:cancel)
                self.assertFalse(dest.exists())

    def test_offline_and_rate_limit(self):
        for error,msg in [(URLError("offline"),"conexión"),
                          (HTTPError("url",429,"limit",{},None),"limitado")]:
            with patch("updater.build_opener") as opener:
                opener.return_value.open.side_effect=error
                task=Worker(None)
                task.run()
                self.assertIn(msg,task.error)

    def test_background_banner_and_busy_game(self):
        lib=Library(":memory:")
        lib.add([("Demo","demo.exe")])
        w=Window(lib,QIcon())
        with patch("updater.latest",return_value=parse_release(sample(),"1.0.0")) as check:
            w.updates.check()
            w.updates.check()
            w.updates.worker.wait()
            self.app.processEvents()
            check.assert_called_once()
        self.assertIn("1.10.0",w.update_notice.text())
        panel=UpdateDialog(w,w)
        self.assertEqual(panel.notes.toPlainText(),"Novedades del juego")
        w.run=object()
        panel.start()
        self.assertIsNone(panel.transfer)
        self.assertIn("partida",panel.message.text())
        w.run=None
        w.close()
        lib.db.close()

    def test_handoff(self):
        lib=Library(":memory:")
        lib.add([("Demo","demo.exe")])
        w=Window(lib,QIcon())
        w.updates.release=parse_release(sample(),"1.0.0")
        def trigger():
            panel=self.app.activeModalWidget()
            QTimer.singleShot(5000,panel,panel.reject)
            panel.install_btn.click()
        QTimer.singleShot(30,trigger)
        with patch("updater.request",return_value=BytesIO(DATA)), \
             patch("updater.os.startfile") as launch, patch.object(w,"quit_orbit") as stop:
            w.show_updates()
            launch.assert_called_once()
            stop.assert_called_once()
            discard(Path(launch.call_args.args[0]))
        self.assertEqual(len(lib.rows()),1)
        w.close()
        lib.db.close()
