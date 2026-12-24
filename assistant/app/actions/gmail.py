"""“Gmail kholo aur pehla mail kholo”: open an email in Gmail on the web, by its place in the inbox.

Uses the Gmail tab already open (or opens one), shows the inbox, finds the email rows through UI
Automation and clicks the chosen one. Nothing is read aloud, sent or deleted.
"""
import re
import time

from . import control
from .apps import Clarify

INBOX = "https://mail.google.com/mail/u/0/#inbox"
ROWS = (50029, 50007)          # DataItem (Gmail's inbox rows), then ListItem
LOAD = 20                      # seconds the inbox may take to appear
WORDS = {"first": 1, "1st": 1, "pehla": 1, "pahla": 1, "पहला": 1, "पहली": 1, "top": 1, "latest": 1, "last": 1,
         "newest": 1, "recent": 1, "second": 2, "2nd": 2, "doosra": 2, "dusra": 2, "दूसरा": 2, "दूसरी": 2,
         "third": 3, "3rd": 3, "teesra": 3, "tisra": 3, "तीसरा": 3, "तीसरी": 3}


def position(which):
    """“first”, “2”, “दूसरा” → 1, 2, 2."""
    text = str(which or "1").strip().casefold()
    if text.isdigit():
        return max(1, min(int(text), 20))
    return next((n for word, n in WORDS.items() if re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text)), 1)


def gmail_tab(browser=None):
    types, uia, tabs = control.all_tabs(browser)
    for hwnd, element, name in tabs:
        if re.search(r"(?:^|\s-\s)Gmail$|mail\.google\.com", name, re.I):
            return types, hwnd, element
    return types, None, None


def show_inbox(browser=None):
    """Bring the Gmail tab to the front at the inbox; open Gmail when no tab has it."""
    types, hwnd, element = gmail_tab(browser)
    if not hwnd:
        control.launch_browser(control.browser_name(browser or "") or "chrome", "--new-tab", INBOX)
        for _ in range(30):
            time.sleep(0.3)
            types, hwnd, element = gmail_tab(browser)
            if hwnd:
                break
        if not hwnd:
            raise Clarify("I opened Gmail, but its tab didn't appear. Say it again once it loads.")
    if not control.focus(hwnd):
        raise OSError("Windows refused to switch to the browser")
    element.GetCurrentPattern(types.UIA_SelectionItemPatternId).QueryInterface(
        types.IUIAutomationSelectionItemPattern).Select()
    time.sleep(0.3)
    control.press("ctrl+l")  # show the inbox even if an email or another label is open
    time.sleep(0.15)
    control.type_unicode(INBOX)
    control.press("enter")
    return hwnd


def rows(hwnd):
    """Email rows on screen, top to bottom."""
    types, uia = control._uia()
    root = uia.ElementFromHandle(hwnd)
    for kind in ROWS:
        found = root.FindAll(types.TreeScope_Descendants,
                             uia.CreatePropertyCondition(types.UIA_ControlTypePropertyId, kind))
        items = []
        for i in range(found.Length):
            item = found.GetElement(i)
            try:
                rect = item.CurrentBoundingRectangle
                name = item.CurrentName or ""
            except Exception:  # noqa: BLE001 - a row redrawn while reading
                continue
            if rect.right - rect.left > 300 and rect.bottom - rect.top > 10 and len(name) > 8:
                items.append(((rect.top, rect.left), (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2))
        if items:
            return [(x, y) for _, x, y in sorted(items)]
    return []


def open_email(which="1", browser=None):
    number = position(which)
    hwnd = show_inbox(browser)
    deadline, found = time.monotonic() + LOAD, []
    while time.monotonic() < deadline:
        time.sleep(0.5)
        found = rows(hwnd)
        if len(found) >= number:
            break
    if len(found) < number:
        raise Clarify("Gmail is open, but I couldn't find the inbox emails. Is it still loading?"
                      if not found else f"I can see only {len(found)} emails in the inbox.")
    if control.current_window() != hwnd:
        raise Clarify("Another window came to the front, so I didn't click. Say it again.")
    x, y = found[number - 1]
    control.click(x, y)
    return "Opened the " + {1: "first", 2: "second", 3: "third"}.get(number, f"#{number}") + " email in Gmail"
