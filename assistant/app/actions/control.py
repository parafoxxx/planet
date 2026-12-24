"""Control what is on screen: browser tabs in any browser, app windows, typing,
keyboard shortcuts and opening files by name."""
import ctypes
import os
import re
import subprocess
import time
from ctypes import wintypes
from pathlib import Path

from .apps import Clarify, canonical
from . import system
from .targets import APPS

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetTopWindow.restype = wintypes.HWND
user32.GetTopWindow.argtypes = [wintypes.HWND]
user32.GetWindow.restype = wintypes.HWND
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]

# ---------------------------------------------------------------- keyboard

ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


KEYUP, UNICODE, EXTENDED = 0x0002, 0x0004, 0x0001
VK = {"ctrl": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "enter": 0x0D, "tab": 0x09, "esc": 0x1B,
      "space": 0x20, "backspace": 0x08, "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
      "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
      "plus": 0xBB, "minus": 0xBD, "comma": 0xBC, "period": 0xBE, "slash": 0xBF, "printscreen": 0x2C,
      "capslock": 0x14, "menu": 0x5D}
VK.update({f"f{n}": 0x6F + n for n in range(1, 25)})
VK.update({c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"})
EXTENDED_KEYS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B, 0x5D}
KEY_WORDS = {"control": "ctrl", "cntrl": "ctrl", "windows": "win", "window": "win", "start": "win",
             "escape": "esc", "return": "enter", "del": "delete", "page down": "pagedown",
             "page up": "pageup", "pgdn": "pagedown", "pgup": "pageup", "arrow up": "up",
             "up arrow": "up", "arrow down": "down", "down arrow": "down", "arrow left": "left",
             "left arrow": "left", "arrow right": "right", "right arrow": "right", "=": "plus",
             "-": "minus", "print screen": "printscreen", "caps lock": "capslock",
             "spacebar": "space", "back space": "backspace", "एंटर": "enter", "इंटर": "enter"}


def send(inputs):
    array = (INPUT * len(inputs))(*inputs)
    if user32.SendInput(len(inputs), array, ctypes.sizeof(INPUT)) != len(inputs):
        raise OSError("Keyboard input was blocked")


def click(x, y):
    """A left click at screen point (x, y)."""
    if not user32.SetCursorPos(int(x), int(y)):
        raise OSError("Windows blocked the pointer")
    time.sleep(0.05)
    send([INPUT(type=0, u=_INPUTUNION(mi=MOUSEINPUT(dwFlags=0x0002))),   # left down
          INPUT(type=0, u=_INPUTUNION(mi=MOUSEINPUT(dwFlags=0x0004)))])  # left up


def key_input(vk, up=False):
    flags = (KEYUP if up else 0) | (EXTENDED if vk in EXTENDED_KEYS else 0)
    return INPUT(type=1, u=_INPUTUNION(ki=KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)))


def parse_keys(value):
    """“ctrl+shift+t, enter” → [[ctrl, shift, t], [enter]]."""
    text = " ".join(value.casefold().replace("dabao", "").replace("दबाओ", "").split())
    text = re.sub(r"\+\s*\+", "+plus", text)  # “ctrl++” is ctrl and the plus key; “alt + tab” is a combo
    for words, key in sorted(KEY_WORDS.items(), key=lambda kv: -len(kv[0])):
        text = re.sub(r"(?<![\w])" + re.escape(words) + r"(?![\w])", key, text)
    combos = []
    for chunk in re.split(r"\s*(?:,|;|\bthen\b|\band\s+then\b|\bphir\b)\s*", text):
        keys = [k for k in re.split(r"\s*\+\s*|\s+", chunk.strip()) if k and k not in ("key", "keys", "button", "press")]
        if not keys:
            continue
        if any(k not in VK for k in keys) or len(keys) > 4:
            raise Clarify(f"I don't know the key “{chunk[:30]}”. Try something like ctrl+s or enter.")
        combos.append([VK[k] for k in keys])
    if not combos or len(combos) > 10:
        raise Clarify("Which keys should I press? For example ctrl+s.")
    return combos


