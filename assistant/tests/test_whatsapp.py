"""Opening anyone's WhatsApp chat by name, against a fake WhatsApp Web page."""
import pytest

from app.actions import apps, control, registry, whatsapp
from app.actions.apps import Clarify
from app.planner.local import local_plan


class Box:
    def __init__(self, page, name, kind=""):
        self.page, self.CurrentName = page, name
        self.CurrentClassName = kind or ("x1hx0egp" if name.startswith("Type a message") else "html-input xdj266r")

    def SetFocus(self):
        self.page.focused = self.CurrentName


class Page:
    """WhatsApp Web as UI Automation sees it: a search box and a message box."""

    def __init__(self, contacts=("Mukund Sharma", "Mummy"), open_chat="Jerry", logged_in=True):
        self.contacts, self.chat, self.logged_in = contacts, open_chat, logged_in
        self.focused, self.search_text, self.typed, self.pressed = None, "", [], []

    def boxes(self):
        if not self.logged_in:
            return []
        boxes = [Box(self, "Search or start a new chat")]
        if self.chat:
            boxes.append(Box(self, f"Type a message to {self.chat}"))
        return boxes

    def type(self, text, soft_newlines=False):
        if self.focused == "Search or start a new chat":
            self.search_text = text
        else:
            self.typed.append((text, soft_newlines))

    def press(self, keys):
        self.pressed.append(keys)
        if keys == "enter" and self.focused == "Search or start a new chat":
            match = next((c for c in self.contacts if self.search_text.casefold() in c.casefold()), None)
            if match:
                self.chat, self.focused = match, None


@pytest.fixture
def web(monkeypatch):
    page = Page()
    state = {"tab": (7, "tab"), "launched": [], "selected": []}
    monkeypatch.setattr(whatsapp, "whatsapp_tab", lambda which: state["tab"])
    monkeypatch.setattr(whatsapp, "text_boxes", lambda hwnd: page.boxes())
    monkeypatch.setattr(whatsapp, "select_tab", lambda hwnd, element: state["selected"].append(hwnd))
    monkeypatch.setattr(whatsapp, "chrome_tab", lambda path, url: state["launched"].append((path, url)))
    monkeypatch.setattr(whatsapp, "launch", lambda url: state["launched"].append((None, url)))
    monkeypatch.setattr(whatsapp, "wait", lambda check, seconds, step=0.5: next(
        (v for v in (check() for _ in range(3)) if v), None))
    monkeypatch.setattr(whatsapp.time, "sleep", lambda s: None)
    monkeypatch.setattr(control, "focus", lambda hwnd: True)
    monkeypatch.setattr(control, "press", page.press)
    monkeypatch.setattr(control, "type_unicode", page.type)
    page.state = state
    return page


def test_opens_any_chat_by_name(web):
    assert whatsapp.open_chat("Mukund") == "Opened WhatsApp chat · Mukund Sharma"
    assert web.state["selected"] == [7] and not web.state["launched"]  # reuses the open WhatsApp tab
    assert web.search_text == "Mukund" and web.pressed == ["ctrl+a", "enter"]


def test_hindi_names_are_searched_in_english_letters(web):
    whatsapp.open_chat("मुकुंद")
    assert web.search_text == "Mukund"


def test_opens_whatsapp_web_when_no_tab_is_open(web, monkeypatch):
    tabs = iter([None, None, (9, "tab")])  # the tab appears a moment after opening
    monkeypatch.setattr(whatsapp, "whatsapp_tab", lambda which: next(tabs))
    assert whatsapp.open_chat("Mukund", r"C:\Chrome\chrome.exe").startswith("Opened WhatsApp chat")
    assert web.state["launched"] == [(r"C:\Chrome\chrome.exe", whatsapp.WEB)] and not web.state["selected"]


def test_unknown_name_stops_without_typing(web):
    with pytest.raises(Clarify, match="couldn't find “Zorro”"):
        whatsapp.open_chat("Zorro", body="hello")
    assert web.chat == "Jerry" and not web.typed and web.pressed[-1] == "esc"


