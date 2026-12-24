"""Fixed Windows controls: media keys, volume, lock, screenshots, closing apps,
power and new documents. No caller-supplied shell commands or paths."""
import ctypes
import os
import re
import subprocess
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

from .apps import Clarify, canonical

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
KEYUP = 0x0002
focus_until = 0.0
VK = {"mute": 0xAD, "down": 0xAE, "up": 0xAF, "next": 0xB0, "previous": 0xB1,
      "stop": 0xB2, "play_pause": 0xB3, "win": 0x5B, "shift": 0x10, "snapshot": 0x2C,
      "d": 0x44, "m": 0x4D, "tab": 0x09, "a": 0x41, "n": 0x4E}

COMMANDS = {
    "volume_up": "Volume up", "volume_down": "Volume down", "mute": "Mute or unmute",
    "play_pause": "Play / pause", "next_track": "Next track", "previous_track": "Previous track",
    "stop_media": "Stop playback", "lock": "Lock the PC", "screenshot": "Take a screenshot",
    "snip": "Snip part of the screen", "show_desktop": "Show the desktop",
    "task_view": "Show all windows", "brightness_up": "Brightness up",
    "brightness_down": "Brightness down", "quick_settings": "Open quick settings",
    "notifications": "Open notifications", "battery": "Battery status",
    "dark_mode": "Dark mode", "light_mode": "Light mode",
}
SYNONYMS = {
    "volume_increase": "volume_up", "increase_volume": "volume_up", "louder": "volume_up",
    "raise_volume": "volume_up", "turn_up_volume": "volume_up",
    "volume_decrease": "volume_down", "decrease_volume": "volume_down", "lower_volume": "volume_down",
    "quieter": "volume_down", "turn_down_volume": "volume_down",
    "unmute": "mute", "toggle_mute": "mute", "volume_mute": "mute",
    "play": "play_pause", "pause": "play_pause", "resume": "play_pause", "playpause": "play_pause",
    "next": "next_track", "skip": "next_track", "next_song": "next_track",
    "previous": "previous_track", "prev": "previous_track", "previous_song": "previous_track",
    "stop": "stop_media", "lock_pc": "lock", "lock_screen": "lock", "lock_computer": "lock",
    "take_screenshot": "screenshot", "print_screen": "screenshot", "screen_shot": "screenshot",
    "snipping": "snip", "minimize_all": "show_desktop", "desktop": "show_desktop",
    "increase_brightness": "brightness_up", "decrease_brightness": "brightness_down",
    "battery_status": "battery", "battery_level": "battery", "check_battery": "battery",
    "dark_theme": "dark_mode", "night_mode": "dark_mode", "light_theme": "light_mode",
}
POWER = {"shutdown": "Shut down in 15 seconds", "restart": "Restart in 15 seconds",
         "sleep": "Sleep", "sign_out": "Sign out"}
POWER_SYNONYMS = {"shut_down": "shutdown", "power_off": "shutdown", "turn_off": "shutdown",
                  "reboot": "restart", "log_out": "sign_out", "logout": "sign_out",
                  "logoff": "sign_out", "log_off": "sign_out", "signout": "sign_out",
                  "suspend": "sleep"}


def slug(value):
    return re.sub(r"[\s-]+", "_", value.strip().casefold())


def command_name(value):
    """Normalise a control command. Volume and brightness may carry a level, e.g. volume_40."""
    name = slug(value)
    if name == "cancel_timer" or re.fullmatch(r"focus_(?:[1-9]|[1-9]\d|1[01]\d|120)", name):
        return name
    level = re.fullmatch(r"(?:set_)?(volume|brightness)(?:_to)?_(\d{1,3})(?:_?%|_percent)?", name)
    if level:
        if int(level[2]) > 100:
            raise Clarify("Choose a level from 0 to 100.")
        return f"{level[1]}_{int(level[2])}"
    name = SYNONYMS.get(name, name)
    if name not in COMMANDS:
        raise Clarify(f"I can't do “{value[:40]}” yet. Try volume, mute, pause, next, lock or screenshot.")
    return name


def describe_command(value):
    try:
        name = command_name(value)
    except Clarify:
        return value
    if name.startswith("focus_"):
        return f"Focus timer · {name[6:]} min"
    if name == "cancel_timer":
        return "Stop focus timer"
    level = re.fullmatch(r"(volume|brightness)_(\d+)", name)
    return f"Set {level[1]} to {level[2]}%" if level else COMMANDS[name]


def press(*keys):
    for k in keys:
        user32.keybd_event(VK[k], 0, 0, 0)
    for k in reversed(keys):
        user32.keybd_event(VK[k], 0, KEYUP, 0)


def run_powershell(script):
    return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                          capture_output=True, text=True, timeout=10,
                          creationflags=subprocess.CREATE_NO_WINDOW)