def press(value):
    for combo in parse_keys(value) if isinstance(value, str) else [value]:
        send([key_input(vk) for vk in combo] + [key_input(vk, True) for vk in reversed(combo)])
        time.sleep(0.05)


def type_unicode(text, soft_newlines=False):
    """Type text as real keystrokes. soft_newlines uses Shift+Enter for line breaks, for chat
    boxes where Enter would send."""
    # One character per SendInput, paced. Sent as one burst, WinUI apps (Windows 11 Notepad)
    # drop or repeat Unicode key packets: “200 ki chai” arrived as “200 iiiiiii”.
    gap = 0.012 if len(text) <= 300 else 0.004
    for ch in text.replace("\r\n", "\n"):
        if ch == "\n":
            enter = [key_input(0x0D), key_input(0x0D, True)]
            send([key_input(0x10)] + enter + [key_input(0x10, True)] if soft_newlines else enter)
            time.sleep(gap)
            continue
        encoded = ch.encode("utf-16-le")
        code_units = [int.from_bytes(encoded[i:i + 2], "little") for i in range(0, len(encoded), 2)]
        inputs = []
        for up in (False, True):
            for unit in code_units:  # a surrogate pair goes down together, then up together
                inputs.append(INPUT(type=1, u=_INPUTUNION(ki=KEYBDINPUT(
                    wVk=0, wScan=unit, dwFlags=UNICODE | (KEYUP if up else 0), time=0, dwExtraInfo=0))))
        send(inputs)
        time.sleep(gap)


# ---------------------------------------------------------------- windows

def own(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value == os.getpid()


def usable(hwnd):
    if not hwnd or not user32.IsWindowVisible(hwnd) or own(hwnd):
        return False
    if user32.GetWindowLongW(hwnd, -20) & 0x80:  # WS_EX_TOOLWINDOW
        return False
    cloaked = ctypes.c_int(0)
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    if cloaked.value:
        return False
    kind = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, kind, 256)
    if kind.value in ("Shell_TrayWnd", "Progman", "WorkerW", "Shell_SecondaryTrayWnd"):
        return False
    return user32.GetWindowTextLengthW(hwnd) > 0


def current_window():
    """The window the user is working in, ignoring Planet's own panel."""
    fg = user32.GetForegroundWindow()
    if usable(fg):
        return fg
    hwnd = user32.GetTopWindow(None)
    while hwnd:
        if usable(hwnd):
            return hwnd
        hwnd = user32.GetWindow(hwnd, 2)  # GW_HWNDNEXT
    return None


def title(hwnd):
    length = user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def focus(hwnd):
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    if user32.GetForegroundWindow() == hwnd:
        return True
    foreground = user32.GetForegroundWindow()
    theirs = user32.GetWindowThreadProcessId(foreground, None) if foreground else 0
    mine = kernel32.GetCurrentThreadId()
    attached = bool(theirs and theirs != mine and user32.AttachThreadInput(mine, theirs, True))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(mine, theirs, False)
    if user32.GetForegroundWindow() != hwnd:
        # Windows only lets the active app change focus. A key press lifts that lock.
        user32.keybd_event(0x12, 0, 0, 0)
        user32.SetForegroundWindow(hwnd)
        user32.keybd_event(0x12, 0, 2, 0)
    for _ in range(10):
        if user32.GetForegroundWindow() == hwnd:
            time.sleep(0.08)
            return True
        time.sleep(0.03)
    return False


def focus_current():
    hwnd = current_window()
    if not hwnd or not focus(hwnd):
        raise Clarify("Click the window you want me to use, then ask again.")
    return hwnd


def find_windows(name):
    hits = [hwnd for hwnd, _ in system.matching_windows(name)]
    if not hits:
        raise Clarify(f"I couldn't find an open window for “{name[:40]}”.")
    return hits


WINDOW_COMMANDS = {"minimize", "maximize", "restore", "focus", "snap_left", "snap_right", "close",
                   "fullscreen", "minimize_others"}
