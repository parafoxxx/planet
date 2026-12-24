from datetime import datetime
from zipfile import ZipFile

from app.actions import files
from app.planner.local import local_plan, office_request
from app.planner.timeparse import parse_time


def test_inbox_not_music():
    request = local_plan("ज़रा मेरी दो unread emails की summary हिंदी में सुना दो ना।")
    assert request["actions"] == [{"name": "summarise_unread_emails",
                                   "args": {"count": 2, "reply_language": "hi"}}]
    assert local_plan("Summarise my unread emails in Hindi")["actions"][0]["args"] == {
        "count": 5, "reply_language": "hi"}


def test_review_time():
    plan = local_plan("कल सुबह 10:00 से 11:00 बजे तक, रिया के साथ launch review की meeting calendar में डाल दो।")
    [action] = plan["actions"]
    assert action["name"] == "create_calendar_event"
    args = action["args"]
    assert args["attendees"] == ["रिया"] and args["title"] == "launch review"
    now = datetime(2026, 3, 31, 20)
    assert parse_time(args["start"], now) == datetime(2026, 4, 1, 10)
    assert parse_time(args["end"], now) == datetime(2026, 4, 1, 11)
    assert office_request("kal shaam 5 se 6 tak Amit ke saath demo ki meeting calendar mein daal do aur open Chrome") is None


def test_blank_office_template(tmp_path, monkeypatch):
    source = tmp_path / 'template.pptx'
    source.touch()
    monkeypatch.setattr(files, 'template', lambda ext: source)
    monkeypatch.setattr(files, 'location', lambda where: tmp_path)
    monkeypatch.setattr(files.os, 'startfile', lambda path: None)
    files.create_file('Pitch', 'powerpoint')
    with ZipFile(tmp_path / 'Pitch.pptx') as pptx:
        assert 'ppt/presentation.xml' in pptx.namelist()
    assert source.stat().st_size == 0

