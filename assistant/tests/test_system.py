import json

import pytest

from app.actions import apps, desktop, registry, review, system
from app.planner.local import local_plan
from app.planner.parser import parse, describe


def plan(*steps):
    return parse(json.dumps({"actions": [{"name": n, "args": a} for n, a in steps],
                             "clarification": None, "spoken_summary": "OK"}))


@pytest.fixture
def keys(monkeypatch):
    pressed = []
    monkeypatch.setattr(system, "press", lambda *k: pressed.append(k))
    return pressed


@pytest.fixture
def opened(monkeypatch):
    targets = []
    monkeypatch.setattr(apps.os, "startfile", lambda *a: targets.append(a[0] if len(a) == 1 else a))
    monkeypatch.setattr(system.os, "startfile", lambda *a: targets.append(a[0]))
    return targets


@pytest.mark.parametrize("text,target", [
    ("Open Recycle Bin.", "shell:RecycleBinFolder"),
    ("Open Recycle Bill.", "shell:RecycleBinFolder"),
    ("open downloads", "shell:Downloads"),
    ("open this pc", "shell:MyComputerFolder"),
    ("open bluetooth settings", "ms-settings:bluetooth"),
    ("open wifi settings", "ms-settings:network-wifi"),
    ("open windows update", "ms-settings:windowsupdate"),
    ("settings kholo", "ms-settings:"),
])
def test_places(opened, text, target):
    result = registry.execute(local_plan(text), text)
    assert result == "Done" and opened == [target]


def test_web_app_fallback(opened, monkeypatch):
    monkeypatch.setattr(desktop, "installed", lambda name, launch=False: False)
    registry.execute(local_plan("open discord"), "open discord")
    assert opened == ["https://discord.com/app"]


@pytest.mark.parametrize("text,command,pressed", [
    ("volume up", "volume_up", [("up",)] * 5),
    ("yaar volume thoda badhao na", "volume_up", [("up",)] * 5),
    ("awaaz kam karo", "volume_down", [("down",)] * 5),
    ("mute", "mute", [("mute",)]),
    ("awaaz band karo", "mute", [("mute",)]),
    ("Play कर दे song को।", "play_pause", [("play_pause",)]),
    ("pause music", "play_pause", [("play_pause",)]),
    ("agla gaana chalao", "next_track", [("next",)]),
    ("previous song", "previous_track", [("previous",)]),
    ("take a screenshot", "screenshot", [("win", "snapshot")]),
    ("show desktop", "show_desktop", [("win", "d")]),
])
def test_controls(keys, text, command, pressed):
    steps = local_plan(text)["actions"]
    assert steps == [{"name": "system_control", "args": {"command": command}}]
    status = registry.execute({"actions": steps, "clarification": None}, text)
    assert keys == pressed and steps[0]["result"] != "failed" and status


class Speakers:
    def __init__(self):
        self.level = .9

    def SetMasterVolumeLevelScalar(self, level, _):
        self.level = level

    def GetMasterVolumeLevelScalar(self):
        return self.level


def test_set_volume_exactly(keys, monkeypatch):
    """The exact level, then one volume key so Windows shows the indicator (40 showed as 36 before)."""
    from app.actions import mixer
    speakers = Speakers()
    monkeypatch.setattr(mixer, "speakers", lambda: speakers)
    text = "set volume to 40"
    registry.execute(local_plan(text), text)
    assert keys == [("up",)] and round(speakers.level * 100) == 40  # set exactly when the key did not land


def test_set_volume_without_audio_api_uses_keys(keys, monkeypatch):
    from app.actions import mixer
    monkeypatch.setattr(mixer, "speakers", lambda: (_ for _ in ()).throw(OSError("no audio")))
    text = "set volume to 40"
    registry.execute(local_plan(text), text)
    assert keys.count(("down",)) == 50 and keys.count(("up",)) == 20


def test_lock(monkeypatch):
    locked = []
    monkeypatch.setattr(system.user32, "LockWorkStation", lambda: locked.append(1) or 1)
    registry.execute(local_plan("lock my pc"), "lock my pc")
    assert locked == [1]


def test_unknown_command():
    status = registry.execute(plan(("system_control", {"command": "format disk"})), "format")
    assert "can't" in status


