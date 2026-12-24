"""Local Windows launch targets. Only these fixed executables can be opened."""
import re
import os
from pathlib import Path

PROGRAMS = Path(os.environ["ProgramFiles"])
X86 = Path(os.environ.get("ProgramFiles(x86)", PROGRAMS))
LOCAL = Path(os.environ["LOCALAPPDATA"])
SYSTEM = Path(os.environ["SystemRoot"]) / "System32"

APPS = {
    **{name: [root / "Microsoft Office" / sub / exe
              for root in (PROGRAMS, X86) for sub in ("root/Office16", "Office16", "Office15")]
       for name, exe in (("word", "WINWORD.EXE"), ("excel", "EXCEL.EXE"),
                         ("powerpoint", "POWERPNT.EXE"), ("outlook", "OUTLOOK.EXE"))},
    "spotify": [Path(os.environ["APPDATA"]) / "Spotify/Spotify.exe",
                LOCAL / "Spotify/Spotify.exe"],
    "chrome": [root / "Google/Chrome/Application/chrome.exe" for root in (PROGRAMS, X86, LOCAL)],
    "vs code": [root / "Microsoft VS Code/Code.exe" for root in (LOCAL / "Programs", PROGRAMS)],
    "edge": [root / "Microsoft/Edge/Application/msedge.exe" for root in (X86, PROGRAMS)],
    "firefox": [root / "Mozilla Firefox/firefox.exe" for root in (PROGRAMS, X86)],
    "brave": [root / "BraveSoftware/Brave-Browser/Application/brave.exe" for root in (PROGRAMS, X86, LOCAL)],
    "opera": [LOCAL / "Programs/Opera/opera.exe", LOCAL / "Programs/Opera GX/opera.exe"],
    "notepad": [SYSTEM / "notepad.exe"],
    "calculator": [SYSTEM / "calc.exe"],
}
SITES = {
    "claude": "https://claude.ai/",
    "chatgpt": "https://chatgpt.com/",
    "gemini": "https://gemini.google.com/",
    "perplexity": "https://www.perplexity.ai/",
    "copilot": "https://copilot.microsoft.com/",
    "github": "https://github.com/",
    "linkedin": "https://www.linkedin.com/",
    "google drive": "https://drive.google.com/",
    "google docs": "https://docs.google.com/",
    "google calendar": "https://calendar.google.com/",
    "whatsapp": "https://web.whatsapp.com/",
    "instagram": "https://www.instagram.com/",
    "gmail": "https://mail.google.com/",
    "google": "https://www.google.com/",
    "youtube": "https://www.youtube.com/",
    "youtube music": "https://music.youtube.com/",
    "spotify": "https://open.spotify.com/",
    "2048": "https://play2048.co/",
}
ALIASES = {
    **{prefix + app: app for app in ("word", "excel", "powerpoint", "outlook")
       for prefix in ("microsoft ", "ms ", "ms", "ms office ", "microsoft office ")},
    "winword": "word", "वर्ड": "word", "एमएस वर्ड": "word", "ms वर्ड": "word",
    "माइक्रोसॉफ्ट वर्ड": "word", "power point": "powerpoint", "ppt": "powerpoint",
    "ms power point": "powerpoint", "microsoft power point": "powerpoint",
    "claude ai": "claude", "claude.ai": "claude", "क्लॉड": "claude", "क्लोड": "claude",
    "anthropic claude": "claude", "chat gpt": "chatgpt", "chatgpt.com": "chatgpt",
    "google gemini": "gemini", "perplexity ai": "perplexity", "git hub": "github",
    "गूगल क्रोम": "chrome", "एज": "edge",
    "web whatsapp": "whatsapp", "web.whatsapp.com": "whatsapp",
    "स्पॉटिफाई": "spotify", "स्पॉटिफ़ाई": "spotify", "spotify music": "spotify",
    "google chrome": "chrome", "क्रोम": "chrome", "microsoft edge": "edge",
    "mozilla firefox": "firefox", "mozilla": "firefox", "फायरफॉक्स": "firefox", "brave browser": "brave",
    "ब्रेव": "brave", "opera gx": "opera", "ओपेरा": "opera",
    "visual studio code": "vs code", "vscode": "vs code", "vs code editor": "vs code",
    "v code": "vs code", "bs code": "vs code", "vs cod": "vs code", "वीएस कोड": "vs code", "बीएस कोड": "vs code",
    "whatsapp web": "whatsapp", "whats app": "whatsapp", "वॉट्सऐप": "whatsapp",
    "व्हाट्सएप": "whatsapp", "व्हाट्सऐप": "whatsapp", "यूट्यूब": "youtube",
    "गूगल": "google", "जीमेल": "gmail", "इंस्टाग्राम": "instagram",
    "2048 game": "2048", "game 2048": "2048", "play2048": "2048", "play2048.co": "2048",
}
SEARCH = {
    "gmail": "https://mail.google.com/mail/u/0/#search/",
    "github": "https://github.com/search?q=",
    "reddit": "https://www.reddit.com/search/?q=",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search=",
    "amazon": "https://www.amazon.in/s?k=",
    "flipkart": "https://www.flipkart.com/search?q=",
    "google maps": "https://www.google.com/maps/search/?api=1&query=",
    "google images": "https://www.google.com/search?tbm=isch&q=",
    "google scholar": "https://scholar.google.com/scholar?q=",
    "stack overflow": "https://stackoverflow.com/search?q=",
    "google": "https://www.google.com/search?q=",
    "bing": "https://www.bing.com/search?q=",
    "youtube": "https://www.youtube.com/results?search_query=",
    "duckduckgo": "https://duckduckgo.com/?q=",
    "youtube music": "https://music.youtube.com/search?q=",
    "spotify": "https://open.spotify.com/search/",
    "linkedin": "https://www.linkedin.com/search/results/all/?keywords=",
    "x": "https://x.com/search?q=",
    "twitter": "https://x.com/search?q=",
    "quora": "https://www.quora.com/search?q=",
    "imdb": "https://www.imdb.com/find/?q=",
    "netflix": "https://www.netflix.com/search?q=",
    "ajio": "https://www.ajio.com/search/?text=",
    "nykaa": "https://www.nykaa.com/search/result/?q=",
    "ebay": "https://www.ebay.com/sch/i.html?_nkw=",
    "maps": "https://www.google.com/maps/search/?api=1&query=",
    "google news": "https://news.google.com/search?q=",
    "pinterest": "https://www.pinterest.com/search/pins/?q=",
    "chatgpt": "https://chatgpt.com/?q=",
    "perplexity": "https://www.perplexity.ai/search?q=",
    "instagram": "https://www.instagram.com/explore/search/keyword/?q=",
    "facebook": "https://www.facebook.com/search/top/?q=",
}

