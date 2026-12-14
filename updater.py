"""Actualizaciones públicas de Orbit. Nunca se ejecutan archivos sin acción del usuario."""
from dataclasses import dataclass
import hashlib
from http.client import HTTPException
import json
import logging
import os
from pathlib import Path
import re
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener

from PySide6.QtCore import QObject, QThread, Signal, Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPlainTextEdit,
                               QProgressBar, QPushButton, QVBoxLayout)
from paths import APP_VERSION

REPOSITORY = "salzate6-debug/Orbit-Game-Launcher"
LATEST = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
INSTALLER = "OrbitLauncher_Setup.exe"
MAX_BYTES = 256 * 1024 * 1024
log = logging.getLogger("orbit")


class UpdateError(Exception):
    """Mensaje apto para mostrar directamente al usuario."""


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    url: str
    size: int
    digest: str


def version_tuple(value):
    if not isinstance(value, str) or not re.fullmatch(r"v?[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}", value):
        raise UpdateError("La versión publicada no tiene un formato compatible.")
    parts = tuple(map(int, value.removeprefix("v").split(".")))
    if max(parts) > 65535:
        raise UpdateError("La versión publicada está fuera del rango de Windows.")
    return parts


class GitHubRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Los binarios de Releases se sirven mediante una URL temporal firmada.
        target = urlsplit(newurl)
        if target.scheme != "https" or target.netloc not in (
                "release-assets.githubusercontent.com", "objects.githubusercontent.com",
                "github.com", "api.github.com"):
            raise UpdateError("GitHub redirigió la petición a un destino no permitido.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url):
    req = Request(url, headers={"User-Agent": "OrbitLauncher/"+APP_VERSION,
                                "Accept": "application/vnd.github+json" if url == LATEST else "application/octet-stream"})
    try:
        return build_opener(GitHubRedirects()).open(req, timeout=10)
    except HTTPError as exc:
        exc.close()
        if exc.code in (403, 429):
            raise UpdateError("GitHub ha limitado las consultas o el acceso. Inténtalo más tarde.") from None
        if exc.code == 404:
            raise UpdateError("No se encontró la publicación o el instalador en GitHub.") from None
        raise UpdateError(f"GitHub no está disponible en este momento (HTTP {exc.code}).") from None


def parse_release(data, current=APP_VERSION):
    if not isinstance(data, dict) or data.get("draft") is not False or data.get("prerelease") is not False:
        raise UpdateError("No se pudo identificar una versión estable de Orbit.")
    tag = data.get("tag_name")
    if version_tuple(tag) <= version_tuple(current):
        return None
    assets = data.get("assets")
    if not isinstance(assets, list):
        raise UpdateError("La publicación de GitHub está incompleta.")
    matches = [a for a in assets if isinstance(a, dict) and a.get("name") == INSTALLER]
    if len(matches) != 1:
        raise UpdateError("La nueva versión aún no tiene un instalador disponible.")
    asset = matches[0]
    expected = f"https://github.com/{REPOSITORY}/releases/download/{tag}/{INSTALLER}"
    size, digest = asset.get("size"), asset.get("digest")
    if (asset.get("browser_download_url") != expected or asset.get("state") != "uploaded"
            or type(size) is not int or not 0 < size <= MAX_BYTES
            or not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest)):
        raise UpdateError("GitHub no proporcionó un instalador verificable. Descarga bloqueada.")
    notes = data.get("body")
    return Release(tag.removeprefix("v"), notes.strip() if isinstance(notes, str) else "",
                   expected, size, digest[7:].lower())


def latest(current=APP_VERSION):
    with request(LATEST) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise UpdateError("La respuesta de GitHub es demasiado grande.")
    return parse_release(json.loads(raw), current)


def discard(path):
    try:
        path.unlink(missing_ok=True)
        path.parent.rmdir()
    except OSError:
        log.warning("No se pudo retirar el instalador temporal.")


def download(release, progress, cancelled):
    # Directorio único. No reutilizar instaladores de descargas anteriores.
    target = Path(tempfile.mkdtemp(prefix="Orbit-update-")) / INSTALLER
    try:
        received = 0
        with request(release.url) as response, target.open("xb") as out:
            while not cancelled():
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                received += len(chunk)
                if received > release.size:
                    raise UpdateError("El instalador excede el tamaño publicado. Descarga descartada.")
                out.write(chunk)
                progress(received, release.size)
        if cancelled():
            raise UpdateError("Descarga cancelada.")
        if received != release.size:
            raise UpdateError("La descarga está incompleta. Vuelve a intentarlo.")
        with target.open("rb") as saved:
            header = saved.read(2)
            saved.seek(0)
            if header != b"MZ" or hashlib.file_digest(saved, "sha256").hexdigest() != release.digest:
                raise UpdateError("El instalador no coincide con el SHA-256 publicado. Se descartó la descarga.")
        return target
    except Exception:
        discard(target)
        raise


class Worker(QThread):
    progress = Signal(int, int)

    def __init__(self, parent, release=None):
        super().__init__(parent)
        self.release = release
        self.result = None
        self.error = ""

    def run(self):
        try:
            self.result = (latest() if self.release is None else
                           download(self.release, self.progress.emit, self.isInterruptionRequested))
        except UpdateError as exc:
            self.error = str(exc)
        except (URLError, TimeoutError, ConnectionError, HTTPException):
            self.error = "No se pudo conectar con GitHub. Comprueba tu conexión y vuelve a intentarlo."
        except OSError:
            self.error = "No se pudo guardar el instalador. Revisa el espacio y los permisos de la carpeta temporal."
        except Exception:
            self.error = "No se pudo validar la respuesta de GitHub. Inténtalo más tarde."
            log.exception("Error del actualizador")


