"""Jarvis controls: browser tabs, windows, keys, typing, files and follow-ups.
Every Windows call is faked, so nothing on screen changes while tests run."""
import json
import sys
import types as pytypes

import pytest

from app import config, sarvam_client
from app.actions import apps, control, registry, system
from app.actions.apps import Clarify
from app.planner import planner
from app.planner.local import local_plan, refer, last_target
from app.planner.parser import parse, sanitize


def steps(plan):
    return [(s["name"], s["args"]) for s in plan["actions"]] if plan else None


# ---------------------------------------------------------------- local rules

@pytest.mark.parametrize("text, expected", [
    ("open a new tab", [("browser_control", {"command": "new_tab", "target": "", "browser": ""})]),
    ("close this tab", [("browser_control", {"command": "close_tab", "target": "", "browser": ""})]),
    ("close the youtube tab", [("browser_control", {"command": "close_tab", "target": "youtube", "browser": ""})]),
    ("youtube wala tab band karo", [("browser_control", {"command": "close_tab", "target": "youtube", "browser": ""})]),
    ("switch to the gmail tab", [("browser_control", {"command": "switch_tab", "target": "gmail", "browser": ""})]),
    ("go back", [("browser_control", {"command": "back", "target": "", "browser": ""})]),
    ("peeche jao", [("browser_control", {"command": "back", "target": "", "browser": ""})]),
    ("refresh the page", [("browser_control", {"command": "refresh", "target": "", "browser": ""})]),
    ("नया टैब खोलो", [("browser_control", {"command": "new_tab", "target": "", "browser": ""})]),
    ("open incognito in edge", [("browser_control", {"command": "incognito", "target": "", "browser": "edge"})]),
    ("open firefox private window", [("browser_control", {"command": "incognito", "target": "", "browser": "firefox"})]),
    ("Chrome mein incognito kholo", [("browser_control", {"command": "incognito", "target": "", "browser": "chrome"})]),
    ("reopen closed tab", [("browser_control", {"command": "reopen_tab", "target": "", "browser": ""})]),
    ("close all other tabs", [("browser_control", {"command": "close_other_tabs", "target": "", "browser": ""})]),
    ("show my tabs", [("browser_control", {"command": "list_tabs", "target": "", "browser": ""})]),
    ("find invoice on this page", [("browser_control", {"command": "find", "target": "invoice", "browser": ""})]),
    ("minimise notepad", [("window_control", {"command": "minimize", "target": "notepad"})]),
    ("minimize all other windows", [("window_control", {"command": "minimize_others", "target": ""})]),
    ("maximize chrome", [("window_control", {"command": "maximize", "target": "chrome"})]),
    ("switch to spotify", [("window_control", {"command": "focus", "target": "spotify"})]),
    ("snap vs code to the left", [("window_control", {"command": "snap_left", "target": "vs code"})]),
    ("type hello world", [("type_text", {"text": "hello world"})]),
    ("press ctrl+s", [("press_keys", {"keys": "ctrl+s"})]),
    ("open my resume pdf", [("open_file", {"name": "resume pdf", "kind": "file"})]),
    ("open chrome and open a new tab", [("open_app", {"name": "chrome"}),
                                        ("browser_control", {"command": "new_tab", "target": "", "browser": ""})]),
    ("open notepad and type hello world", [("open_app", {"name": "notepad"}), ("type_text", {"text": "hello world"})]),
])
def test_jarvis_commands_need_no_ai(text, expected):
    assert steps(local_plan(text)) == expected


# ---------------------------------------------------------------- follow-ups

NOTEPAD = [{"said": "open notepad", "did": [("open_app", {"name": "Notepad"}, "Opened")]}]
YOUTUBE = [{"said": "open youtube", "did": [("open_app", {"name": "YouTube"}, "Opened")]}]
RESUME = [{"said": "open my resume", "did": [("open_file", {"name": "resume", "kind": "file"}, "Opened resume.pdf")]}]


