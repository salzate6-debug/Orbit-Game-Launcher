from pathlib import Path
import logging
import tempfile
from PySide6.QtCore import QThread
from PySide6.QtWidgets import QFileDialog,QMessageBox,QProgressBar
import backup
from paths import APP_VERSION,resource_path
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase
from PySide6.QtWidgets import (QDialog,QLabel,QVBoxLayout,QHBoxLayout,QTabWidget,
    QPushButton,QWidget,QLineEdit,QColorDialog,QCheckBox,QComboBox)
from signin import remember
from accounts import AccountTask, ENABLED

def typography(app):
    path = resource_path("assets/Inter.ttf")
    index = QFontDatabase.addApplicationFont(str(path))
    family = QFontDatabase.applicationFontFamilies(index)[0] if index>=0 else "Segoe UI"
    font = QFont(family)
    font.setPixelSize(15)
    font.setHintingPreference(QFont.PreferNoHinting)
    font.setStyleStrategy(QFont.PreferAntialias)
    app.setFont(font)
    return family

def theme(style,color,base):
    c = QColor(color)
    rgb = c.getRgb()[:3]
    lum = sum(a*(v/255/12.92 if v<11 else ((v/255+.055)/1.055)**2.4)
              for a,v in zip((.2126,.7152,.0722),rgb))
    ink = "#090b11" if lum>.179 else "#ffffff"
    bg,panel = {"Grafito":("#111217","#191a21"),"Medianoche":("#0c1321","#111d30"),
                "Negro":("#060608","#111114")}[base]
    def blend(alpha):
        return QColor(*[round(a*alpha+b*(1-alpha)) for a,b in zip(rgb,QColor(panel).getRgb())]).name()
    for old,new in [("#101116",bg),("#16171f",panel),("#202332",blend(.08)),
                    ("#322e51",blend(.27)),("#34394e",blend(.19)),("#26293c",blend(.13)),
                    ("#9386ff",color),("#483978",blend(.3)),("#6b59dd",color),
                    ("#936dff",c.darker(108).name() if lum>.179 else c.lighter(108).name())]:
        style = style.replace(old,new)
    return style.replace("color:white;font-weight","color:"+ink+";font-weight")+"""
    QTabWidget::pane {border:0}
    QTabBar::tab {border:none;padding:12px 20px;color:#abaec0}
    QTabBar::tab:selected {color:white;border-bottom:2px solid ACCENT}
    QCheckBox {spacing:10px}
    QComboBox::drop-down {border:0;width:18px}
    """.replace("ACCENT",color)

class Transfer(QThread):
    def __init__(self,job,parent):
        super().__init__(parent)
        self.job = job
        self.value = self.issue = None

    def run(self):
        try:
            self.value = self.job()
        except Exception as exc:
            logging.getLogger("orbit").exception("Error de respaldo")
            self.issue = (str(exc) if isinstance(exc,ValueError) else
                          "Comprueba el archivo, las portadas, el espacio disponible y los permisos.")


