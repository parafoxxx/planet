"""Open anyone's WhatsApp chat by the name saved on your phone.

Uses WhatsApp Web's own search, like a person would: find or open the WhatsApp Web tab,
type the name in “Search or start a new chat”, press Enter, then check that the message
box now reads “Type a message to <name>”. A message is typed but never sent.
"""
import re
import time
from pathlib import Path

from _ctypes import COMError

from . import control
from .apps import Clarify, chrome_tab, launch

WEB = "https://web.whatsapp.com/"
LOAD = 45                    # seconds WhatsApp Web may take to show the chat list
SEARCH_LABEL = "search"      # “Search or start a new chat”
COMPOSER_LABEL = "type a message"  # “Type a message to Mukund”
TITLE = re.compile(r"(?:\(\d+\)\s*)?(?:whatsapp(?:\s+web)?|web\.whatsapp\.com)", re.I)


def search_name(name):
    """The name as WhatsApp likely stores it: “मुकुंद” → “Mukund”, “Mukund's” → “Mukund”."""
    from ..planner.script import to_roman
    name = re.sub(r"(?:'s|’s)$", "", " ".join(name.split()))
    if re.search(r"[ऀ-ॿ]", name):
        name = to_roman(name).title()
    return name[:60].strip()


def browser_of(path):
    """chrome.exe path → "chrome"; None when no browser was named."""
    if not path:
        return None
    exe = Path(str(path)).name.casefold()
    return next((name for name, file in control.BROWSERS.items() if file == exe), None)