@pytest.mark.parametrize("text, context, expected", [
    ("close it", NOTEPAD, [("close_app", {"name": "notepad"})]),
    ("isko band karo", NOTEPAD, [("close_app", {"name": "notepad"})]),
    ("minimise it", NOTEPAD, [("window_control", {"command": "minimize", "target": "notepad"})]),
    ("close it", YOUTUBE, [("browser_control", {"command": "close_tab", "target": "", "browser": ""})]),
    ("इसे बंद करो", YOUTUBE, [("browser_control", {"command": "close_tab", "target": "", "browser": ""})]),
    ("maximize it", RESUME, [("window_control", {"command": "maximize", "target": ""})]),
])
def test_it_means_what_lion_just_did(text, context, expected):
    assert steps(local_plan(refer(text, context))) == expected


def test_it_without_history_goes_to_the_planner():
    assert refer("close it", []) == "close it"
    assert local_plan(refer("close it", [])) is None


def test_failed_steps_are_not_what_it_means():
    context = NOTEPAD + [{"said": "open paint", "did": [("open_app", {"name": "Paint"}, "failed")]}]
    assert last_target(context) == "notepad"


def fake_ai(monkeypatch, *actions):
    sent = {}

    def post(key, path, **kwargs):
        sent.update(kwargs["json"])
        return {"choices": [{"message": {"tool_calls": [{"function": {"name": "preview", "arguments": json.dumps({
            "actions": [{"name": n, "args": a} for n, a in actions],
            "clarification": None, "spoken_summary": "OK"})}}]}}]}

    monkeypatch.setattr(sarvam_client, "post", post)
    return sent


def test_planner_sends_recent_history_for_follow_ups(monkeypatch):
    sent = fake_ai(monkeypatch, ("close_app", {"name": "Notepad"}))
    context = [{"said": "open paint", "did": [("open_app", {"name": "Paint"}, "failed")]}] + NOTEPAD
    plan = planner.plan("k", "close that one", context)
    assert steps(plan) == [("close_app", {"name": "Notepad"})]
    assert [m["role"] for m in sent["messages"]] == ["system", "user"]
    request = sent["messages"][1]["content"]
    assert "open_app" in request and "Notepad" in request and "Paint" not in request  # failed steps left out
    assert request.endswith("New request: close that one")


INSTAGRAM = [{"said": "Open Chrome, then open Instagram and then search my ID.", "did": [
    ("open_app", {"name": "chrome"}, "opened"),
    ("web_search", {"engine": "instagram", "query": "my ID"}, "opened")]}]


def test_fresh_commands_get_no_history(monkeypatch):
    """The bug in the screenshot: a new request replayed Chrome and the Instagram search."""
    sent = fake_ai(monkeypatch, ("open_website", {"name_or_url": "YouTube"}))
    planner.plan("k", "Open YouTube and play some lofi", INSTAGRAM)
    assert sent["messages"][1]["content"] == "Open YouTube and play some lofi"


def test_replayed_steps_are_dropped(monkeypatch):
    fake_ai(monkeypatch, ("open_app", {"name": "Chrome"}), ("web_search", {"engine": "Instagram", "query": "my ID"}),
            ("web_search", {"engine": "Google", "query": "Web of Santa"}))
    plan = planner.plan("k", "now search Web of Santa there", INSTAGRAM)
    assert steps(plan) == [("web_search", {"engine": "Google", "query": "Web of Santa"})]
    # Asked for again by name: kept.
    fake_ai(monkeypatch, ("web_search", {"engine": "instagram", "query": "my ID"}))
    assert steps(planner.plan("k", "search my ID on instagram again", INSTAGRAM))


@pytest.mark.parametrize("text, name", [
    ("Open WhatsApp and then find Web of Santa.", "Web of Santa"),
    ("WhatsApp kholo aur Web of Santa dhundo", "Web of Santa"),
    ("open chrome then open whatsapp then search for Mukund", "Mukund"),
])
def test_find_someone_in_whatsapp(text, name):
    assert steps(local_plan(text))[-1] == ("whatsapp_chat", {"to": name})