WINDOW_SYNONYMS = {"minimise": "minimize", "hide": "minimize", "maximise": "maximize", "max": "maximize",
                   "switch": "focus", "switch_to": "focus", "show": "focus", "open": "focus", "bring": "focus",
                   "activate": "focus", "left": "snap_left", "right": "snap_right", "unminimize": "restore",
                   "full_screen": "fullscreen", "quit": "close", "exit": "close"}


def window(command, target=""):
    command = re.sub(r"[\s-]+", "_", command.strip().casefold())
    command = WINDOW_SYNONYMS.get(command, command)
    if command not in WINDOW_COMMANDS:
        raise Clarify("I can minimise, maximise, restore, switch to, snap or close a window.")
    target = target.strip()
    if command == "close":
        return system.close(target) if target else _close(current_window())
    if command == "minimize_others":
        keep = find_windows(target)[0] if target else current_window()
        for hwnd, *_ in system.windows():
            if hwnd != keep and usable(hwnd):
                user32.ShowWindow(hwnd, 6)
        return "Minimised other windows"
    try:
        hwnds = find_windows(target) if target else [current_window()]
    except Clarify:
        if command == "focus":
            return browser("switch_tab", target)  # “switch to WhatsApp” may mean a browser tab
        raise
    if not hwnds[0]:
        raise Clarify("Which window? Say the app name.")
    name = target.title() if target else title(hwnds[0])[:40]
    if command == "minimize":
        for hwnd in hwnds:
            user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
        return f"Minimised {name}"
    hwnd = hwnds[0]
    if command == "maximize":
        user32.ShowWindow(hwnd, 3)
        focus(hwnd)
        return f"Maximised {name}"
    if command == "restore":
        user32.ShowWindow(hwnd, 9)
        focus(hwnd)
        return f"Restored {name}"
    if not focus(hwnd):
        raise OSError("Windows refused to switch windows")
    if command == "snap_left":
        press([VK["win"], VK["left"]])
    elif command == "snap_right":
        press([VK["win"], VK["right"]])
    elif command == "fullscreen":
        press([VK["f11"]])
    return {"focus": f"Switched to {name}", "snap_left": f"Snapped {name} left",
            "snap_right": f"Snapped {name} right", "fullscreen": f"Full screen · {name}"}[command]


def _close(hwnd):
    if not hwnd:
        raise Clarify("Which window should I close?")
    name = title(hwnd)[:40]
    user32.PostMessageW(hwnd, 0x0010, 0, 0)
    return f"Closed {name}"


def type_text(text):
    focus_current()
    type_unicode(text)
    return f"Typed {len(text)} characters"


def press_keys(keys):
    combos = parse_keys(keys)  # validate before touching any window
    focus_current()
    for combo in combos:
        press(combo)
    return "Pressed " + keys.strip()


# ---------------------------------------------------------------- browsers

BROWSERS = {"chrome": "chrome.exe", "edge": "msedge.exe", "firefox": "firefox.exe",
            "brave": "brave.exe", "opera": "opera.exe"}
PRIVATE = {"chrome": "--incognito", "edge": "--inprivate", "brave": "--incognito",
           "firefox": "-private-window", "opera": "--private"}
NEW_WINDOW = {"firefox": "-new-window"}
KEYS = {
    "new_tab": "ctrl+t", "close_tab": "ctrl+w", "next_tab": "ctrl+tab", "previous_tab": "ctrl+shift+tab",
    "reopen_tab": "ctrl+shift+t", "back": "alt+left", "forward": "alt+right", "refresh": "f5",
    "hard_refresh": "ctrl+f5", "scroll_down": "pagedown", "scroll_up": "pageup", "top": "home",
    "bottom": "end", "zoom_in": "ctrl+plus", "zoom_out": "ctrl+minus", "zoom_reset": "ctrl+0",
    "fullscreen": "f11", "bookmark": "ctrl+d", "history": "ctrl+h", "downloads": "ctrl+j",
    "close_window": "ctrl+shift+w", "find": "ctrl+f", "address_bar": "ctrl+l", "print": "ctrl+p",
    "save_page": "ctrl+s", "stop": "esc",
}
# Keys that make sense in whatever app is in front, not only a browser.
ANY_WINDOW = {"scroll_down", "scroll_up", "top", "bottom", "zoom_in", "zoom_out", "zoom_reset", "find",
              "print", "save_page", "fullscreen", "refresh"}
