"""Launch only app entries registered in the Windows Apps folder."""
import re
import threading
import time

import pythoncom
from win32com.client import Dispatch
from .apps import Clarify

BLOCKED = re.compile(r"\b(uninstall|uninstaller|remove|reset|cleanup|shutdown|restart|setup|installer|repair)\b")
FILLER = {"app", "application", "the", "my", "desktop", "program", "software", "windows", "microsoft"}
_cache = {"time": 0.0, "names": []}
_lock = threading.Lock()


def key(name):
    return " ".join(name.casefold().split())


def _items():
    folder = Dispatch("Shell.Application").NameSpace("shell:AppsFolder")
    return list(folder.Items())


def names():
    """Display names of Start menu apps, cached for two minutes."""
    with _lock:
        if time.monotonic() - _cache["time"] < 120 and _cache["names"]:
            return _cache["names"]
    pythoncom.CoInitialize()
    try:
        found = sorted({key(item.Name) for item in _items() if item.Name})
    except pythoncom.com_error:
        found = []
    finally:
        pythoncom.CoUninitialize()
    with _lock:
        _cache.update(time=time.monotonic(), names=found)
    return found


def best(name, candidates):
    """Pick the Start menu name a spoken app name refers to."""
    if name in candidates:
        return name
    words = [w for w in re.findall(r"[\w+#.]+", name) if w not in FILLER] or name.split()
    if not words:
        return None
    squashed = "".join(words)
    scored = []
    for item in candidates:
        if BLOCKED.search(item):
            continue
        tokens = re.findall(r"[\w+#.]+", item)
        compact = "".join(tokens)
        if all(w in tokens for w in words):
            scored.append((0, len(item), item))
        elif compact == squashed or (len(squashed) >= 4 and compact.startswith(squashed)):
            scored.append((1, len(item), item))
        elif len(words) == 1 and len(words[0]) >= 4 and any(t.startswith(words[0]) for t in tokens):
            scored.append((2, len(item), item))
    if not scored:
        return None
    scored.sort()
    top = [s for s in scored if s[0] == scored[0][0]]
    # Prefer the shortest name: "discord" over "discord ptb".
    if len(top) > 1 and top[0][1] == top[1][1]:
        raise Clarify("Several apps match: " + " / ".join(s[2].title() for s in top[:4]) + ". Which one?")
    return top[0][2]


def installed(name, launch=False):
    """Return the matching Start menu name (truthy) or False. Optionally launch it."""
    name = key(name or "")
    if not name or re.search(r"[\\/:*?<>|\x00]", name) or BLOCKED.search(name):
        return False
    match = best(name, names())
    if not match:
        return False
    if launch:
        pythoncom.CoInitialize()
        try:
            items = [item for item in _items() if key(item.Name) == match]
            if not items:
                return False
            items[0].InvokeVerb()
        except pythoncom.com_error:
            return False
        finally:
            pythoncom.CoUninitialize()
    return match


def start(name):
    if not installed(name, launch=True):
        raise OSError("Windows app unavailable")
    return "opened"
