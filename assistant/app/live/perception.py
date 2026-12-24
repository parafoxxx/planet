"""Independent UI Automation and pixel samplers. All session state is volatile."""
import ctypes
import io
import time
from ctypes import wintypes as wt
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from threading import Thread, Event, Lock

from ..actions import control
from .safety_probe import Halt

win = ctypes.windll.user32
win.WindowFromPoint.argtypes = [wt.POINT]
win.WindowFromPoint.restype = wt.HWND
win.GetAncestor.argtypes = [wt.HWND,wt.UINT]
win.GetAncestor.restype = wt.HWND
win.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
win.SetCursorPos.argtypes = [ctypes.c_int,ctypes.c_int]


def foreground():
    w = win.GetForegroundWindow()
    return w if w and control.usable(w) else None


def bounds(hwnd):
    rect=wt.RECT()
    if not win.GetWindowRect(hwnd,ctypes.byref(rect)):
        raise Halt("The target window closed.")
    x=max(rect.left,win.GetSystemMetrics(76))
    y=max(rect.top,win.GetSystemMetrics(77))
    r=min(rect.right,win.GetSystemMetrics(76)+win.GetSystemMetrics(78))
    b=min(rect.bottom,win.GetSystemMetrics(77)+win.GetSystemMetrics(79))
    if r<=x or b<=y:
        raise Halt("The window is off screen.")
    return (x,y,r,b)


@dataclass(frozen=True)
class Node:
    name: str
    role: str
    rect: tuple
    identity: str = ""
    focused: bool = False
    protected: bool = False
    value: str = field(default="", compare=False)  # what a text box holds; changes while typing

    @property
    def center(self):
        x,y,r,b=self.rect
        return (x+r)//2,(y+b)//2

    def contains(self,x,y):
        l,t,r,b=self.rect
        return l<=x<r and t<=y<b


@dataclass(frozen=True)
class Snapshot:
    hwnd: int
    rect: tuple
    nodes: tuple
    tick: float
    clock: str
    elapsed: float
    def resolve(self, label):
        label = label.strip().casefold()
        number=label.removeprefix("number ").removeprefix("#")
        if number.isdecimal():
            if 1<=int(number)<=len(self.nodes):
                return self.nodes[int(number)-1]
            raise Halt("That number is no longer visible.")
        if not label:
            raise Halt("Name a visible control.")
        valid=[n for n in self.nodes if n.name and not n.protected]
        hits=[n for n in valid if n.name.casefold()==label]
        if not hits:
            hits=[n for n in valid if label in n.name.casefold()]
        if len(hits)!=1:
            raise Halt("Several matches. Use “show numbers”." if hits else "Control not found. Try “show numbers”.")
        return hits[0]

    def at(self,x,y):
        return min((n for n in self.nodes if n.contains(x,y)),
                   key=lambda n:(n.rect[2]-n.rect[0])*(n.rect[3]-n.rect[1]), default=None)

    def focus(self):
        return next((n for n in self.nodes if n.focused),None)


class Accessibility:
    def __init__(self):
        self.types,self.client=control._uia()
        self.cache=self.client.CreateCacheRequest()
        for prop in ("Name","LocalizedControlType","BoundingRectangle","IsPassword","HasKeyboardFocus",
                     "IsOffscreen","IsEnabled","AutomationId","ValueValue"):
            self.cache.AddProperty(getattr(self.types,"UIA_"+prop+"PropertyId"))
        self.filter=self.client.CreatePropertyCondition(self.types.UIA_IsControlElementPropertyId,True)

    def read(self,hwnd):
        root=self.client.ElementFromHandle(hwnd)
        values=root.FindAllBuildCache(self.types.TreeScope_Descendants,self.filter,self.cache)
        rows=[]
        for idx in range(min(values.Length,1500)):
            try:
                row=self.row(values.GetElement(idx))
            except Exception:  # one stale element (a page still changing) must not blank the whole window
                continue
            if row:
                rows.append(row)
        return tuple(rows)

    def text(self,item):
        try:
            pattern=item.GetCurrentPattern(self.types.UIA_TextPatternId)
            if not pattern:
                return ""
            text=pattern.QueryInterface(self.types.IUIAutomationTextPattern).DocumentRange.GetText(400)
            return " ".join(str(text or "").split())[:300]
        except Exception:
            return ""

    def row(self,item):
        if item.CachedIsOffscreen or not item.CachedIsEnabled:
            return None
        b=item.CachedBoundingRectangle
        if b.right<=b.left or b.bottom<=b.top:
            return None
        private=bool(item.CachedIsPassword)
        name="" if private else (item.CachedName or "").strip()[:120]
        role=item.CachedLocalizedControlType or "control"
        if not (name or item.CachedHasKeyboardFocus or private):
            return None
        value=""
        if not private:
            try:
                value=str(item.GetCachedPropertyValue(self.types.UIA_ValueValuePropertyId) or "").strip()[:120]
            except Exception:
                value=""
            if not value and item.CachedHasKeyboardFocus:
                value=self.text(item)  # rich editors (Gmail, chat boxes) expose their text this way
        return Node(name,role,(b.left,b.top,b.right,b.bottom),item.CachedAutomationId or "",
                    bool(item.CachedHasKeyboardFocus),private,value)