BROWSER_COMMANDS = set(KEYS) | {"switch_tab", "list_tabs", "close_other_tabs", "new_window", "incognito", "split",
                                "minimize", "maximize", "restore"}
BROWSER_SYNONYMS = {
    "side_by_side": "split", "split_screen": "split", "split_view": "split", "minimise": "minimize",
    "open_tab": "new_tab", "add_tab": "new_tab", "close": "close_tab", "close_this_tab": "close_tab",
    "switch": "switch_tab", "go_to_tab": "switch_tab", "goto_tab": "switch_tab", "focus_tab": "switch_tab",
    "open_tab_named": "switch_tab", "next": "next_tab", "previous": "previous_tab", "prev_tab": "previous_tab",
    "restore_tab": "reopen_tab", "undo_close_tab": "reopen_tab", "go_back": "back", "go_forward": "forward",
    "reload": "refresh", "scroll": "scroll_down", "page_down": "scroll_down", "page_up": "scroll_up",
    "scroll_to_top": "top", "scroll_to_bottom": "bottom", "zoom": "zoom_in", "private": "incognito",
    "private_window": "incognito", "incognito_window": "incognito", "inprivate": "incognito",
    "tabs": "list_tabs", "show_tabs": "list_tabs", "close_others": "close_other_tabs",
    "close_all_other_tabs": "close_other_tabs", "search_page": "find", "find_on_page": "find",
}


def _uia():
    import comtypes
    import comtypes.client
    comtypes.CoInitialize()
    comtypes.client.GetModule("UIAutomationCore.dll")
    from comtypes.gen import UIAutomationClient as uia_types
    return uia_types, comtypes.client.CreateObject(uia_types.CUIAutomation, interface=uia_types.IUIAutomation)


def browser_name(value):
    name = canonical(value or "")
    name = {"google chrome": "chrome", "microsoft edge": "edge", "mozilla firefox": "firefox",
            "firefox browser": "firefox", "brave browser": "brave"}.get(name, name)
    return name if name in BROWSERS else None


def browser_windows(browser=None):
    exes = {BROWSERS[browser]} if browser else set(BROWSERS.values())
    return [(hwnd, name, exe) for hwnd, name, kind, exe in system.windows()
            if exe in exes and kind in ("Chrome_WidgetWin_1", "MozillaWindowClass")]


def all_tabs(browser=None):
    """(window, tab element, tab name) for every open tab, top window first."""
    types, uia = _uia()
    condition = uia.CreatePropertyCondition(types.UIA_ControlTypePropertyId, types.UIA_TabItemControlTypeId)
    found = []
    for hwnd, _, _ in browser_windows(browser):
        try:
            items = uia.ElementFromHandle(hwnd).FindAll(types.TreeScope_Descendants, condition)
        except Exception:
            continue
        walker = uia.ControlViewWalker
        try:
            top = win32_rect(hwnd)[1]
            strip = top + round(110 * user32.GetDpiForWindow(hwnd) / 96)
        except Exception:
            top = strip = None
        for i in range(items.Length):
            element = items.GetElement(i)
            if in_page(types, walker, element) or (strip is not None and element.CurrentBoundingRectangle.top > strip):
                continue  # a web page's own tabs (“Temperature”, “Keep”, “All”) are not browser tabs
            found.append((hwnd, element, element.CurrentName or ""))
    return types, uia, found


def in_page(types, walker, element):
    """True for a tab inside web content: some ancestor is the page's document."""
    try:
        node = walker.GetParentElement(element)
        for _ in range(40):
            if not node:
                return False
            if node.CurrentControlType == types.UIA_DocumentControlTypeId:
                return True
            node = walker.GetParentElement(node)
    except Exception:
        return False
    return False


def win32_rect(hwnd):
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom


def tab_matches(target, name):
    target = re.sub(r"(?<!\S)(?:the|tab|tabs|wala|wali|wale|ka|ki|ke|wa|page|website|site|वाला|वाली|वाले|का|की|के|टैब)(?!\S)",
                    " ", target.casefold())
    words = [w for w in re.findall(r"[\w.]+", target) if w]
    lowered = re.sub(r"^\(\d+\)\s*", "", name.casefold())
    if not words:
        return False
    return all(w in lowered for w in words) or "".join(words) in re.sub(r"[^\w]", "", lowered)


def selected(types, element):
    try:
        pattern = element.GetCurrentPattern(types.UIA_SelectionItemPatternId)
        return bool(pattern.QueryInterface(types.IUIAutomationSelectionItemPattern).CurrentIsSelected)
    except Exception:
        return False


def close_tab_element(types, uia, element, hwnd=None):
    """Click the tab's own Close button. Chrome hides it on background tabs (a playing tab shows only
    “Mute tab”), so otherwise select the tab and press Ctrl+W in its window."""
    try:
        buttons = element.FindAll(types.TreeScope_Descendants, uia.CreatePropertyCondition(
            types.UIA_ControlTypePropertyId, types.UIA_ButtonControlTypeId))
        for i in range(buttons.Length):
            button = buttons.GetElement(i)
            if re.match(r"close|बंद", button.CurrentName or "", re.I):
                button.GetCurrentPattern(types.UIA_InvokePatternId).QueryInterface(
                    types.IUIAutomationInvokePattern).Invoke()
                return
        element.GetCurrentPattern(types.UIA_SelectionItemPatternId).QueryInterface(
            types.IUIAutomationSelectionItemPattern).Select()
    except Exception as error:  # noqa: BLE001 - a stale tab element raises COMError
        raise OSError(f"Couldn't reach the tab: {error}") from error
    if hwnd and not focus(hwnd):
        raise OSError("Windows refused to switch to the browser")
    time.sleep(0.15)
    press("ctrl+w")


def launch_browser(browser, flag, url=""):
    name = browser or "chrome"
    if name not in APPS:
        raise Clarify(f"I can't find {name.title()} on this PC.")
    path = next((p for p in APPS[name] if p.is_file()), None)
    if not path:
        raise Clarify(f"I can't find {name.title()} on this PC.")
    subprocess.Popen([str(path), flag] + ([url] if url else []), close_fds=True)


def split(which=None, url=""):
    """This browser window on the left half, a new window of it on the right."""
    windows = browser_windows(which)
    if not windows:
        raise Clarify("No browser window is open." if not which else f"{which.title()} isn't open.")
    hwnd, _, exe = windows[0]
    name = which or browser_name(exe.removesuffix(".exe").replace("msedge", "edge")) or "chrome"
    if not focus(hwnd):
        raise OSError("Windows refused to switch to the browser")
    user32.ShowWindow(hwnd, 9)  # out of full screen first, or Win+Left does nothing
    time.sleep(0.2)
    press([VK["win"], VK["left"]])
    time.sleep(0.5)
    press([VK["esc"]])  # dismiss Snap Assist's picker
    before = {h for h, _, _ in browser_windows(name)}
    launch_browser(name, NEW_WINDOW.get(name, "--new-window"), url or "")
    fresh = None
    for _ in range(30):
        time.sleep(0.2)
        fresh = next((h for h, _, _ in browser_windows(name) if h not in before), None)
        if fresh:
            break
    if not fresh:
        return f"Moved {name.title()} left · the new window didn't appear"
    time.sleep(0.4)
    if focus(fresh):
        user32.ShowWindow(fresh, 9)
        time.sleep(0.2)
        press([VK["win"], VK["right"]])
        time.sleep(0.4)
        press([VK["esc"]])
    return f"Side by side · new {name.title()} window on the right"