def brightness(change=None, level=None):
    if level is None:
        current = run_powershell("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness"
                                 " -ErrorAction Stop | Select-Object -First 1).CurrentBrightness")
        if current.returncode or not current.stdout.strip().isdigit():
            raise OSError("Brightness control unavailable")
        level = int(current.stdout.strip()) + change
    level = max(0, min(100, int(level)))
    result = run_powershell("Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods"
                            f" -ErrorAction Stop | Invoke-CimMethod -MethodName WmiSetBrightness"
                            f" -Arguments @{{Timeout=1;Brightness={level}}}")
    if result.returncode:
        raise OSError("Brightness control unavailable")
    return f"Brightness {level}%"


def control(value):
    global focus_until
    name = command_name(value)
    if name == "cancel_timer":
        focus_until = 0
        return "Focus timer stopped"
    if name.startswith("focus_"):
        minutes = int(name[6:])
        focus_until = time.monotonic() + 60 * minutes
        return f"Focus timer started · {minutes} min"
    level = re.fullmatch(r"(volume|brightness)_(\d+)", name)
    if level and level[1] == "volume":
        target = min(100, int(level[2]))
        try:
            # Exact level, then one volume key so Windows shows its volume indicator at that level.
            from . import mixer
            speakers = mixer.speakers()
            if target >= 2:
                speakers.SetMasterVolumeLevelScalar((target - 2) / 100, None)
                press("up")
            else:
                speakers.SetMasterVolumeLevelScalar(target / 100, None)
            time.sleep(0.15)
            if abs(speakers.GetMasterVolumeLevelScalar() * 100 - target) > 1:
                speakers.SetMasterVolumeLevelScalar(target / 100, None)
            return f"Volume {target}%"
        except Exception:  # COM errors included: fall back to the volume keys
            pass
        # No audio API: each volume key moves 2%. Drop to zero, then step up to the target.
        for _ in range(50):
            press("down")
        for _ in range(round(target / 2)):
            press("up")
        return f"Volume {target}%"
    if level:
        return brightness(level=int(level[2]))
    if name in ("volume_up", "volume_down"):
        for _ in range(5):
            press("up" if name == "volume_up" else "down")
    elif name == "mute":
        press("mute")
    elif name in ("play_pause", "next_track", "previous_track", "stop_media"):
        press({"play_pause": "play_pause", "next_track": "next",
               "previous_track": "previous", "stop_media": "stop"}[name])
    elif name == "lock":
        if not user32.LockWorkStation():
            raise OSError("Lock failed")
    elif name == "screenshot":
        press("win", "snapshot")
        return "Screenshot saved to Pictures › Screenshots"
    elif name == "snip":
        os.startfile("ms-screenclip:")
    elif name == "show_desktop":
        press("win", "d")
    elif name == "task_view":
        press("win", "tab")
    elif name == "quick_settings":
        press("win", "a")
    elif name == "notifications":
        press("win", "n")
    elif name in ("brightness_up", "brightness_down"):
        return brightness(change=10 if name == "brightness_up" else -10)
    elif name == "battery":
        return battery()
    elif name in ("dark_mode", "light_mode"):
        return theme(dark=name == "dark_mode")
    return COMMANDS[name]


class PowerStatus(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]


def battery():
    status = PowerStatus()
    if not kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        raise OSError("Battery status unavailable")
    if status.BatteryFlag & 128 or status.BatteryLifePercent == 255:
        return "No battery · running on mains power"
    text = f"Battery {status.BatteryLifePercent}%"
    if status.ACLineStatus == 1:
        return text + (" · charging" if status.BatteryFlag & 8 else " · plugged in")
    minutes = status.BatteryLifeTime // 60 if status.BatteryLifeTime != 0xFFFFFFFF else None
    return text + (f" · about {minutes // 60} h {minutes % 60} min left" if minutes else "")