class Updates(QObject):
    changed = Signal()

    def __init__(self, window):
        super().__init__(window)
        self.release = None
        self.status = ""
        self.worker = None
        self.stopping = False
        self.transfer = None

    def check(self):
        if self.worker or self.stopping or self.transfer:
            return
        self.worker = Worker(self)
        self.worker.finished.connect(self.checked)
        self.status = "Consultando GitHub…"
        self.worker.start()
        self.changed.emit()

    def checked(self):
        worker, self.worker = self.worker, None
        worker.deleteLater()
        self.release = worker.result
        self.status = worker.error or (f"Orbit {self.release.version} disponible" if self.release
                                       else "Tienes la versión más reciente de Orbit.")
        if not self.stopping:
            self.changed.emit()

    def stop(self):
        self.stopping = True
        if self.transfer:
            self.transfer.requestInterruption()
            self.transfer.wait()
            if self.transfer.result:
                discard(self.transfer.result)
                self.transfer.result = None
        if self.worker:
            self.worker.requestInterruption()
            self.worker.wait()


class UpdateDialog(QDialog):
    def __init__(self, window, parent, manual=False):
        super().__init__(parent)
        self.window_orbit = window
        self.updates = window.updates
        self.transfer = None
        self.cancelled = False
        self.launched = False
        self.setWindowTitle("Actualizaciones de Orbit")
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24,24,24,24)
        layout.setSpacing(14)
        title = QLabel("Actualizaciones")
        title.setObjectName("title")
        layout.addWidget(title)
        layout.addWidget(QLabel("Versión instalada  ·  "+APP_VERSION))
        self.message = QLabel()
        self.message.setTextFormat(Qt.PlainText)
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.notes = QPlainTextEdit()
        self.notes.setReadOnly(True)
        self.notes.setAccessibleName("Notas de la versión")
        self.notes.setMaximumHeight(185)
        layout.addWidget(self.notes)
        self.bar = QProgressBar()
        self.bar.setStyleSheet("QProgressBar{border:0;background:#303342;border-radius:5px;text-align:center}"
                               "QProgressBar::chunk{background:"+window.color+";border-radius:5px}")
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(10)
        self.bar.hide()
        layout.addWidget(self.bar)
        self.hint = QLabel("Se abrirá el instalador y Orbit se cerrará. Si usas la versión portátil, el asistente instalará una copia independiente.")
        self.hint.setWordWrap(True)
        self.hint.setObjectName("muted")
        layout.addWidget(self.hint)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.close_btn = QPushButton("Cerrar")
        self.check_btn = QPushButton("Buscar actualizaciones")
        self.install_btn = QPushButton("Actualizar ahora")
        self.install_btn.setObjectName("primary")
        for btn, action in ((self.close_btn,self.reject),(self.check_btn,self.updates.check),
                            (self.install_btn,self.start)):
            btn.setAutoDefault(False)
            btn.clicked.connect(action)
            row.addWidget(btn)
        self.updates.changed.connect(self.refresh)
        self.refresh()
        if manual:
            self.updates.check()

    def refresh(self):
        release = self.updates.release
        self.message.setText(self.updates.status)
        self.check_btn.setEnabled(not self.updates.worker and not self.transfer)
        self.install_btn.setVisible(bool(release))
        self.install_btn.setEnabled(not self.updates.worker and not self.transfer)
        self.notes.setVisible(bool(release))
        self.hint.setVisible(bool(release))
        if release:
            self.notes.setPlainText(release.notes or "Sin notas de versión.")

    def reject(self):
        if self.transfer:
            self.cancelled = True
            self.transfer.requestInterruption()
            self.close_btn.setEnabled(False)
            self.message.setText("Cancelando descarga…")
            return
        super().reject()

    def start(self):
        if self.transfer or self.updates.worker or not self.updates.release:
            return
        w = self.window_orbit
        if w.run or w.scan.isRunning():
            self.message.setText("Espera a que termine la partida o el escaneo antes de actualizar.")
            return
        self.cancelled = False
        self.transfer = Worker(self, self.updates.release)
        self.updates.transfer = self.transfer
        self.transfer.progress.connect(self.show_progress)
        self.transfer.finished.connect(self.finish)
        self.refresh()
        self.close_btn.setText("Cancelar descarga")
        self.bar.setRange(0,self.updates.release.size)
        self.bar.setValue(0)
        self.bar.show()
        self.message.setText("Conectando con GitHub…")
        self.transfer.start()

    def show_progress(self, count, total):
        if not self.cancelled:
            self.bar.setValue(count)
            self.message.setText(f"Descargando {count/1048576:.1f} de {total/1048576:.1f} MiB · {count*100//total} %"
                                 if count < total else "Verificando el instalador…")

    def finish(self):
        worker, self.transfer = self.transfer, None
        self.updates.transfer = None
        worker.deleteLater()
        if self.updates.stopping:
            return
        self.bar.hide()
        self.close_btn.setText("Cerrar")
        self.close_btn.setEnabled(True)
        self.refresh()
        if self.cancelled:
            if worker.result:
                discard(worker.result)
            self.message.setText("Descarga cancelada.")
            return
        if worker.error:
            self.message.setText(worker.error)
            return
        w = self.window_orbit
        try:
            if w.run or w.scan.isRunning() or w._quitting:
                raise UpdateError("Termina la partida o el escaneo y vuelve a intentarlo.")
            w.lib.db.commit()
            os.startfile(str(worker.result), "open", cwd=str(worker.result.parent))
        except Exception as exc:
            discard(worker.result)
            log.exception("No se pudo iniciar la actualización")
            self.message.setText(str(exc) if isinstance(exc,UpdateError) else
                                 "No se pudo abrir el instalador. Orbit seguirá abierto.")
            return
        self.launched = True
        self.accept()