# Windows places and Settings pages. Fixed shell URIs only, never caller-supplied paths.
WINDOWS = Path(os.environ["SystemRoot"])
PLACES = {
    "file explorer": WINDOWS / "explorer.exe",
    "this pc": "shell:MyComputerFolder",
    "recycle bin": "shell:RecycleBinFolder",
    "downloads": "shell:Downloads",
    "documents": "shell:Personal",
    "desktop": "shell:Desktop",
    "pictures": "shell:My Pictures",
    "screenshots": "shell:My Pictures\\Screenshots",
    "videos": "shell:My Video",
    "music folder": "shell:My Music",
    "control panel": "shell:ControlPanelFolder",
    "task manager": SYSTEM / "Taskmgr.exe",
    "command prompt": SYSTEM / "cmd.exe",
    "powershell": SYSTEM / "WindowsPowerShell/v1.0/powershell.exe",
    "registry editor": WINDOWS / "regedit.exe",
    "device manager": "devmgmt.msc",
    "disk management": "diskmgmt.msc",
    "services": "services.msc",
    "snipping tool": "ms-screenclip:",
    "microsoft store": "ms-windows-store:",
    "settings": "ms-settings:",
}
SETTINGS = {
    "bluetooth": "bluetooth", "wifi": "network-wifi", "network": "network",
    "internet": "network", "vpn": "network-vpn", "hotspot": "network-mobilehotspot",
    "airplane mode": "network-airplanemode", "display": "display", "screen": "display",
    "night light": "nightlight", "sound": "sound", "audio": "sound", "volume": "apps-volume",
    "windows update": "windowsupdate", "update": "windowsupdate", "apps": "appsfeatures",
    "installed apps": "appsfeatures", "default apps": "defaultapps", "startup apps": "startupapps",
    "startup": "startupapps", "battery": "batterysaver", "power": "powersleep",
    "notifications": "notifications", "focus": "focus", "do not disturb": "quiethours",
    "personalization": "personalization", "wallpaper": "personalization-background",
    "background": "personalization-background", "themes": "themes", "colors": "colors",
    "dark mode": "colors", "lock screen": "lockscreen", "taskbar": "taskbar",
    "storage": "storagesense", "date and time": "dateandtime", "time": "dateandtime",
    "language": "regionlanguage", "keyboard": "typing", "mouse": "mousetouchpad",
    "touchpad": "devices-touchpad", "printers": "printers", "devices": "devices",
    "privacy": "privacy", "microphone": "privacy-microphone", "camera": "privacy-webcam",
    "location": "privacy-location", "accounts": "yourinfo", "about": "about",
    "multitasking": "multitasking", "clipboard": "clipboard", "accessibility": "easeofaccess",
    "mobile devices": "mobile-devices", "phone link": "mobile-devices",
}
PLACE_ALIASES = {
    "explorer": "file explorer", "files": "file explorer", "my files": "file explorer",
    "windows explorer": "file explorer", "folder": "file explorer", "folders": "file explorer",
    "my computer": "this pc", "computer": "this pc", "my pc": "this pc", "this computer": "this pc",
    "recycle bill": "recycle bin", "recycling bin": "recycle bin", "trash": "recycle bin",
    "bin": "recycle bin", "dustbin": "recycle bin", "रीसायकल बिन": "recycle bin",
    "download": "downloads", "my downloads": "downloads", "download folder": "downloads",
    "document": "documents", "my documents": "documents", "photos folder": "pictures",
    "my pictures": "pictures", "screenshot folder": "screenshots", "my videos": "videos",
    "cmd": "command prompt", "terminal": "command prompt", "windows terminal": "command prompt",
    "task manger": "task manager", "taskmgr": "task manager", "regedit": "registry editor",
    "store": "microsoft store", "windows settings": "settings", "setting": "settings",
    "pc settings": "settings", "सेटिंग्स": "settings", "सेटिंग": "settings",
    "screen snip": "snipping tool", "snip": "snipping tool", "wi-fi": "wifi", "wi fi": "wifi",
}
# Websites used when no desktop app with that name is installed.
WEB_APPS = {
    "discord": "https://discord.com/app",
    "telegram": "https://web.telegram.org/",
    "netflix": "https://www.netflix.com/",
    "prime video": "https://www.primevideo.com/",
    "hotstar": "https://www.hotstar.com/",
    "twitter": "https://x.com/",
    "x": "https://x.com/",
    "facebook": "https://www.facebook.com/",
    "reddit": "https://www.reddit.com/",
    "wikipedia": "https://www.wikipedia.org/",
    "amazon": "https://www.amazon.in/",
    "flipkart": "https://www.flipkart.com/",
    "google maps": "https://www.google.com/maps",
    "maps": "https://www.google.com/maps",
    "google translate": "https://translate.google.com/",
    "translate": "https://translate.google.com/",
    "google meet": "https://meet.google.com/",
    "zoom": "https://app.zoom.us/wc",
    "teams": "https://teams.microsoft.com/",
    "outlook": "https://outlook.live.com/",
    "notion": "https://www.notion.so/",
    "canva": "https://www.canva.com/",
    "figma": "https://www.figma.com/",
    "stack overflow": "https://stackoverflow.com/",
    "google photos": "https://photos.google.com/",
    "google sheets": "https://sheets.google.com/",
    "google slides": "https://slides.google.com/",
    "google keep": "https://keep.google.com/",
    "pinterest": "https://www.pinterest.com/",
    "snapchat": "https://web.snapchat.com/",
    "jiocinema": "https://www.jiocinema.com/",
    "irctc": "https://www.irctc.co.in/",
}


