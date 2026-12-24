import json
import time

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app import main, sarvam_client, storage
from app.actions import contacts, google_account, reminders
from app.planner.parser import parse
from app.request import Request


@pytest.fixture
def lion(monkeypatch, tmp_path):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(storage, "LOG", tmp_path / "history.sqlite")
    monkeypatch.setattr(main.user, "RegisterHotKey", lambda *args: 1)
    monkeypatch.setattr(main.user, "UnregisterHotKey", lambda *args: 1)
    monkeypatch.setattr(main.config, "KEY", "test")
    widget = main.Lion()
    widget.scheduler.stop()
    yield widget
    widget.quit()
    widget.panel.close()
    widget.close()
    app.processEvents()


def wait(lion):
    deadline = time.monotonic() + 5
    while (lion.worker or lion.reader) and time.monotonic() < deadline:
        QTest.qWait(20)
    assert not lion.worker and not lion.reader


@pytest.mark.parametrize("choice", ["cancel", "confirm"])
def test_buttons(lion, monkeypatch, choice):
    calls = []
    contacts.save("Mummy", "Mum", "mum@example.org")
    steps = [{"name": "draft_email", "args": {"to": "Mummy", "subject": "Sunday",
              "language": "en", "body": "I am coming home."}},
             {"name": "send_email", "args": {"draft_id": "current"}}]
    monkeypatch.setattr(sarvam_client, "stt", lambda *args: "Mummy ko mail karo")
    monkeypatch.setattr(sarvam_client, "plan_with_llm", lambda *args: parse(json.dumps(
        {"actions": steps, "clarification": None, "spoken_summary": "Send?"})))
    monkeypatch.setattr(sarvam_client, "speech", lambda *args: [])
    monkeypatch.setattr(google_account, "connect", lambda: "fake")
    monkeypatch.setattr(google_account, "request", lambda *a, **kw: calls.append(kw))
    lion.start_request(Request("test", b"test"))
    wait(lion)
    assert lion.panel.confirm.isVisible() and lion.panel.edit.isVisible() and not calls
    getattr(lion.panel, choice).click()
    wait(lion)
    assert len(calls) == int(choice == "confirm")
    assert not lion.panel.confirm.isVisible() and not lion.pending


def test_tray_delivery(lion, monkeypatch):
    alerts = []
    lion.panel.hide()
    monkeypatch.setattr(lion.tray, "showMessage", lambda *args: alerts.append(args))
    with reminders.connect() as db:
        db.execute("INSERT INTO reminders(due,text) VALUES(0,'Ticket')")
    lion.deliver()
    lion.deliver()
    assert len(alerts) == 1 and alerts[0][1] == "Ticket"
    assert not lion.panel.isVisible()


def test_missing_google_file(monkeypatch, tmp_path):
    monkeypatch.setattr(google_account, "CLIENT", tmp_path / "missing.json")
    with pytest.raises(sarvam_client.Problem, match="credentials.json"):
        google_account.connect()


def test_typed_local_without_key(lion, monkeypatch):
    lion.key = ""
    calls = []
    monkeypatch.setattr("app.actions.apps.os.startfile", calls.append)
    lion.present("Ready")
    lion.panel.input.setText("Open Gmail")
    lion.panel.go.click()
    wait(lion)
    assert calls == ["https://mail.google.com/"]
    assert lion.panel.input.text() == ""
    assert lion.panel.status.text() == "Done"


def test_unknown_service_requires_click(lion, monkeypatch):
    lion.key = ""
    calls = []
    monkeypatch.setattr("app.actions.desktop.installed", lambda name: False)
    monkeypatch.setattr("app.actions.apps.os.startfile", calls.append)
    lion.typed("Open MysterySite")
    wait(lion)
    assert not calls and lion.panel.search.isVisible()
    lion.panel.search.click()
    wait(lion)
    assert calls == ["https://www.google.com/search?q=mysterysite"]
    assert not lion.panel.search.isVisible()
