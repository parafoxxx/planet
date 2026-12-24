import sys
import types

import pytest

from app.actions import system
from app.planner.local import local_plan
from app.planner.script import to_devanagari


def steps(text):
    plan = local_plan(text)
    return [(s["name"], s["args"]) for s in plan["actions"]] if plan else None


@pytest.mark.parametrize("text, command", [
    ("battery kitni hai", "battery"), ("how much battery is left", "battery"), ("check my battery", "battery"),
    ("Laptop-இல் எவ்வளவு battery இருக்கு?", "battery"), ("எவ்வளவு பேட்டரி இருக்கிறது?", "battery"),
    ("what's the battery level", "battery"), ("turn on dark mode", "dark_mode"), ("dark mode on karo", "dark_mode"),
    ("dark mode laga do", "dark_mode"), ("डार्क मोड करो", "dark_mode"), ("turn off dark mode", "light_mode"),
    ("dark mode band karo", "light_mode"), ("switch to light mode", "light_mode"),
])
def test_battery_and_theme_need_no_ai(text, command):
    assert steps(text) == [("system_control", {"command": command})]


def test_empty_office_word_template_creates_valid_document(tmp_path, monkeypatch):
    from docx import Document
    from app.actions import files

    placeholder = tmp_path / "blank.docx"
    placeholder.touch()
    opened = []
    monkeypatch.setattr(files, "template", lambda ext: placeholder)
    monkeypatch.setattr(files, "location", lambda where: tmp_path)
    monkeypatch.setattr(files, "label", lambda where: "in Trip")
    monkeypatch.setattr(files.os, "startfile", opened.append)
    files.create_file("Notes", "word file", "Trip")
    assert opened == [str(tmp_path / "Notes.docx")]
    assert Document(opened[0]).sections
    assert placeholder.stat().st_size == 0


def test_battery_status_reads_windows(monkeypatch):
    def fake(status):
        status._obj.ACLineStatus, status._obj.BatteryFlag, status._obj.BatteryLifePercent = 0, 1, 64
        status._obj.BatteryLifeTime = 2 * 3600 + 5 * 60
        return 1
    monkeypatch.setattr(system, "kernel32", types.SimpleNamespace(GetSystemPowerStatus=fake))
    assert system.control("battery") == "Battery 64% · about 2 h 5 min left"


def test_dark_mode_sets_both_theme_values(monkeypatch):
    written = {}

    class Key:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    fake = types.SimpleNamespace(HKEY_CURRENT_USER=1, KEY_SET_VALUE=2, REG_DWORD=4,
                                 OpenKey=lambda *args: Key(),
                                 SetValueEx=lambda key, name, _, kind, value: written.update({name: value}))
    monkeypatch.setitem(sys.modules, "winreg", fake)
    monkeypatch.setattr(system, "user32", types.SimpleNamespace(SendMessageTimeoutW=lambda *args: 1))
    assert system.control("dark mode") == "Dark mode on"
    assert written == {"AppsUseLightTheme": 0, "SystemUsesLightTheme": 0}
    assert system.control("light_mode") == "Light mode on"
    assert written == {"AppsUseLightTheme": 1, "SystemUsesLightTheme": 1}


def fake_clipboard(monkeypatch, text):
    monkeypatch.setitem(sys.modules, "win32clipboard", types.SimpleNamespace(
        OpenClipboard=lambda: None, CloseClipboard=lambda: None, CF_UNICODETEXT=13,
        GetClipboardData=lambda kind: text))


@pytest.mark.parametrize("text, engine", [
    ("search what I copied", "Google"), ("google the copied text", "Google"),
    ("search my clipboard on youtube", "youtube"), ("copied text google pe search karo", "Google"),
    ("Planet, search what I've copied please", "Google"),
])
def test_search_what_was_copied(monkeypatch, text, engine):
    fake_clipboard(monkeypatch, "  noise cancelling\nheadphones  ")
    assert steps(text) == [("web_search", {"engine": engine, "query": "noise cancelling headphones"})]


def test_empty_clipboard_says_so(monkeypatch):
    fake_clipboard(monkeypatch, "")
    [(name, args)] = steps("search what I copied")
    assert name == "answer" and "clipboard has no text" in args["text"]


def test_bengali_letters_become_devanagari():
    assert to_devanagari("আজকে song চালাবে।") == "आजके song चालाबे।"


from app.actions import registry, whatsapp  # noqa: E402


