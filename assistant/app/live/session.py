"""Session-scoped controller. No legacy request, network fallback or history writes."""
import time
from threading import Thread

from PySide6.QtCore import Qt, Signal, QTimer, QPoint
from PySide6.QtWidgets import (QApplication, QWidget, QHBoxLayout, QVBoxLayout, QLabel,
                               QPushButton, QLineEdit)
from PySide6.QtGui import QIcon

from .. import config
from ..audio import Microphone, Recorder
from ..wake import Wake
from . import perception as desktop
from .executor import Run
from .intent_router import commands, intent_router, local_goal
from .models import Speech, VISION
from .ocr import Reader
from .overlay import Overlay, exclude
from .safety_probe import Halt


def desktop_title(hwnd):
    if not hwnd:
        return ""
    from .goal import window_title
    try:
        return window_title(hwnd)[:120]
    except Exception:
        return ""


def write_log(entry):
    """One line per Live run in live.jsonl beside Planet's history: what was said, the route, each
    step (with the control names clicked and text typed), the result and timings. No screenshots
    or OCR text. Kept to 2 MB."""
    import json
    path=config.LOG.parent/"live.jsonl"
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists() and path.stat().st_size>2_000_000:
            path.replace(path.with_suffix(".old.jsonl"))
        with path.open("a",encoding="utf-8") as file:
            file.write(json.dumps(entry,ensure_ascii=False)+"\n")
    except OSError:
        pass


class Listener(Wake):
    def command(self):
        return super().command()+["-Live"]


