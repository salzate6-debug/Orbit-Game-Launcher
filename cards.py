"""Tarjetas dibujadas solo en la región visible de la lista."""
from PySide6.QtCore import QTimer, Qt, QRectF, QSize, QEvent, QVariantAnimation, QEasingCurve, QPropertyAnimation
from PySide6.QtGui import QPainter, QPainterPath, QColor, QPen, QFont, QLinearGradient, QPixmap
from PySide6.QtWidgets import QStyledItemDelegate, QListWidget, QDialog, QStyle

def font(px,weight=QFont.DemiBold):
    f = QFont("Inter")
    f.setHintingPreference(QFont.PreferNoHinting)
    f.setStyleStrategy(QFont.PreferAntialias)
    f.setPixelSize(px)
    f.setWeight(weight)
    return f

def art(p,r,g,image,level=0,active=False,busy=False,waiting=False):
    p.save()
    p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
    path = QPainterPath()
    path.addRoundedRect(r,10,10)
    p.setClipPath(path)
    if image and not image.isNull():
        inset = image.width()*.026*level
        p.drawPixmap(r,image,QRectF(image.rect()).adjusted(inset,inset*1.5,-inset,-inset*1.5))
    else:
        grad = QLinearGradient(r.topLeft(),r.bottomRight())
        grad.setColorAt(0,QColor("#34374a"))
        grad.setColorAt(1,QColor("#191b27"))
        p.fillRect(r,grad)
        p.setPen(QColor("#d2d4e3"))
        p.setFont(font(17))
        p.drawText(r.adjusted(12,12,-12,-12),Qt.AlignCenter|Qt.TextWordWrap,g["name"])
    if g["favorite"] or level:
        p.setOpacity(1 if g["favorite"] else level)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(10,11,20,185))
        star = QRectF(r.right()-36,r.top()+8,28,28)
        p.drawRoundedRect(star,8,8)
        p.setFont(QFont("Segoe UI Symbol",13))
        p.setPen(QColor("#ffe297"))
        p.drawText(star,Qt.AlignCenter,"★" if g["favorite"] else "☆")
    if active:
        p.setOpacity(1)
        chip = QRectF(r.center().x()-49,r.bottom()-37,98,27)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(6,27,25,238))
        p.drawRoundedRect(chip,13,13)
        p.setFont(font(12))
        p.setPen(QColor("#86f6c1"))
        p.drawText(chip,Qt.AlignCenter,"Esperando…" if waiting else "●  En juego")
    elif level:
        p.setOpacity(level)
        shade = QLinearGradient(r.bottomLeft(),r.center())
        shade.setColorAt(0,QColor(5,6,14,200))
        shade.setColorAt(1,QColor(5,6,14,0))
        p.fillRect(r,shade)
        pill = QRectF(r.center().x()-47,r.bottom()-47+5*(1-level),94,34)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#f5f5ff"))
        p.drawRoundedRect(pill,17,17)
        p.setFont(font(13))
        p.setPen(QColor("#19182a"))
        p.drawText(pill,Qt.AlignCenter,"Detalles" if busy else "▶   Jugar")
    p.setOpacity(1)
    p.setClipping(False)
    p.setPen(QPen(QColor(192,185,255,int(30+195*level)),1+level))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)
    p.restore()

def preview(game,image):
    pm = QPixmap(360,540)
    pm.fill(Qt.transparent)
    with QPainter(pm) as p:
        p.scale(2,2)
        art(p,QRectF(1,1,178,267),game,image)
    pm.setDevicePixelRatio(2)
    return pm