PERSONALIZE = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def theme(dark):
    """Switch Windows and apps between dark and light mode."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, PERSONALIZE, 0, winreg.KEY_SET_VALUE) as key:
        for value in ("AppsUseLightTheme", "SystemUsesLightTheme"):
            winreg.SetValueEx(key, value, 0, winreg.REG_DWORD, 0 if dark else 1)
    # Tell open windows the colours changed (WM_SETTINGCHANGE, “ImmersiveColorSet”).
    user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "ImmersiveColorSet", 0x0002, 2000, None)
    return "Dark mode on" if dark else "Light mode on"


def power_name(value):
    name = slug(value)
    name = POWER_SYNONYMS.get(name, name)
    if name not in POWER:
        raise Clarify("Say shut down, restart, sleep or sign out.")
    return name


def power(value):
    name = power_name(value)
    flags = subprocess.CREATE_NO_WINDOW
    if name == "shutdown":
        subprocess.run(["shutdown", "/s", "/t", "15"], check=True, creationflags=flags)
    elif name == "restart":
        subprocess.run(["shutdown", "/r", "/t", "15"], check=True, creationflags=flags)
    elif name == "sign_out":
        subprocess.run(["shutdown", "/l"], check=True, creationflags=flags)
    else:
        ctypes.windll.powrprof.SetSuspendState(False, False, False)
    return POWER[name]


# Process names for apps whose executable differs from their spoken name.
EXES = {
    "chrome": ["chrome.exe"], "edge": ["msedge.exe"], "word": ["winword.exe"],
    "excel": ["excel.exe"], "powerpoint": ["powerpnt.exe"], "outlook": ["outlook.exe", "olk.exe"],
    "vs code": ["code.exe"], "visual studio code": ["code.exe"], "calculator": ["calculatorapp.exe"],
    "paint": ["mspaint.exe"], "settings": ["systemsettings.exe"], "task manager": ["taskmgr.exe"],
    "notepad": ["notepad.exe"], "whatsapp": ["whatsapp.exe", "whatsapp.root.exe"],
    "teams": ["ms-teams.exe", "teams.exe"], "camera": ["windowscamera.exe"],
    "photos": ["photos.exe"], "file explorer": ["explorer.exe"], "spotify": ["spotify.exe"],
    "command prompt": ["cmd.exe", "windowsterminal.exe"], "terminal": ["windowsterminal.exe"],
    "firefox": ["firefox.exe"], "brave": ["brave.exe"], "vlc": ["vlc.exe"],
}
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def process_name(pid):
    handle = kernel32.OpenProcess(0x1000, False, pid)
    if not handle:
        return ""
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return Path(buffer.value).name.casefold()
        return ""
    finally:
        kernel32.CloseHandle(handle)


def process_name_of(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return process_name(pid.value)


def windows():
    """Visible top-level windows as (hwnd, title, class, exe)."""
    found = []

    def visit(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):  # skip owned popups
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if not length:
            return True
        title = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, title, length + 1)
        kind = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, kind, 256)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value != os.getpid():
            found.append((hwnd, title.value, kind.value, process_name(pid.value)))
        return True

    user32.EnumWindows(WNDENUMPROC(visit), 0)
    return found


def matching_windows(name):
    name = canonical(name)
    squashed = re.sub(r"[^\w]", "", name)
    exes = set(EXES.get(name, [])) | {squashed + ".exe"}
    hits = []
    for hwnd, title, kind, exe in windows():
        if exe == "explorer.exe" and kind != "CabinetWClass":
            continue  # never close the taskbar or desktop
        lowered = title.casefold()
        if exe in exes:
            hits.append((hwnd, title))
        elif exe == "applicationframehost.exe" and (lowered == name or lowered.endswith(" - " + name)
                                                     or lowered.startswith(name + " ")):
            hits.append((hwnd, title))
        elif len(squashed) >= 4 and exe.removesuffix(".exe").startswith(squashed):
            hits.append((hwnd, title))
    return hits


def close(name):
    """Ask an app's windows to close. Apps still prompt to save unsaved work."""
    if canonical(name) in ("planet", "para", "lion", "all", "everything", "windows", "all apps", "all windows"):
        raise Clarify("Tell me one app to close, for example “close Chrome”.")
    from . import control
    hits = matching_windows(name)
    if not control.browser_name(canonical(name)):
        # “Close YouTube Music” means its tab: a browser window only matched because of the tab in front.
        browsers = {hwnd for hwnd, _, _ in control.browser_windows()}
        hits = [(hwnd, title) for hwnd, title in hits if hwnd not in browsers]
        if not hits:
            try:
                _, _, tabs = control.all_tabs()
            except Exception:  # noqa: BLE001 - UI Automation unavailable
                tabs = []
            if any(control.tab_matches(name, title) for _, _, title in tabs):
                return control.browser("close_tab", name)
    if not hits:
        raise Clarify(f"I couldn't find an open window or tab for “{name[:40]}”.")
    for hwnd, _ in hits:
        user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    count = len(hits)
    return f"Closed {name.title()}" + (f" · {count} windows" if count > 1 else "")


def documents_folder():
    folder = Path(os.environ.get("USERPROFILE", Path.home())) / "Documents" / "Planet"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def write_document(app, title, content):
    """Create a new document holding the text. Nothing is typed into other windows."""
    app = canonical(app)
    content = content.replace("\r\n", "\n")
    if app in ("word", "microsoft word", "doc", "docx"):
        try:
            import pythoncom
            from win32com.client import Dispatch
            pythoncom.CoInitialize()
            try:
                word = Dispatch("Word.Application")
                word.Visible = True
                doc = word.Documents.Add()
                doc.Content.Text = content
                word.Activate()
                return f"Word document ready · {title} · Not saved yet"
            finally:
                pythoncom.CoUninitialize()
        except Exception:
            pass  # Fall back to a text file below.
    stamp = datetime.now().strftime("%Y-%m-%d %H%M%S")
    safe = re.sub(r"[^\w -]", "", title).strip()[:50] or "Note"
    path = documents_folder() / f"{safe} {stamp}.txt"
    path.write_text(content, encoding="utf-8")
    os.startfile(str(path))
    time.sleep(0.2)
    return f"Saved and opened {path.name} in Documents › Planet"