@pytest.mark.parametrize("text, expected", [
    ("On Chrome, open YouTube and search Ashke.", [("open_app", {"name": "chrome"}),
                                                   ("web_search", {"engine": "youtube", "query": "Ashke"})]),
    ("In Edge, open Amazon and search headphones", [("open_app", {"name": "edge"}),
                                                    ("web_search", {"engine": "amazon", "query": "headphones"})]),
    ("To switch to WhatsApp.", [("window_control", {"command": "focus", "target": "whatsapp"})]),
    ("Minimize the screen.", [("window_control", {"command": "minimize", "target": ""})]),
])
def test_phrasings_from_the_log(text, expected):
    assert steps(local_plan(text)) == expected


def test_ai_site_search_is_not_turned_into_google():
    raw = json.dumps({"actions": [{"name": "open_app", "args": {"name": "Chrome"}},
                                  {"name": "open_website", "args": {"name_or_url": "YouTube"}},
                                  {"name": "web_search", "args": {"query": "Ashke", "engine": "Google"}}],
                      "clarification": None, "spoken_summary": "x"})
    fixed = sanitize(parse(raw), "On Chrome, open YouTube and search Ashke.")
    assert steps(fixed) == [("open_app", {"name": "Chrome"}), ("web_search", {"query": "Ashke", "engine": "youtube"})]
    google = sanitize(parse(raw), "open YouTube then search Ashke on Google")
    assert [s["args"].get("engine") for s in google["actions"]][-1] == "Google"


def test_vs_code_misheard():
    assert steps(local_plan("Switch to V code.")) == [("window_control", {"command": "focus", "target": "vs code"})]


def test_email_without_content_asks_instead_of_failing():
    raw = json.dumps({"actions": [{"name": "draft_email", "args": {"to": "Mugun Singal", "when": "now"}},
                                  {"name": "send_email", "args": {"draft_id": "current"}}],
                      "clarification": None, "spoken_summary": "x"})
    plan = sanitize(parse(raw), "Write email to Mugun Singal.")
    assert not plan["actions"] and plan["clarification"] == "What should the message to Mugun Singal say?"


def test_writing_an_email_does_not_send_it():
    raw = json.dumps({"actions": [{"name": "draft_email", "args": {"to": "Mugun", "body": "Can we meet tomorrow?"}},
                                  {"name": "send_email", "args": {"draft_id": "current"}}],
                      "clarification": None, "spoken_summary": "x"})
    written = sanitize(parse(raw), "Write email to Mugun")["actions"]
    assert [s["name"] for s in written] == ["draft_email"]
    assert written[0]["args"]["subject"] == "Can we meet tomorrow?"
    assert [s["name"] for s in sanitize(parse(raw), "Mugun ko mail kar do")["actions"]] == ["draft_email", "send_email"]


def test_ai_cannot_close_windows_or_tabs_unasked():
    raw = json.dumps({"actions": [
        {"name": "open_app", "args": {"name": "Chrome"}},
        {"name": "browser_control", "args": {"command": "close_tab", "target": "", "browser": ""}},
        {"name": "window_control", "args": {"command": "close", "target": ""}},
    ], "clarification": None, "spoken_summary": "ok"})
    assert [s["name"] for s in sanitize(parse(raw), "open chrome")["actions"]] == ["open_app"]
    assert len(sanitize(parse(raw), "open chrome and close this tab")["actions"]) == 3


# ---------------------------------------------------------------- keys

def test_parse_keys():
    vk = control.VK
    assert control.parse_keys("ctrl+shift+t, enter") == [[vk["ctrl"], vk["shift"], vk["t"]], [vk["enter"]]]
    assert control.parse_keys("control s") == [[vk["ctrl"], vk["s"]]]
    assert control.parse_keys("escape dabao") == [[vk["esc"]]]
    assert control.parse_keys("alt + tab then enter") == [[vk["alt"], vk["tab"]], [vk["enter"]]]
    assert control.parse_keys("ctrl++") == control.parse_keys("ctrl + plus") == [[vk["ctrl"], vk["plus"]]]
    assert control.parse_keys("ctrl+=") == [[vk["ctrl"], vk["plus"]]]
    with pytest.raises(Clarify):
        control.parse_keys("ctrl+banana")
    with pytest.raises(Clarify):
        control.parse_keys("press")