def browser(command, target="", which=""):
    command = re.sub(r"[\s-]+", "_", command.strip().casefold())
    command = BROWSER_SYNONYMS.get(command, command)
    if command not in BROWSER_COMMANDS:
        raise Clarify("I can open, close, switch or reopen tabs, go back, refresh, scroll, zoom or open incognito.")
    which = browser_name(which) if which else None
    target = target.strip()
    if command in ("minimize", "maximize", "restore"):  # the browser's window, not a tab
        windows = browser_windows(which)
        if not windows:
            raise Clarify("No browser window is open.")
        user32.ShowWindow(windows[0][0], {"minimize": 6, "maximize": 3, "restore": 9}[command])
        return {"minimize": "Minimised", "maximize": "Maximised", "restore": "Restored"}[command] + " the browser"
    if command == "split":
        return split(which, target)
    if command in ("incognito", "new_window"):
        name = which or next((browser_name(exe.removesuffix(".exe").replace("msedge", "edge"))
                              for _, _, exe in browser_windows()), "chrome")
        flag = PRIVATE[name] if command == "incognito" else NEW_WINDOW.get(name, "--new-window")
        launch_browser(name, flag)
        return ("Opened a private window" if command == "incognito" else "Opened a new window") + f" in {name.title()}"
    if command in ("switch_tab", "list_tabs", "close_other_tabs") or (command == "close_tab" and target):
        types, uia, tabs = all_tabs(which)
        if not tabs:
            raise Clarify("No browser tabs are open.")
        if command == "list_tabs":
            names = [re.sub(r"^\(\d+\)\s*", "", n)[:45] for _, _, n in tabs]
            return f"{len(names)} tabs open · " + " · ".join(names[:12])
        if command == "close_other_tabs" and target:
            keep = [(h, e) for h, e, n in tabs if tab_matches(target, n)]
            if not keep:
                raise Clarify(f"No open tab matches “{target[:40]}”, so I closed nothing.")
            window_hwnd = keep[0][0]
            others = [e for h, e, n in tabs if h == window_hwnd and not tab_matches(target, n)]
            for element in reversed(others):
                close_tab_element(types, uia, element, window_hwnd)
                time.sleep(0.05)
            return f"Closed {len(others)} tabs · kept {target[:30]}"
        if command == "close_other_tabs":
            window_hwnd = tabs[0][0]
            others = [e for h, e, _ in tabs if h == window_hwnd and not selected(types, e)]
            for element in reversed(others):
                close_tab_element(types, uia, element, window_hwnd)
                time.sleep(0.05)
            return f"Closed {len(others)} other tabs"
        if not target:
            raise Clarify("Which tab? Say part of its title, like “switch to the YouTube tab”.")
        hits = [(h, e, n) for h, e, n in tabs if tab_matches(target, n)]
        if not hits:
            raise Clarify(f"No open tab matches “{target[:40]}”.")
        if command == "switch_tab":
            hwnd, element, name = hits[0]
            focus(hwnd)
            element.GetCurrentPattern(types.UIA_SelectionItemPatternId).QueryInterface(
                types.IUIAutomationSelectionItemPattern).Select()
            return "Switched to " + re.sub(r"^\(\d+\)\s*", "", name)[:50]
        for hwnd, element, _ in reversed(hits):
            close_tab_element(types, uia, element, hwnd)
            time.sleep(0.05)
        first = re.sub(r"^\(\d+\)\s*", "", hits[0][2])[:40]
        return f"Closed {len(hits)} tabs · {first}…" if len(hits) > 1 else f"Closed tab · {first}"
    windows = browser_windows(which)
    here = current_window()
    if (command in ANY_WINDOW and here and not which
            and system.process_name_of(here) not in BROWSERS.values()):
        if not focus(here):
            raise OSError("Windows refused to switch windows")
        press(KEYS[command])
        if command == "find" and target:
            time.sleep(0.15)
            type_unicode(target)
        return command.replace("_", " ").capitalize()
    if not windows:
        if command == "new_tab":
            launch_browser(which, "--new-window" if (which or "chrome") != "firefox" else "-new-window")
            return "Opened the browser"
        raise Clarify("No browser window is open." if not which else f"{which.title()} isn't open.")
    hwnd = windows[0][0]
    if not focus(hwnd):
        raise OSError("Windows refused to switch to the browser")
    press(KEYS[command])
    if command == "find" and target:
        time.sleep(0.15)
        type_unicode(target)
    return {"new_tab": "New tab", "close_tab": "Closed the tab", "next_tab": "Next tab",
            "previous_tab": "Previous tab", "reopen_tab": "Reopened the last closed tab", "back": "Went back",
            "forward": "Went forward", "refresh": "Refreshed", "hard_refresh": "Refreshed",
            "scroll_down": "Scrolled down", "scroll_up": "Scrolled up", "top": "Top of the page",
            "bottom": "Bottom of the page", "zoom_in": "Zoomed in", "zoom_out": "Zoomed out",
            "zoom_reset": "Zoom reset", "fullscreen": "Full screen", "bookmark": "Bookmark this page",
            "history": "History", "downloads": "Downloads", "close_window": "Closed the window",
            "find": "Find on page" + (f" · {target}" if target else ""), "address_bar": "Address bar",
            "print": "Print", "save_page": "Save page", "stop": "Stopped"}[command]