@pytest.mark.parametrize("text, which, who", [
    ("WhatsApp पर जो recent message है उसको read कर।", "latest", ""),  # from the screenshot: never a draft
    ("read my latest WhatsApp message", "latest", ""), ("Hey Planet, check my WhatsApp messages", "latest", ""),
    ("WhatsApp pe unread messages sunao", "unread", ""), ("any new messages on WhatsApp?", "unread", ""),
    ("koi naya message aaya kya", "unread", ""), ("WhatsApp पर नए मैसेज बताओ", "unread", ""),
    ("read Mukund's message", "latest", "Mukund"), ("Mukund ka message padho", "latest", "Mukund"),
    ("Mukund ne kya bheja", "latest", "Mukund"), ("what did Rahul Sharma send", "latest", "Rahul Sharma"),
    ("read messages from Web of Santa", "latest", "Web of Santa"), ("मुकुंद का मैसेज पढ़ो", "latest", "मुकुंद"),
])
def test_reading_whatsapp_needs_no_ai(text, which, who):
    assert steps(text) == [("read_whatsapp", {"which": which, "who": who})]


@pytest.mark.parametrize("text", [
    "send hi to Mukund on whatsapp", "message Mukund saying did you read my message", "read my emails",
    "whatsapp pe Mukund ko hi bhejo", "open Mukund's chat on whatsapp",
])
def test_sending_and_email_are_not_reading(text):
    assert not any(name == "read_whatsapp" for name, _ in steps(text) or [])


@pytest.mark.parametrize("row, title, status, expected", [
    ("2 unread messages Mukund Sharma 10:42 am ~Ravi : \xa0 hello there Muted chat",
     "2 unread messages Mukund Sharma 10:42 am", "Muted chat",
     {"name": "Mukund Sharma", "time": "10:42 am", "unread": 2, "preview": "Ravi: hello there", "pinned": False,
      "muted": True}),
    ("Shriji Yesterday You : \xa0 see you soon Pinned chat", "Shriji Yesterday", "Pinned chat",
     {"name": "Shriji", "time": "Yesterday", "unread": 0, "preview": "You: see you soon", "pinned": True,
      "muted": False}),
    ("Maa Sunday Photo", "Different title", "",
     {"name": "Maa", "time": "Sunday", "unread": 0, "preview": "Photo", "pinned": False, "muted": False}),
])
def test_chat_list_rows(row, title, status, expected):
    assert whatsapp.chat_row(row, title, status) == expected


CHATS = [
    {"name": "Shriji", "time": "9:00 am", "unread": 0, "preview": "pinned hello", "pinned": True, "muted": False},
    {"name": "Mukund Sharma", "time": "10:42 am", "unread": 2, "preview": "Ravi: are you coming?", "pinned": False,
     "muted": False},
    {"name": "Office group", "time": "10:30 am", "unread": 9, "preview": "Meeting at 4", "pinned": False, "muted": True},
    {"name": "Maa", "time": "Yesterday", "unread": 0, "preview": "", "pinned": False, "muted": False},
]


@pytest.fixture
def whatsapp_open(monkeypatch):
    selected = []
    monkeypatch.setattr(whatsapp, "whatsapp_tab", lambda which: (7, "tab"))
    monkeypatch.setattr(whatsapp, "select_tab", lambda hwnd, tab: selected.append(tab))
    monkeypatch.setattr(whatsapp, "chats", lambda hwnd: [dict(c) for c in CHATS])
    return selected


def test_latest_message_skips_pinned_chats(whatsapp_open):
    assert whatsapp.read_messages("latest") == "Mukund Sharma, 2 new · 10:42 am: Ravi: are you coming?"
    assert whatsapp_open == ["tab"]  # WhatsApp brought to the front, no chat opened


def test_unread_messages_leave_muted_chats_out(whatsapp_open):
    assert whatsapp.read_messages("unread") == ("1 chat has unread messages. "
                                                "Mukund Sharma, 2 new · 10:42 am: Ravi: are you coming?")


def test_message_from_someone(whatsapp_open):
    assert whatsapp.read_messages("latest", "maa") == "Maa · Yesterday: a photo or file"
    with pytest.raises(whatsapp.Clarify, match="Kutkut"):
        whatsapp.read_messages("latest", "कुटकुट")


def test_reading_is_spoken_and_shown(whatsapp_open):
    from app.planner.local import local_plan
    plan = local_plan("WhatsApp पर जो recent message है उसको read कर।")
    status = registry.execute(plan, "WhatsApp पर जो recent message है उसको read कर।")
    [step] = plan["actions"]
    assert status == step["detail"] == "Mukund Sharma, 2 new · 10:42 am: Ravi: are you coming?"
    assert step["result"] == "read"  # the Reader speaks it
