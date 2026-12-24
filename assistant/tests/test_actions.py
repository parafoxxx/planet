import json

import pytest

from app.actions import apps
from app.actions.registry import execute, ALLOWED_ACTIONS
from app.planner.parser import parse, CONFIRM


@pytest.fixture
def opened(monkeypatch):
    targets = []
    monkeypatch.setattr(apps.os, "startfile", targets.append)
    return targets


def request(*steps):
    return parse(json.dumps({"actions": [{"name": name, "args": args} for name, args in steps],
                             "clarification": None, "spoken_summary": "OK"}))


@pytest.mark.parametrize("speech,name,args,url", [
    ("WhatsApp kholo", "open_website", {"name_or_url": "WhatsApp"}, "https://web.whatsapp.com/"),
    ("WhatsApp खोलो", "open_app", {"name": "WhatsApp"}, "https://web.whatsapp.com/"),
    ("YouTube pe lo-fi music chalao", "play_music", {"query": "lo-fi"},
     "https://music.youtube.com/search?q=lo-fi"),
    ("Google pe Sarvam AI search karo", "web_search", {"query": "Sarvam AI"},
     "https://www.google.com/search?q=Sarvam+AI"),
    ("search", "web_search", {"query": "C++ & #?", "engine": "Bing"},
     "https://www.bing.com/search?q=C%2B%2B+%26+%23%3F"),
    ("example.org kholo", "open_website", {"name_or_url": "example.org"}, "https://example.org/"),
])
def test_targets(opened, speech, name, args, url):
    plan = request((name, args))
    status = execute(plan, speech)
    # Music falls back to the search page when the top video can't be looked up.
    expected = ("Search opened · Choose a video to play" if name == "play_music" else
                f"Searching {args.get('engine', 'Google')} for “{args['query']}”" if name == "web_search" else "Done")
    assert status == expected
    assert opened == [url]
    assert plan["actions"][0]["result"] == ("opened" if name != "play_music" else status)


@pytest.mark.parametrize("step", [
    ("open_app", {"name": "Mystery App"}),
    ("open_app", {"name": "cmd.exe"}),
    ("open_website", {"name_or_url": "file:///example"}),
    ("open_website", {"name_or_url": "https://example.org/delete"}),
    ("set_reminder", {"when": "kal", "text": "Ticket"}),
    ("send_email", {"draft_id": "1"}),
])
def test_preflight(opened, step):
    plan = request(("open_website", {"name_or_url": "gmail"}), step)
    status = execute(plan, "example.org")
    assert not opened and all(s["result"] == "skipped" for s in plan["actions"])
    if step[0] == "open_app":
        assert "Which app" in status


def test_clock(opened):
    assert not CONFIRM.intersection(ALLOWED_ACTIONS)
    result = execute(request(("show_time_or_date", {})), "time kya hai")
    assert " · " in result and not opened


def test_launch_failure(monkeypatch):
    def fail(target):
        raise OSError()
    monkeypatch.setattr(apps.os, "startfile", fail)
    plan = request(("web_search", {"query": "music"}), ("open_app", {"name": "WhatsApp"}))
    assert "step 1" in execute(plan, "search")
    assert [s["result"] for s in plan["actions"]] == ["failed", "skipped"]


@pytest.mark.parametrize("step,url", [
    (("open_website", {"name_or_url": "invented.example"}), "https://www.google.com/search?q=invented.example"),
    (("web_search", {"query": "shoes", "engine": "Myntra"}), "https://www.google.com/search?q=Myntra+shoes"),
])
def test_unknown_sites_search_google(opened, step, url):
    # Never guess a URL: unknown sites become a Google search instead.
    plan = request(step)
    assert execute(plan, "something else") == "Done"
    assert opened == [url]
