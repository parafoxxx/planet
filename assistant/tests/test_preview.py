import time
import io
import json
import sqlite3
import wave

import httpx
import pytest
from PySide6.QtCore import QTimer

from app import main, storage
from app.actions import apps
from app.audio import wav
from app.planner.parser import parse, REPEAT, REFUSE

STEPS = [{"name": "open_app", "args": {"name": "Chrome"}},
         {"name": "web_search", "args": {"query": "IIT Kanpur"}}]
VOICE = "Chrome kholo aur IIT Kanpur search karo"


def plan(steps, question=None):
    return json.dumps(dict(actions=steps, clarification=question, spoken_summary="Preview"))


@pytest.fixture(scope="module")
def qt():
    return main.QApplication.instance() or main.QApplication([])


@pytest.mark.parametrize("raw", ["no", "null", "[]", plan([{"name": "format", "args": {}}]),
                                 plan([{"name": "open_app", "args": {"name": 9}}])])
def test_invalid(raw):
    with pytest.raises(ValueError):
        parse(raw)


def test_audio():
    with wave.open(io.BytesIO(wav(bytes(32000), 16000))) as clip:
        assert (clip.getnchannels(), clip.getsampwidth(), clip.getnframes()) == (1, 2, 16000)


@pytest.mark.parametrize("speech,raw,status,count", [
    (VOICE, plan(STEPS), "Done · 2 steps", 2),
    ("mera laptop format kar do", plan([], REFUSE), REFUSE, 0),
    (VOICE, "{broken", "The planner returned an invalid plan. Nothing ran. Please repeat.", 0),
    (VOICE, None, "Cannot reach Sarvam. Check your connection and try again.", 0),
])
def test_preview(qt, tmp_path, monkeypatch, speech, raw, status, count):
    from PySide6.QtWidgets import QCheckBox
    monkeypatch.setattr(storage, "LOG", tmp_path / "test.sqlite")
    monkeypatch.setattr(main.config, "KEY", "test")
    # Exercise the API response validator even when the local parser knows this command.
    monkeypatch.setattr("app.request.local_plan", lambda text: None)
    monkeypatch.setattr("app.planner.local.local_plan", lambda text: None)
    monkeypatch.setitem(apps.APPS, "chrome", [tmp_path / "chrome.exe"])
    (tmp_path / "chrome.exe").touch()
    launched = []
    monkeypatch.setattr(apps.os, "startfile", lambda *args: launched.append(args))
    # Keep the desktop shortcut free for the running assistant.
    monkeypatch.setattr(main.user, "RegisterHotKey", lambda *args: 1)
    monkeypatch.setattr(main.user, "UnregisterHotKey", lambda *args: 1)
    calls = []

    def post(url, **kwargs):
        calls.append(url)
        if raw is None:
            raise httpx.ConnectError("offline")
        if url.endswith("/speech-to-text"):
            assert kwargs["data"]["mode"] == "codemix"
            return httpx.Response(200, json={"transcript": speech})
        assert url.endswith("/v2/chat/completions")
        assert kwargs["json"]["messages"][-1]["content"] == speech
        function = {"name": "preview", "arguments": raw}
        message = {"tool_calls": [{"function": function}]}
        return httpx.Response(200, json={"choices": [{"message": message}]})

    class FakeMic:
        def start(self):
            pass

        def stop(self):
            return wav(bytes(32000), 16000)

    monkeypatch.setattr(httpx, "post", post)
    monkeypatch.setattr(main, "Recorder", FakeMic)
    lion = main.Lion()
    assert lion.registered
    # Measure the simulated hold from recording, excluding Qt font and tray startup.
    monkeypatch.setattr(main.user, "GetAsyncKeyState",
                        lambda k: 0x8000 if time.monotonic() - lion.started < 0.8 else 0)
    main.user.PostMessageW(main.wintypes.HWND(int(lion.winId())), 0x312, 1, 0)
    timeout = QTimer()
    timeout.setSingleShot(True)
    timeout.timeout.connect(qt.quit)
    timeout.start(4000)
    check = QTimer()
    check.timeout.connect(lambda: qt.quit() if calls and lion.worker is None else None)
    check.start(40)
    qt.exec()
    check.stop()
    timeout.stop()
    lion.quit()
    assert lion.panel.status.text() == status
    # Chrome opens straight to the results in one call, without a blank tab.
    assert launched == ([(str(tmp_path / "chrome.exe"), "open", "https://www.google.com/search?q=IIT+Kanpur")]
                        if count else [])
    boxes = lion.panel.area.widget().findChildren(QCheckBox)
    assert len(boxes) == count and all(box.isChecked() for box in boxes)
    with sqlite3.connect(storage.LOG) as db:
        row = db.execute("SELECT confirmed, timings_ms, transcript FROM history").fetchone()
        assert row[0] == 0 and "record" in json.loads(row[1])
        if raw is not None:
            assert row[2] == speech
    lion.panel.close()
    lion.close()
