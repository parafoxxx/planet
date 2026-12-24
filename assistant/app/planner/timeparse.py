"""Normalize spoken Hindi clocks before interpreting them in Windows local time."""
import re
from datetime import datetime, timedelta

import dateparser

WORDS = dict(zip(
    "एक दो तीन चार पांच पाँच छह छः सात आठ नौ दस ग्यारह बारह तीस".split(),
    "1 2 3 4 5 5 6 6 7 8 9 10 11 12 30".split()))
WORDS.update(dict(zip("ek do teen char chaar paanch chhe saat aath nau das gyarah barah".split(),
                      "1 2 3 4 4 5 6 7 8 9 10 11 12".split())))
WORDS.update({"aaj":"today", "आज":"today", "कल":"tomorrow", "kal":"tomorrow",
              "परसों":"parso", "परसो":"parso", "सुबह":"subah", "दोपहर":"dopahar",
              "शाम":"shaam", "रात":"raat", "बजे":"baje", "साढ़े":"saade", "साढे":"saade",
              "सवा":"sava", "पौने":"pune", "घंटे":"hours", "घंटा":"hour", "मिनट":"minutes",
              "बाद":"baad", "में":"mein", "को":"", "के":"", "की":"", "at":""})
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()


def parse_time(value, now=None):
    now = now or datetime.now()
    text = " ".join(WORDS.get(w, w) for w in value.casefold().replace(",", " ").split())
    text = " ".join(text.split())
    relative = re.fullmatch(r"(?:in )?(\d+) (hours?|ghante?|minutes?|mins?)(?: baad| mein| me| from now)?", text)
    if relative:
        count = int(relative[1])
        if not 0 < count <= 100000:
            raise ValueError
        return now + timedelta(minutes=count * (1 if relative[2].startswith("m") else 60))
    text = re.sub(r"\b(saade|sadhe|sava|sawa|pune|paune) (\d{1,2})\b",
                  fraction, text)
    text = re.sub(r"\b(baje|bajey|ko)\b", "", text)
    period = re.search(r"\b(subah|morning|dopahar|afternoon|shaam|sham|evening|raat|night)\b", text)
    if period:
        text = text.replace(period[0], "").strip()
        if not re.search(r"(am|pm)\b", text):
            hour = re.search(r"(\d{1,2})(?::\d\d)?\s*$", text)
            if not hour:
                raise ValueError
            am = period[0] in ("subah", "morning") or (period[0] in ("raat", "night") and int(hour[1]) in (12, 1, 2, 3, 4))
            text += " am" if am else " pm"
    text = " ".join(text.split())
    clock = re.fullmatch(r"(?:(today|tomorrow|parso|day after tomorrow|(?:(?:next|is|this) )?(?:" +
                         "|".join(DAYS) + r")) )?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", text)
    if clock:
        day, hour, minute, meridian = clock.groups()
        hour = int(hour)
        if meridian:
            if not 1 <= hour <= 12:
                raise ValueError
            hour = hour % 12 + 12 * (meridian == "pm")
        result = now.replace(hour=hour, minute=int(minute or 0), second=0, microsecond=0)
        if day in ("tomorrow", "parso", "day after tomorrow"):
            result += timedelta(days=1 if day == "tomorrow" else 2)
        elif day and day != "today":
            gap = (DAYS.index(day.split()[-1]) - now.weekday()) % 7
            result += timedelta(days=gap or (7 if day.startswith("next ") or result <= now else 0))
        elif not day and result <= now:
            result += timedelta(days=1)
    else:
        if not re.search(r"\d:\d\d|\d\s*(am|pm)\b", text):
            raise ValueError
        result = dateparser.parse(text, languages=["en"], settings={
            "RELATIVE_BASE": now, "PREFER_DATES_FROM": "future", "DATE_ORDER": "DMY"})
        if result and result.tzinfo:
            result = result.astimezone().replace(tzinfo=None)
    if not result or result <= now:
        raise ValueError
    return result


def fraction(match):
    word, value = match.groups()
    hour = int(value)
    if not 1 <= hour <= 12:
        raise ValueError
    if word in ("pune", "paune"):
        return f"{hour - 1 or 12}:45"
    return f"{hour}:30" if word in ("saade", "sadhe") else f"{hour}:15"
