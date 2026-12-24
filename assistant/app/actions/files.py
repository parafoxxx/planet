"""Make folders and files the way Explorer's New menu does. Nothing is ever overwritten or deleted:
a name already taken gets “ (2)”, and an existing folder is reused."""
import ctypes
import os
import re
import shutil
import subprocess
import time
import uuid
from ctypes import wintypes
from pathlib import Path

from .apps import Clarify

KNOWN = {  # Windows known-folder ids: they follow OneDrive and moved folders
    "desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}",
    "documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
    "downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}",
    "music": "{4BD8D571-6D19-48D3-BE97-422220080E43}",
    "videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}",
}
PLACES = {
    "desktop": "desktop", "desk top": "desktop", "डेस्कटॉप": "desktop", "डेस्कटॉप": "desktop", "डेस्कटोप": "desktop",
    "documents": "documents", "document": "documents", "docs": "documents", "my documents": "documents",
    "डॉक्यूमेंट्स": "documents", "डॉक्यूमेंट": "documents",
    "downloads": "downloads", "download": "downloads", "डाउनलोड्स": "downloads", "डाउनलोड": "downloads",
    "pictures": "pictures", "photos": "pictures", "images": "pictures",
    "music": "music", "videos": "videos", "video": "videos",
    "home": "home", "user folder": "home", "my folder": "home",
}
WHERE = {"desktop": "on the Desktop", "documents": "in Documents", "downloads": "in Downloads",
         "pictures": "in Pictures", "music": "in Music", "videos": "in Videos", "home": "in your user folder"}
# “inside that”, “usme”: the folder made (or used) just before
THAT = re.compile(
    r"(?:that|it|this|there|here|same|wahi|usme|usmein|usmai|isme|ismein|uske\s+andar|iske\s+andar|उसमें|उसमे|इसमें|"
    r"इसमे|उसके\s+अंदर|इसके\s+अंदर|वहाँ|वहां|वहीं|wahan|waha|it's|its)"
    r"|(?:(?:that|this|the|same|new|that\s+new|this\s+new|the\s+new|newly\s+(?:made|created)|us|is|उस|इस|usi|उसी)\s+)?"
    r"(?:folder|directory|फोल्डर|फ़ोल्डर)(?:\s+(?:me|mein|में|ke\s+andar|के\s+अंदर))?", re.I)
RECENT_FOR = 15 * 60  # seconds “that folder” keeps meaning the last one
recent = {"path": None, "at": 0.0}

# extension → (what to call it, how it is made)
TYPES = {
    "txt": ("Text Document", "text"), "md": ("Markdown file", "text"), "csv": ("CSV file", "text"),
    "json": ("JSON file", "text"), "html": ("HTML file", "text"), "htm": ("HTML file", "text"),
    "css": ("CSS file", "text"), "js": ("JavaScript file", "text"), "ts": ("TypeScript file", "text"),
    "py": ("Python file", "text"), "java": ("Java file", "text"), "c": ("C file", "text"),
    "cpp": ("C++ file", "text"), "xml": ("XML file", "text"), "log": ("Log file", "text"),
    "yaml": ("YAML file", "text"), "yml": ("YAML file", "text"), "ini": ("INI file", "text"),
    "docx": ("Microsoft Word Document", "template"), "xlsx": ("Microsoft Excel Worksheet", "template"),
    "pptx": ("Microsoft PowerPoint Presentation", "template"),
}
KINDS = {
    "": "txt", "file": "txt", "text": "txt", "txt": "txt", "text file": "txt", "notepad": "txt", "note": "txt",
    "notes": "txt", "note file": "txt", "notepad file": "txt", "plain text": "txt",
    "word": "docx", "doc": "docx", "docx": "docx", "word file": "docx", "word document": "docx", "document": "docx",
    "ms word": "docx", "microsoft word": "docx",
    "excel": "xlsx", "xlsx": "xlsx", "xls": "xlsx", "spreadsheet": "xlsx", "sheet": "xlsx", "excel sheet": "xlsx",
    "excel file": "xlsx", "workbook": "xlsx",
    "powerpoint": "pptx", "ppt": "pptx", "pptx": "pptx", "presentation": "pptx", "slides": "pptx",
    "python": "py", "py": "py", "html": "html", "web page": "html", "webpage": "html", "markdown": "md", "md": "md",
    "csv": "csv", "json": "json", "javascript": "js", "js": "js", "css": "css", "java": "java", "c": "c",
    "c++": "cpp", "cpp": "cpp", "typescript": "ts", "ts": "ts", "xml": "xml", "yaml": "yaml", "log": "log",
}
OPENS_ITSELF = {"txt", "csv", "docx", "xlsx", "pptx"}  # everything else opens in Notepad, never runs
RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


