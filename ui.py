import os
import logging
from PySide6.QtGui import QShortcut, QKeySequence
log = logging.getLogger("orbit")
from PySide6.QtWidgets import QInputDialog,QSpinBox
from targets import protocol,auto_folder,watch_value
from datetime import datetime
from controls import Action,brand,icon as glyph
import signin
from preferences import Settings,theme
from PySide6.QtCore import QEasingCurve
from PySide6.QtWidgets import QHBoxLayout
from cards import Grid, Details, preview
from covers import Covers, manual
import time
from pathlib import Path
from PySide6.QtCore import Qt, QSize, QTimer, QPropertyAnimation, QRect
from PySide6.QtGui import QColor, QIcon, QPixmap, QPainter, QLinearGradient, QFont, QAction
from PySide6.QtWidgets import (
    QWidget, QLabel, QPushButton, QListWidget, QListWidgetItem, QLineEdit,
    QVBoxLayout, QHBoxLayout, QDialog, QFileDialog, QMessageBox, QMenu,
    QSystemTrayIcon, QGraphicsOpacityEffect, QComboBox, QAbstractItemView)
from launcher import launch, resolve
from playtime import Playtime
import sqlite3
from PySide6.QtWidgets import QApplication
from scanner import Scanner
from updater import Updates, UpdateDialog

STYLE = """
QWidget {background:#101116;color:#eef0fa;font-size:15px}
QWidget#side, #side QLabel, #side QListWidget {background:#16171f}
QLabel#title {font-size:28px;font-weight:600;letter-spacing:-0.6px}
QLabel#brand {letter-spacing:3px;font-size:21px;font-weight:700;color:#f1f0ff}
QLabel#muted {color:#a4aac2;font-size:13px}
QPushButton,QLineEdit,QComboBox {border:1px solid #333649;background:#202332;
 border-radius:9px;padding:10px 14px}
QPushButton:hover {background:#34394e}
QPushButton#primary {background:#6b59dd;border:none;color:white;font-weight:600;padding:12px 18px}
QPushButton#primary:hover {background:#936dff}
QPushButton:disabled {color:#83879b}
QListWidget {border:none;outline:none}
QListWidget::item {padding:10px;border-radius:10px}
QListWidget::item:hover {background:#26293c}
QListWidget::item:selected {background:#322e51;color:#eee6ff}
QListWidget#grid::item {padding:3px;font-weight:600}
QMenu::item {padding:9px 22px}
QMenu::item:selected {background:#483978}
QScrollBar:vertical {width:7px;background:transparent}
QScrollBar::handle:vertical {background:#404153;border-radius:3px;min-height:28px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0px}
QLineEdit:focus {border:1px solid #9386ff}
QLabel#muted {color:#b1b5c6;font-size:13px}
QListWidget#grid::item:selected {background:transparent}
QToolTip {color:white;background:#23253a}
"""

def label(text,style="muted"):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(style)
    w.setWordWrap(True)
    return w

def button(text,callback,primary=False):
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda: callback())
    if primary:
        b.setObjectName("primary")
    b.setAutoDefault(False)
    return b

def row(layout,*widgets):
    line = QHBoxLayout()
    for w in widgets:
        line.addWidget(w)
    layout.addLayout(line)

def dialog(parent,title,width=440,kind=QDialog):
    d = kind(parent)
    d.setWindowTitle(title)
    d.resize(width,360)
    box = QVBoxLayout(d)
    box.setContentsMargins(24,24,24,24)
    box.setSpacing(12)
    box.addWidget(label(title,"title"))
    return d,box

def duration(seconds):
    m,s = divmod(int(seconds),60)
    return f"{m//60} h {m%60:02} min · {s:02} s"

class SortBox(QComboBox):
    def paintEvent(self,event):
        super().paintEvent(event)
        from PySide6.QtGui import QPen
        with QPainter(self) as pen:
            pen.setRenderHint(QPainter.Antialiasing)
            pen.setPen(QPen(QColor("#bec3d2"),1.6))
            x,y = self.width()-18,self.height()//2
            pen.drawLine(x-4,y-2,x,y+2)
            pen.drawLine(x,y+2,x+4,y-2)

