"""Perfiles locales y recuerdo de sesión vinculados al usuario de Windows."""
import hashlib
import secrets
import json
import sqlite3
import win32crypt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QLabel,QLineEdit,QPushButton,
    QCheckBox,QTabBar,QHBoxLayout)
from PySide6.QtCore import Qt
from controls import brand,Action
from accounts import ENABLED,AccountTask,URL

def init(lib):
    lib.execute("CREATE TABLE IF NOT EXISTS profiles(name TEXT COLLATE FOLD PRIMARY KEY, salt BLOB, digest BLOB)")
    lib.execute("CREATE TABLE IF NOT EXISTS remembered(id INTEGER PRIMARY KEY, payload BLOB)")

def remember(lib,session):
    if not session:
        lib.execute("DELETE FROM remembered")
        return
    record = {"name":session["local"]} if "local" in session else {"refresh":session["refresh_token"],"url":URL}
    encrypted = win32crypt.CryptProtectData(json.dumps(record).encode(),"Orbit",None,None,None,1)
    lib.execute("INSERT OR REPLACE INTO remembered VALUES(1,?)",encrypted)

def read(lib):
    row = lib.db.execute("SELECT payload FROM remembered").fetchone()
    if row:
        try:
            data = json.loads(win32crypt.CryptUnprotectData(row[0],None,None,None,1)[1])
            if "name" in data and lib.db.execute("SELECT 1 FROM profiles WHERE name=?",(data["name"],)).fetchone():
                return {"local":data["name"]}
            if ENABLED and data.get("url")==URL:
                return data
        except Exception:
            return None

def identify(lib,name,password,register):
    if not 2<=len(name)<=24 or len(password)<8:
        raise ValueError("Usa un nombre de 2 a 24 caracteres y al menos 8 para la contraseña.")
    row = lib.db.execute("SELECT * FROM profiles WHERE name=?",(name,)).fetchone()
    salt = row["salt"] if row else secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(),salt=salt,n=2**15,r=8,p=3,maxmem=67108864)
    if register:
        try:
            lib.execute("INSERT INTO profiles VALUES(?,?,?)",name,salt,digest)
        except sqlite3.IntegrityError:
            raise ValueError("Ese nombre ya existe en este equipo.") from None
    elif not row or not secrets.compare_digest(row["digest"],digest):
        raise ValueError("Usuario o contraseña incorrectos.")
    return {"local":row["name"] if row else name}

from PySide6.QtWidgets import QWidget,QGraphicsOpacityEffect
from PySide6.QtCore import QPropertyAnimation,QEasingCurve,QRectF
from PySide6.QtGui import QPainter,QColor,QLinearGradient,QFont,QPen

class Identity(QWidget):
    """Panel de marca reservado a la pantalla de acceso."""
    def __init__(self,w):
        super().__init__()
        self.setFixedWidth(292)
        self.logo = w.windowIcon().pixmap(256,256)
        self.tint = QColor(w.color)

    def paintEvent(self,event):
        with QPainter(self) as p:
            p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
            h = self.height()
            gradient = QLinearGradient(0,0,292,h)
            gradient.setColorAt(0,QColor("#1b1e2c"))
            gradient.setColorAt(1,QColor("#0f1018"))
            p.fillRect(self.rect(),gradient)
            p.translate(146,h*.45)
            # Contornos derivados de los ángulos del símbolo.
            from PySide6.QtGui import QPolygonF
            from PySide6.QtCore import QPointF
            for radius in (108,143,178,213):
                color = QColor(self.tint)
                color.setAlpha(52 if radius==108 else 28)
                p.setPen(QPen(color,1))
                p.drawPolygon(QPolygonF([QPointF(x*radius,y*radius) for x,y in
                    [(0,-1),(.866,-.5),(.866,.5),(0,1),(-.866,.5),(-.866,-.5)]]))
            p.drawPixmap(QRectF(-58,-67,116,116),self.logo,QRectF(self.logo.rect()))
            p.setPen(QColor("#f4f5ff"))
            f = QFont("Inter")
            f.setPixelSize(21)
            f.setWeight(QFont.Bold)
            f.setLetterSpacing(QFont.AbsoluteSpacing,4)
            p.setFont(f)
            p.drawText(QRectF(-96,48,196,28),Qt.AlignCenter,"ORBIT")
            p.resetTransform()
            f.setPixelSize(13)
            f.setWeight(QFont.Normal)
            f.setLetterSpacing(QFont.AbsoluteSpacing,0)
            p.setFont(f)
            p.setPen(QColor("#b8bed1"))
            p.drawText(QRectF(24,h-85,244,62),Qt.AlignCenter|Qt.TextWordWrap,
                       "Los perfiles locales comparten la biblioteca de este equipo.")

