"""Per-request Claude Code notifications on the user's Windows session."""
import json
from pathlib import Path
from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QPlainTextEdit
from ..claude_hook import PIPE, MAX, EVENTS


class Card(QWidget):
    def __init__(self, obj, finish):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(448)
        self.setStyleSheet("""
        QWidget#body {background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #302753,stop:1 #0d142a);
                       border:1px solid #796ab1;border-radius:22px}
        QLabel {font:15px 'Segoe UI';color:#e8e4ff}
        QPlainTextEdit {background:#0d1124;color:#f1f4ff;border:1px solid #4e4973;
            border-radius:12px;padding:9px;font:14px Consolas}
        QPushButton {font:600 14px 'Segoe UI'; color:white;background:#434066;
                     padding:10px 14px;border-radius:12px}
        QPushButton:hover {background:#524e83}
        QPushButton#allow {background:#a2f3d5;color:#11162a}
        QPushButton#deny {background:#683952;color:#ffe9f1}
        """)
        self.done = finish
        self.data = obj
        self.permission = obj["event"] == "PermissionRequest"
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        body = QWidget()
        body.setObjectName("body")
        outer.addWidget(body)
        column = QVBoxLayout(body)
        column.setContentsMargins(23,20,23,22)
        column.setSpacing(12)

        def label(s, size=15, color="#bab9db"):
            item = QLabel()
            item.setTextFormat(Qt.PlainText)
            item.setText(s)
            item.setWordWrap(True)
            item.setStyleSheet(f"font:600 {size}px 'Segoe UI';color:{color}")
            return item

        row = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QIcon(str(Path(__file__).with_name("avatar.png"))).pixmap(37,37))
        row.addWidget(logo)
        row.addWidget(label("Planet",20,"#ffffff"),1)
        row.addWidget(label("CLAUDE CODE",13,"#bcabff"))
        column.addLayout(row)
        title = ("Permission requested" if self.permission else
                 "Claude replied" if obj["event"] == "Stop" else "Claude stopped with an error")
        column.addWidget(label(title,23,"#ffffff"))
        folder = Path(obj.get("cwd") or ".").name or "Workspace"
        column.addWidget(label(folder+"   /   "+obj.get("session","")[:8],14))
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setFixedHeight(155)
        actions = QHBoxLayout()
        if self.permission:
            column.addWidget(label(str(obj["tool"]),18,"#b6f4e6"))
            # Full arguments, including paths and commands. Never interpret rich text.
            self.details.setPlainText(str(obj["cwd"])+"\n"+json.dumps(obj["args"],indent=2,ensure_ascii=True))
        else:
            self.details.setPlainText(str(obj.get("reply") or "Response complete."))
            self.details.hide()
        column.addWidget(self.details)
        column.addLayout(actions)
        def button(text, name, action):
            b = QPushButton(text)
            b.setObjectName(name)
            b.setAutoDefault(False)
            b.clicked.connect(action)
            actions.addWidget(b)
            return b
        if self.permission:
            button("In Claude", "later", lambda: finish("defer"))
            self.deny = button("Deny","deny",lambda: finish("deny"))
            self.allow = button("Allow once","allow",lambda: finish("allow"))
            self.allow.setEnabled(False)
            QTimer.singleShot(600,self.allow,lambda:self.allow.setEnabled(True))
        else:
            button("Dismiss","later",lambda:finish("defer"))
            self.read = button("Show response","allow",self.expand)
        self.adjustSize()

    def expand(self):
        self.details.show()
        self.read.hide()
        self.adjustSize()
        self.locate()

    def locate(self):
        area = self.screen().availableGeometry()
        self.move(area.right()-self.width()-36, area.bottom()-self.height()-136)

    def closeEvent(self, event):
        self.done("defer")
        event.accept()


class Bridge(QObject):
    def __init__(self, parent=None, channel=PIPE):
        super().__init__(parent)
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        self.server.newConnection.connect(self.connect_clients)
        self.queue = []
        self.active = None
        self.card = None
        self.recent = None
        self.server.listen(channel)

    def connect_clients(self):
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            sock.setReadBufferSize(MAX+1)
            sock.disconnected.connect(lambda s=sock:self.drop(s))
            sock.readyRead.connect(lambda s=sock:self.receive(s))
            QTimer.singleShot(2000, sock, lambda s=sock: self.expire_empty(s))
            self.receive(sock)

    @staticmethod
    def expire_empty(sock):
        if not sock.property("seen"):
            sock.abort()

    def receive(self, sock):
        if sock.property("seen") or not sock.canReadLine():
            return
        sock.setProperty("seen",True)
        try:
            data = json.loads(bytes(sock.readLine(MAX)))
            if data.get("event") not in EVENTS or not isinstance(data.get("cwd"), str):
                raise ValueError
            if data["event"] == "PermissionRequest":
                if not isinstance(data.get("args"),dict) or not isinstance(data.get("tool"),str):
                    raise ValueError
                self.queue.append((sock,data))
                QTimer.singleShot(45000,sock,lambda:self.expire(sock))
            else:
                self.recent = data
                self.queue.append((None,data))
                sock.write(b"ok\n")
                sock.disconnectFromServer()
            self.next_card()
        except (KeyError, ValueError, TypeError, AttributeError):
            sock.abort()

    def expire(self, sock):
        if self.active is sock:
            self.finish("defer")
        else:
            sock.abort()

    def drop(self, sock):
        self.queue = [(s,a) for s,a in self.queue if s is not sock]
        if self.active is sock:
            self.finish("defer")
        sock.deleteLater()

    def next_card(self):
        if not self.queue:
            return
        if self.card:
            if not self.active and any(s is not None for s,_ in self.queue):
                self.finish("defer")
            return
        idx = next((i for i,(s,_) in enumerate(self.queue) if s is not None),0)
        self.active,info = self.queue.pop(idx)
        card = Card(info,lambda choice: self.finish(choice) if self.card is card else None)
        self.card = card
        card.locate()
        card.show()
        if not self.active:
            QTimer.singleShot(15000,card,lambda:card.done("defer") if not card.details.isVisible() else None)

    def show_last(self):
        if self.card:
            self.card.raise_()
        elif self.recent:
            self.queue.append((None,self.recent))
            self.next_card()

    def finish(self,choice):
        card,sock = self.card,self.active
        self.card = self.active = None
        if card:
            card.hide()
            card.deleteLater()
        if sock and sock.isOpen():
            sock.write((choice+"\n").encode("ascii"))
            sock.disconnectFromServer()
        QTimer.singleShot(0,self.next_card)