def test_unknown_keys_are_refused_before_touching_any_window(monkeypatch):
    touched = []
    monkeypatch.setattr(control, "focus_current", lambda: touched.append(1))
    with pytest.raises(Clarify):
        control.press_keys("ctrl+banana")
    assert not touched


def test_typing_goes_to_the_window_in_front(monkeypatch):
    calls = []
    monkeypatch.setattr(control, "focus_current", lambda: calls.append("focus"))
    monkeypatch.setattr(control, "type_unicode", lambda text: calls.append(text))
    assert control.type_text("नमस्ते hi") == "Typed 9 characters"
    assert calls == ["focus", "नमस्ते hi"]


# ---------------------------------------------------------------- browser keys

@pytest.fixture
def screen(monkeypatch):
    """A Chrome window in front; records focus changes, key presses and launches."""
    state = {"front": 111, "exe": {111: "chrome.exe", 222: "notepad.exe"}, "windows": [(111, "Tab", "chrome.exe")],
             "focus": [], "pressed": [], "launched": [], "typed": []}
    monkeypatch.setattr(control, "browser_windows", lambda which=None: [
        w for w in state["windows"] if not which or w[2] == control.BROWSERS[which]])
    monkeypatch.setattr(control, "current_window", lambda: state["front"])
    monkeypatch.setattr(system, "process_name_of", lambda hwnd: state["exe"].get(hwnd, ""))
    monkeypatch.setattr(control, "focus", lambda hwnd: state["focus"].append(hwnd) or True)
    monkeypatch.setattr(control, "press", lambda keys: state["pressed"].append(keys))
    monkeypatch.setattr(control, "type_unicode", lambda text: state["typed"].append(text))
    monkeypatch.setattr(control, "launch_browser", lambda *a: state["launched"].append(a))
    monkeypatch.setattr(control.time, "sleep", lambda s: None)
    return state


@pytest.mark.parametrize("command, keys, said", [
    ("go back", "alt+left", "Went back"),
    ("reload", "f5", "Refreshed"),
    ("new tab", "ctrl+t", "New tab"),
    ("close", "ctrl+w", "Closed the tab"),
    ("restore tab", "ctrl+shift+t", "Reopened the last closed tab"),
    ("zoom in", "ctrl+plus", "Zoomed in"),
])
def test_browser_keyboard_commands(screen, command, keys, said):
    assert control.browser(command) == said
    assert screen["focus"] == [111] and screen["pressed"] == [keys]


def test_find_types_the_words(screen):
    assert control.browser("find", "invoice") == "Find on page · invoice"
    assert screen["pressed"] == ["ctrl+f"] and screen["typed"] == ["invoice"]


def test_page_keys_work_in_any_app(screen):
    screen["front"] = 222  # Notepad in front: scroll it, not the browser behind
    control.browser("scroll_down")
    assert screen["focus"] == [222] and screen["pressed"] == ["pagedown"]


def test_new_tab_without_a_browser_opens_one(screen):
    screen["windows"] = []
    assert control.browser("new_tab") == "Opened the browser"
    assert screen["launched"] == [(None, "--new-window")]


def test_close_tab_needs_an_open_browser(screen):
    screen["windows"] = []
    with pytest.raises(Clarify):
        control.browser("close_tab")
    assert not screen["pressed"]


@pytest.mark.parametrize("which, flag", [("Edge", "--inprivate"), ("chrome", "--incognito"),
                                         ("firefox", "-private-window"), ("", "--incognito")])
def test_private_windows(screen, which, flag):
    result = control.browser("incognito", "", which)
    assert result.startswith("Opened a private window")
    assert screen["launched"][0][1] == flag


