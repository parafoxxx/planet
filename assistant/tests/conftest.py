import pytest

from app import hotkey
from app.actions import whatsapp, youtube


@pytest.fixture(autouse=True)
def no_real_keyboard_hook(monkeypatch):
    """Tests never install the real Space + B hook, which would hold back your typing."""
    monkeypatch.setattr(hotkey.Chord, "install", lambda self: True)


@pytest.fixture(autouse=True)
def offline_youtube(monkeypatch):
    """Tests never contact YouTube. A failed lookup opens the search page."""
    monkeypatch.setattr(youtube, "first_video", lambda query: None)


@pytest.fixture(autouse=True)
def no_real_whatsapp_tab(monkeypatch):
    """Tests never touch a real browser: no WhatsApp Web tab is ever found open."""
    monkeypatch.setattr(whatsapp, "whatsapp_tab", lambda which: None)
    monkeypatch.setattr(whatsapp, "use_here", lambda hwnd: False)


class QuietStream:
    def __init__(self, *args, **kwargs):
        self.callback = kwargs.get("callback")

    def start(self):
        pass

    def close(self):
        pass


@pytest.fixture(autouse=True)
def no_real_microphone_or_wake(monkeypatch, tmp_path):
    """Tests never open the microphone, start the “Hey Planet” recogniser or touch your settings."""
    from types import SimpleNamespace
    from app import audio, config, wake
    monkeypatch.setattr(config, "SETTINGS", tmp_path / "settings.json")
    monkeypatch.setattr(wake.Wake, "start", lambda self: None)
    monkeypatch.setattr(audio, "sd", SimpleNamespace(RawInputStream=QuietStream,
                                                     query_devices=lambda kind: {"default_samplerate": 16000}))
    monkeypatch.setattr(audio, "beep", lambda on: None)


@pytest.fixture(autouse=True)
def no_sarvam_rewrite(monkeypatch):
    """Tests never call Sarvam to rewrite a request; with no rewrite, the plain planning path runs.
    tests/test_rewrite.py covers the rewrite step itself."""
    from app.planner import rewrite
    monkeypatch.setattr(rewrite, "rewrite", lambda key, text, history="": [])


@pytest.fixture(autouse=True)
def no_agent_handoff(monkeypatch):
    """Tests never start Live's agent loop on the real screen. tests/test_agent_loop.py checks
    the hand-off rule itself."""
    from app import request
    monkeypatch.setattr(request, "handoff", lambda status, plan, transcript: False)


@pytest.fixture(autouse=True)
def no_real_speakers(monkeypatch):
    """Tests never change the PC's real volume."""
    from app.actions import mixer

    class Quiet:
        level = .5

        def SetMasterVolumeLevelScalar(self, level, _):
            self.level = level

        def GetMasterVolumeLevelScalar(self):
            return self.level
    monkeypatch.setattr(mixer, "speakers", lambda: Quiet())
