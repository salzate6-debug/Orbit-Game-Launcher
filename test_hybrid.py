import os
import sqlite3
import sys
import time
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import psutil
from database import Library
from launcher import launch, resolve
from targets import auto_folder
from scanner import scan
from playtime import Playtime
from monitor import image_path

def sleeper(seconds):
    return [sys.executable,"-c",f"import time;time.sleep({seconds})"]

def phase(proc,expected,limit=4):
    end = time.monotonic()+limit
    while time.monotonic()<end:
        snapshot = proc.state
        if snapshot[0]==expected:
            return snapshot
        time.sleep(.025)
    raise AssertionError((expected,proc.state))

class Hybrid(unittest.TestCase):
    def test_external_handoff(self):
        # El segundo proceso es hermano, no hijo. Debe recuperarse por la carpeta.
        folder = image_path(psutil.Process()).parent
        with patch("launcher.os.startfile") as start:
            proc = launch("steam://rungameid/123456789","",""+str(folder),1.3)
            start.assert_called_once()
        self.addCleanup(proc.release)
        self.assertEqual(proc.state[0],"waiting")
        with subprocess.Popen(sleeper(.8)) as child:
            first = phase(proc,"playing")
        gap = phase(proc,"grace")
        time.sleep(.3)
        with subprocess.Popen(sleeper(.8)) as child:
            second = phase(proc,"playing")
        self.assertEqual(first[1],second[1])
        self.assertGreater(second[2],gap[2])
        proc.wait(6)
        self.assertGreaterEqual(time.monotonic()-proc.state[2],1.29)
        run = Playtime({"id":1,"seconds":0,"name":"Test"})
        run.sync(proc.state)
        self.assertAlmostEqual(run.elapsed,proc.state[2]-first[1])

    def test_recursive_without_windows_job(self):
        import pywintypes
        grandchild = sleeper(1.9)
        child = [sys.executable,"-c",f"import subprocess,time;subprocess.Popen({grandchild!r});time.sleep(.95)"]
        code = f"import subprocess,time;subprocess.Popen({child!r});time.sleep(.7)"
        with patch("launcher.auto_folder",return_value=None),patch("launcher.win32job.AssignProcessToJobObject",side_effect=pywintypes.error(5,"job","denied")):
            proc = launch(sys.executable,subprocess.list2cmdline(["-c",code]),grace=.35)
        self.addCleanup(proc.release)
        proc.root.wait(timeout=4)
        time.sleep(.55)
        self.assertEqual(proc.state[0],"playing")
        proc.wait(6)
        self.assertGreater(proc.state[2]-proc.state[1],1.8)

    def test_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp)/"games.db"
            con = sqlite3.connect(db)
            con.execute("CREATE TABLE games(id INTEGER PRIMARY KEY,name TEXT,seconds REAL,last REAL)")
            con.execute("INSERT INTO games VALUES(1,'Demo',100,20)")
            con.commit()
            con.close()
            lib = Library(db)
            row = lib.rows()[0]
            self.assertEqual((row["watch"],row["grace"],row["seconds"]),("",10,100))
            lib.db.close()

    def test_no_match_no_history(self):
        proc = launch(sys.executable,subprocess.list2cmdline(sleeper(.3)[1:]),"NotTheGame.exe",.25)
        proc.wait(5)
        lib = Library(":memory:")
        lib.add([("Demo","demo.exe")])
        run = Playtime(lib.rows()[0])
        run.sync(proc.state)
        run.save(lib,True)
        self.assertEqual(lib.rows()[0]["last"],0)
        lib.db.close()

    def test_stores(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            root = base/"common"/"OrbitDemo"
            root.mkdir(parents=True)
            (base/"appmanifest_123.acf").write_text('"installdir"    "OrbitDemo"')
            short = base/"Demo.url"
            short.write_text("[InternetShortcut]\nURL=steam://rungameid/123")
            with patch("targets.steam_dirs",return_value=[base]):
                self.assertEqual(auto_folder(resolve(short)[0]),root)
            manifest = base/"Epic/EpicGamesLauncher/Data/Manifests"
            manifest.mkdir(parents=True)
            (manifest/"test.item").write_text(json.dumps({"AppName":"Demo","InstallLocation":str(root)}))
            with patch.dict(os.environ,{"ProgramData":temp}):
                self.assertEqual(auto_folder("com.epicgames.launcher://apps/A%3AB%3ADemo?action=launch&silent=true"),root)
            bad = base/"Other.url"
            bad.write_text("[InternetShortcut]\nURL=https://example.com")
            with self.assertRaises(ValueError):
                resolve(bad)
            with patch("scanner.registry",return_value=[]),patch("scanner.DEFAULTS",[]):
                self.assertEqual([r[1] for r in scan([temp])],[str(short)])

if __name__=="__main__":
    unittest.main()
