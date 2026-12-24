"""Click-through Windows annotations. One surface per screen, in the screen's own scale."""
import ctypes
import math
import time
from PySide6.QtCore import Qt, QRectF, QPointF, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QFont, QLinearGradient
from PySide6.QtWidgets import QWidget, QApplication
from .schema import Mark

# Exclude our own surfaces from the Windows capture stream where supported.
def exclude(widget):
    ctypes.windll.user32.SetWindowDisplayAffinity(ctypes.c_void_p(int(widget.winId())),0x11)


def text(p,x,y,label,size=13,color="#ffffff",weight=600,limit=260):
    f=QFont("Segoe UI")
    f.setPixelSize(size)
    f.setWeight(QFont.Weight(weight))
    p.setFont(f)
    p.setPen(QColor(color))
    line=p.fontMetrics().elidedText(label.replace("\n"," "),Qt.ElideRight,limit)
    p.drawText(QPointF(x,y),line)


def card(p,x,y,w,h,r=14,fill="#ed121632",border="#576085"):
    p.setBrush(QColor(fill))
    p.setPen(QPen(QColor(border),1))
    p.drawRoundedRect(QRectF(x,y,w,h),r,r)


class Surface(QWidget):
    def __init__(self,screen,state):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint|
                         Qt.WindowTransparentForInput|Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.state=state
        self.monitor=screen
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        screen.geometryChanged.connect(self.setGeometry)
        self.show()
        exclude(self)

    def local(self,x,y):
        box=self.monitor.geometry()
        d=self.monitor.devicePixelRatio()
        return (x-box.x())/d,(y-box.y())/d

    def marker(self,p,m):
        x,y=self.local(m.x,m.y)
        d=self.monitor.devicePixelRatio()
        w,h=m.w/d,m.h/d
        color=QColor(m.color)
        p.setPen(QPen(color,2.5))
        p.setBrush(Qt.NoBrush)
        if m.type=="bbox":
            p.drawRoundedRect(QRectF(x-3,y-3,w+6,h+6),8,8)
        elif m.type=="arrow":
            a=math.atan2(h,w)
            p.drawLine(QPointF(x,y),QPointF(x+w,y+h))
            for sign in (-1,1):
                p.drawLine(QPointF(x+w,y+h),QPointF(x+w-17*math.cos(a+sign*.5),y+h-17*math.sin(a+sign*.5)))
        caption=m.label or m.text
        if m.type=="checklist_item":
            caption=("✓  " if m.checked else "○  ")+caption
        if m.type=="counter":
            caption+=f"   {time.monotonic()-self.state.started:.1f} s"
        if caption:
            width=min(254,24+len(caption)*9)
            y=y-35 if y>=36 else y+4
            card(p,x,y,width,28,9,border=m.color)
            text(p,x+9,y+19,caption,13,m.color,600,width-14)

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        state=self.state
        for mark in state.marks.values():
            self.marker(p,mark)
        shot=state.shot
        if shot and state.numbered:
            seen=set()
            for i,n in enumerate(shot.nodes[:100],1):
                if n.protected:
                    continue
                x,y=self.local(*n.rect[:2])
                key=int(x//22),int(y//21)
                if key in seen:
                    continue
                seen.add(key)
                card(p,x,y,34,22,7,"#302389","#c8bfff")
                text(p,x+6,y+16,str(i),12)
        if self.monitor==state.hud_screen:
            rows=state.steps
            start=max(0,min(len(rows)-4,state.index-1))
            subset=rows[start:start+4]
            x=self.width()-318
            y=max(16,self.height()-155-34*len(subset))
            card(p,x,y,292,81+34*len(subset),19,border="#6f739c")
            text(p,x+18,y+27,"PLANET    /    LIVE",12,"#9aeaff",700)
            secs=int(time.monotonic()-state.started)
            text(p,x+212,y+27,f"{secs//60:02}:{secs%60:02}",13,"#ccceff")
            text(p,x+18,y+55,state.info,13,"#e9eaff")
            for k,label in enumerate(subset,start):
                done=k<state.index
                color="#65e4d4" if done else "#ffffff" if k==state.index else "#a3a8c7"
                text(p,x+18,y+91+(k-start)*34,("✓" if done else "›" if k==state.index else "·")+"    "+label,14,color)
        p.end()


class Overlay:
    def __init__(self):
        self.started=time.monotonic()
        self.marks={}
        self.steps=[]
        self.index=0
        self.numbered=False
        self.shot=None
        self.info="Watching the active window"
        self.hud_screen=QApplication.primaryScreen()
        self.surfaces=[]
        self.rebuild()
        QApplication.instance().screenAdded.connect(self.rebuild)
        QApplication.instance().screenRemoved.connect(self.rebuild)

    def rebuild(self,*_):
        for surface in self.surfaces:
            surface.close()
            surface.deleteLater()
        self.surfaces=[Surface(screen,self) for screen in QApplication.screens()]

    def apply(self,action):
        if action.tool=="overlay_clear":
            if "all" in action.ids:
                self.marks.clear()
                self.numbered=False
            for key in action.ids:
                self.marks.pop(key,None)
                if key=="numbers":
                    self.numbered=False
        else:
            for element in action.elements:
                if element.id=="numbers":
                    self.numbered=True
                else:
                    self.marks[element.id]=element
        while len(self.marks)>48:
            self.marks.pop(next(iter(self.marks)))

    def update(self,shot,info):
        self.shot=shot
        self.info=info
        if shot:
            x,y,r,b=shot.rect
            for s in self.surfaces:
                a,c=s.local((x+r)/2,(y+b)/2)
                if 0<=a<s.width() and 0<=c<s.height():
                    self.hud_screen=s.monitor
        for surface in self.surfaces:
            surface.update()

    def close(self):
        QApplication.instance().screenAdded.disconnect(self.rebuild)
        QApplication.instance().screenRemoved.disconnect(self.rebuild)
        for surface in self.surfaces:
            surface.close()
            surface.deleteLater()
        self.surfaces.clear()
        self.shot=None
        self.marks.clear()