class Settings(QDialog):
    def __init__(self,w,account=False):
        super().__init__(w)
        self.w = w
        self.before = w.color,w.base,w.density,w.minimize,w.return_after
        self.setWindowTitle("Configuración de Orbit")
        self.setMinimumWidth(760)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26,24,26,24)
        layout.setSpacing(16)
        title = QLabel("Configuración")
        title.setObjectName("title")
        layout.addWidget(title)
        tabs = QTabWidget()
        layout.addWidget(tabs)
        def page(name):
            widget = QWidget()
            tabs.addTab(widget,name)
            box = QVBoxLayout(widget)
            box.setContentsMargins(0,20,0,16)
            box.setSpacing(12)
            return box
        looks = page("Apariencia")
        looks.addWidget(QLabel("Fondo del launcher"))
        self.base = QComboBox()
        self.base.addItems(["Grafito","Medianoche","Negro"])
        self.base.setCurrentText(w.base)
        self.base.currentTextChanged.connect(lambda base:w.apply_theme(w.color,base))
        looks.addWidget(self.base)
        looks.addWidget(QLabel("Color de acento"))
        palette = QHBoxLayout()
        looks.addLayout(palette)
        for name,color in zip(["Lavanda","Azul","Menta","Coral","Rosa","Ámbar"],
                              ["#a598ff","#74afff","#68e1ba","#ff906f","#ff91ce","#ffd477"]):
            b = QPushButton()
            b.setFixedSize(44,44)
            b.setToolTip(name)
            b.setAccessibleName(name)
            b.setStyleSheet("background:"+color+";border-radius:22px")
            b.clicked.connect(lambda checked=False,c=color:self.pick(c))
            palette.addWidget(b)
        self.custom = QPushButton("Personalizar  ·  "+w.color.upper())
        self.custom.clicked.connect(self.choose)
        looks.addWidget(self.custom)
        reset = QPushButton("Restablecer colores")
        reset.clicked.connect(lambda:(self.base.setCurrentIndex(0),self.pick("#a598ff")))
        looks.addWidget(reset)
        looks.addWidget(QLabel("Tamaño de las portadas"))
        self.size_box = QComboBox()
        self.size_box.addItems(["Compactas","Medianas","Grandes"])
        self.size_box.setCurrentIndex(w.density)
        self.size_box.currentIndexChanged.connect(w.density_changed)
        looks.addWidget(self.size_box)
        looks.addStretch()
        self.profile = page("Cuenta Orbit")
        self.profile.addWidget(QLabel("Nombre visible del invitado"))
        self.name = QLineEdit(w.nickname)
        self.name.setMaxLength(24)
        self.profile.addWidget(self.name)
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.profile.addWidget(self.status)
        self.login = QWidget()
        form = QVBoxLayout(self.login)
        form.setContentsMargins(0,0,0,0)
        self.email = QLineEdit()
        self.email.setPlaceholderText("Correo electrónico")
        self.code = QLineEdit()
        self.code.setPlaceholderText("Código del correo")
        def pair(field,text,callback):
            row = QHBoxLayout()
            row.addWidget(field)
            btn = QPushButton(text)
            btn.clicked.connect(callback)
            row.addWidget(btn)
            form.addLayout(row)
        pair(self.email,"Enviar código",lambda:self.start("send",self.email.text().strip()))
        pair(self.code,"Crear cuenta o entrar",lambda:self.start("verify",(self.email.text().strip(),self.code.text().strip())))
        social = QHBoxLayout()
        for provider in ["Google","GitHub"]:
            b = QPushButton("Entrar con "+provider)
            b.clicked.connect(lambda checked=False,p=provider:self.start(p.lower(),None))
            social.addWidget(b)
        form.addLayout(social)
        self.profile.addWidget(self.login)
        self.news = QCheckBox("Recibir novedades de Orbit por correo")
        self.news.clicked.connect(lambda on:self.start("news",on))
        self.profile.addWidget(self.news)
        self.logout = QPushButton("Cerrar sesión")
        self.logout.clicked.connect(lambda:self.start("logout",None))
        self.profile.addWidget(self.logout)
        change = QPushButton("Cambiar cuenta" if w.session else "Iniciar sesión o registrarse")
        change.clicked.connect(self.change)
        self.profile.addWidget(change)
        self.change_btn = change
        self.profile.addStretch()
        behavior = page("Al jugar")
        for attr,text,desc in [("minimize","Minimizar a la bandeja","Oculta Orbit al iniciar una partida. Puedes volver desde el icono junto al reloj."),("return_after","Restaurar al terminar","Trae la biblioteca al frente cuando se cierre el juego.")]:
            check = QCheckBox(text)
            check.setChecked(bool(getattr(w,attr)))
            check.toggled.connect(lambda val,a=attr:setattr(w,a,val))
            check.toggled.connect(self.persist)
            behavior.addWidget(check)
            hint = QLabel(desc)
            hint.setObjectName("muted")
            hint.setWordWrap(True)
            behavior.addWidget(hint)
            behavior.addSpacing(15)
        behavior.addStretch()
        self.task = AccountTask(self)
        self.task.result.connect(self.result)
        self.task.finished.connect(self.refresh)
        self.refresh()
        library = page("Biblioteca y escaneo")
        library.addWidget(QLabel("Ubicaciones de juegos"))
        help_text = QLabel("Orbit revisa el Registro de Windows y las carpetas de juegos. Puedes agregar otras ubicaciones o iniciar una búsqueda manual.")
        help_text.setWordWrap(True)
        help_text.setObjectName("muted")
        library.addWidget(help_text)
        locations = QPushButton("Administrar carpetas…")
        locations.clicked.connect(lambda:w.folders(self))
        library.addWidget(locations)
        scan = QPushButton("Escanear ahora")
        scan.setEnabled(not w.scan.isRunning())
        scan.clicked.connect(self.scan_now)
        library.addWidget(scan)
        self.auto = QCheckBox("Buscar juegos nuevos al abrir la biblioteca")
        self.auto.setChecked(bool(w.auto_scan))
        self.auto.toggled.connect(self.scan_option)
        library.addWidget(self.auto)
        self.original_scan = w.auto_scan
        library.addStretch()
        copies = page("Respaldo de datos")
        copies.addWidget(QLabel("Copia de la biblioteca"))
        note = QLabel("Guarda tus juegos, parámetros, tiempos, favoritos, categorías, carpetas, orden y portadas en un ZIP. Los juegos instalados, la cuenta y la sesión quedan fuera. El archivo contiene rutas y argumentos de inicio. Guárdalo en un lugar privado.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        copies.addWidget(note)
        for text,restore in (("Exportar copia de seguridad…",False),("Restaurar copia de seguridad…",True)):
            btn = QPushButton(text)
            btn.setAutoDefault(False)
            btn.clicked.connect(lambda checked=False,r=restore:self.transfer(r))
            copies.addWidget(btn)
        copies.addStretch()
        self.base.currentTextChanged.connect(self.persist)
        self.size_box.currentIndexChanged.connect(self.persist)
        tabs.setCurrentIndex(int(account))
        bottom = QHBoxLayout()
        updates = QPushButton("Buscar actualizaciones")
        updates.setAutoDefault(False)
        updates.clicked.connect(self.open_updates)
        bottom.addWidget(updates)
        version = QLabel("v"+APP_VERSION)
        version.setObjectName("muted")
        bottom.addWidget(version)
        bottom.addStretch()
        for text,callback in [("Cancelar",self.reject),("Guardar cambios",self.save)]:
            b = QPushButton(text)
            b.setAutoDefault(False)
            if text.startswith("Guardar"):
                b.setObjectName("primary")
            b.clicked.connect(callback)
            bottom.addWidget(b)
        layout.addLayout(bottom)

    def open_updates(self):
        if self.task.isRunning():
            self.status.setText("Espera a que termine la conexión de la cuenta.")
            return
        self.w.show_updates(manual=True,parent=self)

    def transfer(self, restoring):
        w = self.w
        if self.task.isRunning() or w.run or w.scan.isRunning() or not w.covers:
            QMessageBox.information(self,"Respaldo","Espera a que termine la partida, el escaneo o la conexión.")
            return
        if restoring:
            file = QFileDialog.getOpenFileName(self,"Restaurar biblioteca","","Copia de Orbit (*.zip)")[0]
        else:
            file = QFileDialog.getSaveFileName(self,"Exportar biblioteca","Orbit-Biblioteca.zip","Copia de Orbit (*.zip)")[0]
        if not file:
            return
        path = Path(file)
        if not restoring and path.suffix.lower()!=".zip":
            path = Path(file+".zip")
            if path.exists():
                QMessageBox.warning(self,"Respaldo","El archivo ya existe. Elige otro nombre.")
                return
        try:
            root = w.covers.folder.parent.parent
            root.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                stage = Path(tmp)
                if restoring:
                    job = lambda:backup.read_zip(path,stage,w.covers.folder)
                else:
                    rows = backup.snapshot(w.lib.db)
                    job = lambda:backup.export_zip(path,rows)
                busy = QDialog(self)
                busy.setWindowTitle("Respaldo de datos")
                busy.setWindowFlag(Qt.WindowCloseButtonHint,False)
                busy.reject = lambda:None
                box = QVBoxLayout(busy)
                box.addWidget(QLabel("Validando biblioteca y portadas…" if restoring else "Creando copia de seguridad…"))
                bar = QProgressBar()
                bar.setRange(0,0)
                box.addWidget(bar)
                worker = Transfer(job,busy)
                worker.finished.connect(busy.accept)
                worker.start()
                busy.exec()
                worker.wait()
                busy.deleteLater()
                if worker.issue is not None:
                    QMessageBox.warning(self,"Respaldo",worker.issue)
                    return
                if restoring:
                    rows = worker.value
                    count = len(rows["games"])
                    if QMessageBox.question(self,"Restaurar biblioteca",
                            f"La copia contiene {count} juegos. Se reemplazará la biblioteca actual, incluido el historial. "
                            "Restaura solo copias de confianza porque contienen rutas y argumentos ejecutables. ¿Continuar?",
                            QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
                        return
                    backup.restore(w.lib.db,rows,stage,w.covers.folder)
                    w.covers.reset()
                    w.results = None
                    w.progress()
                    order,w.auto_scan = rows["library_options"][0][1:]
                    self.original_scan = w.auto_scan
                    self.auto.setChecked(bool(w.auto_scan))
                    w.order.setCurrentIndex(order)
                    w.filters.setCurrentRow(0)
                    w.search.clear()
                    w.reload()
                    w.grid.scrollToTop()
                    self.save()
                    QMessageBox.information(w,"Orbit",f"Biblioteca restaurada. Juegos recuperados: {count}.")
                else:
                    QMessageBox.information(self,"Orbit","Copia de seguridad guardada en "+str(path))
        except Exception:
            logging.getLogger("orbit").exception("Error al completar el respaldo")
            QMessageBox.warning(self,"Orbit","No se pudo completar el respaldo. Consulta logs/orbit.log.")

    def scan_option(self,value):
        self.w.auto_scan = value
        self.w.lib.execute("UPDATE library_options SET auto_scan=? WHERE id=1",value)

    def scan_now(self):
        if not self.task.isRunning():
            self.save()
            self.w.start_scan()

    def persist(self,*args):
        w = self.w
        with w.lib.db:
            w.lib.db.execute("INSERT OR REPLACE INTO preferences VALUES(1,?,?,?)",(w.nickname,w.color,w.base))
            w.lib.db.execute("INSERT OR REPLACE INTO behavior VALUES(1,?,?,?)",(w.density,w.minimize,w.return_after))

    def change(self):
        if not self.task.isRunning():
            self.w.access()
            self.status.clear()
            self.refresh()

    def pick(self,color):
        self.w.apply_theme(color,self.base.currentText())
        self.persist()
        self.custom.setText("Personalizar  ·  "+color.upper())

    def choose(self):
        c = QColorDialog.getColor(QColor(self.w.color),self,"Color del launcher")
        if c.isValid():
            self.pick(c.name())

    def start(self,action,arg):
        if self.task.isRunning():
            return
        if action=="logout" and self.w.session and "local" in self.w.session:
            self.w.session = None
            remember(self.w.lib,None)
            self.status.clear()
            self.refresh()
            return
        self.status.setText("Completa el acceso en el navegador…" if action in ("google","github") else "Conectando…")
        for widget in (self.login,self.news,self.logout):
            widget.setEnabled(False)
        self.task.args = action,arg,self.w.session
        self.task.start()

    def result(self,action,value):
        if action in ("error","send"):
            self.status.setText(value)
        else:
            self.w.session = value
            if action!="news":
                remember(self.w.lib,value)
            self.status.clear()

    def refresh(self):
        s = self.w.session
        local = bool(s and "local" in s)
        self.change_btn.setText("Cambiar cuenta" if s else "Iniciar sesión o registrarse")
        self.login.setVisible(ENABLED and not s)
        self.login.setEnabled(ENABLED)
        self.news.setVisible(bool(s) and not local)
        self.logout.setVisible(bool(s))
        self.news.setEnabled(True)
        self.logout.setEnabled(True)
        self.news.setChecked(bool(s and not local and s["news"]))
        if local:
            self.status.setText("Perfil local activo  ·  "+s["local"])
        elif not ENABLED:
            self.status.setText("Modo invitado. Puedes crear un perfil local o usar uno existente. El acceso con Google y GitHub requiere conectar Supabase.")
        elif not self.status.text():
            self.status.setText((s["user"].get("email") or "Conectado")+" · Preferencias de correo de aplicación inmediata." if s else "Usa tu correo para registrarte o iniciar sesión. La biblioteca se guarda en este equipo.")

    def save(self):
        if self.task.isRunning():
            return
        w = self.w
        w.nickname = self.name.text().strip() or "Invitado"
        self.persist()
        self.accept()

    def reject(self):
        if self.task.isRunning():
            self.task.requestInterruption()
            self.status.setText("Cancelando…")
            self.task.finished.connect(self.reject)
            return
        self.w.density,self.w.minimize,self.w.return_after = self.before[2:]
        self.w.apply_theme(*self.before[:2])
        self.scan_option(self.original_scan)
        self.persist()
        super().reject()