# ---------------------------------------------------------------- files

BLOCKED_TYPES = {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".msi",
                 ".com", ".scr", ".reg", ".hta", ".pif", ".cpl", ".msc", ".jar", ".psm1", ".lnk", ".url"}
FILE_TYPES = {"pdf", "doc", "docx", "ppt", "pptx", "xls", "xlsx", "csv", "txt", "jpg", "jpeg", "png", "mp4",
              "mp3", "zip"}
SKIP_DIRS = {"appdata", "node_modules", ".git", "__pycache__", ".packages", ".venv", "venv", "$recycle.bin",
             "windows", "program files", "program files (x86)", "programdata", ".cache", "site-packages"}


def _indexed(words, folders):
    import win32com.client
    connection = win32com.client.Dispatch("ADODB.Connection")
    connection.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
    try:
        clauses = " AND ".join("System.FileName LIKE '%" + w.replace("'", "''") + "%'" for w in words)
        kind = " AND System.Kind = 'folder'" if folders else ""
        query = ("SELECT TOP 40 System.ItemPathDisplay FROM SystemIndex WHERE " + clauses + kind +
                 " AND System.ItemPathDisplay NOT LIKE '%\\AppData\\%' ORDER BY System.DateModified DESC")
        records = win32com.client.Dispatch("ADODB.Recordset")
        records.Open(query, connection)
        paths = []
        while not records.EOF:
            paths.append(records.Fields.Item("System.ItemPathDisplay").Value)
            records.MoveNext()
        return paths
    finally:
        connection.Close()


def _walk(words, folders, budget=2.5):
    """Search drives the Windows index skips, for a short time."""
    deadline = time.monotonic() + budget
    roots = [Path(f"{d}:/") for d in "DEFGH" if Path(f"{d}:/").exists()]
    found, stack = [], [(r, 0) for r in roots]
    while stack and time.monotonic() < deadline and len(found) < 40:
        folder, depth = stack.pop(0)
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for entry in entries:
            lowered = entry.name.casefold()
            is_dir = entry.is_dir(follow_symlinks=False)
            if all(w in lowered for w in words) and is_dir == folders:
                found.append(entry.path)
            if is_dir and depth < 4 and lowered not in SKIP_DIRS and not lowered.startswith("."):
                stack.append((entry.path, depth + 1))
    return found


SKIP_DIRS = {"$recycle.bin", "system volume information", "windows", "program files", "program files (x86)",
             "programdata", "appdata", "node_modules", ".git", "$windows.~ws", "recovery"}


def plain(text):
    return " ".join(re.sub(r"[_\-.]+", " ", text.casefold()).split())