def place(name):
    """Return the shell target for a Windows place or Settings page, if any."""
    name = " ".join(name.casefold().replace("’", "'").split())
    for prefix in ("the ", "my ", "open "):
        name = name.removeprefix(prefix)
    drive = re.fullmatch(r"([a-z])\s*(?::\\?|\s*drive|\s*ड्राइव)", name)
    if drive and os.path.isdir(drive[1].upper() + ":\\"):
        return drive[1].upper() + ":\\"  # “d drive” is D:\
    for candidate in (name, name.removesuffix(" folder"), name.removesuffix(" app")):
        candidate = PLACE_ALIASES.get(candidate, candidate)
        if candidate in PLACES:
            return PLACES[candidate]
    words = name.replace("windows ", "", 1) if name.startswith("windows ") and name != "windows update" else name
    for suffix in (" settings", " setting", " ki settings", " की सेटिंग्स", " सेटिंग्स"):
        if words.endswith(suffix):
            words = words.removesuffix(suffix)
            break
    else:
        if words.startswith("settings "):
            words = words.removeprefix("settings ").removeprefix("for ")
        elif words not in ("bluetooth", "wifi", "wi-fi", "wi fi", "hotspot", "vpn", "night light", "windows update"):
            return None
    words = PLACE_ALIASES.get(words, words)
    if words in SETTINGS:
        return "ms-settings:" + SETTINGS[words]
    return None

BROWSER_NAMES = ("chrome", "edge", "firefox", "brave", "opera")
