from urllib.parse import parse_qs, urlparse

import pytest

from app import storage
from app.actions import apps, contacts, desktop, registry, spotify
from app.planner.local import local_plan


@pytest.fixture
def launches(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(storage, "LOG", tmp_path / "contacts.sqlite")
    monkeypatch.setattr(apps.os, "startfile", lambda *args: calls.append(args))
    for name in ("chrome", "spotify", "spotify_cli"):
        path = tmp_path / (name + ".exe")
        path.touch()
        monkeypatch.setitem(apps.APPS, name, [path])
    return calls


def test_spotify(launches, monkeypatch):
    commands = []
    def run(cli, *args):
        commands.append(args)
        return b'{"tracks":[{"name":"Billie Jean","artists":["Michael Jackson"],"uri":"spotify:track:7J1uxwnxfQLu4APicE5Rnj"}]}'
    monkeypatch.setattr(spotify, "command", run)
    text = "Spotify खोल के Billie Jean चला दे।"
    result = registry.execute(local_plan(text), text)
    assert "Michael Jackson" in result
    assert len(launches) == 1 and launches[0][0].endswith("spotify.exe")
    assert commands[0][:2] == ("search", "Billie Jean")
    assert commands[1] == ("play", "spotify:track:7J1uxwnxfQLu4APicE5Rnj")


def test_chrome_whatsapp(launches):
    text = "Open Chrome and then open web WhatsApp"
    registry.execute(local_plan(text), text)
    assert launches[-1] == (str(apps.APPS["chrome"][0]), "open", "https://web.whatsapp.com/")


def test_self_draft(launches):
    text = "Chrome पर WhatsApp खोल के मेरे को text कर Hi."
    plan = local_plan(text)
    assert "Save a WhatsApp number" in registry.execute(plan, text)
    assert not launches
    contacts.save_phone("Me", "+91 90000 00000")
    registry.execute(plan, text)
    path, verb, url = launches[-1]
    assert path.endswith("chrome.exe") and verb == "open"
    assert urlparse(url).netloc == "web.whatsapp.com"
    assert parse_qs(urlparse(url).query) == {"phone": ["919000000000"], "text": ["Hi"]}


def test_installed_name(launches, monkeypatch):
    invoked = []
    def found(name, launch=False):
        if launch:
            invoked.append(name)
        return name == "github desktop"
    monkeypatch.setattr(desktop, "installed", found)
    text = "open GitHub Desktop"
    registry.execute(local_plan(text), text)
    assert invoked == ["github desktop"]
    assert not launches


@pytest.mark.parametrize("bad", ["C:/Temp/test.exe", "  ", "file:///tmp", "app|cmd"])
def test_paths_rejected(bad):
    assert not desktop.installed(bad)


@pytest.mark.parametrize("text", [
    "Then open Claude. Open Chrome then open Claude. हिंदी में बोलो।",
    "open chrome then ipen claude", "Open Claude in Chrome", "क्रोम में क्लॉड खोलो",
])
def test_browser_destination(launches, text):
    from app.request import Request
    results = []
    worker = Request("", mode="typed", typed=text)
    worker.result.connect(lambda status, transcript, plan: results.append(plan))
    worker.run()
    assert launches == [(str(apps.APPS["chrome"][0]), "open", "https://claude.ai/")]
    if "हिंदी" in text:
        assert "Chrome में Claude" in results[0]["hindi_reply"]


@pytest.mark.parametrize("text", ["Open MS Word.", "open Microsoft Word", "वर्ड खोलो", "Open Word"])
def test_word_alias(launches, tmp_path, monkeypatch, text):
    path = tmp_path / "WINWORD.EXE"
    path.touch()
    monkeypatch.setitem(apps.APPS, "word", [path])
    registry.execute(local_plan(text), text)
    assert launches == [(str(path),)]


@pytest.mark.parametrize("text,url", [
    ("Chrome kholo aur IIT Kanpur search karo", "https://www.google.com/search?q=IIT+Kanpur"),
    ("Google पर Sarvam AI सर्च करो", "https://www.google.com/search?q=Sarvam+AI"),
    ("Search GitHub for C++", "https://github.com/search?q=C%2B%2B"),
    ("Search headphones on Amazon", "https://www.amazon.in/s?k=headphones"),
    ("Search python on docs.python.org", "https://www.google.com/search?q=site%3Adocs.python.org+python"),
    ("Open Chrome then open example.org.", "https://example.org/"),
])
def test_search_destinations(launches, text, url):
    registry.execute(local_plan(text), text)
    assert launches[-1][-1] == url
    if text.lower().startswith(("chrome", "open chrome")):
        assert launches[-1][0].endswith("chrome.exe")