def scoped(name):
    """(“D:\\”, “koa dhaka”) for “D:\\koa dhaka”, “d drive koa dhaka”, “koa dhaka in d drive”."""
    text = " ".join(name.split())
    m = (re.fullmatch(r"([a-zA-Z]):\\\s*(.+)", text)
         or re.fullmatch(r"([a-zA-Z])\s*(?:drive|ड्राइव)\s+(?:(?:ke\s+andar|के\s+अंदर|mein|में|me|in|ka|ki|ke|का|की|के)\s+)?(.+)", text, re.I))
    if m:
        return m[1].upper() + ":\\", m[2]
    m = re.fullmatch(r"(.+?)\s+(?:in|on|from|inside)\s+(?:the\s+)?([a-zA-Z])\s*(?::|drive|ड्राइव)", text, re.I)
    if m:
        return m[2].upper() + ":\\", m[1]
    return None


def find_within(root, name, folders, depth=4, budget=60000):
    """The best fuzzy match for name under root, breadth first: “koa dhaka” finds KOA_DHAKA."""
    from difflib import SequenceMatcher
    want = plain(re.sub(r"\s+(?:folder|file|फ़ोल्डर|फोल्डर|फाइल|फ़ाइल)$", "", name, flags=re.I))
    best, score, seen = None, 0.0, 0
    level = [Path(root)]
    for _ in range(depth):
        nxt = []
        for folder in level:
            try:
                entries = list(os.scandir(folder))
            except OSError:
                continue
            for entry in entries:
                seen += 1
                try:
                    is_dir = entry.is_dir(follow_symlinks=False)
                except OSError:
                    continue
                if is_dir and entry.name.casefold() not in SKIP_DIRS and not entry.name.startswith("."):
                    nxt.append(entry.path)
                if is_dir != folders:
                    continue
                have = plain(entry.name if folders else Path(entry.name).stem)
                value = 1.0 if have == want else SequenceMatcher(None, want, have).ratio()
                if value > score:
                    best, score = entry.path, value
            if seen > budget:
                break
        if score == 1.0 or seen > budget:
            break
        level = nxt
    return best if score >= 0.8 else None


def open_file(name, kind="file"):
    folders = kind.casefold().startswith(("folder", "dir", "फ़ोल्डर", "फोल्डर"))
    scope = scoped(name)
    if scope and os.path.isdir(scope[0]):
        hit = find_within(scope[0], scope[1], folders)
        if not hit:
            raise Clarify(f"I couldn't find a {'folder' if folders else 'file'} named “{scope[1][:40]}” in {scope[0][:2]}.")
        if not folders and Path(hit).suffix.casefold() in BLOCKED_TYPES:
            raise Clarify("Planet doesn't open programs or scripts by file name.")
        os.startfile(hit)
        return f"Opened {Path(hit).name}"
    words = [w for w in re.findall(r"[\w.-]+", name.casefold())
             if w not in ("file", "folder", "the", "my", "named", "called", "document", "फाइल", "फ़ाइल", "मेरी", "मेरा")]
    if not words:
        raise Clarify("Which file? Say part of its name.")
    try:
        paths = _indexed(words, folders)
    except Exception:
        paths = []
    if not paths:
        paths = _walk(words, folders)
    paths = [p for p in paths if folders or Path(p).suffix.casefold() not in BLOCKED_TYPES]
    if not paths:
        raise Clarify(f"I couldn't find a {'folder' if folders else 'file'} named “{name[:40]}”.")
    types = {"." + w for w in words if w in FILE_TYPES}
    names = [w for w in words if w not in FILE_TYPES] or words
    joined = " ".join(names)

    def rank(path):
        stem, suffix = Path(path).stem.casefold(), Path(path).suffix.casefold()
        return (bool(types) and not any(suffix.startswith(t) for t in types), stem != joined, not stem.startswith(names[0]), len(stem))
    ranked = sorted(paths, key=rank)
    best = ranked[0]
    if Path(best).stem.casefold() != joined and len(paths) >= 5:
        # Only part of many names matched (“new” in new3.jpg): ask rather than open a stranger's pick.
        examples = ", ".join(Path(p).name for p in ranked[:3])
        raise Clarify(f"{len(paths)} {'folders' if folders else 'files'} have “{joined[:40]}” in their name, "
                      f"like {examples}. Say more of the name.")
    os.startfile(best)
    others = len(paths) - 1
    return f"Opened {Path(best).name}" + (f" · {others} other matches" if others else "")
