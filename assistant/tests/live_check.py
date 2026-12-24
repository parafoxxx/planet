"""Opt-in native smoke check in a disposable window. No outside desktop input or screen files."""
import sys,time
from types import SimpleNamespace
import mss
from threading import Thread
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication,QPushButton,QWidget,QVBoxLayout
from app.live import perception
from app.live.session import Live
from app.live.executor import Run
from app.live.intent_router import commands
from app import main

app=QApplication([])
app.setQuitOnLastWindowClosed(False)
target=QWidget()
target.setWindowTitle("Planet live integration test")
layout=QVBoxLayout(target)
button=QPushButton("Demo target")
layout.addWidget(button)
target.resize(440,230)
target.move(150,290)
target.show()
target.activateWindow()
button.setFocus()
handle=int(target.winId())
# Pin accessibility to the test widget. Use its own Qt pixels so no other window can be sampled.
perception.foreground=lambda:handle
image=target.grab().toImage()
class Fixture:
    def __enter__(self):
        return self
    def __exit__(self,*args):
        pass
    def grab(self,rect):
        return SimpleNamespace(size=(image.width(),image.height()),bgra=bytes(image.constBits()))
mss.mss=Fixture
main.user.RegisterHotKey=lambda *args:1
main.user.UnregisterHotKey=lambda *args:1
main.Chord.install=lambda self:True
main.config.setting=lambda name,default:False
main.reminders.deliver=lambda *args:None
host=main.Lion()
host.panel.hide()
host.toggle_live()
live=host.live
target.raise_()
target.activateWindow()
result=[]
def check():
    try:
        until=time.monotonic()+7
        while time.monotonic()<until:
            shot=live.sensor.latest(handle)
            if shot and any(n.name=="Demo target" for n in shot.nodes) and live.sensor.frame(handle,shot.rect):
                break
            time.sleep(.1)
        else:
            raise AssertionError((bool(shot),len(shot.nodes) if shot else 0,live.sensor.error,live.sensor.pixel_error))
        events=[]
        run=Run(live.sensor,handle,lambda name,data:events.append(name))
        run.execute(commands("highlight Demo target"))
        assert "mark" in events
        result.append("ok")
    except Exception as e:
        result.append(repr(e))

def done():
    if result:
        count=len(live.sensor.snapshots)
        print(result[0],count,"samples",len(live.sensor.frames),"frame entries")
        live.end()
        assert not live.sensor.snapshots and not live.sensor.frames
        host.quit()
    else:
        QTimer.singleShot(100,done)
QTimer.singleShot(450,lambda:Thread(target=check,daemon=True).start())
QTimer.singleShot(600,done)
app.exec()
sys.exit(0 if result==["ok"] else 1)

