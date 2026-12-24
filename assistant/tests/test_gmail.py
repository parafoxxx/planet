"""Opening an email in Gmail by its place in the inbox."""
import pytest

from app.actions import gmail
from app.planner.local import local_plan


@pytest.mark.parametrize("text, which", [("मेरा Gmail open कर and पहला mail खोल।", "1"), ("open the first email in gmail", "1"),
                                         ("gmail pe dusra mail kholo", "2"), ("open my latest email", "1"),
                                         ("Gmail खोलो, उसमें पहली ईमेल खोलो", "1"), ("open the third mail", "3")])
def test_plans(text, which):
    assert [(s["name"], s["args"]) for s in local_plan(text)["actions"]] == [("open_email", {"which": which})]


def test_open_gmail_alone_is_still_the_website():
    assert local_plan("open gmail")["actions"][0]["name"] == "open_website"


@pytest.mark.parametrize("which, n", [("1", 1), ("2", 2), ("first", 1), ("दूसरा", 2), ("teesra", 3), ("", 1), ("99", 20)])
def test_position(which, n):
    assert gmail.position(which) == n


def test_clicks_the_chosen_row(monkeypatch):
    clicks = []
    monkeypatch.setattr(gmail, "show_inbox", lambda browser=None: 7)
    monkeypatch.setattr(gmail, "rows", lambda hwnd: [(100, 200), (100, 240), (100, 280)])
    monkeypatch.setattr(gmail.control, "current_window", lambda: 7)
    monkeypatch.setattr(gmail.control, "click", lambda x, y: clicks.append((x, y)))
    monkeypatch.setattr(gmail.time, "sleep", lambda s: None)
    assert gmail.open_email("2") == "Opened the second email in Gmail"
    assert clicks == [(100, 240)]


def test_never_clicks_when_another_window_is_in_front(monkeypatch):
    clicks = []
    monkeypatch.setattr(gmail, "show_inbox", lambda browser=None: 7)
    monkeypatch.setattr(gmail, "rows", lambda hwnd: [(100, 200)])
    monkeypatch.setattr(gmail.control, "current_window", lambda: 9)
    monkeypatch.setattr(gmail.control, "click", lambda x, y: clicks.append((x, y)))
    monkeypatch.setattr(gmail.time, "sleep", lambda s: None)
    with pytest.raises(gmail.Clarify):
        gmail.open_email("1")
    assert clicks == []