def wait(check, seconds, step=0.5):
    """Call check until it returns something, or give up after the given seconds."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            value = check()
        except Exception:  # the page may be reloading
            value = None
        if value or time.monotonic() >= deadline:
            return value
        time.sleep(step)


def whatsapp_tab(which):
    """(hwnd, tab element) of an open WhatsApp Web tab, the one in front first, or None."""
    types, uia, tabs = control.all_tabs(which)
    hits = [(hwnd, element) for hwnd, element, name in tabs if TITLE.fullmatch(name.strip())]
    hits.sort(key=lambda hit: not control.selected(types, hit[1]))
    return hits[0] if hits else None


def document(hwnd):
    """The WhatsApp page shown in this browser window, or None."""
    types, uia = control._uia()
    condition = uia.CreatePropertyCondition(types.UIA_ControlTypePropertyId, types.UIA_DocumentControlTypeId)
    # Chrome can expose other tabs' pages too, and not always in tab order: pick the WhatsApp one.
    pages = uia.ElementFromHandle(hwnd).FindAll(types.TreeScope_Descendants, condition)
    found = [pages.GetElement(i) for i in range(pages.Length)]
    found = [page for page in found if "whatsapp" in (page.CurrentName or "").casefold()]
    return next((page for page in found if not page.CurrentIsOffscreen), found[0] if found else None)


def text_boxes(hwnd):
    """The text boxes on the WhatsApp page in this window, in page order."""
    types, uia = control._uia()
    page = document(hwnd)
    if not page:
        return []
    condition = uia.CreatePropertyCondition(types.UIA_ControlTypePropertyId, types.UIA_EditControlTypeId)
    found = page.FindAll(types.TreeScope_Descendants, condition)
    return [found.GetElement(i) for i in range(found.Length)]


def labelled(hwnd, label):
    boxes = text_boxes(hwnd)
    found = next((box for box in boxes if label in " ".join(
        (box.CurrentName or "", getattr(box, "CurrentHelpText", "") or "")).casefold()), None)
    if not found and label == SEARCH_LABEL:
        # The search box is an <input>; its label is sometimes blank. The message box never is.
        found = next((box for box in boxes if (getattr(box, "CurrentClassName", "") or "").startswith("html-input")
                      and COMPOSER_LABEL not in (box.CurrentName or "").casefold()), None)
    return found


def use_here(hwnd):
    """“WhatsApp is open in another window”: press its Use here button."""
    types, uia = control._uia()
    page = document(hwnd)
    if not page:
        return False
    button = page.FindFirst(types.TreeScope_Descendants, uia.CreateAndCondition(
        uia.CreatePropertyCondition(types.UIA_ControlTypePropertyId, types.UIA_ButtonControlTypeId),
        uia.CreatePropertyConditionEx(types.UIA_NamePropertyId, "Use here", 1)))
    if not button:
        return False
    button.GetCurrentPattern(types.UIA_InvokePatternId).QueryInterface(types.IUIAutomationInvokePattern).Invoke()
    return True


def search_box(hwnd):
    box = labelled(hwnd, SEARCH_LABEL)
    if not box:
        use_here(hwnd)
    return box


def show(browser_path=None):
    """Open WhatsApp Web, reusing its tab when one is already open."""
    try:
        tab = whatsapp_tab(browser_of(browser_path))
        if tab:
            select_tab(*tab)
            use_here(tab[0])
            return "Switched to WhatsApp"
    except Exception:  # no tab list available: just open it
        pass
    chrome_tab(browser_path, WEB) if browser_path else launch(WEB)
    return "opened"


def result_row(hwnd, words):
    """The first search result, top to bottom, whose name has all these words."""
    try:
        types, uia = control._uia()
        page = document(hwnd)
        if not page:
            return None
        condition = uia.CreatePropertyCondition(types.UIA_LocalizedControlTypePropertyId, "row")
        found = page.FindAll(types.TreeScope_Descendants, condition)
    except (COMError, OSError):
        return None
    rows = []
    for i in range(found.Length):
        try:
            row = found.GetElement(i)
            name = (row.CurrentName or "").casefold()
            if all(w in name for w in words) and not row.CurrentIsOffscreen:
                rows.append((row.CurrentBoundingRectangle.top, i, row))
        except COMError:
            continue
    return min(rows)[2] if rows else None


def chat_with(hwnd, words):
    """The message box, once it belongs to a chat whose name has all these words."""
    box = labelled(hwnd, COMPOSER_LABEL)
    name = (box.CurrentName or "").casefold() if box else ""
    return box if box and all(w in name for w in words) else None


def select_tab(hwnd, element):
    types, _ = control._uia()
    control.focus(hwnd)
    element.GetCurrentPattern(types.UIA_SelectionItemPatternId).QueryInterface(
        types.IUIAutomationSelectionItemPattern).Select()


def open_chat(name, browser_path=None, body=""):
    try:
        return _open_chat(name, browser_path, body)
    except (Clarify, OSError):
        raise
    except Exception as error:  # UI Automation (COM) errors while the page changes
        raise OSError("WhatsApp Web didn't respond") from error


def _open_chat(name, browser_path, body):
    query = search_name(name)
    words = [w for w in re.findall(r"\w+", query.casefold()) if len(w) > 1] or [query.casefold()]
    if not query or query.casefold() in ("me", "myself", "mujhe", "mere"):
        raise Clarify("Save your own WhatsApp number under Me in Contacts, then repeat.")
    which = browser_of(browser_path)
    tab = whatsapp_tab(which)
    if tab:
        select_tab(*tab)  # reuse it: a second WhatsApp Web tab asks to “Use here”
    else:
        chrome_tab(browser_path, WEB) if browser_path else launch(WEB)
        tab = wait(lambda: whatsapp_tab(which), 15)
        if not tab:
            raise Clarify("WhatsApp Web didn't open. Open it once in your browser, then repeat.")
    hwnd = tab[0]
    search = wait(lambda: search_box(hwnd), LOAD)
    if not search:
        raise Clarify("WhatsApp Web isn't ready. Log in by scanning the QR code with your phone, then repeat.")
    box = chat_with(hwnd, words)  # that chat may already be open
    if not box:
        if not control.focus(hwnd):
            raise OSError("Windows refused to switch to the browser")
        search.SetFocus()
        control.press("ctrl+a")
        control.type_unicode(query)
        time.sleep(1.8)  # WhatsApp shows matching chats and contacts as you type
        row = result_row(hwnd, words)
        if row:  # the top match can be another chat (your own chat matches your profile name)
            r = row.CurrentBoundingRectangle
            control.click((r.left + r.right) // 2, (r.top + r.bottom) // 2)
        else:
            control.press("enter")  # opens the top match
        box = wait(lambda: chat_with(hwnd, words), 6)
        if not box:
            control.press("esc")
            raise Clarify(f"I couldn't find “{query}” in your WhatsApp. Say the name as it's saved on your phone.")
    # WhatsApp re-renders the message box just after a chat opens; a stale element fails with COMError.
    for attempt in range(4):
        try:
            box = chat_with(hwnd, words) or box
            who = re.sub(r"^type a message to\s*", "", box.CurrentName or "", flags=re.I).strip() or query
            if not body:
                return f"Opened WhatsApp chat · {who}"
            control.focus(hwnd)
            box.SetFocus()
            break
        except COMError:
            if attempt == 3:
                raise
            time.sleep(0.4)
    control.type_unicode(body, soft_newlines=True)
    return f"Typed your message to {who} · Press Enter in WhatsApp to send"


# Reading: from the chat list only. Opening a chat would mark it read and send blue ticks.
WHEN = re.compile(r"\s+(\d{1,2}:\d{2}\s*(?:am|pm)?|yesterday|today|monday|tuesday|wednesday|thursday|friday|saturday|"
                  r"sunday|\d{1,2}/\d{1,2}/\d{2,4})$", re.I)
UNREAD = re.compile(r"^(\d+)\s+unread\s+messages?\s+", re.I)


STATUS = re.compile(r"\s*\b(?:muted|pinned|archived)\s+chat\b\s*", re.I)
TIME_TOKEN = (r"\d{1,2}:\d{2}\s*(?:am|pm)?|yesterday|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday"
              r"|\d{1,2}/\d{1,2}/\d{2,4}")


def chat_row(row_name, title, status):
    """One chat-list row: “[2 unread messages ]Name 10:42 am” + preview + “[Muted chat]”."""
    full = " ".join((row_name or "").replace("\xa0", " ").split())
    title = " ".join((title or "").replace("\xa0", " ").split())
    flags = " ".join((status or "", title, full[-14:])).casefold()
    title = STATUS.sub(" ", title).strip()
    unread = UNREAD.match(title) or UNREAD.match(full)
    if title and full.startswith(title):
        rest = full[len(title):]
        title = title[unread.end():] if unread and title.startswith(unread[0]) else title
        when = WHEN.search(title)
        name = title[:when.start()] if when else title
        when = when[1] if when else ""
    else:  # the title cell doesn't lead the row: find the time in the row itself
        body = full[unread.end():] if unread else full
        found = re.search(r"\s(" + TIME_TOKEN + r")(?=\s|$)", body, re.I)
        name, when, rest = (body[:found.start()], found[1], body[found.end():]) if found else (title, "", "")
    preview = re.sub(r"\s+:\s+", ": ", STATUS.sub(" ", rest).strip())
    return {"name": name.strip(), "time": when, "unread": int(unread[1]) if unread else 0,
            "preview": preview.lstrip("~").strip(), "pinned": "pinned chat" in flags, "muted": "muted chat" in flags}


def chats(hwnd):
    """The chats WhatsApp shows in its list, top first."""
    types, uia = control._uia()
    page = document(hwnd)
    if not page:
        return []
    kind = types.UIA_ControlTypePropertyId
    grid = page.FindFirst(types.TreeScope_Descendants, uia.CreatePropertyCondition(kind, types.UIA_DataGridControlTypeId))
    if not grid:
        return []
    item = uia.CreatePropertyCondition(kind, types.UIA_DataItemControlTypeId)
    rows = grid.FindAll(types.TreeScope_Children, item)
    found = []
    for i in range(rows.Length):
        row = rows.GetElement(i)
        cells = row.FindAll(types.TreeScope_Descendants, item)
        names = [cells.GetElement(k).CurrentName or "" for k in range(cells.Length)]
        title = names[1] if len(names) > 1 else ""
        status = names[2] if len(names) > 2 else ""
        found.append(chat_row(row.CurrentName, title, status))
    return [chat for chat in found if chat["name"]]


def say(chat, count=False):
    preview = chat["preview"] if len(chat["preview"]) <= 160 else chat["preview"][:157].rstrip() + "…"
    new = f", {chat['unread']} new" if count and chat["unread"] else ""
    when = f" · {chat['time']}" if chat["time"] else ""
    return f"{chat['name']}{new}{when}: {preview or 'a photo or file'}"


def read_messages(which="latest", who="", browser_path=None):
    try:
        return _read_messages(which, who, browser_path)
    except (Clarify, OSError):
        raise
    except Exception as error:  # UI Automation (COM) errors while the page changes
        raise OSError("WhatsApp Web didn't respond") from error


def _read_messages(which, who, browser_path):
    browser = browser_of(browser_path)
    tab = whatsapp_tab(browser)
    if tab:
        select_tab(*tab)  # the browser only shows the page of the tab in front
    else:
        chrome_tab(browser_path, WEB) if browser_path else launch(WEB)
        tab = wait(lambda: whatsapp_tab(browser), 15)
        if not tab:
            raise Clarify("WhatsApp Web didn't open. Open it once in your browser, then repeat.")
    found = wait(lambda: chats(tab[0]), LOAD)
    if not found:
        raise Clarify("WhatsApp Web isn't ready. Log in by scanning the QR code with your phone, then repeat.")
    if who:
        words = [w for w in re.findall(r"\w+", search_name(who).casefold()) if len(w) > 1]
        hits = [c for c in found if words and all(w in c["name"].casefold() for w in words)]
        if not hits:
            raise Clarify(f"I don't see “{search_name(who)}” among your recent WhatsApp chats.")
        return say(hits[0], count=True)
    if which == "unread":
        unread = [c for c in found if c["unread"] and not c["muted"]] or [c for c in found if c["unread"]]
        if not unread:
            return "No unread WhatsApp messages."
        total = len(unread)
        lines = [say(c, count=True) for c in unread[:4]]
        more = f" And {total - 4} more chats." if total > 4 else ""
        head = "1 chat has unread messages. " if total == 1 else f"{total} chats have unread messages. "
        return head + " ".join(line if line[-1] in ".!?…" else line + "." for line in lines) + more
    latest = next((c for c in found if not c["pinned"]), found[0])
    return say(latest, count=True)