class Cards(QStyledItemDelegate):
    def sizeHint(self,opt,index):
        return self.parent().gridSize()

    def paint(self,p,opt,index):
        grid = self.parent()
        key = index.data(Qt.UserRole)
        g = grid.owner.by_id.get(key)
        if not g:
            return
        t = grid.levels.get(key,0)
        p.save()
        p.translate(opt.rect.topLeft())
        width = opt.rect.width()-18
        rect = QRectF(9,9-4*t,width,width*1.5)
        run = grid.owner.run
        active = run is not None and run.key==key and run.stopped is None
        art(p,rect,g,grid.owner.thumbnail(g,width*grid.devicePixelRatioF()),t,active,run is not None,active and not run.detected)
        p.setFont(font(14,QFont.Medium))
        p.setPen(QColor("#f4f4fc"))
        name = g["name"]
        fm = p.fontMetrics()
        title = QRectF(9,rect.bottom()+9,width,40)
        if fm.horizontalAdvance(name)>width:
            split = len(fm.elidedText(name,Qt.ElideRight,width))-1
            split = name.rfind(" ",0,split+1) or split
            if split<1:
                split = max(1,len(fm.elidedText(name,Qt.ElideRight,width))-1)
            name = name[:split]+"\n"+fm.elidedText(name[split:].strip(),Qt.ElideRight,width)
        p.drawText(title,Qt.AlignTop|Qt.AlignLeft,name)
        m = int(g["seconds"]//60)
        subtitle = f"{m//60} h {m%60} min" if m>=60 else f"{m} min" if m else "Menos de 1 min" if g["seconds"] else "Sin jugar"
        p.setFont(font(13,QFont.Normal))
        if active:
            subtitle = run.clock
        elif m<1 and g["seconds"]:
            subtitle = f"{int(g['seconds'])} s" if g["seconds"]>=1 else "< 1 s"
        p.setPen(QColor("#86f6c1" if active else "#b2b6c8"))
        p.drawText(title.translated(0,21 if "\n" not in name else 40),Qt.AlignTop,subtitle)
        if opt.state & QStyle.State_HasFocus:
            p.setPen(QColor("#aba1ff"))
            p.drawRoundedRect(rect,10,10)
        p.restore()

class Grid(QListWidget):
    def __init__(self,owner):
        super().__init__()
        self.owner = owner
        self.levels = {}
        self.anim = {}
        self.hot = None
        self.setMouseTracking(True)
        self.setItemDelegate(Cards(self))
        self.entered.connect(lambda i:self.hover(i.data(Qt.UserRole)))
        self.viewportEntered.connect(lambda:self.hover(None))
        self.verticalScrollBar().valueChanged.connect(lambda:self.hover(None))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.reflow()

    def reflow(self):
        w = self.viewport().width()
        cols = max(1,w//(133,162,209)[self.owner.density])
        step = max(120,(w-6)//cols)
        size = QSize(step,int((step-18)*1.5)+88)
        if self.gridSize()!=size:
            self.setGridSize(size)
            QTimer.singleShot(0,self.doItemsLayout)

    def viewportEvent(self,event):
        if event.type()==QEvent.Leave:
            self.hover(None)
        return super().viewportEvent(event)

    def hover(self,key):
        if key==self.hot:
            return
        old,self.hot = self.hot,key
        for k in (old,key):
            if k is None:
                continue
            if k in self.anim:
                prior = self.anim.pop(k)
                prior.stop()
                prior.deleteLater()
            a = QVariantAnimation(self)
            a.setDuration(180)
            a.setEasingCurve(QEasingCurve.OutCubic)
            a.setStartValue(float(self.levels.get(k,0)))
            a.setEndValue(float(k==key))
            a.valueChanged.connect(lambda v,id=k:self.update_card(id,v))
            self.anim[k] = a
            a.start()

    def update_card(self,k,v):
        self.levels[k] = v
        item = self.owner.items.get(k)
        if item is not None:
            self.viewport().update(self.visualItemRect(item))

class Details(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.fade = QPropertyAnimation(self,b"windowOpacity",self)
        self.fade.setDuration(170)
        self.fade.setEasingCurve(QEasingCurve.OutCubic)
        self.closing = False

    def showEvent(self,event):
        super().showEvent(event)
        self.setWindowOpacity(0)
        self.fade.setStartValue(0.)
        self.fade.setEndValue(1.)
        self.fade.start()

    def done(self,result):
        if self.closing:
            return
        self.closing = True
        self.setEnabled(False)
        self.fade.stop()
        self.fade.setStartValue(self.windowOpacity())
        self.fade.setEndValue(0.)
        self.fade.finished.connect(lambda:QDialog.done(self,result))
        self.fade.start()

    def closeEvent(self,event):
        event.ignore()
        self.reject()