def test_close(monkeypatch):
    posted = []
    monkeypatch.setattr(system, "windows", lambda: [
        (1, "Inbox - Google Chrome", "Chrome_WidgetWin_1", "chrome.exe"),
        (2, "Taskbar", "Shell_TrayWnd", "explorer.exe"),
        (3, "Calculator", "ApplicationFrameWindow", "applicationframehost.exe"),
        (4, "Doc - Word", "OpusApp", "winword.exe"),
    ])
    monkeypatch.setattr(system.user32, "PostMessageW", lambda hwnd, *a: posted.append(hwnd))
    for text in ("close chrome", "Calculator band karo", "close MS Word"):
        registry.execute(local_plan(text), text)
    assert posted == [1, 3, 4]
    status = registry.execute(local_plan("close spotify"), "close spotify")
    assert "couldn't find" in status
    assert local_plan("close all") is None


@pytest.mark.parametrize("text,command", [
    ("shutdown", "shutdown"), ("pc band karo", "shutdown"),
    ("restart my computer", "restart"), ("sign out", "sign_out"),
])
def test_power_needs_confirmation(monkeypatch, text, command):
    ran = []
    monkeypatch.setattr(system, "power", lambda c: ran.append(c) or "ok")
    current = local_plan(text)
    assert review.prepare(current, text, "") == "Review before confirming"
    assert not ran and current["actions"][0]["result"] == "pending"
    review.commit(current, confirmed=True, transcript=text)
    assert ran == [command]


def test_answer():
    current = plan(("answer", {"text": "안녕하세요! Hello in Korean.", "language": "ko"}))
    assert registry.execute(current, "Tell me something in Korean.") == "Here you go"
    assert current["actions"][0]["result"] == "read"
    assert describe(current["actions"][0]).startswith("안녕하세요")
    from app.request import Reader
    assert Reader("k", current["actions"]).parts == []  # voice skipped, text shown
    hindi = plan(("answer", {"text": "नमस्ते", "language": "hi"}))
    registry.execute(hindi, "")
    assert Reader("k", hindi["actions"]).parts == [("नमस्ते", True)]


def test_write_notepad(tmp_path, monkeypatch, opened):
    monkeypatch.setattr(system, "documents_folder", lambda: tmp_path)
    current = plan(("write_document", {"app": "notepad", "title": "Leave letter",
                                       "content": "Dear Sir,\nPlease grant me leave."}))
    status = registry.execute(current, "")
    files = list(tmp_path.glob("Leave letter *.txt"))
    assert len(files) == 1 and files[0].read_text(encoding="utf-8").startswith("Dear Sir")
    assert opened == [str(files[0])] and "Leave letter" in status


def test_lenient_parse():
    raw = {"actions": [{"name": "web_search", "args": {"query": "x", "engine": "", "extra": 1}},
                       {"name": "show_time_or_date"},
                       {"name": "ask_clarification", "args": {"question": "?"}}],
           "clarification": "stray"}
    result = parse(json.dumps(raw))
    assert [s["name"] for s in result["actions"]] == ["web_search", "show_time_or_date"]
    assert result["actions"][0]["args"] == {"query": "x", "engine": "Google"}
    assert result["clarification"] is None


@pytest.mark.parametrize("query,expected", [
    ("code", "visual studio code"), ("discord", "discord"), ("calc", "calculator"),
    ("teams", "microsoft teams"), ("mystery app", None),
])
def test_fuzzy_names(query, expected):
    names = ["visual studio code", "discord", "discord ptb", "calculator", "microsoft teams",
             "uninstall discord", "notepad"]
    assert desktop.best(query, names) == expected


@pytest.mark.parametrize("text,url", [
    ("open chrome and search shoes on myntra", "https://www.google.com/search?q=myntra+shoes"),
    ("open chrome and open myntra", "https://www.google.com/search?q=myntra"),
    ("Chrome kholo aur myntra pe jao", "https://www.google.com/search?q=myntra"),
    ("open chrome and go to myntra.com", "https://myntra.com/"),
    ("open chrome then open wikipedia and search India", "https://en.wikipedia.org/w/index.php?search=India"),
    ("open chrome and open youtube and search arijit singh",
     "https://www.youtube.com/results?search_query=arijit+singh"),
    ("open chrome and search kurta on ajio", "https://www.ajio.com/search/?text=kurta"),
])
def test_chrome_any_site(monkeypatch, tmp_path, text, url):
    calls = []
    chrome = tmp_path / "chrome.exe"
    chrome.touch()
    monkeypatch.setitem(apps.APPS, "chrome", [chrome])
    monkeypatch.setattr(apps.os, "startfile", lambda *a: calls.append(a))
    monkeypatch.setattr(desktop, "installed", lambda name, launch=False: False)
    registry.execute(local_plan(text), text)
    assert calls == [(str(chrome), "open", url)]