def known_folder(key):
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    if key == "home":
        return home
    value = uuid.UUID(KNOWN[key])
    guid = GUID(value.fields[0], value.fields[1], value.fields[2], (ctypes.c_ubyte * 8)(*value.bytes[8:]))
    found = ctypes.c_wchar_p()
    try:
        shell, ole = ctypes.windll.shell32, ctypes.windll.ole32
        if shell.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(found)) == 0 and found.value:
            path = Path(found.value)
            ole.CoTaskMemFree(found)
            return path
    except (AttributeError, OSError):
        pass
    return home / key.capitalize()


def remember(folder):
    recent["path"], recent["at"] = str(folder), time.monotonic()


def last_folder():
    path = recent["path"]
    if path and time.monotonic() - recent["at"] < RECENT_FOR and Path(path).is_dir():
        return Path(path)
    return None


def place_of(folder):
    for key in (*KNOWN, "home"):
        try:
            if known_folder(key) == folder:
                return key
        except OSError:
            continue
    return None


def label(folder):
    """“on the Desktop”, “in “Projects” on the Desktop”, “in “2024””."""
    folder = Path(folder)
    if folder.anchor and folder == Path(folder.anchor):
        return f"in the {folder.drive.rstrip(':')} drive"
    key = place_of(folder)
    if key:
        return WHERE[key]
    parent = place_of(folder.parent)
    return f"in “{folder.name}”" + (" " + WHERE[parent] if parent and parent != "home" else "")


def unsafe(folder):
    """Never make things inside Windows or program folders."""
    text = str(folder).casefold()
    roots = [os.environ.get("SystemRoot", r"C:\Windows"), os.environ.get("ProgramFiles", r"C:\Program Files"),
             os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), os.environ.get("ProgramData", r"C:\ProgramData")]
    return any(text == r.casefold() or text.startswith(r.casefold() + "\\") for r in roots if r)


def location(where):
    """The folder a request means: a known place, “that folder”, a path, or a folder's name."""
    text = " ".join(str(where or "").replace("/", "\\").split()).strip(" .")
    low = text.casefold()
    low = re.sub(r"^(?:on|in|at|inside|into|within|to|under)\s+", "", low)
    low = re.sub(r"^(?:the|my|a)\s+", "", low)
    low = re.sub(r"\s+(?:pe|par|mein|me|में|पर|पे|ke\s+andar|के\s+अंदर)$", "", low)
    if not low:
        return known_folder("desktop")
    if THAT.fullmatch(low):
        folder = last_folder()
        if folder:
            return folder
        if low == "new folder":
            return named_folder("New folder")
        raise Clarify("Which folder? Say where, like “on the Desktop”.")
    key = PLACES.get(low) or PLACES.get(re.sub(r"\s+(?:folder|फोल्डर|फ़ोल्डर)$", "", low))
    if key:
        return known_folder(key)
    drive = re.fullmatch(r"([a-z])\s*(?::|\s+drive)", low)
    if drive:
        root = Path(drive[1].upper() + ":\\")
        if root.is_dir():
            return root
        raise Clarify(f"There's no {drive[1].upper()} drive on this PC.")
    if re.match(r"^[a-z]:\\", low) or low.startswith("\\\\"):
        path = Path(text)
        if path.is_dir() and unsafe(path):
            raise Clarify("Planet doesn't make things inside Windows or program folders.")
        if path.is_dir():
            return path
        raise Clarify(f"I couldn't find the folder “{text[:60]}”.")
    parts = [p.strip() for p in text.split("\\") if p.strip()]
    first = PLACES.get(parts[0].casefold()) if parts else None
    if first and len(parts) > 1:
        path = known_folder(first).joinpath(*parts[1:])
        if path.is_dir():
            return path
        raise Clarify(f"I couldn't find “{parts[-1][:40]}” {WHERE[first]}.")
    name = re.sub(r"\s+(?:folder|directory|फोल्डर|फ़ोल्डर)$", "", text, flags=re.I).strip()
    return named_folder(name)


