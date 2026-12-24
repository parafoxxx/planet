from pathlib import Path
from PySide6.QtCore import Qt, QRectF, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QLinearGradient, QPen, QShortcut
from PySide6.QtWidgets import (QWidget, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
                               QCheckBox, QScrollArea, QLineEdit, QFrame)
from ..planner.parser import describe


def label(text, color="#f5f4ef", size=14, weight=400):
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setWordWrap(True)
    widget.setStyleSheet(f"color:{color};font-size:{size}px;font-weight:{weight};")
    return widget


class Meter(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(68)
        self.samples = [0] * 63

    def push(self, value):
        self.samples = self.samples[1:] + [min(1, value)]
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(7, 9, 32, 130))
        p.drawRoundedRect(self.rect(), 15, 15)
        dx = self.width() / len(self.samples)
        for i, sample in enumerate(self.samples):
            height = 2 + 48 * max(0, sample)**.68
            color = QColor.fromHsvF(.735 - .27*i/len(self.samples), .46, 1.0, .5 + .5*i/len(self.samples))
            p.setPen(QPen(color, 3.5, Qt.SolidLine, Qt.RoundCap))
            x = int((i + .5) * dx)
            p.drawLine(x, int(34 - height/2), x, int(34 + height/2))
        p.end()


class Panel(QWidget):
    def __init__(self, setup, contacts, respond, edit, submit=None, search=None):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(446)
        self.setStyleSheet("""
            QWidget {background:transparent;color:#f7f8ff;font:14px 'Segoe UI';}
            QPushButton {background:rgba(213,221,255,20);color:#e2e4ff;padding:7px 12px;
                         border:1px solid rgba(203,212,255,25);border-radius:12px;font-size:13px;}
            QPushButton:hover, QPushButton:focus {background:#404471;color:white;border-color:#929aff;}
            QPushButton:pressed {background:#545ba4;}
            QPushButton#primary {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #bfa9ff,stop:1 #86dcff);
                                 color:#111431;font-weight:600;}
            QPushButton#primary:hover, QPushButton#primary:focus {background:#dae7ff;}
            QFrame#input {border:1px solid #525986;background:rgba(9,11,34,175);border-radius:17px;}
            QLineEdit {border:0;padding:7px;selection-background-color:#6359bf;font-size:15px;}
            QFrame#step {border-radius:12px;background:rgba(180,196,255,18);}
            QScrollArea {border:0;}
            QScrollBar:vertical {width:5px;background:transparent;}
            QScrollBar::handle:vertical {background:#505157;min-height:18px;border-radius:2px;}
            QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
            QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {background:none;}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(27, 24, 27, 24)
        layout.setSpacing(14)
        bar = QHBoxLayout()
        bar.setSpacing(7)
        icon = QLabel()
        icon.setPixmap(QIcon(str(Path(__file__).with_name("avatar.png"))).pixmap(40, 40))
        bar.addWidget(icon)
        bar.addWidget(label("Planet", "#ffffff", 22, 600), 1)
        for caption, callback in [("Contacts", contacts), ("API key", setup), ("×", self.hide)]:
            button = QPushButton(caption)
            button.setCursor(Qt.PointingHandCursor)
            if caption == "×":
                button.setAccessibleName("Close")
                button.setStyleSheet("font-size:20px;background:transparent;color:#bbbdc5;padding:2px 5px;")
            button.clicked.connect(callback)
            bar.addWidget(button)
        layout.addLayout(bar)
        self.status = label("", "#f5f6ff", 21, 600)
        self.focus_clock = QTimer(self)
        self.focus_clock.timeout.connect(self.show_remaining)
        layout.addWidget(self.status)
        self.sales_csv = None
        self.file_button = QPushButton()
        self.file_button.setToolTip("Remove CSV")
        self.file_button.clicked.connect(self.remove_csv)
        self.file_button.hide()
        layout.addWidget(self.file_button)
        self.meter = Meter()
        layout.addWidget(self.meter)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(self.area)
        self.search = QPushButton("Search Google")
        self.search.setObjectName("primary")
        if search:
            self.search.clicked.connect(lambda: search(self.offer))
        layout.addWidget(self.search)
        self.actions = QWidget()
        actions = QHBoxLayout(self.actions)
        actions.setContentsMargins(0, 0, 0, 0)
        self.confirm = QPushButton("Confirm")
        self.confirm.setObjectName("primary")
        self.confirm.clicked.connect(lambda: respond("confirm"))
        self.edit = QPushButton("Edit")
        self.edit.clicked.connect(edit)
        self.cancel = QPushButton("Cancel")
        self.cancel.clicked.connect(lambda: respond("cancel"))
        for button in (self.confirm, self.edit, self.cancel):
            button.setMinimumHeight(36)
            actions.addWidget(button)
        layout.addWidget(self.actions)
        self.suggestions = QWidget()
        examples = QHBoxLayout(self.suggestions)
        examples.setContentsMargins(0, 0, 0, 0)
        examples.setSpacing(6)
        for title, text in [("Inbox summary", "Summarise my unread emails in Hindi"),
                            ("New project", "Create a Launch folder on desktop and inside it create a Budget Excel file"),
                            ("Show tabs", "Show my tabs")]:
            chip = QPushButton(title)
            chip.setToolTip(text)
            chip.clicked.connect(lambda checked=False, text=text: self.suggest(text))
            examples.addWidget(chip)
        layout.addWidget(self.suggestions)
        self.live_button = QPushButton("Start Live   ·   Watch and control the active window")
        self.live_button.setToolTip("Screen goals ask before sharing window content with Sarvam.")
        self.live_button.setStyleSheet("color:#aeeaff; padding:9px;")
        layout.addWidget(self.live_button)
        self.entry = QFrame()
        self.entry.setObjectName("input")
        line = QHBoxLayout(self.entry)
        line.setContentsMargins(6, 6, 6, 6)
        self.input = QLineEdit()
        self.input.setPlaceholderText("Ask Planet to do something…")
        self.input.setMaxLength(4000)
        line.addWidget(self.input, 1)
        self.go = QPushButton("↑")
        self.go.setAccessibleName("Run command")
        self.go.setObjectName("primary")
        self.go.setFixedSize(36, 34)
        self.go.setStyleSheet("font-size:19px;padding:0;")
        line.addWidget(self.go)
        layout.addWidget(self.entry)
        if submit:
            self.go.clicked.connect(lambda: submit(self.input.text()))
            self.input.returnPressed.connect(self.go.click)
        self.escape = QShortcut("Esc", self)
        self.escape.activated.connect(lambda: self.cancel.click() if self.cancel.isVisible() else self.hide())
        foot = QHBoxLayout()
        foot.setSpacing(5)
        foot.addWidget(label("Hold to talk", "#c3c7e6", 12))
        for key in ("Ctrl", "Win"):
            cap = QLabel(key)
            cap.setStyleSheet("font-size:11px;color:#eceeff;background:#292e51;border:1px solid #494e73;border-radius:5px;padding:2px 6px;")
            foot.addWidget(cap)
        foot.addStretch()
        self.state = label("●   Mic off", "#a5a6b2", 12)
        self.state.setWordWrap(False)
        foot.addWidget(self.state)
        layout.addLayout(foot)
        for button in self.findChildren(QPushButton):
            button.setCursor(Qt.PointingHandCursor)

    def attach(self, path):
        self.sales_csv = path
        self.file_button.setVisible(bool(path))
        if path:
            self.file_button.setText(self.fontMetrics().elidedText(path.name, Qt.ElideMiddle, 280) + "     ×")
            self.suggest("Build a sales report")
        else:
            self.input.clear()

    def remove_csv(self):
        self.attach(None)
        self.update_plan("Ready to listen")

    def hideEvent(self, event):
        if self.sales_csv:
            self.remove_csv()
        super().hideEvent(event)

    def suggest(self, text):
        self.input.setText(text)
        self.input.setCursorPosition(0)
        self.input.setFocus()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(7, 7, -7, -7)
        for i in range(6, 0, -1):
            painter.setPen(QPen(QColor(0, 0, 0, (7 - i) * 4), 2))
            painter.drawRoundedRect(rect.adjusted(-i, -i, i, i), 20+i, 20+i)
        gradient = QLinearGradient(35, 0, 180, max(self.height(), 240))
        gradient.setColorAt(0, QColor(62, 55, 105, 213))
        gradient.setColorAt(.48, QColor(20, 23, 46, 222))
        gradient.setColorAt(1, QColor(12, 20, 43, 207))
        rim = QLinearGradient(0, 0, self.width(), self.height())
        rim.setColorAt(0, QColor(233, 225, 255, 205))
        rim.setColorAt(.58, QColor(189, 192, 246, 60))
        rim.setColorAt(1, QColor(157, 220, 255, 145))
        painter.setBrush(gradient)
        painter.setPen(QPen(rim, 1.2))
        painter.drawRoundedRect(rect, 25, 25)
        painter.end()

    def show_remaining(self):
        import time
        from ..actions import system
        seconds = max(0, int(system.focus_until - time.monotonic() + .99))
        if not seconds:
            self.focus_clock.stop()
        self.status.setText(f"Focus timer   ·   {seconds//60:02d}:{seconds%60:02d}" if seconds else "Focus timer ended")

    def update_plan(self, status, transcript="", steps=()):
        self.focus_clock.stop()
        if status.startswith("Focus timer started"):
            self.focus_clock.start(250)
        self.offer = next((s["search_offer"] for s in steps if s.get("search_offer")), None)
        self.search.setVisible(bool(self.offer))
        pending = any(s.get("result") == "pending" for s in steps)
        listening = status.startswith("Listening")
        busy = listening or status.startswith(("Transcribing", "Planning", "Working", "Preparing", "Cancelling"))
        self.meter.setVisible(listening)
        self.suggestions.setVisible(status == "Ready to listen" and not steps and not transcript)
        self.live_button.setVisible(not pending and not busy and not steps and not self.sales_csv)
        self.entry.setVisible(not pending and not busy)
        self.state.setText("●   Recording" if listening else "●   Mic off")
        self.state.setStyleSheet("font-size:12px;color:" + ("#82e6ea" if listening else "#bdc3e3"))
        if listening:
            self.meter.samples = [0] * 63
        self.confirm.setVisible(pending)
        message = pending and len(steps) == 1 and steps[0]["name"] == "draft_whatsapp"
        self.confirm.setText("Open WhatsApp" if message else "Confirm")
        self.cancel.setVisible(pending)
        editable = (pending or len(steps) == 1) and any(s.get("result") == "draft" for s in steps)
        self.edit.setVisible(editable)
        self.actions.setVisible(pending or editable)
        self.status.setText(status)
        body = QWidget()
        rows = QVBoxLayout(body)
        rows.setContentsMargins(0, 0, 10, 0)
        rows.setSpacing(10)
        if message:
            rows.addWidget(label("TO    " + steps[0]["args"]["to"], "#91eed5", 16, 600))
        elif transcript:
            rows.addWidget(label("“" + transcript + "”", "#c6c9ed"))
        if self.offer:
            rows.addWidget(label("Google search · " + self.offer, "#f6d59c"))
        for i, step in enumerate(steps, 1):
            card = QFrame()
            card.setObjectName("step")
            row = QHBoxLayout(card)
            row.setContentsMargins(10, 9, 10, 9)
            row.setSpacing(9)
            check = QCheckBox()
            result = step.get("result", "skipped")
            check.setChecked(step.get("selected", True) and result not in ("skipped", "failed", "cancelled"))
            check.setEnabled(pending and result == "pending")
            if check.isEnabled():
                check.toggled.connect(lambda selected, item=step: item.update(selected=selected))
            row.addWidget(check, 0, Qt.AlignTop)
            check.setVisible(check.isEnabled())
            if not check.isEnabled():
                badge = label(str(i).zfill(2), "#a6abff", 12, 600)
                badge.setWordWrap(False)
                row.addWidget(badge, 0, Qt.AlignTop)
            detail = step.get("detail") or describe(step)
            suffix = f" · {result}" if result in ("skipped", "failed", "sent", "created", "scheduled", "cancelled") else ""
            if result not in ("pending", "skipped"):
                detail = detail.removesuffix(" (confirmation required)")
            check.setAccessibleName(detail)
            if message:
                row.addWidget(label(step["args"]["body"], "#f4f5ff", 18), 1)
            else:
                row.addWidget(label(f"{detail}{suffix}", "#ffada9" if result == "failed" else "#f4f5ff"), 1)
            rows.addWidget(card)
        if message:
            rows.addWidget(label("Review and send it yourself in WhatsApp.", "#bdbfe2", 13))
        rows.addStretch()
        self.area.setWidget(body)
        self.area.setVisible(bool(transcript or steps))
        self.area.setFixedHeight(min(300, max(36, rows.heightForWidth(self.width()-60) + 8)))
        self.adjustSize()