class Window(QWidget):
    def __init__(self,library,icon,folder=None):
        super().__init__()
        self.lib = library
        self.updates = Updates(self)
        self.items = {}
        self.by_id = {}
        self.covers = Covers(self,folder) if folder else None
        if self.covers:
            self.covers.ready.connect(self.loaded)
            self.covers.updated.connect(self.repaint_cover)
            self.covers.progress.connect(self.progress)
        self.proc = None
        self.run = None
        self.exit_when_done = False
        self._saving_error = False
        self._last_display = -1
        self._was_maximized = False
        self._quitting = False
        self.scan = Scanner(self)
        self.scan.ready.connect(self.review)
        self.scan.failed.connect(self.error)
        self.scan.finished.connect(self.scan_done)
        self.setWindowTitle("Orbit  •  Game Launcher")
        self.setWindowIcon(icon)
        self.resize(1120,730)
        self.setMinimumSize(900,660)
        signin.init(library)
        restored = signin.read(library)
        self.session = restored if restored and "local" in restored else None
        library.execute("CREATE TABLE IF NOT EXISTS behavior(id INTEGER PRIMARY KEY,density INTEGER,tray INTEGER,restore INTEGER)")
        opts = library.db.execute("SELECT density,tray,restore FROM behavior WHERE id=1").fetchone()
        self.density,self.minimize,self.return_after = opts or (1,True,True)
        library.execute("CREATE TABLE IF NOT EXISTS preferences(id INTEGER PRIMARY KEY,nickname TEXT,color TEXT,base TEXT)")
        prefs = library.db.execute("SELECT nickname,color,base FROM preferences WHERE id=1").fetchone()
        self.nickname,self.color,self.base = prefs or ("Invitado","#a598ff","Grafito")
        self.apply_theme(self.color,self.base)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        side = QWidget()
        side.setObjectName("side")
        side.setFixedWidth(229)
        nav = QVBoxLayout(side)
        nav.setContentsMargins(16,28,16,22)
        nav.setSpacing(8)
        nav.addWidget(brand(icon))
        nav.addSpacing(20)
        nav.addWidget(label("  BIBLIOTECA"))
        self.filters = QListWidget()
        for title,image in zip([" Todos los juegos"," Favoritos"," Recientes"],["games","star","recent"]):
            self.filters.addItem(QListWidgetItem(glyph(image),title))
        self.filters.setIconSize(QSize(18,18))
        self.filters.setFixedHeight(132)
        self.filters.setCurrentRow(0)
        nav.addWidget(self.filters)
        nav.addWidget(label("  CATEGORÍAS"))
        self.categories = QListWidget()
        self.categories.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.categories.setContextMenuPolicy(Qt.CustomContextMenu)
        self.categories.customContextMenuRequested.connect(self.group_menu)
        self.categories.itemDoubleClicked.connect(lambda item:self.group_edit(item.data(Qt.UserRole)))
        nav.addWidget(Action(self,"Nueva categoría","add",self.group_edit,"nav"))
        nav.addWidget(self.categories)
        nav.addWidget(Action(self,"Carpetas de escaneo","folder",self.folders,"nav"))
        self.scan_btn = Action(self,"Escanear PC","scan",self.start_scan,"nav")
        nav.addWidget(self.scan_btn)
        nav.addWidget(Action(self,"Configuración","settings",lambda:self.settings(False),"nav"))
        nav.addSpacing(2)
        self.profile_btn = Action(self,"Invitado","profile",lambda:self.settings(True))
        self.update_profile()
        nav.addWidget(self.profile_btn)
        layout.addWidget(side)
        body = QVBoxLayout()
        body.setContentsMargins(22,28,26,18)
        body.setSpacing(15)
        layout.addLayout(body,1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Buscar juegos…")
        self.search.setAccessibleName("Buscar juegos")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(glyph("scan"),QLineEdit.LeadingPosition)
        row(body,self.search,Action(self,"Agregar juego","add",self.add,"primary"))
        self.update_notice = button("",self.show_updates)
        self.update_notice.setObjectName("updateNotice")
        self.update_notice.hide()
        body.addWidget(self.update_notice)
        self.updates.changed.connect(self.update_banner)
        self.heading = label("","title")
        self.info = label("")
        self.activity = button("",self.show_results)
        self.activity.setStyleSheet("QPushButton{font-size:12px;padding:5px 8px;border:none;background:transparent;color:#b1b5c6} QPushButton:hover:enabled{background:#303343}")
        self.activity.hide()
        self.results = None
        self.download_queue = QTimer(self)
        self.download_queue.setInterval(150)
        self.download_queue.timeout.connect(self.queue_more)
        self.order = SortBox()
        self.order.addItems(["Nombre (A-Z)","Nombre (Z-A)","Más jugados","Jugados recientemente","Favoritos primero"])
        self.order.setMinimumWidth(237)
        ordering,self.auto_scan = library.db.execute("SELECT ordering,auto_scan FROM library_options WHERE id=1").fetchone()
        self.order.setCurrentIndex(ordering)
        self.order.currentIndexChanged.connect(lambda i:self.lib.execute("UPDATE library_options SET ordering=? WHERE id=1",i))
        self.order.currentIndexChanged.connect(self.render)
        line = QHBoxLayout()
        line.addWidget(self.heading)
        line.addSpacing(10)
        line.addWidget(self.info)
        line.addStretch()
        line.addWidget(self.activity)
        line.addWidget(self.order)
        body.addSpacing(6)
        body.addLayout(line)
        self.grid = Grid(self)
        self.grid.setObjectName("grid")
        self.grid.setViewMode(QListWidget.IconMode)
        self.grid.setResizeMode(QListWidget.Adjust)
        self.grid.setMovement(QListWidget.Static)
        self.grid.setUniformItemSizes(True)
        self.grid.setGridSize(QSize(164,307))
        self.grid.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.grid.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self.context)
        self.grid.setWordWrap(False)
        self.grid.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        body.addWidget(self.grid)
        self.effect = QGraphicsOpacityEffect(self.grid)
        self.grid.setGraphicsEffect(self.effect)
        self.effect.setEnabled(False)
        self.fade = QPropertyAnimation(self.effect,b"opacity",self)
        self.fade.setDuration(180)
        self.fade.finished.connect(lambda:self.effect.setEnabled(False))
        self.fade.setEasingCurve(QEasingCurve.OutCubic)
        self.fade.setStartValue(.45)
        self.fade.setEndValue(1.)
        self.filters.currentRowChanged.connect(lambda n:self.select(self.categories,n))
        self.categories.currentRowChanged.connect(lambda n:self.select(self.filters,n))
        self.search.textChanged.connect(self.render)
        self.grid.itemClicked.connect(self.card_click)
        self.search.setPlaceholderText("Buscar juegos…    Ctrl + F")
        self.scan_btn.setToolTip("Escanear PC  ·  F5")
        for sequence,callback in [("Ctrl+F",self.focus_search),("Esc",self.escape),
                                  ("F5",self.start_scan)]:
            QShortcut(QKeySequence(sequence),self,activated=callback).setAutoRepeat(False)
        self.search.returnPressed.connect(self.open_selected)
        for sequence in ("Return","Enter"):
            shortcut = QShortcut(QKeySequence(sequence),self.grid,activated=self.open_selected)
            shortcut.setContext(Qt.WidgetShortcut)
            shortcut.setAutoRepeat(False)
        self.tray = QSystemTrayIcon(icon,self)
        self.tray.setToolTip("Orbit • Game Launcher")
        self.menu = QMenu(self)
        self.tray_status = self.menu.addAction("Sin partida activa")
        self.tray_status.setEnabled(False)
        self.tray_clock = self.menu.addAction("")
        self.tray_clock.setEnabled(False)
        self.tray_clock.setVisible(False)
        self.menu.addSeparator()
        self.menu.addAction("Abrir Orbit",self.restore)
        self.exit_action = self.menu.addAction("Salir",self.request_exit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda reason:self.restore() if reason in
            (QSystemTrayIcon.Trigger,QSystemTrayIcon.DoubleClick) else None)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.setInterval(200)
        QApplication.instance().aboutToQuit.connect(self.shutdown_session)
        self.reload()
        self.initial_scan = not self.games or self.auto_scan

    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def escape(self):
        if self.search.text():
            self.search.clear()
        self.grid.setFocus()

    def open_selected(self):
        item = self.grid.currentItem() or self.grid.item(0)
        if item:
            self.grid.setCurrentItem(item)
            self.details(item)

    def showEvent(self,event):
        super().showEvent(event)
        if self.covers:
            self.queue_missing()
        if self.initial_scan:
            self.initial_scan = False
            QTimer.singleShot(300,self.start_scan)

    def update_profile(self):
        s = self.session
        text = self.nickname if not s else s.get("local") or s["user"].get("email") or "Orbit"
        self.profile_btn.setText(text)
        self.profile_btn.setToolTip(text)

    def access(self):
        panel = signin.SignIn(self)
        result = panel.exec()
        if not panel.task.isRunning():
            panel.deleteLater()
        return result

    def density_changed(self,value):
        self.density = value
        self.grid.reflow()
        self.effect.setEnabled(True)
        self.fade.stop()
        self.fade.start()

    def apply_theme(self,color,base):
        self.color,self.base = color,base
        self.setStyleSheet(theme(STYLE,color,base))
        if hasattr(self,"fade"):
            self.density_changed(self.density)

    def update_banner(self):
        release = self.updates.release
        self.update_notice.setVisible(bool(release))
        if release:
            self.update_notice.setText(f"Orbit {release.version} disponible   ·   Ver novedades y actualizar")
            self.update_notice.setToolTip("Ver notas de la versión")

    def show_updates(self,manual=False,parent=None):
        if self._quitting:
            return
        panel = UpdateDialog(self,parent or self,manual)
        panel.exec()
        panel.deleteLater()
        if panel.launched:
            if parent:
                parent.accept()
            self.quit_orbit()

    def settings(self,account):
        panel = Settings(self,account)
        panel.exec()
        self.update_profile()
        panel.deleteLater()

    def error(self,msg):
        QMessageBox.warning(self,"Orbit",str(msg))

    def select(self,other,n):
        if n>=0:
            other.setCurrentRow(-1)
            self.render()
            self.fade.start()

    def group_edit(self,old=None):
        name,ok = QInputDialog.getText(self,"Renombrar categoría" if old else "Nueva categoría",
                                       "Nombre de la categoría",text=old or "")
        if not ok:
            return
        try:
            name = self.lib.category(name,old)
        except ValueError as exc:
            return self.error(exc)
        self.reload(name if old else None)
        self.categories.scrollToItem(self.categories.item(self.cats.index(name)))
        return name

    def group_menu(self,pos):
        item = self.categories.itemAt(pos)
        if not item:
            return
        name = item.data(Qt.UserRole)
        menu = QMenu(self)
        rename = menu.addAction("Renombrar categoría…")
        remove = menu.addAction("Eliminar categoría…")
        act = menu.exec(self.categories.viewport().mapToGlobal(pos))
        if act==rename:
            self.group_edit(name)
        elif act==remove and QMessageBox.question(self,"Eliminar categoría",
                f"¿Eliminar «{name}»? Sus juegos seguirán en la biblioteca sin categoría.")==QMessageBox.Yes:
            self.lib.ungroup(name)
            self.reload()

    def assign(self,key,name):
        self.lib.execute("UPDATE games SET category=? WHERE id=?",name,key)
        self.reload()

    def queue_missing(self):
        # Limitar el trabajo pendiente y dar prioridad a la primera pantalla.
        self.missing = iter(g for g in self.games if not g["cover"])
        self.download_queue.start()

    def queue_more(self):
        while self.covers.downloads < 9:
            game = next(self.missing,None)
            if game is None:
                self.download_queue.stop()
                break
            self.covers.request(game)

    def reload(self,selected=None):
        cat = self.categories.currentItem()
        old = selected or (cat.data(Qt.UserRole) if cat else None)
        self.games = self.lib.rows()
        self.by_id = {g["id"]:g for g in self.games}
        self.positions = {g["id"]:i for i,g in enumerate(self.games)}
        if self.covers:
            self.download_queue.stop()
            if self.isVisible():
                self.queue_missing()
        groups = self.lib.groups()
        self.cats = [name for name,count in groups]
        self.categories.blockSignals(True)
        self.categories.clear()
        for name,count in groups:
            text = self.categories.fontMetrics().elidedText(name,Qt.ElideRight,118)
            item = QListWidgetItem(f"{text}   ·   {count}",self.categories)
            item.setData(Qt.UserRole,name)
            item.setToolTip(f"{name} · {count} juegos\nClic derecho para renombrar o eliminar")
        if old in self.cats:
            self.categories.setCurrentRow(self.cats.index(old))
            self.filters.setCurrentRow(-1)
        elif self.filters.currentRow()<0:
            self.filters.blockSignals(True)
            self.filters.setCurrentRow(0)
            self.filters.blockSignals(False)
        self.categories.blockSignals(False)
        self.render()

    def render(self):
        n = self.filters.currentRow()
        current = self.filters.currentItem() or self.categories.currentItem()
        if not current:
            return
        title = current.data(Qt.UserRole) if n<0 else current.text()
        self.heading.setText(["Todos los juegos","Favoritos","Recientes"][n] if n>=0 else self.heading.fontMetrics().elidedText(title,Qt.ElideRight,max(160,self.width()-650)))
        self.heading.setToolTip(title)
        self.grid.hover(None)
        self.items.clear()
        self.effect.setEnabled(True)
        self.fade.stop()
        self.fade.start()
        self.grid.clear()
        query = self.search.text().strip().casefold()
        games = self.games
        if self.order.currentIndex()==3:
            games = sorted(games,key=lambda g:-g["last"])
        elif self.order.currentIndex()==4:
            games = sorted(games,key=lambda g:-g["favorite"])
        elif self.order.currentIndex()==1:
            games = reversed(games)
        elif self.order.currentIndex()==2:
            games = sorted(games,key=lambda g:-g["seconds"])
        for g in games:
            if query not in g["name"].casefold() or (n==1 and not g["favorite"]):
                continue
            if (n==2 and g["last"]<time.time()-30*86400) or (n<0 and g["category"].casefold()!=title.casefold()):
                continue
            key = g["id"]
            item = QListWidgetItem(g["name"])
            self.items[key] = item
            item.setData(Qt.UserRole,key)
            if self.run and self.run.key==key:
                item.setToolTip("Jugando ahora  ·  "+self.run.clock)
            self.grid.addItem(item)
        count = self.grid.count()
        self.info.setText(("Últimos 30 días   /   " if n==2 else "")+
            (f"{count} juegos" if count>1 else "1 juego" if count else
            "Sin resultados" if self.games else "Agrega un juego o escanea tu PC para empezar."))

    def thumbnail(self,g,width):
        return self.covers.thumbnail(g,width) if self.covers else None

    def repaint_cover(self,key):
        if key in self.items:
            rect = self.grid.visualItemRect(self.items[key])
            if rect.intersects(self.grid.viewport().rect()):
                self.grid.viewport().update(rect)

    def loaded(self,token,path):
        key,name,old = token
        g = self.by_id.get(key)
        if not g or (g["name"],g["cover"])!=(name,old):
            return
        self.lib.execute("UPDATE games SET cover=? WHERE id=? AND name=? AND cover=?",path,key,name,old)
        g = dict(g)
        g["cover"] = path
        self.by_id[key] = g
        self.games[self.positions[key]] = g
        self.covers.updated.emit(key)

    def open_folder(self,g):
        try:
            p,arguments,_ = resolve(g["path"])
            folder = Path(g["watch"]) if g["watch"] else None
            if folder and folder.is_file():
                folder = folder.parent
            if not folder or not folder.is_dir():
                folder = auto_folder(p,arguments) if protocol(p) else p.parent
            if not folder:
                return self.error("Configura la carpeta de instalación en Editar juego.")
            os.startfile(str(folder))
        except Exception:
            log.exception("Error al abrir la carpeta")
            self.error("No se pudo abrir la carpeta. Comprueba la ubicación del juego.")

    def remove_game(self,key,parent):
        if self.proc and self.key==key:
            return False
        if QMessageBox.question(parent,"Quitar de la biblioteca",
                "¿Quitar el juego y su historial de Orbit? Los archivos del juego se conservarán.",
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return False
        self.lib.execute("DELETE FROM games WHERE id=?",key)
        self.reload()
        return True

    def repair(self,g,parent,reason):
        box = QMessageBox(QMessageBox.Warning,"No se pudo iniciar el juego",
                           "Orbit no pudo abrir el juego.",parent=parent)
        box.setTextFormat(Qt.PlainText)
        box.setInformativeText(reason)
        locate = box.addButton("Localizar nuevo .exe",QMessageBox.AcceptRole)
        remove = box.addButton("Quitar de la biblioteca",QMessageBox.DestructiveRole)
        box.setDefaultButton(box.addButton("Cancelar",QMessageBox.RejectRole))
        box.exec()
        if box.clickedButton()==remove:
            return self.remove_game(g["id"],parent)
        if box.clickedButton()!=locate:
            return False
        path = QFileDialog.getOpenFileName(parent,"Localizar nuevo .exe","","Ejecutables (*.exe)")[0]
        if not path:
            return False
        try:
            if Path(path).suffix.lower()!=".exe":
                raise ValueError()
            resolve(path)
            watch = g["watch"]
            if watch and Path(watch).is_absolute() and not Path(watch).exists():
                watch = ""
            self.lib.execute("UPDATE games SET path=?,watch=? WHERE id=?",path,watch,g["id"])
        except sqlite3.IntegrityError:
            self.error("El ejecutable ya está en tu biblioteca.")
            return False
        except (OSError,ValueError):
            self.error("Elige un archivo .exe válido.")
            return False
        self.reload()
        return True

    def context(self,pos):
        item = self.grid.itemAt(pos)
        if not item:
            return
        key = item.data(Qt.UserRole)
        g = self.by_id[key]
        menu = QMenu(self)
        play = menu.addAction(glyph("play"),"Jugar")
        play.setEnabled(not self.proc)
        fav = menu.addAction(glyph("star"),"Quitar favorito" if g["favorite"] else "Marcar favorito")
        sub = menu.addMenu("Asignar categoría")
        choices = {sub.addAction("Sin categoría"):""}
        for name in self.cats:
            choices[sub.addAction(name.replace("&","&&"))] = name
        for entry,name in choices.items():
            entry.setCheckable(True)
            entry.setChecked(name.casefold()==g["category"].casefold())
        sub.addSeparator()
        create = sub.addAction("+ Nueva categoría…")
        choose = menu.addAction("Cambiar portada…")
        retry = menu.addAction("Usar portada automática")
        change = menu.addAction(glyph("edit"),"Editar juego…")
        folder = menu.addAction(glyph("folder"),"Abrir carpeta")
        menu.addSeparator()
        remove = menu.addAction(glyph("trash"),"Quitar de la biblioteca…")
        for action in (remove,change):
            action.setEnabled(not self.proc or self.key!=key)
        action = menu.exec(self.grid.viewport().mapToGlobal(pos))
        menu.deleteLater()
        if key not in self.by_id:
            return
        g = self.by_id[key]
        if action==play:
            return self.details(self.items[key],True)
        if action==fav:
            self.lib.execute("UPDATE games SET favorite=1-favorite WHERE id=?",key)
            return self.reload()
        if action==folder:
            return self.open_folder(g)
        if action==remove:
            return self.remove_game(key,self)
        if action in choices:
            return self.assign(key,choices[action])
        if action==create:
            name = self.group_edit()
            if name:
                self.assign(key,name)
            return
        if action==change:
            return self.edit(g)
        if action not in (choose,retry):
            return
        path = ""
        if action==choose:
            path = QFileDialog.getOpenFileName(self,"Portada","","Imágenes (*.png *.jpg *.jpeg *.webp)")[0]
            if not path:
                return
            try:
                path = manual(self.covers.folder,path)
            except (ValueError,OSError) as exc:
                return self.error(exc)
        self.set_cover(key,path)

    def set_cover(self,key,path):
        self.lib.execute("UPDATE games SET cover=? WHERE id=?",path,key)
        if self.covers:
            self.covers.requested = {t for t in self.covers.requested if t[0]!=key}
        self.reload()

    def add(self):
        menu = QMenu(self)
        file = menu.addAction("Ejecutable o acceso directo…")
        link = menu.addAction("Enlace de Steam o Epic…")
        from PySide6.QtGui import QCursor
        choice = menu.exec(QCursor.pos())
        if choice==link:
            path,ok = QInputDialog.getText(self,"Enlace de tienda","steam:// o com.epicgames.launcher://")
            if not ok:
                return
            path = path.strip()
            if not protocol(path):
                return self.error("Introduce un enlace de inicio de juego de Steam o Epic.")
        elif choice==file:
            path = QFileDialog.getOpenFileName(self,"Agregar juego","","Juegos (*.exe *.lnk *.url)",
                options=QFileDialog.DontResolveSymlinks)[0]
        else:
            return
        if path:
            try:
                resolve(path)
            except Exception as exc:
                return self.error(exc)
            if any(Path(path)==Path(g["path"]) for g in self.games):
                return self.error("Ese archivo ya está en tu biblioteca.")
            name = "" if protocol(path) else Path(path).stem
            self.edit(dict(name=name,path=path if protocol(path) else str(Path(path)),category="",args="",cover="",watch="",grace=10),True)

    def edit(self,g,new=False):
        d,box = dialog(self,"Agregar juego" if new else "Editar juego",520)
        name = QLineEdit(g["name"])
        name.setPlaceholderText("Nombre del juego")
        cat = QComboBox()
        cat.setEditable(True)
        cat.lineEdit().setMaxLength(48)
        cat.addItems([""]+self.cats)
        cat.setCurrentText(g["category"])
        args = QLineEdit(g["args"])
        cover = QLineEdit(g["cover"])
        for title,w in [("Nombre",name),("Categoría · escribe una nueva o elige una existente",cat),
                        ("Parámetros de lanzamiento",args)]:
            box.addWidget(label(title))
            box.addWidget(w)
        def choose():
            path = QFileDialog.getOpenFileName(d,"Portada","","Imágenes (*.png *.jpg *.jpeg *.webp)")[0]
            if path:
                cover.setText(path)
        box.addWidget(label("Portada local"))
        row(box,cover,button("Elegir",choose))
        watch = QLineEdit(g["watch"])
        watch.setClearButtonEnabled(True)
        try:
            destination,options,_ = resolve(g["path"])
            if protocol(destination):
                args.setEnabled(False)
                args.setPlaceholderText("Configura los parámetros en la tienda")
            automatic = auto_folder(destination,options+" "+args.text())
            if automatic:
                watch.setToolTip("Carpeta automática: "+str(automatic))
        except Exception:
            pass
        watch.setPlaceholderText("Automático · carpeta, archivo o nombre.exe")
        def browse(directory):
            value = QFileDialog.getExistingDirectory(d,"Carpeta del juego") if directory else QFileDialog.getOpenFileName(d,"Proceso del juego","","Ejecutables (*.exe)")[0]
            if value:
                watch.setText(value)
        box.addWidget(label("Proceso o carpeta a vigilar"))
        row(box,watch,button("EXE",lambda:browse(False)),button("Carpeta",lambda:browse(True)))
        grace = QSpinBox()
        grace.setRange(1,120)
        grace.setValue(int(g["grace"]))
        grace.setSuffix(" s")
        grace.setStyleSheet("QSpinBox{border:1px solid #454859;padding:6px 16px;border-radius:6px}")
        row(box,label("Espera tras el cierre del proceso"),grace)
        origin = label(self.fontMetrics().elidedText(g["path"],Qt.ElideMiddle,440))
        origin.setToolTip(g["path"])
        box.addWidget(origin)
        def save():
            if not name.text().strip():
                return self.error("Escribe un nombre.")
            try:
                watched = watch_value(watch.text())
            except ValueError as exc:
                return self.error(exc)
            if cover.text() and QPixmap(cover.text()).isNull():
                return self.error("No se pudo leer la imagen.")
            path = cover.text()
            if self.covers and path and path!=g["cover"]:
                try:
                    path = manual(self.covers.folder,path)
                except (ValueError,OSError) as exc:
                    return self.error(exc)
            elif name.text().strip()!=g["name"] and Path(path).name.startswith("auto-"):
                path = ""
            if not new and self.covers:
                self.covers.requested = {t for t in self.covers.requested if t[0]!=g["id"]}
            group = cat.currentText().strip()
            group = next((x for x in self.cats if x.casefold()==group.casefold()),group)
            values = (name.text().strip(),group,args.text(),path,watched,grace.value(),g["path"])
            if new:
                self.lib.execute("INSERT INTO games(name,category,args,cover,watch,grace,path) VALUES(?,?,?,?,?,?,?)",*values)
                self.search.clear()
                self.filters.setCurrentRow(0)
            else:
                self.lib.execute("UPDATE games SET name=?,category=?,args=?,cover=?,watch=?,grace=? WHERE path=?",*values)
            d.accept()
            self.reload()
        box.addWidget(button("Guardar",save,True))
        d.exec()

    def card_click(self,item):
        from PySide6.QtGui import QCursor
        r = self.grid.visualItemRect(item)
        point = self.grid.viewport().mapFromGlobal(QCursor.pos())-r.topLeft()
        key = item.data(Qt.UserRole)
        level = self.grid.levels.get(key,0)
        if (level>.1 or self.by_id[key]["favorite"]) and r.width()-47<=point.x()<=r.width()-15 and 11<=point.y()<=46:
            scroll = self.grid.verticalScrollBar().value()
            self.lib.execute("UPDATE games SET favorite=1-favorite WHERE id=?",key)
            self.reload()
            self.grid.verticalScrollBar().setValue(scroll)
            target = self.grid.itemAt(self.grid.viewport().mapFromGlobal(QCursor.pos()))
            if target:
                self.grid.hover(target.data(Qt.UserRole))
            return
        bottom = int((r.width()-18)*1.5)+5
        direct = level>.1 and abs(point.x()-r.width()/2)<=47 and bottom-47<=point.y()<=bottom-13
        self.details(item,direct and not self.proc)

    def details(self,item,direct=False):
        key = item.data(Qt.UserRole)
        g = next(x for x in self.games if x["id"]==key)
        g = dict(g)
        d = Details(self)
        d.setWindowTitle("Orbit  •  "+g["name"])
        from PySide6.QtWidgets import QPlainTextEdit,QFrame
        from PySide6.QtGui import QTextOption
        d.setMinimumWidth(864)
        d.setStyleSheet("""
            QLabel#gameTitle {font-size:32px;font-weight:700;letter-spacing:-0.8px}
            QLabel#metric {font-size:17px;font-weight:600}
            QLabel#caption {font-size:13px;color:#aab0c4}
            QPlainTextEdit {font-size:13px;color:#d3d8e6;background:rgba(125,136,174,16);
                border:1px solid rgba(153,167,196,38);border-radius:9px;padding:5px 9px}
        """)
        layout = QVBoxLayout(d)
        layout.setContentsMargins(28,28,28,22)
        layout.setSpacing(20)
        hero = QHBoxLayout()
        hero.setSpacing(34)
        layout.addLayout(hero)
        art = QLabel()
        art.setFixedSize(248,372)
        art.setScaledContents(True)
        def show_art(changed):
            if changed==key and key in self.by_id:
                g["cover"] = self.by_id[key]["cover"]
                art.setPixmap(preview(g,self.thumbnail(g, max(360,248*d.devicePixelRatioF()))))
        if self.covers:
            self.covers.updated.connect(show_art)
        show_art(key)
        hero.addWidget(art,alignment=Qt.AlignTop)
        box = QVBoxLayout()
        box.setSpacing(10)
        hero.addLayout(box,1)
        target = g["path"]
        exists = protocol(target) or Path(target).is_file()
        if target.lower().endswith((".lnk",".url")):
            try:
                target = str(resolve(target)[0])
            except Exception:
                exists = False
        status = label("","caption")
        box.addWidget(status,alignment=Qt.AlignLeft)
        title = label(g["name"],"gameTitle")
        title.setMaximumWidth(522)
        box.addWidget(title)
        category = label(g["category"] or "Sin categoría","caption")
        category.setMaximumWidth(510)
        box.addWidget(category)
        box.addSpacing(7)
        meta = QHBoxLayout()
        total,last = label("","metric"),label("","metric")
        for caption,field in [("Tiempo total jugado",total),("Última partida",last)]:
            col = QVBoxLayout()
            col.setSpacing(5)
            col.addWidget(label(caption,"caption"))
            col.addWidget(field)
            meta.addLayout(col,1)
        box.addLayout(meta)
        box.addSpacing(7)
        box.addWidget(label("Enlace de tienda" if protocol(target) else "Ejecutable","caption"))
        path = QPlainTextEdit()
        path.setAccessibleName("Ruta del ejecutable")
        path.setPlainText(target)
        path.setReadOnly(True)
        path.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        path.setFixedHeight(61)
        path.setToolTip(target)
        box.addWidget(path)
        box.addStretch()
        launch_line = QHBoxLayout()
        box.addLayout(launch_line)
        session = label("","caption")
        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet("background:rgba(157,171,202,45)")
        layout.addWidget(divider)
        tools = QHBoxLayout()
        tools.setSpacing(10)
        layout.addLayout(tools)
        launched = False
        edit_after = False

        def refresh():
            active = self.proc is not None and self.key==key
            seconds = g["seconds"]
            if active:
                seconds = self.run.initial+self.run.elapsed
                from playtime import hms
                visible = self.run.elapsed
                if self.run.phase=="playing":
                    visible = min(visible+.3,time.monotonic()-self.run.started)
                session.setText("Esta partida   ·   "+hms(visible))
                status.setText({"waiting":"Esperando el juego…","grace":"●   En juego · verificando cierre","done":"Guardando partida…"}.get(self.run.phase,"●   Jugando ahora"))
            else:
                session.clear()
                status.setText("●   Instalado" if exists else "●   Archivo no disponible")
            status.setStyleSheet("color:"+("#79e1bc" if exists else "#f5b18c")+";font-size:13px;font-weight:600")
            total.setText(duration(seconds))
            last.setText("Ahora" if active and self.run.detected else datetime.fromtimestamp(g["last"]).strftime("%d/%m/%Y  ·  %H:%M") if g["last"] else "Sin partidas")
            b.setText("ESPERANDO" if active and not self.run.detected else "GUARDANDO" if active and self.run.stopped is not None else "EN JUEGO" if active else "Partida en curso" if self.proc else "JUGAR")
            b.setEnabled(not self.proc)
            if not exists and not self.proc:
                b.setText("LOCALIZAR .EXE")
            trash.setEnabled(not active)
            edit.setEnabled(not active)

        def play():
            nonlocal launched
            if self.proc or d.closing:
                return
            try:
                if not exists:
                    raise FileNotFoundError(g["path"])
                self.start_session(g)
            except Exception as exc:
                log.exception("Fallo de lanzamiento")
                reason = ("No encontramos el juego. Si lo moviste, selecciona su nueva ubicación."
                          if isinstance(exc,FileNotFoundError) else str(exc) if isinstance(exc,ValueError)
                          else "Comprueba los permisos, la ubicación del juego y sus parámetros.")
                if self.repair(g,d,reason):
                    d.accept()
                return
            launched = True
            refresh()
            if self.minimize:
                hide_delay.start(650)

        def favorite():
            self.lib.execute("UPDATE games SET favorite=1-favorite WHERE id=?",key)
            g["favorite"] = 1-g["favorite"]
            fav.symbol_name = "saved" if g["favorite"] else "star"
            fav.setText("En favoritos" if g["favorite"] else "Favorito")
            show_art(key)
            self.reload()

        def remove():
            if self.remove_game(key,d):
                d.accept()

        def edit_game():
            nonlocal edit_after
            edit_after = True
            d.accept()

        b = Action(self,"JUGAR","play",play,"play")
        b.setFixedWidth(218)
        for sequence in ("Return","Enter"):
            QShortcut(QKeySequence(sequence),d,activated=play).setAutoRepeat(False)
        launch_line.addWidget(b)
        launch_line.addSpacing(12)
        launch_line.addWidget(session,1)
        fav = Action(self,"En favoritos" if g["favorite"] else "Favorito","saved" if g["favorite"] else "star",favorite)
        edit = Action(self,"Editar","edit",edit_game)
        trash = Action(self,"Quitar de la biblioteca","trash",remove,"quiet")
        tools.addWidget(fav)
        tools.addWidget(edit)
        tools.addWidget(Action(self,"Abrir carpeta","folder",lambda:self.open_folder(g)))
        tools.addStretch()
        tools.addWidget(trash)
        hide_delay = QTimer(d)
        hide_delay.setSingleShot(True)
        hide_delay.timeout.connect(d.accept)
        # El temporizador principal registra en SQLite. Este solo actualiza los textos.
        clock = QTimer(d)
        def update_live():
            if not self.proc and key in self.by_id:
                g.update(self.by_id[key])
            refresh()
        clock.timeout.connect(update_live)
        clock.start(200)
        refresh()
        if direct:
            QTimer.singleShot(0,d,play)
        d.exec()
        clock.stop()
        if self.covers:
            self.covers.updated.disconnect(show_art)
        hide_delay.stop()
        d.deleteLater()
        if launched and self.minimize and self.proc:
            self.minimize_session()
        elif edit_after:
            self.edit(g)

    def folders(self,parent=None):
        d,box = dialog(parent or self,"Carpetas adicionales",580)
        lst = QListWidget()
        lst.addItems(self.lib.folders())
        box.addWidget(label("Elige una carpeta que contenga una subcarpeta por juego."))
        box.addWidget(lst)
        def add():
            path = QFileDialog.getExistingDirectory(d,"Carpeta de juegos")
            if path:
                self.lib.execute("INSERT OR IGNORE INTO folders VALUES(?)",str(Path(path)))
                lst.clear()
                lst.addItems(self.lib.folders())
        def delete():
            if lst.currentItem():
                self.lib.execute("DELETE FROM folders WHERE path=?",lst.currentItem().text())
                lst.takeItem(lst.currentRow())
        row(box,button("Agregar carpeta",add),button("Quitar",delete),button("Listo",d.accept,True))
        d.exec()

    def progress(self,*args):
        count = self.covers.downloads if self.covers else 0
        text = []
        if self.results:
            text.append(f"Revisar {len(self.results)} resultados")
        elif self.scan.isRunning():
            text.append("Escaneando…")
        if count:
            text.append("Buscando portadas…")
        self.activity.setToolTip(f"{count} portadas en curso" if count else "Revisar resultados del escaneo")
        self.activity.setEnabled(bool(self.results))
        self.activity.setText("   /   ".join(text))
        self.activity.setVisible(bool(text))

    def show_results(self):
        if self.results:
            results,self.results = self.results,None
            self.progress()
            self.review(results,True)

    def start_scan(self):
        if not self.scan.isRunning():
            self.scan.extra = self.lib.folders()
            self.scan_btn.setEnabled(False)
            self.scan_btn.setText("Escaneando…")
            self.results = None
            self.scan.start()
            self.progress()

    def scan_done(self):
        self.progress()
        self.scan_btn.setText("Escanear PC")
        self.scan_btn.setEnabled(True)

    def review(self,results,opened=False):
        existing = {g["path"].casefold() for g in self.games}
        results = [r for r in results if r[1].casefold() not in existing]
        if not results:
            self.info.setText("Escaneo terminado. No se encontraron juegos nuevos.")
            return
        if not opened:
            self.results = results
            self.progress()
            return
        d,box = dialog(self,"Revisar resultados",780)
        box.addWidget(label("Marca solo juegos que reconozcas. El Registro también contiene otras aplicaciones."))
        lst = QListWidget()
        for name,path,source in results:
            item = QListWidgetItem(f"{name}   ·   {source}\n{path}",lst)
            item.setToolTip(path)
            item.setCheckState(Qt.Unchecked)
        box.addWidget(lst)
        def save():
            self.lib.add((r[0],r[1]) for i,r in enumerate(results) if lst.item(i).checkState()==Qt.Checked)
            d.accept()
            self.search.clear()
            self.filters.setCurrentRow(0)
            self.reload()
        row(box,button("Cancelar",d.reject),button("Importar seleccionados",save,True))
        d.resize(780,540)
        d.exec()

    def start_session(self,game):
        if self.proc is not None:
            return
        proc = launch(game["path"],game["args"],game["watch"],game["grace"])
        self.proc = proc
        self.key = game["id"]
        self.run = Playtime(game)
        self._last_display = -1
        self._was_maximized = self.isMaximized()
        self._saving_error = False
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        self.timer.start(200)
        self.tick()

    def minimize_session(self):
        self._was_maximized = self.isMaximized() or (self.isMinimized() and self._was_maximized)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
            self.hide()
        else:
            self.showMinimized()

    def restore(self):
        if not self.proc:
            self.tray.hide()
        if not self.isVisible() or self.isMinimized():
            if self._was_maximized:
                self.showMaximized()
            else:
                self.showNormal()
        current = QApplication.activeModalWidget() or self
        current.raise_()
        current.activateWindow()

    def display_session(self):
        run = self.run
        sec = (int(run.elapsed),run.phase)
        if sec==self._last_display:
            return
        self._last_display = sec
        name = run.name.replace("&","&&")
        state = {"waiting":"Esperando el juego","grace":"Verificando cierre"}.get(run.phase,"En juego")
        self.tray_status.setText(state+"  ·  "+name)
        self.tray_clock.setVisible(True)
        self.tray_clock.setText("Esta partida  ·  "+run.clock)
        self.tray.setToolTip(f"Orbit • {state} · {run.clock} · {run.name[:80]}")
        item = self.items.get(run.key)
        if item is not None:
            item.setToolTip(("Jugando ahora" if run.phase=="playing" else state)+"  ·  "+run.clock)
            self.grid.viewport().update(self.grid.visualItemRect(item))

    def persist_session(self,force=False):
        try:
            self.run.save(self.lib,force)
            self._saving_error = False
            return True
        except sqlite3.Error:
            if not self._saving_error:
                log.exception("No se pudo guardar el tiempo")
                self.tray.showMessage("Orbit","No se pudo guardar el tiempo. Se volverá a intentar.")
            self._saving_error = True
            return False

    def tick(self):
        if not self.proc:
            return
        state = self.proc.state
        done = state[0]=="done"
        self.run.sync(state)
        self.display_session()
        if not self.persist_session(done):
            if done:
                self.timer.setInterval(1000)
                self.tray.setToolTip("Orbit • Guardado pendiente · "+self.run.clock)
                self.grid.viewport().update()
                self.tray_status.setText("Partida terminada · Guardado pendiente")
            return
        if not done:
            return
        missing = not self.run.detected
        self.clear_session()
        self.reload()
        if missing:
            self.info.setText("No se detectó el juego. Revisa el proceso o la carpeta en Editar juego.")
        if self.exit_when_done:
            QTimer.singleShot(0,self,self.quit_orbit)
        elif self.return_after:
            self.restore()
        elif self.isVisible():
            self.tray.hide()

    def clear_session(self):
        self.timer.stop()
        if self.proc:
            self.proc.release()
        self.proc = self.run = None
        self.tray.setToolTip("Orbit • Game Launcher")
        self.tray_status.setText("Sin partida activa")
        self.tray_clock.setVisible(False)
        self.tray_clock.setText("")

    def shutdown_session(self):
        if self.run:
            self.run.sync(self.proc.state)
            self.persist_session(True)
            self.clear_session()
        self.tray.hide()

    def request_exit(self):
        if self._quitting:
            return
        if self.exit_when_done:
            self.exit_when_done = False
            self.exit_action.setText("Salir")
            return
        if self.run:
            was_hidden = not self.isVisible() or self.isMinimized()
            if was_hidden:
                self.restore()
            alert = QMessageBox(QMessageBox.Warning,"Salir de Orbit",
                "Hay una partida en curso. Si sales ahora, el juego seguirá abierto y Orbit dejará de contar el tiempo.",
                parent=QApplication.activeModalWidget() or self)
            wait = alert.addButton("Salir al terminar",QMessageBox.AcceptRole)
            leave = alert.addButton("Salir ahora",QMessageBox.DestructiveRole)
            cancel = alert.addButton("Cancelar",QMessageBox.RejectRole)
            alert.setDefaultButton(cancel)
            alert.exec()
            if alert.clickedButton()==wait and self.proc:
                self.exit_when_done = True
                self.exit_action.setText("Cancelar salida al terminar")
                self.minimize_session()
                return
            if alert.clickedButton() not in (wait,leave):
                if was_hidden and self.proc:
                    self.minimize_session()
                return
        self.quit_orbit()

    def quit_orbit(self):
        if self.run:
            self.run.sync(self.proc.state)
            if not self.persist_session(True):
                self.restore()
                self.error("No se pudo guardar la partida. Orbit seguirá abierto para volver a intentarlo.")
                return
            self.clear_session()
        self._quitting = True
        self.close()
        QApplication.instance().quit()

    def closeEvent(self,event):
        if self.proc and not self._quitting:
            event.ignore()
            self.minimize_session()
            return
        self.tray.hide()
        self.updates.stop()
        self.download_queue.stop()
        if self.covers:
            self.covers.reset()
        for task in self.findChildren(signin.AccountTask):
            if task.isRunning():
                task.requestInterruption()
                task.wait()
        self.scan.requestInterruption()
        self.scan.wait()
        event.accept()