@pytest.mark.parametrize("text,url", [
    ("YouTube खोलो और उसमें गाना चलाओ तड़बन तड़बन तड़प तड़प के मारन।", "https://www.youtube.com/watch?v=abcdefghijk"),
    ("YouTube open करो और उसमें चलाओ तड़बन तड़प", "https://www.youtube.com/watch?v=abcdefghijk"),
    ("youtube pe kesariya chalao", "https://www.youtube.com/watch?v=abcdefghijk"),
    ("play billie jean on youtube", "https://www.youtube.com/watch?v=abcdefghijk"),
    ("play Billie Jean", "https://music.youtube.com/watch?v=abcdefghijk"),
])
def test_youtube_plays(monkeypatch, text, url):
    from app.actions import youtube
    calls = []
    monkeypatch.setattr(apps.os, "startfile", lambda *a: calls.append(a))
    monkeypatch.setattr(youtube, "first_video", lambda q: ("abcdefghijk", "Song"))
    status = registry.execute(local_plan(text), text)
    assert calls == [(url,)] and status == "Playing Song"


def test_youtube_in_chrome(monkeypatch, tmp_path):
    from app.actions import youtube
    calls = []
    chrome = tmp_path / "chrome.exe"
    chrome.touch()
    monkeypatch.setitem(apps.APPS, "chrome", [chrome])
    monkeypatch.setattr(apps.os, "startfile", lambda *a: calls.append(a))
    monkeypatch.setattr(youtube, "first_video", lambda q: ("abcdefghijk", "Song"))
    current = local_plan("Chrome kholo aur youtube pe kesariya chalao")
    registry.execute(current, "")
    assert calls == [(str(chrome), "open", "https://www.youtube.com/watch?v=abcdefghijk")]
    assert all(s["result"] == "opened" for s in current["actions"][:2])


def test_youtube_lookup_fails_opens_search(monkeypatch):
    calls = []
    monkeypatch.setattr(apps.os, "startfile", lambda *a: calls.append(a))
    status = registry.execute(local_plan("youtube pe kesariya chalao"), "")
    assert calls == [("https://www.youtube.com/results?search_query=kesariya",)]
    assert "Choose a video" in status


@pytest.mark.parametrize("text,calls_expected", [
    ("Chrome open करो, उस में Instagram open करो, उस में तड़बन तड़प reel निकालो।",
     "chrome:https://www.instagram.com/explore/search/keyword/?q=tadban+tadap"),
    ("Instagram है इसमें। Instagram खोलो और virat kohli वाली reel निकालो।",
     "https://www.instagram.com/explore/search/keyword/?q=virat+kohli"),
    ("open instagram and search cooking reels", "https://www.instagram.com/explore/search/keyword/?q=cooking"),
    ("Instagram kholo aur virat kohli dhundo", "https://www.instagram.com/explore/search/keyword/?q=virat+kohli"),
])
def test_instagram_find(monkeypatch, tmp_path, text, calls_expected):
    calls = []
    chrome = tmp_path / "chrome.exe"
    chrome.touch()
    monkeypatch.setitem(apps.APPS, "chrome", [chrome])
    monkeypatch.setattr(apps.os, "startfile", lambda *a: calls.append(a))
    registry.execute(local_plan(text), text)
    if calls_expected.startswith("chrome:"):
        assert calls == [(str(chrome), "open", calls_expected[7:])]
    else:
        assert calls == [(calls_expected,)]


def test_invalid_planner_output_is_logged(monkeypatch, tmp_path):
    import sqlite3
    from app import sarvam_client, storage
    from app.request import Request
    monkeypatch.setattr(storage, "LOG", tmp_path / "h.sqlite")
    monkeypatch.setattr(sarvam_client, "post", lambda *a, **k: {"choices": [{"message": {"tool_calls": [
        {"function": {"name": "preview", "arguments": {"actions": [{"name": "dance", "args": {}}]}}}]}}]})
    worker = Request("key", mode="typed", typed="something unusual nobody handles locally")
    statuses = []
    worker.result.connect(lambda status, t, plan: statuses.append((status, plan)))
    worker.run()
    assert "invalid plan" in statuses[0][0] and statuses[0][1] is None
    with sqlite3.connect(storage.LOG) as db:
        saved = json.loads(db.execute("SELECT plan FROM history").fetchone()[0])
    assert "dance" in saved["planner_output"]