def test_unknown_browser_command_is_refused(screen):
    with pytest.raises(Clarify):
        control.browser("dance")


# ---------------------------------------------------------------- tabs by name (UI Automation)

class Pattern:
    def __init__(self, element):
        self.element = element

    def QueryInterface(self, _):
        return self

    @property
    def CurrentIsSelected(self):
        return self.element.selected

    def Select(self):
        self.element.log.append(("select", self.element.CurrentName))

    def Invoke(self):
        self.element.log.append(("close", self.element.CurrentName))


class Tab:
    def __init__(self, name, log, selected=False):
        self.CurrentName, self.log, self.selected = name, log, selected

    def GetCurrentPattern(self, _):
        return Pattern(self)


@pytest.fixture
def tabs(screen, monkeypatch):
    log = []
    found = [(111, Tab("Inbox (3) - Gmail", log), "Inbox (3) - Gmail"),
             (111, Tab("(2) Kesariya - YouTube", log, selected=True), "(2) Kesariya - YouTube"),
             (111, Tab("lo-fi beats - YouTube", log), "lo-fi beats - YouTube"),
             (333, Tab("ChatGPT", log), "ChatGPT")]
    uia_types = pytypes.SimpleNamespace(UIA_SelectionItemPatternId=1, IUIAutomationSelectionItemPattern=None)
    monkeypatch.setattr(control, "all_tabs", lambda which=None: (uia_types, None, found))
    monkeypatch.setattr(control, "close_tab_element", lambda t, u, element, hwnd=None: log.append(("close", element.CurrentName)))
    monkeypatch.setattr(control, "selected", lambda t, element: element.selected)
    return log


def test_switch_to_tab_by_name(tabs, screen):
    assert control.browser("switch_tab", "the gmail tab") == "Switched to Inbox (3) - Gmail"
    assert screen["focus"] == [111] and tabs == [("select", "Inbox (3) - Gmail")]


def test_close_every_matching_tab(tabs):
    assert control.browser("close_tab", "youtube") == "Closed 2 tabs · Kesariya - YouTube…"
    assert tabs == [("close", "lo-fi beats - YouTube"), ("close", "(2) Kesariya - YouTube")]


def test_close_other_tabs_keeps_the_current_one(tabs):
    assert control.browser("close_other_tabs") == "Closed 2 other tabs"
    assert ("close", "(2) Kesariya - YouTube") not in tabs and ("close", "ChatGPT") not in tabs


def test_list_tabs(tabs):
    assert control.browser("list_tabs").startswith("4 tabs open · Inbox (3) - Gmail · Kesariya - YouTube")


def test_no_matching_tab(tabs):
    with pytest.raises(Clarify):
        control.browser("close_tab", "netflix")
    assert not tabs


def test_tab_matches():
    assert control.tab_matches("the youtube tab", "(3) Kesariya - YouTube")
    assert control.tab_matches("whats app", "WhatsApp")
    assert not control.tab_matches("tab", "Gmail")


# ---------------------------------------------------------------- windows

@pytest.fixture
def desk(monkeypatch):
    shown = []
    monkeypatch.setattr(control, "user32", pytypes.SimpleNamespace(ShowWindow=lambda h, c: shown.append((h, c))))
    monkeypatch.setattr(control, "focus", lambda hwnd: True)
    monkeypatch.setattr(system, "matching_windows", lambda name: [(5, "Untitled - Notepad")] if "notepad" in name else [])
    return shown


def test_minimise_a_window_by_name(desk):
    assert control.window("minimise", "notepad") == "Minimised Notepad"
    assert desk == [(5, 6)]


def test_maximise_a_window_by_name(desk):
    assert control.window("maximize", "notepad") == "Maximised Notepad"
    assert desk == [(5, 3)]


def test_switch_to_falls_back_to_a_browser_tab(desk, monkeypatch):
    monkeypatch.setattr(control, "browser", lambda command, target="", which="": f"{command}:{target}")
    assert control.window("switch to", "whatsapp") == "switch_tab:whatsapp"


