"""On-screen text from Windows' own OCR, for apps whose controls have no names.
The screenshot stays in memory and goes to a local helper through a pipe."""
import base64
import io
import json
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

SCRIPT = Path(__file__).with_name("ocr.ps1")


@dataclass(frozen=True)
class Line:
    text: str
    rect: tuple  # screen pixels

    @property
    def center(self):
        x, y, r, b = self.rect
        return (x + r) // 2, (y + b) // 2


class Reader:
    def __init__(self):
        self.process = None
        self.lock = threading.Lock()
        self.language = ""

    def start(self):
        if self.process and self.process.poll() is None:
            return
        self.process = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
            encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
        ready = json.loads(self.process.stdout.readline() or "{}")
        if "ready" not in ready:
            self.close()
            raise OSError("Windows text recognition is unavailable")
        self.language = ready["ready"]

    def read(self, image, origin=(0, 0)):
        """Lines of text in a PIL image, positioned on screen from origin (the image's top-left)."""
        buffer = io.BytesIO()
        image.save(buffer, format="PNG", compress_level=1)
        with self.lock:
            self.start()
            self.process.stdin.write(base64.b64encode(buffer.getvalue()).decode() + "\n")
            self.process.stdin.flush()
            answer = json.loads(self.process.stdout.readline() or "{}", strict=False)
        if isinstance(answer, dict):
            if "error" in answer:
                raise OSError(answer["error"])
            answer = [answer] if answer else []
        return parse(answer, origin)

    def close(self):
        if self.process:
            try:
                self.process.kill()
            except OSError:
                pass
            self.process = None


def parse(lines, origin=(0, 0)):
    ox, oy = origin
    found = []
    for line in lines:
        words = line.get("words") or []
        if words and not isinstance(words[0], list):
            words = [words]  # PowerShell flattens a one-word line
        boxes = [w[1:5] for w in words if isinstance(w, list) and len(w) == 5]
        text = " ".join(str(line.get("text") or "").split())
        if not text or not boxes:
            continue
        left = min(x for x, y, w, h in boxes)
        top = min(y for x, y, w, h in boxes)
        right = max(x + w for x, y, w, h in boxes)
        bottom = max(y + h for x, y, w, h in boxes)
        found.append(Line(text[:160], (ox + left, oy + top, ox + right, oy + bottom)))
    return found