def test_whatsapp_chat(monkeypatch, tmp_path):
    from app import storage
    from app.actions import contacts
    monkeypatch.setattr(storage, "LOG", tmp_path / "c.sqlite")
    calls = []
    chrome = tmp_path / "chrome.exe"
    chrome.touch()
    monkeypatch.setitem(apps.APPS, "chrome", [chrome])
    monkeypatch.setattr(apps.os, "startfile", lambda *a: calls.append(a))
    from app.actions import whatsapp
    searched = []
    monkeypatch.setattr(whatsapp, "open_chat", lambda *a: searched.append(a) or "Opened WhatsApp chat · Kutkut")
    text = "Chrome खोलो, उसपे WhatsApp खोलो, उसमें कुटकुट का chat box खोलो।"
    current = local_plan(text)
    assert [s["name"] for s in current["actions"]] == ["open_app", "whatsapp_chat"]
    # No saved number: search WhatsApp for the name in Chrome. Chrome isn't opened separately.
    assert registry.execute(current, text) == "Opened WhatsApp chat · Kutkut" and not calls
    assert searched == [("कुटकुट", chrome, "")]
    contacts.save_phone("कुटकुट", "+91 90000 00001")
    assert registry.execute(local_plan(text), text) == "WhatsApp chat opened"
    assert calls == [(str(chrome), "open", "https://web.whatsapp.com/send?phone=919000000001")]
    assert local_plan("open chrome then web whatsapp then open mine chat")["actions"][1]["args"] == {"to": "Me"}
    assert local_plan("WhatsApp kholo aur Mummy ki chat kholo")["actions"] == [
        {"name": "whatsapp_chat", "args": {"to": "Mummy"}}]


def test_sanitize_drops_unrequested_steps():
    from app.planner.parser import sanitize
    raw = plan(("open_app", {"name": "Chrome"}), ("open_website", {"name_or_url": "WhatsApp"}),
               ("answer", {"text": "I have opened Chrome.", "language": "en"}),
               ("close_app", {"name": "Chrome"}), ("power", {"command": "shutdown"}))
    kept = sanitize(raw, "Chrome खोलो, उसपे WhatsApp खोलो")
    assert [s["name"] for s in kept["actions"]] == ["open_app", "open_website"]
    asked = plan(("close_app", {"name": "Chrome"}))
    assert sanitize(asked, "chrome band karo")["actions"]


@pytest.mark.parametrize("query,url_query", [
    ("Sneha Agarwal की ID", "Sneha+Agarwal"),
    ("तड़बन तड़बन तड़क तड़क के मारने", "tadban+tadban+tadak+tadak+ke+marne"),
    ("virat kohli की", "virat+kohli"),
])
def test_instagram_query_cleanup(opened, query, url_query):
    registry.execute(plan(("web_search", {"engine": "Instagram", "query": query})), "")
    assert opened == ["https://www.instagram.com/explore/search/keyword/?q=" + url_query]


def test_gurmukhi_transcript():
    from app.planner.script import to_devanagari
    text = to_devanagari("Instagram open ਕਰੋ Chrome ਕੇ through ਔਰ ਉਸਮੇਂ ਤੜਬਨ ਤੜਪ ਵਾਲੀ reel ਨਿਕਾਲੋ।")
    assert "करो" in text and "तड़बन" in text
    steps = local_plan(text)["actions"]
    assert steps[0]["args"] == {"name": "chrome"} and steps[1]["args"]["engine"] == "instagram"


