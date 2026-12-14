"""Controles compartidos con iconos vectoriales nativos y estados animados."""
from PySide6.QtCore import Qt,QRectF,QVariantAnimation,QEasingCurve,QSize
from PySide6.QtGui import QColor,QPainter,QPen,QFont,QPixmap,QIcon
from PySide6.QtWidgets import QPushButton,QWidget,QHBoxLayout,QLabel

GLYPHS = {"folder":0xe8b7,"scan":0xe721,"settings":0xe713,"profile":0xe77b,
    "play":0xe768,"star":0xe734,"saved":0xe735,"edit":0xe70f,"add":0xe710,
    "trash":0xe74d,"games":0xe80a,"recent":0xe823,"more":0xe712,"back":0xe72b}

def symbol(p,name,r,color,size=17):
    f = QFont("Segoe MDL2 Assets")
    f.setPixelSize(size)
    p.setFont(f)
    p.setPen(color)
    p.drawText(r,Qt.AlignCenter,chr(GLYPHS[name]))

def icon(name):
    pm = QPixmap(40,40)
    pm.fill(Qt.transparent)
    with QPainter(pm) as p:
        symbol(p,name,pm.rect(),QColor("#d3d7e3"),32)
    pm.setDevicePixelRatio(2)
    return QIcon(pm)

def brand(source):
    widget = QWidget()
    widget.setStyleSheet("background:transparent")
    line = QHBoxLayout(widget)
    line.setContentsMargins(6,0,0,0)
    line.setSpacing(11)
    logo = QLabel()
    logo.setPixmap(source.pixmap(36,36))
    word = QLabel("ORBIT")
    word.setObjectName("brand")
    for item in (logo,word):
        item.setFixedHeight(40)
        item.setAlignment(Qt.AlignVCenter|Qt.AlignLeft)
        line.addWidget(item)
    line.addStretch()
    return widget

class Action(QPushButton):
    def __init__(self,w,text,symbol_name,callback,kind="secondary"):
        super().__init__(text)
        self.owner,self.symbol_name,self.kind = w,symbol_name,kind
        self.setAutoDefault(False)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda:callback())
        self.setFixedHeight(50 if kind=="play" else 41)
        self.pressed.connect(lambda:self.animate(.35))
        self.released.connect(lambda:self.animate(1. if self.underMouse() else 0.))
        self.progress = 0.
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(155)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.valueChanged.connect(self.frame)

    def sizeHint(self):
        return QSize(max(48,self.fontMetrics().horizontalAdvance(self.text())+56),self.height())

    def frame(self,t):
        self.progress = t
        self.update()

    def animate(self,end):
        self.motion.stop()
        self.motion.setStartValue(self.progress)
        self.motion.setEndValue(end)
        self.motion.start()

    def enterEvent(self,e):
        self.animate(1.)
        super().enterEvent(e)

    def leaveEvent(self,e):
        self.animate(0.)
        super().leaveEvent(e)

    def paintEvent(self,e):
        primary = self.kind in ("play","primary")
        ghost = self.kind in ("nav","quiet")
        accent = QColor(self.owner.color)
        t = self.progress
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            if not self.isEnabled():
                p.setOpacity(.42)
            rect = QRectF(self.rect()).adjusted(1,1,-1,-1)
            if self.isDown():
                rect.adjust(1,2,-1,0)
            fill = accent.lighter(100+int(9*t)) if primary else QColor(180,191,224,int((0 if ghost else 12)+24*t))
            p.setBrush(fill)
            border = accent if self.hasFocus() else QColor(205,214,245,int((0 if ghost or primary else 35)+38*t))
            p.setPen(QPen(border,1))
            p.drawRoundedRect(rect,10,10)
            ink = QColor("#e3e6f0") if not primary else QColor("#10121a" if accent.lightnessF()>.6 or accent.greenF()>.65 else "#ffffff")
            f = self.font()
            f.setPixelSize(16 if self.kind=="play" else 14)
            f.setWeight(QFont.DemiBold if primary else QFont.Medium)
            p.setFont(f)
            txt = p.fontMetrics().elidedText(self.text(),Qt.ElideRight,max(0,self.width()-45))
            width = p.fontMetrics().horizontalAdvance(txt)
            x = 12 if self.kind=="nav" else (self.width()-width-(28 if txt else 20))/2
            symbol(p,self.symbol_name,QRectF(x,rect.y(),20,rect.height()),ink)
            p.setFont(f)
            p.drawText(QRectF(x+28,rect.y(),width+3,rect.height()),Qt.AlignVCenter|Qt.AlignLeft,txt)