def named_folder(name):
    """A folder by name, made just before or sitting on the Desktop, in Documents, Downloads or home."""
    wanted = name.casefold()
    found = []
    folder = last_folder()
    if folder and folder.name.casefold() == wanted:
        return folder
    places = [known_folder(k) for k in ("desktop", "documents", "downloads", "home")]
    if folder:
        places.insert(0, folder)
    for place in places:
        try:
            for entry in os.scandir(place):
                if entry.is_dir() and entry.name.casefold() == wanted and Path(entry.path) not in found:
                    found.append(Path(entry.path))
        except OSError:
            continue
    if len(found) == 1:
        return found[0]
    if found:
        raise Clarify(f"There are {len(found)} folders named “{name[:40]}”, {label(found[0].parent)} and "
                      f"{label(found[1].parent)}. Say which, like “in {name[:40]} on the Desktop”.")
    raise Clarify(f"I couldn't find a folder named “{name[:40]}” on the Desktop, in Documents or in Downloads.")


def safe_name(name):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(name or ""))
    name = " ".join(name.split()).strip(" .")[:120].rstrip(" .")
    if name.split(".")[0].casefold() in RESERVED:
        name = "_" + name
    return name


def free(folder, stem, suffix=""):
    """Explorer's naming: “New folder”, then “New folder (2)”, …"""
    path = folder / (stem + suffix)
    number = 2
    while path.exists():
        path = folder / f"{stem} ({number}){suffix}"
        number += 1
    return path


def create_folder(name, where=""):
    base = location(where)
    if unsafe(base):
        raise Clarify("Planet doesn't make folders inside Windows or program folders.")
    given = safe_name(name)
    if given and (base / given).is_dir():
        remember(base / given)
        return f"“{given}” is already {label(base)} · Using it"
    folder = free(base, given or "New folder")
    folder.mkdir(parents=True)
    remember(folder)
    return f"Created folder “{folder.name}” {label(base)}"


def file_type(name, kind):
    """The extension a request means: from the name (“notes.txt”), else the kind (“word file”)."""
    name = safe_name(name)
    stem, dot, ext = name.rpartition(".")
    if dot and stem and re.fullmatch(r"[A-Za-z][A-Za-z0-9+]{0,4}", ext):
        ext = ext.casefold()
        ext = {"text": "txt", "doc": "docx", "xls": "xlsx", "ppt": "pptx"}.get(ext, ext)
        if ext not in TYPES:
            raise Clarify(f"Planet makes text, Word, Excel, PowerPoint and code files, not .{ext[:5]} files.")
        return stem.strip(), ext
    words = " ".join(str(kind or "").casefold().replace(".", " ").split())
    words = re.sub(r"\s+(?:file|document)$", "", words) if words not in KINDS else words
    ext = KINDS.get(words) or KINDS.get(words.split()[-1] if words else "")
    if not ext:
        raise Clarify(f"Planet makes text, Word, Excel, PowerPoint and code files. Which one is “{str(kind)[:30]}”?")
    return name, ext


def template(ext):
    """The file Explorer's New menu copies for this type, if Office (or another app) registered one."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "." + ext) as key:
            progid = winreg.QueryValue(key, None)
    except OSError:
        progid = ""
    for sub in ([f".{ext}\\{progid}\\ShellNew"] if progid else []) + [f".{ext}\\ShellNew"]:
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, sub) as key:
                try:
                    path = Path(os.path.expandvars(winreg.QueryValueEx(key, "FileName")[0]))
                except OSError:
                    continue
                if not path.is_absolute():
                    path = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "ShellNew" / path
                if path.is_file():
                    return path
        except OSError:
            continue
    return None


def create_file(name, kind="", where="", content=""):
    base = location(where)
    if unsafe(base):
        raise Clarify("Planet doesn't make files inside Windows or program folders.")
    stem, ext = file_type(name, kind)
    title, how = TYPES[ext]
    path = free(base, stem or f"New {title}", "." + ext)
    if how == "template":
        source = template(ext)
        app = title.split()[1]
        if not source:
            raise Clarify(f"{app} isn't installed, so I can't make a .{ext} file. Try a text file instead.")
        if ext in ("pptx","docx") and source.stat().st_size == 0:
            # Some Office installations register a zero-byte Explorer placeholder.
            if ext == "pptx":
                from pptx import Presentation as blank
            else:
                from docx import Document as blank
            with path.open("xb") as output:
                blank().save(output)
        else:
            shutil.copyfile(source, path)
    else:
        text = str(content or "").replace("\r\n", "\n")
        path.write_text(text, encoding="utf-8-sig" if ext == "csv" else "utf-8")
    if ext in OPENS_ITSELF:
        os.startfile(str(path))
    else:  # code files open for editing, never run
        subprocess.Popen(["notepad.exe", str(path)], creationflags=subprocess.CREATE_NO_WINDOW)
    time.sleep(0.2)
    return f"Created “{path.name}” {label(base)} · Opened it"