class Perception:
    def __init__(self):
        self.started=time.monotonic()
        self.end=Event()
        self.lock=Lock()
        self.snapshots=deque(maxlen=10)
        self.frames=deque(maxlen=10)
        self.audio=deque(maxlen=10)
        self.ambient=deque(maxlen=10)
        self.error=""
        self.pixel_error=""
        self.camera=None
        self.faces=None

    def start(self):
        for work in (self.structure,self.visual):
            Thread(target=work,daemon=True).start()

    def close(self):
        self.end.set()
        if self.camera:
            self.camera.set()
        with self.lock:
            for queue in (self.snapshots,self.frames,self.audio,self.ambient):
                queue.clear()

    def latest(self, hwnd=None, since=0):
        with self.lock:
            if self.snapshots:
                shot=self.snapshots[-1]
                if (not hwnd or shot.hwnd==hwnd) and shot.tick>=since and time.monotonic()-shot.tick<1:
                    return shot

    def frame(self, hwnd, rect):
        with self.lock:
            if self.frames:
                w,box,when,jpg=self.frames[-1]
                if (w,box)==(hwnd,rect) and time.monotonic()-when<1:
                    return jpg

    def structure(self):
        backend=None
        try:
            backend=Accessibility()
        except Exception:
            self.error="UI Automation unavailable"
        try:
            while not self.end.is_set():
                before=time.monotonic()
                try:
                    w=foreground()
                    if w:
                        try:
                            box=bounds(w)
                            nodes=backend.read(w) if backend else ()
                            if backend:
                                self.error=""
                        except Exception:
                            nodes=()
                            self.error="Accessibility read failed"
                            try:
                                box=bounds(w)
                            except Halt:
                                self.end.wait(.1)
                                continue
                        if foreground()==w:
                            snap=Snapshot(w,box,nodes,before,datetime.now().isoformat(timespec="milliseconds"),
                                          before-self.started)
                            with self.lock:
                                if not self.end.is_set():
                                    self.snapshots.append(snap)

                except Exception:  # never let one bad read stop the sampler for the session
                    self.error="Accessibility read failed"
                self.end.wait(max(.012,.08-(time.monotonic()-before)))
        finally:
            if backend:
                import comtypes
                comtypes.CoUninitialize()

    def visual(self):
        from PIL import Image,ImageChops
        import mss
        previous=jpeg=None
        try:
            with mss.mss() as grabber:
                while not self.end.wait(.17):
                    shot=self.latest()
                    if not shot or foreground()!=shot.hwnd or any(n.protected for n in shot.nodes):
                        continue
                    l,t,r,b=shot.rect
                    if (r-l)*(b-t)>18_000_000:
                        self.pixel_error="Reduce window size"
                        continue
                    try:
                        raw=grabber.grab(shot.rect)
                        img=Image.frombytes("RGB",raw.size,raw.bgra,"raw","BGRX")
                        thumb=img.resize((96,54)).convert("L")
                        if (previous is None or previous[:2]!=(shot.hwnd,shot.rect)
                                or ImageChops.difference(previous[2],thumb).getextrema()[1]>9):
                            img.thumbnail((1024,768))
                            buf=io.BytesIO()
                            img.save(buf,format="JPEG",quality=79)
                            jpeg=buf.getvalue()
                            previous=shot.hwnd,shot.rect,thumb
                        if foreground()==shot.hwnd:
                            with self.lock:
                                if not self.end.is_set():
                                    self.frames.append((shot.hwnd,shot.rect,time.monotonic(),jpeg))
                        self.pixel_error=""
                        del raw,img
                    except Exception:
                        self.pixel_error="Screen capture unavailable"
        except Exception:
            self.pixel_error="Screen capture unavailable"

    def camera_mode(self,on):
        if self.camera:
            self.camera.set()
        self.faces=None
        self.camera=Event() if on else None
        if on:
            Thread(target=self.count_faces,args=(self.camera,),daemon=True).start()

    def count_faces(self,stop):
        cap=None
        try:
            import cv2
            detector=cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_frontalface_default.xml")
            cap=cv2.VideoCapture(0)
            while not stop.wait(.19) and not self.end.is_set():
                ok,frame=cap.read()
                if not ok:
                    raise RuntimeError
                gray=cv2.cvtColor(cv2.resize(frame,(320,240)),cv2.COLOR_BGR2GRAY)
                count=len(detector.detectMultiScale(gray,1.16,5))
                if not stop.is_set():
                    self.faces=count
        except Exception:
            if not stop.is_set():
                self.faces="unavailable"
        finally:
            if cap is not None:
                cap.release()