def test_close_window_by_name_uses_a_polite_close(desk, monkeypatch):
    monkeypatch.setattr(system, "close", lambda name: f"Closed {name}")
    assert control.window("close", "notepad") == "Closed notepad"


def test_unknown_window_command(desk):
    with pytest.raises(Clarify):
        control.window("dance", "notepad")


# ---------------------------------------------------------------- files

@pytest.fixture
def files(monkeypatch):
    opened = []
    monkeypatch.setattr(control.os, "startfile", lambda path: opened.append(path), raising=False)
    return opened


def test_open_file_prefers_the_exact_name_and_type(files, monkeypatch):
    monkeypatch.setattr(control, "_indexed", lambda words, folders: [
        r"C:\Users\me\Downloads\resume.exe", r"C:\Users\me\Documents\My Resume old.pdf",
        r"C:\Users\me\Documents\resume.docx", r"C:\Users\me\Documents\resume.pdf"])
    assert control.open_file("my resume pdf") == "Opened resume.pdf · 2 other matches"
    assert files == [r"C:\Users\me\Documents\resume.pdf"]


def test_open_file_never_runs_programs(files, monkeypatch):
    monkeypatch.setattr(control, "_indexed", lambda words, folders: [r"C:\x\setup.exe", r"C:\x\setup.bat"])
    monkeypatch.setattr(control, "_walk", lambda words, folders: [])
    with pytest.raises(Clarify):
        control.open_file("setup")
    assert not files


def test_open_file_falls_back_to_a_folder_walk(files, monkeypatch):
    def broken(words, folders):
        raise OSError("index off")
    monkeypatch.setattr(control, "_indexed", broken)
    monkeypatch.setattr(control, "_walk", lambda words, folders: [r"D:\Projects"] if folders else [])
    assert control.open_file("projects", "folder") == "Opened Projects"


def test_open_file_needs_a_name(files):
    with pytest.raises(Clarify):
        control.open_file("my file")


# ---------------------------------------------------------------- planning into jobs

def test_browser_named_earlier_is_used_for_the_tab_step():
    plan = local_plan("open edge and open incognito")
    jobs = registry.build_jobs(plan["actions"], "open edge and open incognito")
    assert plan["actions"][1]["args"]["browser"] == "edge"
    assert jobs[0].func is apps.already  # the private window replaces a plain Edge window
    assert jobs[1].func is control.browser and jobs[1].args == ("incognito", "", "edge")


def test_screen_steps_wait_for_the_app_that_just_opened(monkeypatch):
    plan = local_plan("open notepad and type hello world")
    order = []
    monkeypatch.setitem(registry.ALLOWED_ACTIONS, "open_app",
                        lambda args, transcript: lambda: order.append("open") or "Opened")
    monkeypatch.setattr(control, "type_text", lambda text: order.append(text) or f"Typed {len(text)} characters")
    monkeypatch.setattr(registry.time, "sleep", lambda s: order.append("wait"))
    status = registry.execute(plan, "open notepad and type hello world")
    assert order == ["open", "wait", "hello world"] and status == "Typed 11 characters"


# ---------------------------------------------------------------- saved key

def test_key_is_saved_in_windows_credential_manager(monkeypatch):
    store = {}
    fake = pytypes.SimpleNamespace(
        CRED_TYPE_GENERIC=1, CRED_PERSIST_LOCAL_MACHINE=2,
        CredWrite=lambda cred, flags: store.update({cred["TargetName"]: cred["CredentialBlob"].encode("utf-16-le")}),
        CredRead=lambda target, kind: {"CredentialBlob": store[target]},
        CredDelete=lambda target, kind, flags: store.pop(target))
    monkeypatch.setitem(sys.modules, "win32cred", fake)
    assert config.saved_key() == ""
    config.save_key("sk_test_123")
    assert config.saved_key() == "sk_test_123"
    config.forget_key()
    assert config.saved_key() == ""