class Live(QWidget):
    message=Signal(object,str,object)
    finished=Signal()

    def __init__(self,host):
        super().__init__(None,Qt.Tool|Qt.FramelessWindowHint|Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Planet Live")
        self.host=host
        self.closed=False
        self.run=self.listener=self.mic=self.rec=None
        self.reviewing=None
        self.memory=[]  # recent goals and how they ended, for short follow-ups
        self.numbered_snapshot=None
        self.target=desktop.foreground() or desktop.control.current_window()
        self.sensor=desktop.Perception()
        self.speech=Speech()
        self.reader=Reader()
        self.overlay=Overlay()
        self.setStyleSheet("""
            QWidget {font:13px 'Segoe UI'; color:#eef0ff;}
            QWidget#shell {background:qlineargradient(x1:0, y1:0, x2:1, y2:0.8,
                stop:0 rgba(57,49,99,211),stop:0.52 rgba(20,22,48,221),stop:1 rgba(10,34,63,207));
                border:1px solid rgba(204,222,255,145); border-radius:22px;}
            QLabel {background:transparent;}
            QLineEdit {background:rgba(8,11,33,135); border:1px solid rgba(200,213,255,63); border-radius:11px;
                       padding:9px 12px; selection-background-color:#6958c4; font-size:15px;}
            QLineEdit:focus {border-color:#8ddfff;}
            QPushButton {border:1px solid rgba(186,214,255,61); border-radius:10px; background:rgba(167,177,248,27);
                         padding:6px 10px; font-weight:500;}
            QPushButton:hover {background:#3f497c;}
            QPushButton:checked, QPushButton#go {background:#aeeaff; color:#111733;}
            QPushButton#stop {background:#4b2841; color:#ffc0cf;}
        """)
        layer=QVBoxLayout(self)
        layer.setContentsMargins(0,0,0,0)
        shell=QWidget()
        shell.setObjectName("shell")
        layer.addWidget(shell)
        form=QVBoxLayout(shell)
        form.setContentsMargins(15,12,15,14)
        form.setSpacing(9)
        top=QHBoxLayout()
        top.setSpacing(6)
        icon=QLabel()
        icon.setPixmap(host.icon.pixmap(32,32))
        top.addWidget(icon)
        title=QLabel("Planet  /  LIVE")
        title.setStyleSheet("font-size:16px; font-weight:600; color:#cceeff")
        top.addWidget(title)
        top.addStretch()
        def button(row,name,func,check=False):
            b=QPushButton(name)
            b.setCursor(Qt.PointingHandCursor)
            b.setCheckable(check)
            b.clicked.connect(func)
            row.addWidget(b)
            return b
        self.speed=button(top,"Fast",self.speed_changed,True)
        self.handsfree=button(top,"Hey Planet",self.wake_mode,True)
        self.handsfree.setToolTip("Keep the microphone on for local wake and stop commands")
        button(top,"Stop",self.stop).setObjectName("stop")
        button(top,"End live",self.end)
        form.addLayout(top)
        mid=QHBoxLayout()
        self.entry=QLineEdit()
        self.entry.setMaxLength(24000)
        self.entry.setPlaceholderText("Open the first email and reply thanks  ·  Highlight Save  ·  Left, down")
        self.entry.returnPressed.connect(self.submit)
        mid.addWidget(self.entry)
        button(mid,"Run",self.submit).setObjectName("go")
        form.addLayout(mid)
        self.notice=QLabel()
        self.notice.setTextFormat(Qt.PlainText)
        self.notice.setWordWrap(True)
        form.addWidget(self.notice)
        self.info("Ctrl + Win to speak    ·    Esc to stop    ·    Screen goals ask before sharing")
        self.setFixedWidth(min(596,host.screen().availableGeometry().width()-12))
        self.adjustSize()
        area=host.screen().availableGeometry()
        self.move(area.center().x()-self.width()//2,area.top()+16)
        self.message.connect(self.receive,Qt.QueuedConnection)
        self.tick=QTimer(self)
        self.tick.timeout.connect(self.refresh)
        self.tick.start(25)
        self.last_frame=0
        self.approval_key=False  # Enter is held only while an approval is on screen
        self.sensor.start()
        self.show()
        exclude(self)

    def mousePressEvent(self,event):
        self.offset=event.globalPosition().toPoint()-self.pos()

    def mouseMoveEvent(self,event):
        if event.buttons() & Qt.LeftButton and hasattr(self,"offset"):
            self.move(event.globalPosition().toPoint()-self.offset)

    def info(self,line,warning=False):
        self.notice.setText(line)
        color="#ffcb82" if warning else "#c6ceff"
        self.notice.setStyleSheet("color:"+color+";font-weight:500;")
        self.adjustSize()

    def speed_changed(self):
        if self.run:
            self.run.fast=self.speed.isChecked()
        if not self.run or not self.run.waiting:
            self.info("Fast · 200 ms minimum step" if self.speed.isChecked() else "Default · 470 ms minimum step")

    def wake_mode(self,on):
        if self.run and self.run.waiting:
            self.handsfree.setChecked(not on)
            return
        if on:
            try:
                self.mic=Microphone(seconds=3)
                self.listener=Listener()
                self.listener.detected.connect(self.heard)
                self.listener.failed.connect(self.wake_failed)
                self.listener.start()
                self.info("Mic on · Say “Hey Planet” before a command. Say “stop” to interrupt.")
            except Exception:
                self.wake_failed()
        else:
            self.close_listener()
            self.info("Hands-free off · Hold Ctrl + Win to speak")

    def wake_failed(self):
        if not self.closed:
            self.close_listener()
            self.info("Hands-free unavailable · Try holding Ctrl + Win.",True)

    def close_listener(self):
        if self.rec and self.rec.microphone:
            self.discard()
        self.handsfree.setChecked(False)
        if self.listener:
            self.listener.stop()
            self.listener=None
        if self.mic:
            self.mic.close()
            self.mic=None

    def heard(self,at,kind,text,ms):
        if self.closed or not self.listener:
            return
        if text=="stop":
            self.stop()
        elif not self.rec and kind=="said":
            self.record(at-max(1.5,ms/1000+.75))

    def record(self,since=None):
        if self.rec:
            if since is None:
                self.finish_audio()
            return
        self.stop()
        try:
            self.auto=since is not None
            self.rec=Recorder(self.mic,since) if self.auto else Recorder()
            self.rec.start()
            self.rec_start=time.monotonic()
            self.last_voice=self.rec_start
            self.info("Listening locally…   ·   Esc to discard")
        except Exception:
            self.rec=None
            self.info("Microphone unavailable.",True)

    def discard(self):
        if self.rec:
            try:
                self.rec.stop()
            except Exception:
                pass
            self.rec=None

    def finish_audio(self):
        recorder,self.rec=self.rec,None
        try:
            audio=recorder.stop()
        except Exception:
            audio=None
        if not audio:
            self.info("No speech detected.")
            return
        self.sensor.audio.append(audio)
        self.launch(audio,True,self.auto)

    def refresh(self):
        if desktop.win.GetAsyncKeyState(0x1b)&0x8000 and (self.run or self.rec or self.overlay.marks or self.overlay.numbered):
            self.stop()
        now=time.monotonic()
        if self.rec:
            if self.rec.level>.22:
                self.last_voice=now
            if ((not self.auto and not self.host.held()) or now-self.rec_start>=20
                    or self.auto and now-self.last_voice>1.25):
                self.finish_audio()
        if now-self.last_frame<.10:
            return
        self.last_frame=now
        w=desktop.foreground()
        if w and w!=self.target:
            self.overlay.marks.clear()
            self.overlay.numbered=False
            self.numbered_snapshot=None
            self.target=w
        shot=self.sensor.latest(self.target)
        count=len(shot.nodes) if shot else 0
        msg=f"{count} controls    ·    "+("Fast" if self.speed.isChecked() else "Default")
        if self.sensor.camera:
            msg+="    ·    Camera "+(str(self.sensor.faces) if self.sensor.faces is not None else "on")
        elif self.sensor.error:
            msg+="    ·    UIA offline"
        elif self.listener:
            msg+="    ·    Mic on"
        self.overlay.update(shot,msg)

    def submit(self):
        line=self.entry.text().strip()
        if not line:
            return
        self.entry.clear()
        if self.rec:
            self.discard()
        self.launch(line)

    def agent(self,text):
        """A request Planet's own actions couldn't do, handed over to the agent loop."""
        self.launch("goal "+text,handoff=True)

    def launch(self,data,audio=False,auto=False,handoff=False):
        if self.run or self.rec:
            self.stop()
        if not audio and data.strip().lower() in ("stop","cancel","pause","wait"):
            self.stop()
            return
        if self.closed:
            return
        if not audio and data.lower() in ("camera on","camera off"):
            self.sensor.camera_mode(data.lower()=="camera on")
            self.info("Camera on · Local face count only" if self.sensor.camera else "Camera off")
            return
        if not audio and data.lower() in ("go faster","go slower","fastest","default"):
            self.speed.setChecked(data.lower() in ("go faster","fastest"))
            self.speed_changed()
            return
        w=desktop.foreground() if handoff else desktop.foreground() or self.target
        if not w and not handoff:
            self.info("Switch to the app you want to control first.",True)
            return
        if w and self.isActiveWindow():
            desktop.win.SetForegroundWindow(w)
        if w and desktop.foreground()!=w:
            if not handoff:
                self.info("Activate the target window and try again.",True)
                return
            w=None  # the agent starts by opening what it needs
        cloud=audio and bool(self.host.key) and config.setting("live_speech","sarvam")!="local"
        self.info(("Transcribing with Sarvam…" if cloud else "Transcribing on this PC…") if audio
                  else "Checking the active window…")
        run=Run(self.sensor,w,lambda name,arg:self.message.emit(run,name,arg))
        self.run=run
        fast=self.speed.isChecked()
        numbers=self.numbered_snapshot
        entry={"at":time.strftime("%Y-%m-%d %H:%M:%S"),"input":"voice" if audio else "typed",
               "speech":("sarvam" if cloud else "local") if audio else "","handoff":handoff,
               "window":desktop_title(w)}
        began=time.monotonic()
        def work():
            line=""
            try:
                line=(self.hear(data) if cloud else self.speech.transcribe(data)) if audio else data
                entry["heard"]=line
                entry["transcribe_ms"]=round((time.monotonic()-began)*1000) if audio else 0
                run.wait()
                if audio:
                    kind,line=intent_router(line,directed=not auto)
                    if kind=="AMBIENT_CHATTER":
                        with self.sensor.lock:
                            if not self.sensor.end.is_set():
                                self.sensor.ambient.append((time.monotonic(),kind))
                        raise Halt("Ignored · No directed command.")
                    if kind=="INTERRUPT_STOP":
                        raise Halt("Stopped.")
                    if line.startswith("{"):
                        raise Halt("Enter structured plans by keyboard.")
                    run.report("status","Heard · "+line[:100])
                goal=line.lower().startswith("goal ")
                local=local_goal(line[5:] if goal else line,fast)
                plan=None
                if not goal and not local:
                    try:
                        plan=commands(line,fast)
                    except Halt:
                        if line.lstrip().startswith("{"):
                            raise
                        goal=True  # not a direct command: treat it as a goal
                entry["route"]="goal" if goal and not local else "local" if local else "direct"
                if goal and not local:
                    result=self.pursue(run,line[5:] if line.lower().startswith("goal ") else line,fast)
                else:
                    plan=local or plan
                    run.numbered=numbers
                    run.execute(plan)
                    result=f"Finished · {len(plan.actions)} steps   /   Esc clears marks"
            except Halt as error:
                result=str(error)
            except Exception as error:
                result="Stopped · "+type(error).__name__+" · Check the command or local model."
            if isinstance(line,str) and line.startswith("{"):
                entry.pop("heard",None)  # a structured plan typed by hand: not logged
            entry.update(result=result,ms=round((time.monotonic()-began)*1000),
                         rounds=getattr(run,"rounds",0),steps=list(getattr(run,"history",[]))[-60:])
            write_log(entry)
            try:
                run.report("done",result)
            except RuntimeError:
                pass
        Thread(target=work,daemon=True).start()

    def hear(self,audio):
        """Sarvam saaras:v4 in codemix mode, the same speech-to-text as Planet's main voice."""
        from .. import sarvam_client
        try:
            return sarvam_client.stt(self.host.key,audio)
        except sarvam_client.Problem as error:
            raise Halt(str(error)) from None

    def pursue(self,run,text,fast):
        if VISION and run.hwnd:
            return run.goal(text,fast)  # a local Ollama vision model was chosen
        if not self.host.key:
            raise Halt("Goals use your Sarvam key. Add it from the tray, or try “show numbers”.")
        result=run.assist(text,self.host.key,self.reader,fast,earlier=tuple(self.memory))
        self.memory=(self.memory+[(text[:200],result[:200])])[-3:]  # follow-ups: “aur Pune mein?”
        return result

    def receive(self,run,event,data):
        if self.closed or self.run is not run:
            return
        if event=="plan":
            self.overlay.steps=data
            self.overlay.index=0
        elif event=="step":
            self.overlay.index=data
        elif event=="status":
            self.info(data)
        elif event=="overlay":
            self.overlay.apply(data)
            self.numbered_snapshot=self.sensor.latest(run.hwnd) if self.overlay.numbered else None
        elif event=="mark":
            self.overlay.marks["target"]=data
        elif event=="confirm":
            if not self.hold_enter(True):
                self.stop()
                self.info("Blocked · Another app is using Enter as a shortcut.",True)
                return
            reason,mark,action=data
            self.reviewing=run
            self.overlay.marks["target"]=mark
            self.info(reason+"    ·    Enter to approve once    ·    Esc to cancel",True)
        elif event=="approved":
            self.hold_enter(False)
            self.reviewing=None
            self.overlay.marks.pop("target",None)
            self.info("Approved once · Watching for changes")
        elif event=="done":
            self.hold_enter(False)
            self.reviewing=None
            self.run=None
            if self.overlay.marks.get("target") and self.overlay.marks["target"].color=="#FFB656":
                self.overlay.marks.pop("target",None)
            self.info(data)

    def hold_enter(self,on):
        """Enter approves only while an approval waits; the rest of the time it reaches apps."""
        if on and not self.approval_key and not self.closed:
            self.approval_key=bool(desktop.win.RegisterHotKey(int(self.host.winId()),3,0x4000,0x0D))
        elif not on and self.approval_key:
            desktop.win.UnregisterHotKey(int(self.host.winId()),3)
            self.approval_key=False
        return self.approval_key

    def approve(self):
        run=self.run
        if run and self.reviewing is run and run.waiting and self.approval_key and not self.closed:
            # Do not let the approval modifiers leak into the requested action.
            def release():
                if self.run is not run or not run.waiting:
                    return
                if desktop.win.GetAsyncKeyState(0x0D)&0x8000:
                    QTimer.singleShot(20,release)
                else:
                    run.approve()
            release()

    def stop(self):
        self.hold_enter(False)
        self.reviewing=None
        self.numbered_snapshot=None
        if self.run:
            self.run.cancel()
            self.run=None
        self.discard()
        self.overlay.marks.clear()
        self.overlay.steps=[]
        self.overlay.numbered=False
        self.info("Stopped · Ready for a new command")

    def end(self):
        if self.closed:
            return
        self.closed=True
        self.tick.stop()
        self.stop()
        self.close_listener()
        self.sensor.close()
        self.reader.close()
        self.overlay.close()
        self.hold_enter(False)
        self.hide()
        self.finished.emit()
        self.deleteLater()

    def closeEvent(self,event):
        self.end()
        event.accept()

