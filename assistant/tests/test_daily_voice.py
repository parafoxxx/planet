import pytest
from app import config
from app.actions import apps, review, spotify, registry
from app.planner.local import local_plan
from app.planner import rewrite


@pytest.mark.parametrize("text, target", [
    ("यूट्यूबवर गोवा बीच शोध.", "https://www.youtube.com/results?search_query=%E0%A4%97%E0%A5%8B%E0%A4%B5%E0%A4%BE+%E0%A4%AC%E0%A5%80%E0%A4%9A"),
    ("YouTube वर Goa Beach शोध.", "https://www.youtube.com/results?search_query=Goa+Beach"),
    ("युट्युबवर Goa beach शोधा", "https://www.youtube.com/results?search_query=Goa+beach"),
    ("Youtuber best beaches in Goa शोधून दाखव.", "https://www.youtube.com/results?search_query=best+beaches+in+Goa"),
    ("YouTube वर Goa Beach song शोध", "https://www.youtube.com/results?search_query=Goa+Beach+song"),
    ("YouTube वर Pune food शोध", "https://www.youtube.com/results?search_query=Pune+food"),
    ("Search Gmail for hotel bookings", "https://mail.google.com/mail/u/0/#search/hotel+bookings"),
    ("Open Night Light settings.", "ms-settings:nightlight"),
    ("Open sound settings.", "ms-settings:sound"),
])
def test_keep_explicit_destination(monkeypatch, text, target):
    monkeypatch.setattr(config, "setting", lambda *a: "always")
    monkeypatch.setattr(rewrite, "rewrite", lambda *a: pytest.fail("unexpected rewrite"))
    plan, _ = rewrite.plan("key", text)
    assert registry.build_jobs(plan["actions"], text)[0].args == (target,)


def test_spoken_percent():
    assert local_plan("25 मिनट का focus timer लगाओ।")["actions"][0]["args"] == {"command":"focus_25"}
    assert local_plan("Set system volume to forty percent.")["actions"][0]["args"] == {"command": "volume_40"}
    assert local_plan("Set Spotify volume to twenty-five percent.")["actions"][0]["args"] == {"app":"spotify", "level":"25"}


def test_review_draft_locally(monkeypatch):
    text = "Draft a WhatsApp message to Kabir saying, I will be there in ten minutes."
    plan = local_plan(text)
    opened = []
    monkeypatch.setitem(registry.ALLOWED_ACTIONS, "draft_whatsapp", lambda a,t: lambda: opened.append(a) or "opened")
    assert review.prepare(plan, text, "") == "Open draft in WhatsApp?"
    assert not opened
    assert plan["actions"][0]["result"] == "pending"
    review.commit(plan, confirmed=True, transcript=text)
    assert opened == [{"to": "Kabir", "body": "I will be there in ten minutes"}]


def test_spotify_search(monkeypatch, tmp_path):
    (tmp_path / "spotify.exe").touch()
    monkeypatch.setitem(spotify.APPS, "spotify", [tmp_path / "spotify.exe"])
    opened = []
    monkeypatch.setattr(apps.os, "startfile", opened.append)
    for query in ["Jazz", "Deep Focus"]:
        text = "Search Spotify for " + query
        review.prepare(local_plan(text), text, "")
    assert opened == ["spotify:search:Jazz", "https://open.spotify.com/search/Deep%20Focus"]


@pytest.mark.parametrize("text, expected", [
    ("बाकी सारी window minimize कर दो।", ("window_control", "minimize_others")),
    ("Baaki saari windows minimize kar do", ("window_control", "minimize_others")),
    ("बाकी सब windows minimize करो", ("window_control", "minimize_others")),
    ("Gmail-मध्ये hotel booking शोध.", ("web_search", "hotel booking")),
])
def test_found_by_language_check(text, expected):
    steps = local_plan(text)["actions"]
    assert len(steps) == 1 and steps[0]["name"] == expected[0] and expected[1] in steps[0]["args"].values()


def test_planner_never_repeats_a_step():
    import json
    from app.planner.parser import parse
    once = {"name": "set_reminder", "args": {"text": "Call mom", "when": "6 pm"}}
    plan = parse(json.dumps({"actions": [once, dict(once)], "spoken_summary": "OK"}))
    assert len(plan["actions"]) == 1
    twice = {"name": "system_control", "args": {"command": "volume_up"}}
    assert len(parse(json.dumps({"actions": [twice, dict(twice)], "spoken_summary": "OK"}))["actions"]) == 2


def test_screen_agent_gmail_search_becomes_site_search(monkeypatch):
    monkeypatch.setattr(rewrite, "rewrite", lambda *a: ["do on screen: search Gmail for hotel booking"])
    plan, _ = rewrite.plan("key", "जीमेलमध्ये हॉटेल बुकिंग शोध")
    assert [(s["name"], s["args"]["engine"].casefold()) for s in plan["actions"]] == [("web_search", "gmail")]
