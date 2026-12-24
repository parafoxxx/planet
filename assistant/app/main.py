import ctypes
from ctypes import wintypes
from pathlib import Path
import sys
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon, QPainter, QColor, QPen, QRadialGradient
from PySide6.QtWidgets import (QApplication, QInputDialog, QLineEdit, QMenu,
                               QSystemTrayIcon, QWidget)

from . import config, storage
from .actions import contacts, reminders
from .actions.targets import BROWSER_NAMES
from .request import Request, Reader, elapsed
from .ui import settings
from .audio import Microphone, Recorder
from .wake import SETTLE, Wake
from .hotkey import Chord
from .planner.parser import REPEAT
from .ui.panel import Panel
from .ui.claude import Bridge
from . import claude_hook
from .actions import system

user = ctypes.windll.user32
KEYS = (0x11, 0x12, 0x20)  # Control, Alt, Space


class Lion(QWidget):
    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(80, 80)
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip("Planet  ·  Hold Ctrl + Win to talk")
        self.icon = QIcon(str(Path(__file__).parent / "ui" / "avatar.png"))
        self.setWindowIcon(self.icon)
        self.key = config.KEY
        self.recorder = self.worker = None
        self.handsfree, self.voiced = False, None
        self.memory = []  # the last few requests and what Planet did
        self.pending = self.reader = self.draft = None
        self.whatsapp = None
        self.panel = Panel(self.setup, self.contacts, self.respond, self.edit, self.typed, self.search_instead)
        self.setAcceptDrops(True)
        self.panel.setAcceptDrops(True)
        self.panel.input.setAcceptDrops(False)
        self.panel.installEventFilter(self)
        self.live = None
        self.panel.live_button.clicked.connect(self.toggle_live)
        self.menu = QMenu()
        self.menu.addAction("Show Planet", self.reveal)
        self.live_action = self.menu.addAction("Start Live · screen control", self.toggle_live)
        self.menu.addAction("Contacts", self.contacts)
        self.handsfree_action = self.menu.addAction("Hands-free “Hey Planet” (experimental, keeps the mic on)")
        self.handsfree_action.setCheckable(True)
        self.handsfree_action.setChecked(bool(config.setting("handsfree", False)))
        self.handsfree_action.toggled.connect(self.set_wake)
        self.menu.addAction("Connect Google", lambda: self.respond("connect"))
        self.menu.addAction("Set Sarvam key", self.setup)
        self.claude = Bridge(self)
        self.claude_action = self.menu.addAction("Claude Code alerts")
        self.claude_action.setCheckable(True)
        self.claude_action.setChecked(claude_hook.installed())
        self.claude_action.triggered.connect(self.toggle_claude)
        self.menu.addAction("Last Claude response", self.show_claude)
        self.focus_action = self.menu.addAction("Stop focus timer", self.cancel_focus)
        self.focus_action.setVisible(False)
        self.focus_refresh = QTimer(self)
        self.focus_refresh.timeout.connect(self.refresh_focus)
        self.focus_refresh.start(500)
        self.menu.addAction("Quit Planet", self.quit)
        self.tray = QSystemTrayIcon(self.icon, self)
        self.tray.setToolTip(self.toolTip())
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.tray_click)
        self.tray.show()
        self.scheduler = QTimer(self)
        self.scheduler.timeout.connect(self.deliver)
        self.scheduler.start(3000)
        area = self.screen().availableGeometry()
        self.move(area.right() - 110, area.bottom() - 120)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        # Ctrl + Alt + Space also works. It fails when another copy of Planet is running.
        self.registered = user.RegisterHotKey(wintypes.HWND(int(self.winId())), 1, 0x4003, 32)
        self.live_key = self.registered and user.RegisterHotKey(wintypes.HWND(int(self.winId())), 2, 0x4003, ord("L"))
        if self.live_key:
            self.live_action.setText("Start Live · Ctrl+Alt+L")
        self.source = "keys"  # what started listening: keys (Ctrl+Alt+Space), chord (Ctrl + Win) or wake
        self.chord = Chord(self.chord_pressed)
        if self.registered and not self.chord.install():
            self.tray.setToolTip("Planet · Ctrl + Win unavailable. Use Ctrl + Alt + Space")
        self.mic = self.wake = None
        self.wake_tail = None  # “plain”: only “Hey Planet” was said, the request follows; “command”: said with it
        if self.registered and self.handsfree_action.isChecked():
            self.start_wake()
        self.show()
        if not self.registered:
            self.present("Shortcut in use. Quit other copies of Planet and restart.")
        elif not self.key:
            self.present("Type a command or add your API key")
        else:
            self.panel.update_plan("Ready to listen")

    def eventFilter(self, watched, event):
        from PySide6.QtCore import QEvent
        if watched is getattr(self, "panel", None):
            if event.type() == QEvent.DragEnter:
                self.dragEnterEvent(event)
                return True
            if event.type() == QEvent.Drop:
                self.dropEvent(event)
                return True
        return super().eventFilter(watched, event)

    def sales_source(self, event):
        from .actions.sales_report import accepts
        urls = event.mimeData().urls()
        if (self.worker or self.live or self.pending or self.reader or self.recorder or
                len(urls) != 1 or not urls[0].isLocalFile()):
            return None
        path = Path(urls[0].toLocalFile())
        return path if accepts(path) else None

    def dragEnterEvent(self, event):
        if self.sales_source(event):
            event.setDropAction(Qt.CopyAction)
            event.accept()

    def dropEvent(self, event):
        source = self.sales_source(event)
        if source:
            event.setDropAction(Qt.CopyAction)
            event.accept()
            self.panel.attach(source)
            self.present("Sales CSV attached")

    def nativeEvent(self, event_type, message):
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == 0x312 and msg.wParam == 2:
            self.toggle_live()
            return True, 0
        if msg.message == 0x312 and msg.wParam == 3 and self.live:
            self.live.approve()
            return True, 0
        if msg.message == 0x312 and msg.wParam == 1:
            self.source = "keys"
            self.begin()
            return True, 0
        return super().nativeEvent(event_type, message)

    def toggle_live(self):
        if self.live:
            self.live.end()
            return
        if self.worker or self.recorder or self.reader or self.pending or QApplication.activeModalWidget():
            self.reveal()
            return
        try:
            from .live.session import Live
        except ImportError:
            self.present("Install the Live dependencies in requirements.txt first.")
            return
        self.panel.hide()
        self.stop_wake()
        self.handsfree_action.setEnabled(False)
        self.live = Live(self)
        self.live.finished.connect(self.live_ended)
        self.live_action.setText("End Live")
        self.tray.setToolTip("Planet Live · Esc stops input · End Live to stop screen capture")

    def agent(self, text):
        """Hand a request Planet's own actions couldn't do to the agent loop in Live."""
        if not self.live:
            self.toggle_live()
        if self.live:
            self.live.agent(text)

    def live_ended(self):
        self.live = None
        self.live_action.setText("Start Live · Ctrl+Alt+L" if self.live_key else "Start Live · screen control")
        self.handsfree_action.setEnabled(True)
        self.tray.setToolTip(self.toolTip())
        if self.handsfree_action.isChecked() and not getattr(self, "quitting", False):
            self.start_wake()

    def chord_pressed(self):
        # Called from the keyboard hook: return at once, start listening right after.
        self.source = "chord"
        QTimer.singleShot(0, self.begin)

    def start_wake(self):
        if self.wake:
            return
        try:
            self.mic = Microphone()
        except Exception:
            self.mic = None
            self.tray.setToolTip("Planet · Hands-free needs a microphone. Hold Ctrl + Win to talk")
            return
        self.wake = Wake()
        self.wake.detected.connect(self.wake_heard)
        self.wake.failed.connect(self.wake_failed)
        self.wake.start()
        self.tray.setToolTip("Planet  ·  Say “Hey Planet”, or hold Ctrl + Win")

    def stop_wake(self):
        if self.wake:
            self.wake.stop()
            self.wake = None
        if self.mic and not (self.recorder and self.recorder.microphone is self.mic):
            self.mic.close()
            self.mic = None
        self.tray.setToolTip(self.toolTip())

    def set_wake(self, on):
        config.save_setting("handsfree", on)
        if on:
            self.start_wake()
        else:
            self.stop_wake()

    def wake_failed(self):
        self.stop_wake()
        self.tray.setToolTip("Planet · “Hey Planet” is unavailable. Hold Ctrl + Win to talk")

    def wake_heard(self, at, kind, text, ms):
        if self.live:
            return
        if self.recorder and self.source == "wake":
            if kind == "said":  # the wake phrase has ended: did the request come with it?
                self.wake_tail = ("command" if text.endswith("...") else "plain", elapsed(self.started))
            return
        if (not self.key or self.recorder or self.worker or self.reader or not self.mic
                or QApplication.activeModalWidget()):
            return  # busy, or Planet is speaking
        self.source = "wake"
        self.wake_tail = ("command" if text.endswith("...") else "plain", 0) if kind == "said" else None
        self.begin(since=at - max(SETTLE, ms / 1000 + 0.9))

    def held(self):
        """True while the shortcut that started listening is still held down."""
        if self.source == "wake":
            return False
        if self.source == "chord":
            return self.chord.held()
        return all(user.GetAsyncKeyState(k) & 0x8000 for k in KEYS)

    def begin(self, since=None):
        if self.live:
            self.live.record()
            return
        if self.recorder and self.handsfree:
            self.finish()  # A second tap ends hands-free listening.
            return
        if not self.registered or self.recorder or self.worker or QApplication.activeModalWidget():
            return
        if self.reader:
            self.reveal()
            return
        if self.pending and not self.panel.isVisible():
            self.reveal()
            return
        if not self.key:
            self.present("Add your Sarvam API key to start listening.")
            return
        try:
            self.recorder = Recorder(self.mic, since) if since is not None and self.mic else Recorder()
            self.recorder.start()
        except Exception:
            self.recorder = None
            self.present("Check the default microphone and Windows microphone permissions.", *self.current())
            return
        self.started = time.monotonic()
        self.handsfree, self.voiced = since is not None, None
        self.timer.start(25)
        self.update()
        if since is not None:
            self.present("Listening…  Say yes or cancel" if self.pending else "Listening…  Go ahead")
        else:
            self.present("Listening…  Say yes or cancel" if self.pending else "Listening…  Release to run")

    def tick(self):
        level = getattr(self.recorder, "level", 0)
        self.panel.meter.push(level)
        self.update()
        now = elapsed(self.started)
        if self.source == "wake":
            self.wake_tick(level, now)
            return
        if self.source == "chord" and self.chord.interrupted:
            self.drop()  # Ctrl + Win + D or similar: a Windows shortcut, not a request
            return
        if level > 0.2:
            self.voiced = now
        if not self.handsfree:
            if now < config.LIMIT * 1000 and self.held():
                return
            if now < 700:
                # A quick tap instead of a hold: keep listening until the speaker pauses.
                self.handsfree = True
                self.present("Listening…  Speak now. I'll stop when you pause")
                return
        elif now < 30000 and ((self.voiced is None and now < 6000)
                              or (self.voiced is not None and now - self.voiced < 1400)):
            return
        elif self.voiced is None:
            self.timer.stop()
            recorder, self.recorder = self.recorder, None
            try:
                recorder.stop()
            except Exception:
                pass
            self.update()
            self.present("I didn't hear anything. Tap or hold Ctrl + Win and speak after the beep.",
                         *self.current())
            return
        self.finish()

    def drop(self):
        """Stop listening without a word: nothing was meant for Planet."""
        self.timer.stop()
        recorder, self.recorder = self.recorder, None
        try:
            recorder.stop()
        except Exception:
            pass
        self.update()
        self.panel.update_plan("Ready to listen")
        if not self.pending:
            self.panel.hide()

    def wake_tick(self, level, now):
        """After “Hey Planet”: wait for the request, then stop when the speaker pauses."""
        if level > 0.2 and now > 900:  # the first moment is still the wake phrase itself
            self.voiced = now
        tail, at = self.wake_tail or (None, 0)
        if self.voiced is not None:
            done = now - self.voiced > 1400 or now > 30000
        elif tail == "command":
            done = now - at > 600  # the request came in the same breath, and it has ended
        else:
            done = now > 5000      # “Hey Planet” … nothing followed
        if not done:
            return
        if self.voiced is None and tail != "command":
            self.timer.stop()
            recorder, self.recorder = self.recorder, None
            try:
                recorder.stop()
            except Exception:
                pass
            self.update()
            self.panel.update_plan("Ready to listen")
            self.panel.hide()  # nothing asked: go quiet again
            return
        self.finish()

    def finish(self):
        self.timer.stop()
        recorder, self.recorder = self.recorder, None
        self.update()
        try:
            data = recorder.stop()
        except Exception:
            self.present("Microphone disconnected. Please try again.", *self.current())
            return
        self.present("Transcribing…")
        request = Request(self.key, data, elapsed(self.started), self.pending, context=list(self.memory),
                          wake=self.source == "wake")
        request.timings["mic_peak"] = getattr(recorder, "peak", None)
        self.start_request(request)

    def search_instead(self, query):
        if not query or self.worker or self.recorder or self.pending:
            return
        browser = getattr(self, "search_browser", None)
        self.present("Planning…", query)
        self.start_request(Request(self.key, mode="search", typed=query, browser=browser))

    def typed(self, text):
        if self.live:
            return
        if not text.strip() or self.worker or self.recorder or self.pending or self.reader:
            return
        self.panel.input.clear()
        self.present("Planning…", text.strip())
        self.start_request(Request(self.key, mode="typed", typed=text.strip(), context=list(self.memory)))

    def current(self):
        return (self.pending[0], self.pending[1]["actions"]) if self.pending else ("", [])

    def start_request(self, worker):
        if worker.mode in ("listen", "typed") and not worker.pending and not worker.wake:
            worker.sales_csv = self.panel.sales_csv
            if worker.sales_csv:
                self.panel.attach(None)
        self.worker = worker
        self.worker.heard.connect(self.on_heard)
        self.worker.result.connect(self.complete)
        self.worker.finished.connect(self.done)
        self.worker.start()

    def complete(self, status, transcript, plan):
        steps = plan["actions"] if plan else []
        if transcript and any(s.get("result") not in (None, "skipped", "failed", "cancelled") for s in steps):
            self.memory = (self.memory + [{"said": transcript, "did": [
                (s["name"], s["args"], s.get("result")) for s in steps]}])[-5:]
        self.search_browser = None
        for step in steps:
            if step.get("search_offer"):
                break
            if step["name"] == "open_app" and step["args"]["name"].casefold() in BROWSER_NAMES:
                self.search_browser = step["args"]["name"]
        if status.startswith("Save a WhatsApp number for ") and any(s["name"] in ("draft_whatsapp", "whatsapp_chat") for s in steps):
            self.whatsapp = (transcript, plan)
        self.pending = (transcript, plan) if any(s.get("result") == "pending" for s in steps) else None
        self.draft = (transcript, plan) if any(s.get("result") == "draft" for s in steps) and (
            self.pending or len(steps) == 1) else None
        self.handoff_text = transcript if getattr(self.worker, "handoff", False) and self.key else None
        if self.handoff_text:
            status += " · Trying it on screen…"
        self.present(status, transcript, steps)
        if self.key and plan and plan.get("hindi_reply"):
            reader = Reader(self.key, [])
            reader.parts.append((plan["hindi_reply"], True))
            self.read(reader)
        elif self.key and ((self.worker.mode in ("listen", "resume", "typed") and self.draft)
                         or any(s.get("result") == "read" for s in steps)):
            self.read(Reader(self.key, steps))

    def read(self, reader):
        self.reader = reader
        self.reader.failed.connect(self.speech_failed)
        self.reader.finished.connect(self.speech_done)
        self.reader.start()

    def speech_failed(self):
        if self.reader and not self.reader.isInterruptionRequested():
            self.panel.status.setText("Voice unavailable · See text below")

    def speech_done(self):
        self.reader.deleteLater()
        self.reader = None

    def respond(self, mode):
        if self.live:
            self.reveal()
            return
        if self.worker or self.recorder or QApplication.activeModalWidget():
            return
        if (mode == "connect" and self.pending) or (mode != "connect" and not self.pending):
            self.reveal()
            return
        if self.reader:
            self.reader.requestInterruption()
        self.present("Cancelling…" if mode == "cancel" else "Working… Check your browser if Google asks for sign-in.")
        self.start_request(Request(self.key, pending=self.pending, mode=mode))

    def contacts(self):
        if not self.worker and not self.recorder:
            settings.manage(self)

    def edit(self):
        if self.worker or self.recorder or not self.draft:
            return
        transcript, plan = self.draft
        drafts = [s["args"] for s in plan["actions"] if s["name"] == "draft_email"]
        draft = drafts[0]
        if len(drafts) > 1:
            choices = [f"{i}. {item['to']} · {item['subject'][:35]}" for i, item in enumerate(drafts, 1)]
            choice, ok = QInputDialog.getItem(self.panel, "Planet", "Which email?", choices, 0, False)
            if not ok:
                return
            draft = drafts[choices.index(choice)]
        if self.reader:
            self.reader.requestInterruption()
        if settings.edit(self, draft):
            self.present("Edited · Nothing sent", transcript, plan["actions"])
            try:
                storage.record(transcript, plan, "Edited", {})
            except Exception:
                self.panel.status.setText("Edited · History unavailable")

    def toggle_claude(self, enabled):
        try:
            claude_hook.configure(enabled)
            self.tray.showMessage("Planet", "Claude Code alerts updated. Start a new Claude Code session.")
        except Exception:
            self.claude_action.setChecked(claude_hook.installed())
            self.tray.showMessage("Planet", "Could not update Claude Code settings. Check the file and permissions.")

    def show_claude(self):
        if self.claude.recent or self.claude.card:
            self.claude.show_last()
        else:
            self.tray.showMessage("Planet", "No Claude responses received this session.")

    def cancel_focus(self):
        system.control("cancel_timer")
        self.refresh_focus()

    def refresh_focus(self):
        if not system.focus_until:
            self.focus_action.setVisible(False)
            return
        left = max(0, int(system.focus_until-time.monotonic()+.99))
        self.focus_action.setVisible(True)
        self.focus_action.setText(f"Stop focus timer   ·   {left//60:02d}:{left%60:02d}")
        if left == 0:
            system.focus_until = 0
            self.notify("Focus timer finished. Time for a break.")

    def deliver(self):
        if not self.registered:
            return
        try:
            reminders.deliver(self.notify)
        except Exception:
            self.tray.setToolTip("Planet · Reminder check failed. Retrying…")

    def notify(self, message):
        self.tray.showMessage("Planet · Reminder", message, QSystemTrayIcon.Information, 12000)
        if config.SPEAK_REMINDERS and self.key and not (self.reader or self.worker or self.recorder or self.live):
            reader = Reader(self.key, [])
            reader.parts.append((message, any("\u0900" <= c <= "\u097f" for c in message)))
            self.read(reader)

    def on_heard(self, transcript):
        self.present("Planning…", transcript)

    def done(self):
        ignored = self.worker.ignored
        self.worker.deleteLater()
        self.worker = None
        if ignored:
            self.panel.update_plan("Ready to listen")
            self.panel.hide()  # “Hey Planet” was a false alarm
            return
        text, self.handoff_text = getattr(self, "handoff_text", None), None
        if text:
            QTimer.singleShot(700, lambda: self.agent(text))
            return
        if self.whatsapp:
            transcript, plan = self.whatsapp
            self.whatsapp = None
            args = next(s["args"] for s in plan["actions"] if s["name"] in ("draft_whatsapp", "whatsapp_chat")
                        and not contacts.phone_for(s["args"]["to"]))
            prompt = f"WhatsApp number for {args['to'][:50]} with country code (+91…)\nSave locally and open the unsent draft?"
            while True:
                number, ok = QInputDialog.getText(self.panel, "Planet · WhatsApp", prompt)
                if not ok:
                    self.present("Cancelled · Nothing sent", transcript)
                    return
                try:
                    contacts.save_phone(args["to"], number)
                    break
                except ValueError as error:
                    prompt = str(error)
            self.present("Preparing your plan…", transcript)
            self.start_request(Request(self.key, pending=(transcript, plan), mode="resume"))

    def setup(self):
        if not self.registered or self.recorder or self.worker or QApplication.activeModalWidget():
            return
        key, ok = QInputDialog.getText(self, "Planet", "Sarvam API key · saved securely in Windows",
                                       QLineEdit.Password)
        if ok and key.strip():
            self.key = key.strip()
            try:
                config.save_key(self.key)
                self.present("Key saved. Ready to listen", *self.current())
            except Exception:
                self.present("Key set for this session only (couldn't save it)", *self.current())

    def present(self, status, transcript="", steps=()):
        self.panel.update_plan(status, transcript, steps)
        self.reveal()

    def reveal(self):
        if self.live:
            self.live.show()
            self.live.raise_()
            return
        area = self.screen().availableGeometry()
        width, height = self.panel.width(), self.panel.height()
        x = min(max(area.left(), self.x() + 80 - width), area.right() - width)
        y = self.y() - height - 8
        self.panel.move(x, y if y >= area.top() else min(self.y() + 88, area.bottom() - height))
        self.panel.show()
        self.panel.raise_()

    def tray_click(self, reason):
        if reason == QSystemTrayIcon.Trigger:
            self.reveal()

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self.menu.popup(event.globalPosition().toPoint())
        elif event.button() == Qt.LeftButton:
            self.origin = event.globalPosition().toPoint()
            self.offset = self.origin - self.pos()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self.offset)
            if self.panel.isVisible():
                self.reveal()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and (event.globalPosition().toPoint() - self.origin).manhattanLength() < 5:
            if self.panel.isVisible():
                self.panel.hide()
            else:
                self.reveal()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        glow = QRadialGradient(40, 40, 40)
        glow.setColorAt(.7, QColor("#87e8c6" if self.recorder else "#7d6bf2" if self.underMouse() else "#211f33"))
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(0, 0, 80, 80)
        if self.recorder:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor("#82e6ca"), 2 + 4 * getattr(self.recorder, "level", 0)))
            painter.drawEllipse(4, 4, 72, 72)
        pad = 5 if self.underMouse() and not self.recorder else 7
        self.icon.paint(painter, pad, pad, 80 - pad*2, 80 - pad*2)
        painter.end()

    def enterEvent(self, event):
        self.update()

    def leaveEvent(self, event):
        self.update()

    def quit(self):
        self.quitting = True
        if self.live:
            self.live.end()
        if self.reader:
            self.reader.requestInterruption()
            self.reader.finished.connect(self.quit)
            return
        if self.worker:
            self.worker.finished.connect(self.quit)
            return
        self.timer.stop()
        if self.recorder:
            try:
                self.recorder.stop()
            except Exception:
                pass
            self.recorder = None
        self.stop_wake()
        self.chord.remove()
        if self.registered:
            user.UnregisterHotKey(wintypes.HWND(int(self.winId())), 1)
        if self.live_key:
            user.UnregisterHotKey(wintypes.HWND(int(self.winId())), 2)
        self.tray.hide()
        QApplication.quit()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("Planet")
    app.setApplicationDisplayName("Planet")
    app.setQuitOnLastWindowClosed(False)
    lion = Lion()
    sys.exit(app.exec())
