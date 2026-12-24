import io
import json
import wave

import pytest

from app import sarvam_client, storage
from app.actions import contacts, apps, google_account, review, reminders
from app.audio import clips, wav
from app.planner.local import local_plan, make


@pytest.mark.parametrize("speech,recipient,body", [
    ("Chrome खोल के web WhatsApp चालू करो और मम्मी को text करो Hi.", "Mummy", "Hi"),
    ("Chrome kholo aur WhatsApp pe Rahul Sharma ko message karo Hello friend", "Rahul Sharma", "Hello friend"),
    ("Open Chrome and then open web WhatsApp and text Papa saying I am coming home", "Papa", "I am coming home"),
    ("WhatsApp पर पापा को मैसेज करो कैसे हो?", "Papa", "कैसे हो?"),
])
def test_named(speech, recipient, body):
    steps = local_plan(speech)["actions"]
    assert steps[-1] == {"name": "draft_whatsapp", "args": {"to": recipient, "body": body}}


def test_no_swallowing():
    assert local_plan("WhatsApp pe Mummy ko text karo Hi aur kal 10 baje reminder lagao") is None
    assert local_plan("Spotify खोल के Billie Jean चला दे और कल reminder लगा दे") is None


def test_chain():
    plan = local_plan("Open Chrome then search Google for AI and open Gmail and show time")
    assert [s["name"] for s in plan["actions"]] == ["open_app", "web_search", "open_app", "show_time_or_date"]


def test_confirmation_before_all(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "LOG", tmp_path / "local.sqlite")
    calls = []
    monkeypatch.setattr(apps.os, "startfile", calls.append)
    monkeypatch.setattr(reminders, "schedule", lambda t, text: calls.append(text))
    plan = make(("open_website", {"name_or_url": "Gmail"}),
                ("draft_whatsapp", {"to": "Mummy", "body": "Hi"}),
                ("set_reminder", {"when": "in 5 minutes", "text": "Book tickets"}))
    review.prepare(plan, "", "")  # no saved number: WhatsApp will be searched by name later
    assert not calls  # nothing runs before confirmation
    contacts.save_phone("Mummy", "+919000000000")
    review.prepare(plan, "", "")
    assert not calls
    review.commit(plan, confirmed=True)
    assert calls[0] == "https://mail.google.com/" and "text=Hi" in calls[1]
    assert calls[2] == "Book tickets"


def test_multiple_drafts(monkeypatch):
    messages = []
    monkeypatch.setattr(google_account, "connect", lambda: "fake")
    monkeypatch.setattr(review.email_actions, "send_email", lambda token, d: messages.append(d["to"]))
    actions = []
    for address in ["one@example.org", "two@example.org"]:
        actions.extend([("draft_email", dict(to=address, subject="Hello", body="Hi", language="en")),
                        ("send_email", dict(draft_id="current"))])
    plan = make(*actions)
    review.prepare(plan, "", "")
    assert not messages
    review.commit(plan, confirmed=True)
    assert messages == ["one@example.org", "two@example.org"]


def test_multiple_calls(monkeypatch):
    def call(name):
        return {"function": {"name": "preview", "arguments": json.dumps(make(("open_app", {"name": name})))}}
    calls = [call("Chrome"), call("Calculator")]
    monkeypatch.setattr(sarvam_client, "post", lambda *a, **k: {"choices": [{"message": {"tool_calls": calls}}]})
    assert len(sarvam_client.plan_with_llm("", "")["actions"]) == 2
    calls[-1]["function"]["arguments"] = "broken"
    with pytest.raises(sarvam_client.Problem):
        sarvam_client.plan_with_llm("", "")


def test_long_audio(monkeypatch):
    rate = 16000
    data = bytes(range(256)) * (rate * 120 * 2 // 256)
    recording = wav(data, rate)
    reconstructed = bytearray()
    for clip in clips(recording):
        with wave.open(io.BytesIO(clip)) as reader:
            assert reader.getnframes() <= rate * 28
            reconstructed.extend(reader.readframes(reader.getnframes()))
    assert reconstructed == data
    count = iter(range(10))
    monkeypatch.setattr(sarvam_client, "post", lambda *a, **k: {"transcript": str(next(count))})
    assert sarvam_client.stt("test", recording) == "0 1 2 3 4"


def test_skip_step(monkeypatch):
    calls = []
    monkeypatch.setattr(apps.os, "startfile", calls.append)
    monkeypatch.setattr(reminders, "schedule", lambda t, text: calls.append(text))
    plan = make(("open_website", {"name_or_url": "Gmail"}),
                ("set_reminder", {"when": "in 5 minutes", "text": "Book tickets"}))
    review.prepare(plan, "", "")
    plan["actions"][1]["selected"] = False
    review.commit(plan, confirmed=True)
    assert calls == ["https://mail.google.com/"]
    assert plan["actions"][1]["result"] == "skipped"