def test_tap_to_talk(monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication
    from app import main, storage
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(storage, "LOG", tmp_path / "h.sqlite")
    monkeypatch.setattr(main.user, "RegisterHotKey", lambda *a: 1)
    monkeypatch.setattr(main.user, "UnregisterHotKey", lambda *a: 1)
    monkeypatch.setattr(main.user, "GetAsyncKeyState", lambda k: 0)  # keys already released
    lion = main.Lion()
    lion.scheduler.stop()
    finished = []
    monkeypatch.setattr(lion, "finish", lambda: finished.append(1))

    class Mic:
        level = 0.0
        def stop(self):
            return None
    lion.recorder = Mic()
    clock = [0.0]
    monkeypatch.setattr(main, "elapsed", lambda start: clock[0])
    lion.started, lion.handsfree, lion.voiced = 0, False, None
    lion.tick()                      # tap released after 0 ms
    assert lion.handsfree and not finished and "Speak now" in lion.panel.status.text()
    clock[0], lion.recorder.level = 1500, 0.6
    lion.tick()                      # speaking
    clock[0], lion.recorder.level = 2500, 0.0
    lion.tick()                      # short pause: keep listening
    assert not finished
    clock[0] = 3000
    lion.tick()                      # 1.5 s of quiet: stop
    assert finished == [1]
    # Nobody speaks: stop after six seconds without sending anything.
    lion.recorder, lion.handsfree, lion.voiced = Mic(), True, None
    clock[0] = 6100
    lion.tick()
    assert lion.recorder is None and "didn't hear" in lion.panel.status.text()
    lion.timer.stop()
    lion.tray.hide()
    lion.panel.close()
    lion.close()


def test_whatsapp_chat_asks_for_number_then_opens(monkeypatch, tmp_path):
    """The full flow in the Lion window for your own chat: no number → dialog → saved → chat opens in Chrome."""
    import time as clock
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QInputDialog
    from app import main, storage
    from app.actions import contacts
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(storage, "LOG", tmp_path / "h.sqlite")
    monkeypatch.setattr(main.user, "RegisterHotKey", lambda *a: 1)
    monkeypatch.setattr(main.user, "UnregisterHotKey", lambda *a: 1)
    chrome = tmp_path / "chrome.exe"
    chrome.touch()
    monkeypatch.setitem(apps.APPS, "chrome", [chrome])
    calls = []
    monkeypatch.setattr(apps.os, "startfile", lambda *a: calls.append(a))
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("+91 98765 43210", True)))
    lion = main.Lion()
    lion.scheduler.stop()
    lion.key = ""
    lion.typed("On Chrome, search web WhatsApp and then open my chat.")
    deadline = clock.monotonic() + 8
    while not calls and clock.monotonic() < deadline:
        QTest.qWait(30)
    assert contacts.phone_for("Me") == "919876543210"
    assert calls == [(str(chrome), "open", "https://web.whatsapp.com/send?phone=919876543210")]
    while lion.worker and clock.monotonic() < deadline:
        QTest.qWait(30)
    assert lion.panel.status.text() == "WhatsApp chat opened"
    lion.quit()
    lion.panel.close()
    lion.close()


def test_bare_yes_without_pending(monkeypatch, tmp_path):
    from app import storage
    from app.request import Request
    monkeypatch.setattr(storage, "LOG", tmp_path / "h.sqlite")
    worker = Request("key", mode="typed", typed="Yes.")
    out = []
    worker.result.connect(lambda status, t, plan: out.append(status))
    worker.run()
    assert out == ["Nothing is waiting for a yes or no. Say a command."]


def test_planner_wrong_argument_names():
    raw = {"actions": [{"name": "open_app", "args": {"name": "Chrome"}},
                       {"name": "open_website", "args": {"name": "web WhatsApp"}},
                       {"name": "whatsapp_chat", "args": {"to": "Mukund"}}],
           "clarification": None, "spoken_summary": "x"}
    steps = parse(json.dumps(raw))["actions"]
    assert steps[1]["args"] == {"name_or_url": "web WhatsApp"}
    assert parse(json.dumps({"actions": [], "clarification": None, "spoken_summary": ""}))["clarification"]


@pytest.mark.parametrize("text,last", [
    ("Open Chrome, then open WhatsApp, and then text me hi.", ("draft_whatsapp", {"to": "Me", "body": "hi"})),
    ("Chrome खोलो, उसपे WhatsApp खोलो, फिर मम्मी को text करो Hi", ("draft_whatsapp", {"to": "Mummy", "body": "Hi"})),
    ("On Chrome, open web WhatsApp, and then open chat with Rahul", ("whatsapp_chat", {"to": "Rahul"})),
])
def test_whatsapp_connectors(text, last):
    steps = local_plan(text)["actions"]
    assert steps[0] == {"name": "open_app", "args": {"name": "chrome"}}
    assert (steps[-1]["name"], steps[-1]["args"]) == last and len(steps) == 2


def test_planner_misplaced_field_recovered():
    raw = {"actions": [{"name": "draft_whatsapp", "args": {"to": "Me", "when": "hi"}}],
           "clarification": None, "spoken_summary": "x"}
    assert parse(json.dumps(raw))["actions"][0]["args"] == {"to": "Me", "body": "hi"}