def test_message_is_typed_in_the_right_chat_but_not_sent(web):
    result = whatsapp.open_chat("Mukund", body="Hi\nCall me")
    assert result == "Typed your message to Mukund Sharma · Press Enter in WhatsApp to send"
    assert web.typed == [("Hi\nCall me", True)]  # Shift+Enter for the new line
    assert web.pressed == ["ctrl+a", "enter"]  # no Enter after the message


def test_chat_already_open_skips_the_search(web):
    web.chat = "Mukund Sharma"
    assert whatsapp.open_chat("mukund") == "Opened WhatsApp chat · Mukund Sharma"
    assert web.pressed == [] and web.search_text == ""


def test_search_box_found_while_its_label_is_blank(web, monkeypatch):
    monkeypatch.setattr(whatsapp, "text_boxes", lambda hwnd: [Box(web, ""), Box(web, f"Type a message to {web.chat}")])
    assert whatsapp.labelled(7, whatsapp.SEARCH_LABEL).CurrentName == ""
    monkeypatch.setattr(whatsapp, "text_boxes", lambda hwnd: [Box(web, "Type a message to Jerry")])
    assert whatsapp.labelled(7, whatsapp.SEARCH_LABEL) is None  # never mistake the message box for search
    monkeypatch.setattr(whatsapp, "text_boxes", lambda hwnd: [Box(web, "", kind="x1hx0egp")])
    assert whatsapp.labelled(7, whatsapp.SEARCH_LABEL) is None  # an unknown blank box isn't trusted


def test_open_whatsapp_reuses_the_open_tab(web, monkeypatch, tmp_path):
    chrome = tmp_path / "chrome.exe"
    chrome.touch()
    monkeypatch.setitem(apps.APPS, "chrome", [chrome])
    started = []
    monkeypatch.setattr(apps.os, "startfile", lambda *a: started.append(a))
    text = "Open Chrome and then open web WhatsApp"
    assert registry.execute(local_plan(text), text) == "Done · 2 steps"
    assert web.state["selected"] == [7] and not started and not web.state["launched"]


def test_asks_to_log_in_when_whatsapp_web_is_not_ready(web):
    web.logged_in = False
    with pytest.raises(Clarify, match="QR code"):
        whatsapp.open_chat("Mukund")


def test_myself_still_needs_a_number(web):
    with pytest.raises(Clarify, match="Save a WhatsApp number for Me"):
        apps.whatsapp_chat({"to": "Me"}, "")


def test_automation_errors_become_a_clean_failure(web, monkeypatch):
    def broken(hwnd):
        raise RuntimeError("COM error")
    monkeypatch.setattr(whatsapp, "select_tab", lambda *a: broken(0))
    with pytest.raises(OSError):
        whatsapp.open_chat("Mukund")


def test_the_screenshot_request_now_works(web, monkeypatch, tmp_path):
    """“Open Chrome, then open WhatsApp, and then open Mukund's chat.” with no saved number."""
    chrome = tmp_path / "chrome.exe"
    chrome.touch()
    monkeypatch.setitem(apps.APPS, "chrome", [chrome])
    started = []
    monkeypatch.setattr(apps.os, "startfile", lambda *a: started.append(a))
    text = "Open Chrome, then open WhatsApp, and then open Mukund's chat."
    plan = local_plan(text)
    assert registry.execute(plan, text) == "Opened WhatsApp chat · Mukund Sharma"
    assert not started  # Chrome and WhatsApp were already open: just switch to the tab
    assert [s["result"] for s in plan["actions"]][-1] == "Opened WhatsApp chat · Mukund Sharma"


def test_soft_newlines_press_shift_enter(monkeypatch):
    sent = []
    monkeypatch.setattr(control, "send", lambda inputs: sent.extend(inputs))
    monkeypatch.setattr(control.time, "sleep", lambda s: None)
    control.type_unicode("a\nb", soft_newlines=True)
    keys = [(i.u.ki.wVk, bool(i.u.ki.dwFlags & control.KEYUP)) for i in sent if i.u.ki.wVk]
    assert keys == [(0x10, False), (0x0D, False), (0x0D, True), (0x10, True)]
