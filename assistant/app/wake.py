"""Hands-free: start listening when someone says “Hey Planet”.

The offline Windows speech recogniser (wake.ps1) listens only for the wake phrase. Nothing is
sent anywhere until it hears it. Then Planet records the request, and the transcript must
contain “Planet” too, or the request is dropped without a word: “hey parent” never runs anything.
"""
import json
import re
import subprocess
import time
from pathlib import Path

from PySide6.QtCore import QThread, Signal

SCRIPT = Path(__file__).with_name("wake.ps1")
# “Hey Planet” as speech-to-text may write it.
NAME = r"(?:planet|प्लैनेट|प्लेनेट|प्लॅनेट)"
# A name without a greeting must start the request. Ignore "our planet" in conversation.
CALL = re.compile(r"(?:^\s*|(?:^|[\s,.!?।])(?:hey|hi|hello|ok|okay|ओके|हे|है|हाय|हेलो)[\s,]+)"
                  + NAME + r"(?=$|[\s,.!?।])[\s,.!?।]*", re.I)
SETTLE = 1.6   # seconds of audio kept from before the wake phrase was recognised


def after_wake(transcript):
    """The request after “Hey Planet”, "" when nothing followed, or None when Planet wasn't called."""
    match = CALL.search(transcript or "")
    if not match:
        return None
    return transcript[match.end():].strip(" ,.!?।")


class Wake(QThread):
    """Runs the recogniser and reports each detection: (time, kind, text, ms).
    kind is "heard" while the phrase is still being spoken, then "said" when it ends.
    text ends in “...” when more speech followed the wake phrase."""
    detected = Signal(float, str, str, int)
    failed = Signal()

    def __init__(self):
        super().__init__()
        self.process = None

    def command(self):
        return ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                "-File", str(SCRIPT)]

    def run(self):
        quick_exits = 0
        while not self.isInterruptionRequested():
            started = time.monotonic()
            try:
                self.process = subprocess.Popen(
                    self.command(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    text=True, encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
            except OSError:
                self.failed.emit()
                return
            for line in self.process.stdout:
                self.handle(line)
            self.process.wait()
            if self.isInterruptionRequested():
                return
            quick_exits = quick_exits + 1 if time.monotonic() - started < 30 else 0
            if quick_exits >= 3:
                self.failed.emit()  # no microphone, or the recogniser is missing
                return
            self.msleep(2000)

    def handle(self, line):
        try:
            event = json.loads(line)
        except ValueError:
            return
        if isinstance(event, dict) and event.get("kind") in ("heard", "said"):
            self.detected.emit(time.monotonic(), event["kind"], str(event.get("text", "")), int(event.get("ms") or 0))

    def stop(self):
        self.requestInterruption()
        if self.process and self.process.poll() is None:
            self.process.kill()
        self.wait(3000)
