"""Calendar events without a Google sign-in: Google Calendar's new-event page, filled in."""
from datetime import datetime

import pytest

from app.actions.calendar_draft import describe, until, url, window
from app.planner.local import local_plan

NOW = datetime(2026, 12, 15, 23, 20)  # a Tuesday night


@pytest.mark.parametrize("words, want", [
    ("7 से 8 के बीच में, Saturday को", "Sat 19 Dec · 7 PM–8 PM"),
    ("kal subah 9 se 10", "Wed 16 Dec · 9 AM–10 AM"),
    ("friday 10:30 am to 12", "Fri 18 Dec · 10:30 AM–12 PM"),
    ("10 pm to 1 am sunday", "Sun 20 Dec · 10 PM–1 AM"),
    ("5 baje", "Wed 16 Dec · 5 PM–6 PM"),
])
def test_window(words, want):
    assert describe(*window(words, NOW)) == want


def test_past_time_today_is_refused():
    with pytest.raises(ValueError):
        window("aaj 4 baje", NOW)


def test_separate_end_follows_the_start():
    begin, _ = window("Saturday 7 pm", NOW)
    assert describe(begin, until("Saturday 8", begin)) == "Sat 19 Dec · 7 PM–8 PM"


def test_url_is_calendars_own_template():
    assert url("Gym", *window("saturday 7 to 8", NOW)) == (
        "https://calendar.google.com/calendar/render?action=TEMPLATE&text=Gym&dates=20261219T190000%2F20261219T200000")


@pytest.mark.parametrize("text, title", [("एक event add करें 7 से 8 के बीच में, Saturday को।", "Event"),
                                         ("add a gym event tomorrow from 6 to 7", "Gym"),
                                         ("kal subah 9 baje meeting daal do", "Meeting")])
def test_plans(text, title):
    [step] = local_plan(text)["actions"]
    assert step["name"] == "calendar_draft" and step["args"]["title"] == title


def test_no_time_goes_to_the_planner():
    assert local_plan("add an event") is None
