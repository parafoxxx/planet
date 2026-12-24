"""“Saturday ko 7 se 8 ek event add karo”: open Google Calendar's new-event page filled in.

Needs no Google sign-in in Planet: the page opens in the browser where Calendar is already signed
in, and nothing is saved until the user clicks Save there.
"""
import re
from datetime import datetime, timedelta
from urllib.parse import urlencode

DAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
        "somvar": 0, "mangalvar": 1, "budhvar": 2, "guruvar": 3, "shukravar": 4, "shanivar": 5, "ravivar": 6,
        "सोमवार": 0, "मंगलवार": 1, "बुधवार": 2, "गुरुवार": 3, "शुक्रवार": 4, "शनिवार": 5, "रविवार": 6,
        "मंडे": 0, "ट्यूसडे": 1, "वेडनेसडे": 2, "थर्सडे": 3, "फ्राइडे": 4, "सैटरडे": 5, "संडे": 6}
AM = r"subah|morning|सुबह|am|a\.m\."
PM = r"shaam|sham|evening|raat|night|dopahar|afternoon|शाम|रात|दोपहर|pm|p\.m\."


def day_of(words, now):
    """The date a spoken day names: today, kal, parso, Saturday, शनिवार; None if no day was said."""
    text = words.casefold()
    if re.search(r"(?<!\w)(?:today|aaj|आज)(?!\w)", text):
        return now.date()
    if re.search(r"(?<!\w)(?:day after tomorrow|parso|parson|परसों|परसो)(?!\w)", text):
        return now.date() + timedelta(days=2)
    if re.search(r"(?<!\w)(?:tomorrow|kal|कल)(?!\w)", text):
        return now.date() + timedelta(days=1)
    for name, index in DAYS.items():
        if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text):
            gap = (index - now.weekday()) % 7
            return now.date() + timedelta(days=gap or (7 if "next" in text else 0))
    return None


def hour24(hour, minute, period, guess_from=None):
    """Spoken 7 → 19:00 unless “subah/am” was said. Without a period: 1–7 is afternoon or evening,
    8–11 morning; an end time follows its start (7 se 8 → 7 PM to 8 PM)."""
    if not 1 <= hour <= 12 and not (0 <= hour <= 23 and period is None):
        raise ValueError
    if hour > 12:
        return hour, minute
    if period == "am":
        return hour % 12, minute
    if period == "pm":
        return hour % 12 + 12, minute
    if guess_from is not None:
        start = guess_from
        for value in (hour % 12, hour % 12 + 12):
            if value * 60 + minute > start[0] * 60 + start[1]:
                return value, minute
        return hour % 12 + 12, minute
    return (hour % 12 + 12, minute) if hour <= 7 or hour == 12 else (hour, minute)


def times(words):
    """(start (h, m), end (h, m) or None) from “7 se 8”, “from 7 to 8 pm”, “at 5”, “शाम 6 बजे”."""
    text = words.casefold().replace("बजे", " ").replace("baje", " ")
    period = "am" if re.search(r"(?<!\w)(?:" + AM + r")(?!\w)", text) else (
        "pm" if re.search(r"(?<!\w)(?:" + PM + r")(?!\w)", text) else None)
    clock = r"(\d{1,2})(?:[:.](\d\d))?\s*(am|pm|a\.m\.|p\.m\.)?"
    pair = re.search(clock + r"\s*(?:से|se|to|till|until|tak|-|–|and)\s*" + clock, text)
    if pair:
        h1, m1, p1, h2, m2, p2 = pair.groups()
        p1 = (p1 or "").replace(".", "") or (p2 or "").replace(".", "") or period
        p2 = (p2 or "").replace(".", "") or None
        start = hour24(int(h1), int(m1 or 0), p1)
        end = hour24(int(h2), int(m2 or 0), p2, start)  # the first such clock time after the start
        return start, end
    single = re.search(clock, text)
    if single:
        h, m, p = single.groups()
        return hour24(int(h), int(m or 0), (p or "").replace(".", "") or period), None
    return None, None


def window(when, now=None):
    """(start datetime, end datetime) for spoken words like “Saturday 7 se 8”."""
    now = now or datetime.now()
    start, end = times(when)
    if start is None:
        raise ValueError("no time")
    day = day_of(when, now) or now.date()
    begin = datetime(day.year, day.month, day.day, *start)
    if begin <= now and day == now.date() and not re.search(r"(?<!\w)(?:today|aaj|आज)(?!\w)", when.casefold()):
        begin += timedelta(days=1)  # “7 baje meeting” said at 9 pm means tomorrow
    elif begin <= now:
        raise ValueError("in the past")
    day = begin.date()
    finish = datetime(day.year, day.month, day.day, *end) if end else begin + timedelta(hours=1)
    if finish <= begin:
        finish += timedelta(days=1)
    return begin, finish


def url(title, begin, finish):
    stamp = "%Y%m%dT%H%M%S"
    return "https://calendar.google.com/calendar/render?" + urlencode({
        "action": "TEMPLATE", "text": title, "dates": begin.strftime(stamp) + "/" + finish.strftime(stamp)})


def describe(begin, finish):
    fmt = lambda t: t.strftime("%I:%M %p").lstrip("0").replace(":00", "")
    return f"{begin.strftime('%a %d %b')} · {fmt(begin)}–{fmt(finish)}"


def until(end, begin):
    """The end time said separately (“8 pm”, “Saturday 8”), on the start's day unless it names one."""
    first, _ = times(end)
    if first is None:
        raise ValueError("no end time")
    text = end.casefold()
    explicit = re.search(r"(?<!\w)(?:am|pm|a\.m\.|p\.m\.|" + AM + "|" + PM + r")(?!\w)", text)
    h, m = first if explicit else hour24(int(re.search(r"\d{1,2}", text)[0]) % 12 or 12,
                                         first[1], None, (begin.hour, begin.minute))
    day = day_of(end, begin) or begin.date()
    finish = datetime(day.year, day.month, day.day, h, m)
    return finish if finish > begin else finish + timedelta(days=1)


def draft(title, start, end=""):
    from .apps import Clarify, launch
    try:
        begin, finish = window(start)
        if end.strip():
            finish = until(end, begin)
    except ValueError as error:
        raise Clarify("That time has already passed today. Say the day too, like “kal 4 baje”."
                      if "past" in str(error) else "When is it? Say a day and time, like “Saturday 7 se 8 baje”.") from None
    launch(url(title or "Event", begin, finish))
    return f"Calendar · “{title or 'Event'}” {describe(begin, finish)} · check it and click Save"
