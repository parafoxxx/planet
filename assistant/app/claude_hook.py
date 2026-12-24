"""Claude Code event client. Never grant by default. No transcript or log files."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
PIPE = "Planet-" + hashlib.sha256(str(Path.home()).encode()).hexdigest()[:24]
EVENTS = ("PermissionRequest", "Stop", "StopFailure")
SETTINGS = Path.home() / ".claude" / "settings.json"
MAX = 128 * 1024


def command():
    exe = Path(sys.executable).with_name("python.exe")
    return f'"{exe.as_posix()}" -I "{Path(__file__).resolve().as_posix()}"'


def update(settings, enabled):
    hooks = settings.setdefault("hooks", {})
    for event in EVENTS:
        rows = []
        for group in hooks.get(event, []):
            other = [h for h in group["hooks"] if h.get("command") != command()]
            if other:
                rows.append({**group, "hooks": other})
        if enabled:
            rows.append({"hooks": [{"type": "command", "command": command(),
                                    "timeout": 55 if event == "PermissionRequest" else 5}]})
        if rows:
            hooks[event] = rows
        else:
            hooks.pop(event, None)
    if not hooks:
        settings.pop("hooks", None)
    return settings


def installed(path=SETTINGS):
    try:
        obj = json.loads(path.read_text(encoding="utf-8-sig"))
        return not obj.get("disableAllHooks") and all(
            any(h.get("command") == command() for g in obj["hooks"][e] for h in g["hooks"]) for e in EVENTS)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def configure(enabled, path=SETTINGS):
    before = path.read_bytes() if path.exists() else None
    obj = json.loads(before.decode("utf-8-sig")) if before is not None else {}
    if enabled and obj.get("disableAllHooks"):
        raise ValueError("Claude hooks are disabled")
    updated = update(obj, enabled)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf8") as f:
        json.dump(updated, f, ensure_ascii=False, indent=2)
        f.write("\n")
    try:
        if before != (path.read_bytes() if path.exists() else None):
            raise RuntimeError("Settings changed")
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def packet(src):
    event = src.get("hook_event_name")
    if event not in EVENTS:
        return None
    obj = {"event": event, "cwd": src.get("cwd", ""), "session": str(src.get("session_id", ""))[:8]}
    if event == EVENTS[0]:
        if not src.get("tool_name") or not isinstance(src.get("tool_input"), dict):
            return None
        obj.update(tool=src["tool_name"], args=src["tool_input"])
    elif event == "Stop":
        obj["reply"] = str(src.get("last_assistant_message") or "")[:2000]
    else:
        obj["reply"] = str(src.get("error", "Response interrupted"))[:160]
    return obj


def decision(event, choice):
    if event != "PermissionRequest" or choice not in ("allow", "deny"):
        return None
    return {"hookSpecificOutput": {"hookEventName": event, "decision": {"behavior": choice}}}


def send(src, channel=PIPE):
    obj = packet(src)
    if not obj:
        return None
    data = json.dumps(obj).encode("ascii") + b"\n"
    if len(data) > MAX:
        return None
    sys.path.insert(0, str(ROOT / ".packages"))
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtNetwork import QLocalSocket
    app = QCoreApplication.instance() or QCoreApplication([])
    sock = QLocalSocket()
    sock.connectToServer(channel)
    if not sock.waitForConnected(350):
        return None
    sock.write(data)
    sock.flush()
    deadline = time.monotonic() + (47 if obj["event"] == EVENTS[0] else 1)
    while not sock.canReadLine():
        if time.monotonic() >= deadline or not sock.waitForReadyRead(max(1, int(1000*(deadline-time.monotonic())))):
            return None
    return decision(obj["event"], bytes(sock.readLine()).decode("ascii").strip())


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] in ("--install", "--remove"):
        configure(sys.argv[1] == "--install")
        print("Planet hooks enabled:", installed())
    else:
        try:
            output = send(json.loads(sys.stdin.buffer.read(MAX+1).decode("utf8")))
            if output:
                print(json.dumps(output), flush=True)
        except Exception:
            pass  # Leave the request with Claude's native permission UI.