class SignIn(QDialog):
    def __init__(self,w,startup=False):
        super().__init__(None if startup else w)
        if startup:
            self.setWindowFlags(Qt.Window|Qt.WindowCloseButtonHint|Qt.WindowMinimizeButtonHint)
            self.setWindowIcon(w.windowIcon())
            self.setStyleSheet(w.styleSheet())
        self.w = w
        self.setWindowTitle("Orbit • Acceso")
        self.setFixedWidth(756)
        self.setMinimumHeight(590)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        outer.addWidget(Identity(w))
        box = QVBoxLayout()
        outer.addLayout(box,1)
        box.setContentsMargins(38,24,38,24)
        box.setSpacing(10)
        self.heading = QLabel("Bienvenido a Orbit")
        self.heading.setObjectName("title")
        box.addStretch()
        box.addWidget(self.heading)
        self.tabs = QTabBar()
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(True)
        self.tabs.addTab("Iniciar sesión")
        self.tabs.addTab("Registrarse")
        self.tabs.setCursor(Qt.PointingHandCursor)
        box.addWidget(self.tabs)
        self.fields = QWidget()
        form = QVBoxLayout(self.fields)
        form.setContentsMargins(0,6,0,0)
        form.setSpacing(7)
        self.name,self.password,self.confirm = QLineEdit(),QLineEdit(),QLineEdit()
        self.name.setMaxLength(24)
        self.name.setPlaceholderText("Nombre de usuario")
        self.password.setPlaceholderText("Tu contraseña")
        self.confirm.setPlaceholderText("Repite la contraseña")
        for field,caption in [(self.name,"Usuario local"),(self.password,"Contraseña"),(self.confirm,"Confirmar contraseña")]:
            title = QLabel(caption)
            title.setStyleSheet("font-size:13px;font-weight:600;color:#c8ccda")
            title.setFixedHeight(18)
            field.setFixedHeight(44)
            title.setBuddy(field)
            if field is self.confirm:
                self.confirm_label = title
            if field is not self.name:
                field.setEchoMode(QLineEdit.Password)
            field.setAccessibleName(caption)
            field.textEdited.connect(self.clear_error)
            form.addWidget(title)
            form.addWidget(field)
        box.addWidget(self.fields)
        self.keep = QCheckBox("Recordar sesión en este equipo")
        self.keep.setChecked(True)
        form.addSpacing(8)
        form.addWidget(self.keep)
        self.status = QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        self.status.setFixedHeight(34)
        self.tabs.setFixedHeight(48)
        self.heading.setFixedHeight(42)
        form.setSpacing(8)
        box.addStretch()
        box.addWidget(self.status)
        self.submit = Action(w,"Iniciar sesión","profile",self.login,"primary")
        self.submit.setFixedHeight(46)
        box.addWidget(self.submit)
        if ENABLED:
            online = QPushButton("Correo, Google o GitHub")
            online.setAutoDefault(False)
            online.clicked.connect(self.online)
            box.addWidget(online)
        guest = QPushButton("Continuar como invitado")
        guest.setAutoDefault(False)
        guest.setCursor(Qt.PointingHandCursor)
        guest.setStyleSheet("QPushButton{background:transparent;border:0;color:#c8cede} QPushButton:hover{background:#242735;color:white}")
        guest.clicked.connect(lambda:self.finish(None))
        box.addWidget(guest)
        box.addStretch()
        self.transition = QGraphicsOpacityEffect(self.fields)
        self.fields.setGraphicsEffect(self.transition)
        self.motion = QPropertyAnimation(self.transition,b"opacity",self)
        self.motion.setDuration(175)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.setStartValue(.35)
        self.motion.setEndValue(1.)
        self.motion.finished.connect(lambda:self.transition.setEnabled(False))
        self.tabs.currentChanged.connect(self.mode)
        self.name.returnPressed.connect(self.password.setFocus)
        self.password.returnPressed.connect(lambda:self.confirm.setFocus() if self.tabs.currentIndex() else self.login())
        self.confirm.returnPressed.connect(self.login)
        box.setSpacing(11)
        self.mode(0)
        self.name.setFocus()
        self.task = AccountTask(self)
        self.task.result.connect(self.restored)
        self.task.finished.connect(self.completed)
        self.pending = None
        data = read(w.lib) if startup else None
        self.resume = QPushButton()
        self.resume.setAutoDefault(False)
        self.resume.hide()
        box.insertWidget(1,self.resume)
        self.resume.setCursor(Qt.PointingHandCursor)
        self.resume.clicked.connect(lambda:self.finish(self.pending))
        if data and "local" in data:
            self.pending = data
            self.completed()
        if data and "refresh" in data:
            self.status.setText("Restaurando sesión…")
            self.task.args = "refresh",data["refresh"],None
            self.task.start()

    def restored(self,action,value):
        if action=="error":
            self.status.setText("No se pudo restaurar la sesión. Vuelve a entrar o elige invitado.")
        else:
            self.pending = value

    def completed(self):
        if self.pending:
            identity = self.pending.get("local") or self.pending["user"].get("email") or "Orbit"
            self.resume.setText("Continuar como "+self.fontMetrics().elidedText(identity,Qt.ElideRight,210))
            self.resume.show()
            self.status.setText("Puedes continuar con tu sesión guardada o elegir otro perfil.")

    def clear_error(self):
        self.status.clear()
        self.status.setStyleSheet("")
        for field in (self.name,self.password,self.confirm):
            field.setStyleSheet("")

    def mode(self,index):
        self.clear_error()
        self.confirm.clear()
        self.password.clear()
        self.confirm_label.setVisible(bool(index))
        self.confirm.setVisible(bool(index))
        self.password.setPlaceholderText("Mínimo 8 caracteres" if index else "Tu contraseña")
        self.heading.setText("Crea tu perfil local" if index else "Bienvenido a Orbit")
        self.submit.setText("Registrarse" if index else "Iniciar sesión")
        self.motion.stop()
        self.transition.setEnabled(True)
        self.motion.start()

    def invalid(self,field,text):
        self.status.setStyleSheet("color:#ffa89f;font-size:13px")
        self.status.setText(text)
        field.setStyleSheet("border:1px solid #eb827d")
        field.setFocus()

    def login(self):
        self.clear_error()
        register = self.tabs.currentIndex()==1
        name,password = self.name.text().strip(),self.password.text()
        if len(name)<2:
            return self.invalid(self.name,"Escribe un usuario de 2 a 24 caracteres.")
        if len(password)<8:
            return self.invalid(self.password,"La contraseña debe tener al menos 8 caracteres.")
        if register and self.confirm.text()!=password:
            return self.invalid(self.confirm,"Las contraseñas no coinciden.")
        try:
            self.finish(identify(self.w.lib,name,password,register))
        except ValueError as exc:
            self.invalid(self.name if register else self.password,str(exc))

    def online(self):
        from preferences import Settings
        old = self.w.session
        self.w.session = None
        panel = Settings(self.w,True)
        panel.change_btn.hide()
        panel.setParent(self,Qt.Dialog)
        panel.exec()
        if self.w.session:
            self.finish(self.w.session)
        else:
            self.w.session = old

    def finish(self,value):
        self.pending = None
        self.password.clear()
        self.confirm.clear()
        self.w.session = value
        remember(self.w.lib,value if self.keep.isChecked() else None)
        self.w.update_profile()
        self.accept()

    def reject(self):
        self.pending = None
        super().reject()
