import base64
import json
import sqlite3
from datetime import datetime, timedelta
from email import message_from_bytes
from email.policy import default

import pytest

from app import storage, sarvam_client
from app.actions import contacts, google_account, review, reminders
from app.actions.apps import Clarify
from app.planner.parser import parse
from app.planner.timeparse import parse_time
from app.request import Request, Reader

NOW = datetime(2026, 12, 14, 6, 0)


@pytest.mark.parametrize("text,day,hour,minute", [
    ("aaj 10 baje",14,10,0), ("kal 10 baje",15,10,0), ("parso 7",16,7,0),
    ("kal subah 8",15,8,0), ("dopahar 2 baje",14,14,0), ("shaam saade 4",14,16,30),
    ("raat 9 baje",14,21,0), ("sava 5",15,5,15), ("pune 6",15,5,45),
    ("next Monday 9 am",21,9,0), ("is Sunday 11",20,11,0),
    ("do ghante baad",14,8,0), ("30 minute mein",14,6,30),
    ("in 2 minutes",14,6,2), ("tomorrow at 10:30 PM",15,22,30),
    ("कल शाम साढ़े चार बजे",15,16,30), ("दो मिनट बाद",14,6,2),
    ("tomorrow 10:00",15,10,0), ("15 December 2026 4:30 PM",15,16,30),
])
def test_time(text, day, hour, minute):
    assert parse_time(text, NOW) == NOW.replace(day=day, hour=hour, minute=minute)


@pytest.fixture
def calls(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "LOG", tmp_path / "db.sqlite")
    contacts.save("Mummy", "Mum", "mum@example.org")
    requests = []
    monkeypatch.setattr(google_account, "connect", lambda: "fake")
    monkeypatch.setattr(google_account, "request", lambda *a, **kw: requests.append((a, kw)))
    return requests


def make(*steps):
    return parse(json.dumps({"actions": [{"name": n, "args": a} for n, a in steps],
                             "clarification": None, "spoken_summary": "yes?"}))


DRAFT = ("draft_email", dict(to="Mummy", subject="Sunday", body="Coming home", language="en"))
SEND = ("send_email", dict(draft_id="current"))
REMIND = ("set_reminder", dict(when="in 2 minutes", text="Tickets"))
EVENT = ("create_calendar_event", dict(title="Travel", start="kal 10 baje",
                                       end="kal 11 baje", attendees=["Mummy"]))


@pytest.mark.parametrize("steps", [(DRAFT, SEND), (REMIND,), (EVENT,)])
def test_no_confirmation(calls, steps):
    plan = make(*steps)
    review.prepare(plan, "", "")
    with pytest.raises(sarvam_client.Problem):
        review.commit(plan)
    assert not calls
    with reminders.connect() as db:
        assert not db.execute("SELECT * FROM reminders").fetchall()


def test_contact(calls):
    contacts.save("Sir", "Rahul Kumar", "rk@example.org")
    contacts.save("Buddy", "Rahul Sharma", "rs@example.org")
    for wrong in ("Rahul", "Papa", "Unknown"):
        with pytest.raises(Clarify):
            contacts.resolve(wrong)
    assert contacts.resolve("SIR") == "rk@example.org"
    with pytest.raises(Clarify):
        review.prepare(make(SEND), "", "")
    assert not calls


@pytest.mark.parametrize("answer", ["haan", "yes", "bhej do", "हाँ, भेज दो।", "yes but wait",
                                    "नहीं", "cancel", "I said yes yesterday"])
def test_confirmation(calls, monkeypatch, answer):
    plan = make(DRAFT, SEND)
    review.prepare(plan, "", "")
    plan["actions"][0]["args"]["body"] = "Edited content"
    monkeypatch.setattr(sarvam_client, "stt", lambda *args: answer)
    request = Request("test", b"audio", pending=("mail", plan))
    request.run()
    accepted = answer in ("haan", "yes", "bhej do", "हाँ, भेज दो।")
    assert len(calls) == int(accepted)
    with sqlite3.connect(storage.LOG) as db:
        assert db.execute("SELECT confirmed FROM history").fetchone()[0] == int(accepted)
    if accepted:
        msg = message_from_bytes(base64.urlsafe_b64decode(calls[0][1]["json"]["raw"]), policy=default)
        assert msg["To"] == "mum@example.org" and msg.get_content().strip() == "Edited content"
        with pytest.raises(sarvam_client.Problem):
            review.commit(plan, confirmed=True)
        assert len(calls) == 1


def test_invite(calls):
    plan = make(EVENT)
    review.prepare(plan, "", "")
    review.commit(plan, confirmed=True)
    payload = calls[0][1]
    assert payload["params"]["sendUpdates"] == "all"
    assert payload["json"]["attendees"] == [{"email": "mum@example.org"}]
    assert datetime.fromisoformat(payload["json"]["start"]["dateTime"]).tzinfo


def test_draft_alone(calls):
    plan = make(DRAFT)
    review.prepare(plan, "", "")
    with pytest.raises(sarvam_client.Problem):
        review.commit(plan, confirmed=True)
    assert not calls


def test_hindi_inbox(calls, monkeypatch):
    def get(token, method, url, **kwargs):
        assert method == "GET"
        if url.endswith("messages"):
            assert kwargs["params"]["maxResults"] == 5
            return {"messages": [{"id": str(i)} for i in range(5)]}
        return {"payload": {"headers": [{"name": "Subject", "value": "Meeting"},
                                        {"name": "From", "value": "Dad <p@example.org>"}]},
                "snippet": "Tomorrow"}
    monkeypatch.setattr(google_account, "request", get)
    monkeypatch.setattr(sarvam_client, "summary", lambda key, body, hi: "कल" if hi else "Tomorrow")
    plan = make(("summarise_unread_emails", {"reply_language": "hi"}))
    review.prepare(plan, "", "test")
    reader = Reader("test", plan["actions"])
    text, hi = reader.parts[0]
    assert hi and text.count("Dad · Meeting") == text.count("कल") == 5
    monkeypatch.setattr(sarvam_client, "speech", lambda key, text, hi: [b"wav"] if hi else [])
    monkeypatch.setattr("app.request.winsound.PlaySound", lambda wav, flags: calls.append(wav))
    reader.run()
    assert calls == [b"wav"]


def test_reminder_restart(calls):
    plan = make(REMIND)
    review.prepare(plan, "", "")
    review.commit(plan, confirmed=True)
    assert not reminders.deliver(calls.append)
    with reminders.connect() as db:
        db.execute("UPDATE reminders SET due=0")
    assert reminders.deliver(calls.append)
    assert not reminders.deliver(calls.append)
    assert calls == ["Tickets"]


def test_google_failure_stops(calls, monkeypatch):
    plan = make(DRAFT, SEND, REMIND)
    review.prepare(plan, "", "")
    def fail(*a, **kw):
        calls.append(1)
        raise sarvam_client.Problem("Offline")
    monkeypatch.setattr(google_account, "request", fail)
    with pytest.raises(sarvam_client.Problem):
        review.commit(plan, confirmed=True)
    assert calls == [1]
    assert [s["result"] for s in plan["actions"]] == ["draft", "failed", "skipped"]
