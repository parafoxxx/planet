import pytest

from app.actions import apps, control, mixer
from app.planner.local import local_plan


def steps(text):
    plan = local_plan(text)
    return [(s["name"], s["args"]) for s in plan["actions"]] if plan else None


@pytest.mark.parametrize("text, app, level", [
    ("spotify volume 20", "spotify", "20"),
    ("Spotify ka volume 30 kar do", "spotify", "30"),
    ("set spotify volume to 20", "spotify", "20"),
    ("set the volume of spotify to 40", "spotify", "40"),
    ("spotify ko 20 volume pe kar do", "spotify", "20"),
    ("स्पॉटिफाई का volume 20 कर दो", "spotify", "20"),
    ("chrome volume 50", "chrome", "50"),
    ("vlc volume 80 kar", "vlc", "80"),
])
def test_app_named_sets_that_app(text, app, level):
    assert steps(text) == [("app_volume", {"app": app, "level": level})]


@pytest.mark.parametrize("text, command", [
    ("volume 20", "volume_20"), ("set volume to 40", "volume_40"), ("system volume 30", "volume_30"),
    ("mera volume 20 kar do", "volume_20"), ("set the volume to 70", "volume_70"),
])
def test_no_app_is_system_volume(text, command):
    assert steps(text) == [("system_control", {"command": command})]


class Channel:
    def __init__(self):
        self.levels = [1.0, 1.0]

    def GetChannelCount(self):
        return 2

    def SetChannelVolume(self, i, level, _):
        self.levels[i] = level


def test_sets_only_the_named_apps_sessions(monkeypatch):
    spotify, chrome = Channel(), Channel()
    monkeypatch.setattr(mixer, "sessions", lambda: [("spotify", spotify), ("chrome", chrome)])
    assert mixer.set_volume("spotify", 20) == "Spotify volume 20%"
    assert spotify.levels == [0.2, 0.2] and chrome.levels == [1.0, 1.0]


def test_silent_app_asks(monkeypatch):
    monkeypatch.setattr(mixer, "sessions", lambda: [("chrome", Channel())])
    monkeypatch.setattr(mixer, "browser_showing", lambda app: "")
    with pytest.raises(apps.Clarify):
        mixer.set_volume("spotify", 20)


def test_web_player_falls_back_to_its_browser(monkeypatch):
    chrome = Channel()
    monkeypatch.setattr(mixer, "sessions", lambda: [("chrome", chrome)])
    monkeypatch.setattr(mixer, "browser_showing", lambda app: "chrome")
    assert "whole browser" in mixer.set_volume("spotify", 30)
    assert chrome.levels == [0.3, 0.3]


def test_typing_sends_one_character_at_a_time(monkeypatch):
    sent = []
    monkeypatch.setattr(control, "send", lambda inputs: sent.append(len(inputs)))
    monkeypatch.setattr(control.time, "sleep", lambda s: None)
    control.type_unicode("200 ki chai")
    assert sent == [2] * 11
