"""Thousands of spoken variants of everyday commands, planned without the AI.

Each base command is wrapped in the filler people add when they talk ("hey Planet",
"please", "yaar", "for me", a stray "To" from speech-to-text, a full stop).
"""
import itertools

import pytest

from app.actions import apps, desktop, registry
from app.actions.apps import canonical
from app.actions.apps import Clarify
from app.planner.local import local_plan

PREFIX = ["", "please ", "Planet, ", "hey planet ", "can you ", "could you please ", "To ", "Okay, ", "यार ", "zara ",
          "एक बार ", "jaldi se ", "bhai ", "I want to "]
SUFFIX = ["", ".", " please", "?", " na", " yaar", " for me", " जल्दी", "!"]
WRAPS = list(itertools.product(PREFIX, SUFFIX))


def variants(text, i):
    """The bare command plus three fillers, picked so every filler gets used."""
    out = [text]
    for k in range(3):
        before, after = WRAPS[(i * 7 + k * 41) % len(WRAPS)]
        out.append((before + text + after).capitalize() if k == 1 else before + text + after)
    return out


def norm(value):
    return " ".join(str(value).casefold().replace("’", "'").split())


def steps(text):
    plan = local_plan(text)
    return [(s["name"], s["args"]) for s in plan["actions"]] if plan else None


def opens(target):
    def check(result):
        return bool(result) and any(n in ("open_app", "open_website") and target in (
            canonical(a.get("name") or a.get("name_or_url") or ""),
            canonical((a.get("name") or "").removesuffix(" folder"))) for n, a in result)
    return check


def searches(site, query, browser):
    def check(result):
        found = [a for n, a in result or [] if n == "web_search"]
        if not found or canonical(found[-1]["engine"]) != site or norm(found[-1]["query"]) != norm(query):
            return False
        if browser and not any(n == "open_app" and canonical(a["name"]) == browser for n, a in result):
            return False
        # One tab: the results page opens the site itself.
        return not any(n == "open_website" or n == "open_app" and canonical(a["name"]) == site for n, a in result)
    return check


def plays(song, service):
    def check(result):
        music = [a for n, a in result or [] if n == "play_music"]
        if not music or norm(song) not in norm(music[-1]["query"]):
            return False
        return service == "any" or service in {canonical(a.get("name", "")) for n, a in result if n == "open_app"}
    return check


def chat(person):
    return lambda result: any(n == "whatsapp_chat" and norm(a["to"]) == norm(person) for n, a in result or [])


def message(person, body):
    def same(got):
        got = norm(got).rstrip("?!")
        return got == norm(body) or got.startswith(norm(body) + " ") and got[len(body) + 1:] in ("yaar", "na", "जल्दी")
    return lambda result: any(n == "draft_whatsapp" and norm(a["to"]) == norm(person) and same(a["body"])
                              for n, a in result or [])


def one(action, **want):
    return lambda result: any(n == action and all(norm(a.get(f, "")) == norm(v) for f, v in want.items())
                              for n, a in result or [])


OPEN = ["open {x}", "{x} kholo", "{x} खोलो", "launch {x}", "start {x}", "{x} open karo", "{x} open करो", "go to {x}",
        "{x} chalu karo", "open the {x}", "{x} kholna", "{x} खोल दो", "{x}", "open up {x}", "{x} khol do",
        "can you open {x}"]
APPS = {"chrome": "chrome", "edge": "edge", "notepad": "notepad", "calculator": "calculator", "spotify": "spotify",
        "vs code": "vs code", "word": "word", "excel": "excel", "file explorer": "file explorer", "settings": "settings",
        "task manager": "task manager", "youtube": "youtube", "gmail": "gmail", "whatsapp": "whatsapp",
        "instagram": "instagram", "recycle bin": "recycle bin", "downloads": "downloads",
        "control panel": "control panel", "क्रोम": "chrome", "यूट्यूब": "youtube", "व्हाट्सएप": "whatsapp",
        "ms word": "word", "google chrome": "chrome", "microsoft edge": "edge"}
SEARCH = ["open {s} and search {q}", "open {s} then search for {q}", "{s} kholo aur {q} search karo",
          "{s} pe {q} search karo", "search {q} on {s}", "{s} par {q} dhundo", "search {s} for {q}",
          "{s} खोलो और {q} सर्च करो", "go to {s} and search {q}", "find {q} on {s}", "look up {q} on {s}",
          "{s} mein {q} search karo", "open {s} and look for {q}", "{s} pe jao aur {q} search karo"]
SITES = {"youtube": "youtube", "amazon": "amazon", "flipkart": "flipkart", "instagram": "instagram",
         "wikipedia": "wikipedia", "google": "google", "यूट्यूब": "youtube"}
BROWSERS = {"": None, "On Chrome, ": "chrome", "open chrome and ": "chrome", "Chrome pe ": "chrome",
            "In Edge, ": "edge", "chrome kholo aur ": "chrome", "open chrome then ": "chrome"}
PLAY = {"play {s} on youtube": "youtube", "youtube pe {s} chalao": "youtube", "youtube par {s} bajao": "youtube",
        "{s} play karo youtube pe": "youtube", "open youtube and play {s}": "youtube",
        "youtube kholo aur {s} chalao": "youtube", "यूट्यूब पर {s} चलाओ": "youtube", "play {s}": "any",
        "{s} chalao": "any", "{s} bajao": "any", "{s} gaana chalao": "any", "spotify pe {s} play karo": "spotify",
        "play {s} on spotify": "spotify", "spotify kholo aur {s} chalao": "spotify",
        "spotify par {s} chala do": "spotify", "open spotify and play {s}": "spotify", "{s} laga do": "any",
        "youtube pe {s} ke gaane chalao": "youtube", "On Chrome, open YouTube and play {s}": "youtube"}
CHATS = ["open {n}'s chat on whatsapp", "whatsapp pe {n} ki chat kholo", "open whatsapp and open {n}'s chat",
         "whatsapp kholo aur {n} ko dhundo", "open whatsapp and find {n}", "On Chrome, open WhatsApp and open {n}'s chat",
         "whatsapp par {n} ka chat kholo", "open chat with {n} on whatsapp", "go to {n}'s chat on whatsapp",
         "open whatsapp chat of {n}", "whatsapp mein {n} ki chat kholo", "{n} ki whatsapp chat kholo",
         "search {n} on whatsapp", "find {n} in whatsapp"]
SENDS = ["send {m} to {n} on whatsapp", "message {n} on whatsapp saying {m}", "open whatsapp and text {n} {m}",
         "whatsapp kholo aur {n} ko text karo {m}", "text {n} on whatsapp {m}", "whatsapp pe {n} ko {m} bhejo",
         "{n} ko whatsapp pe {m} bhejo", "whatsapp {n} {m}", "on whatsapp send {n} {m}",
         "open whatsapp and send {m} to {n}", "whatsapp par {n} ko message karo ki {m}"]
# Without a comma, “whatsapp Rahul Sharma hi” could split anywhere: those go to the AI.
UNSPLIT = {"whatsapp {n} {m}", "on whatsapp send {n} {m}", "open whatsapp and text {n} {m}"}
PEOPLE = ["Mukund", "Web of Santa", "Rahul Sharma"]
FIXED = [
    ("close this tab", one("browser_control", command="close_tab", target="")),
    ("ye tab band karo", one("browser_control", command="close_tab", target="")),
    ("naya tab kholo", one("browser_control", command="new_tab")),
    ("go back", one("browser_control", command="back")), ("peeche jao", one("browser_control", command="back")),
    ("reload the page", one("browser_control", command="refresh")),
    ("neeche scroll karo", one("browser_control", command="scroll_down")),
    ("switch to youtube tab", one("browser_control", command="switch_tab", target="youtube")),
    ("close youtube tab", one("browser_control", command="close_tab", target="youtube")),
    ("reopen the closed tab", one("browser_control", command="reopen_tab")),
    ("open incognito mode in chrome", one("browser_control", command="incognito", browser="chrome")),
    ("close all other tabs", one("browser_control", command="close_other_tabs")),
    ("minimise this window", one("window_control", command="minimize", target="")),
    ("notepad minimize karo", one("window_control", command="minimize", target="notepad")),
    ("maximize chrome", one("window_control", command="maximize", target="chrome")),
    ("spotify pe switch karo", one("window_control", command="focus", target="spotify")),
    ("go to notepad window", one("window_control", command="focus", target="notepad")),
    ("notepad band karo", one("close_app", name="notepad")),
    ("minimize all windows", one("system_control", command="show_desktop")),
    ("snap chrome to the left", one("window_control", command="snap_left", target="chrome")),
    ("type hello world", one("type_text", text="hello world")),
    ("hello world type karo", one("type_text", text="hello world")),
    ("press ctrl s", one("press_keys", keys="ctrl s")), ("enter dabao", one("press_keys", keys="enter")),
    ("copy this", one("press_keys", keys="ctrl+c")), ("save it", one("press_keys", keys="ctrl+s")),
    ("awaaz badhao", one("system_control", command="volume_up")),
    ("volume 40 par karo", one("system_control", command="volume_40")),
    ("gaana roko", one("system_control", command="play_pause")),
    ("agla gaana chalao", one("system_control", command="next_track")),
    ("lock my pc", one("system_control", command="lock")), ("screenshot lo", one("system_control", command="screenshot")),
    ("what time is it", one("show_time_or_date")), ("kitne baje hain", one("show_time_or_date")),
    ("what's the date today", one("show_time_or_date")), ("restart my computer", one("power", command="restart")),
    ("resume wali file kholo", one("open_file", name="resume")),
    ("open the projects folder", one("open_file", name="projects", kind="folder")),
]


def cases():
    out = {"open": [], "search": [], "play": [], "chat": [], "message": [], "fixed": []}
    for t, (x, target) in itertools.product(OPEN, APPS.items()):
        out["open"].append((t.format(x=x), opens(target)))
    for t, (s, site), (b, browser) in itertools.product(SEARCH, SITES.items(), BROWSERS.items()):
        out["search"].append((b + t.format(s=s, q="virat kohli"), searches(site, "virat kohli", browser)))
    for (t, service), song in itertools.product(PLAY.items(), ["kesariya", "arijit singh songs"]):
        out["play"].append((t.format(s=song), plays(song, service)))
    for t, n in itertools.product(CHATS, PEOPLE):
        out["chat"].append((t.format(n=n), chat(n)))
    for t, n, m in itertools.product(SENDS, PEOPLE, ["hi", "I will be late today"]):
        if not (t in UNSPLIT and " " in n):
            out["message"].append((t.format(n=n, m=m), message(n, m)))
    out["fixed"] = FIXED
    return out


CASES = cases()


@pytest.mark.parametrize("intent", list(CASES))
def test_spoken_variants_are_planned_locally(intent):
    failures = []
    for i, (text, check) in enumerate(CASES[intent]):
        for said in variants(text, i):
            result = steps(said)
            if not check(result):
                failures.append(f"{said!r} -> {result}")
    assert not failures, f"{len(failures)} failing, e.g.\n" + "\n".join(failures[:15])


@pytest.mark.parametrize("text", [
    "what is the capital of france", "tell me a joke", "write an email to Rahul about the meeting",
    "remind me to call mom at 5 pm", "alarm laga do 6 baje ka", "hi", "hello", "thank you", "kya haal hai",
    "koi gaana chalao", "video chalao", "next video chalao", "fan chalao", "tv chalao", "lock laga do",
    "wallpaper laga do", "type a letter to my boss about leave", "hey planet", "please", "I am bored",
])
def test_conversation_and_open_requests_go_to_the_ai(text):
    assert local_plan(text) is None


@pytest.mark.parametrize("text, expected", [
    ("type thank you", ("type_text", {"text": "thank you"})),
    ("type please wait", ("type_text", {"text": "please wait"})),
    ("hello world type karo", ("type_text", {"text": "hello world"})),
    ("text Mukund on whatsapp thank you", ("draft_whatsapp", {"to": "Mukund", "body": "thank you"})),
    ("whatsapp pe Mukund ko aa jao na bhejo", ("draft_whatsapp", {"to": "Mukund", "body": "aa jao na"})),
    ("message Mukund on whatsapp saying are you coming?", ("draft_whatsapp", {"to": "Mukund", "body": "are you coming?"})),
    ("play just dance", ("play_music", {"query": "just dance"})),
    ("Open Recycle Bill", ("open_app", {"name": "recycle bin"})),
    ("recycle bin", ("open_app", {"name": "recycle bin"})),
    ("YouTube पर अर्श के गाने चलाता हूँ", ("play_music", {"query": "अर्श songs"})),
    ("Spotify पे Party Bollywood song play कर दो", ("play_music", {"query": "Party Bollywood"})),
    ("Spotify पर पंजाबी song चला दो यार", ("play_music", {"query": "पंजाबी"})),
    ("एक बार Chrome पे WhatsApp खोलना और मेरे को text करो Hi", ("draft_whatsapp", {"to": "Me", "body": "Hi"})),
])
def test_words_reach_the_step_untouched(text, expected):
    assert expected in steps(text)


def test_every_planned_variant_builds_jobs(monkeypatch):
    """Plans the rules make must also run: no step the executor can't build."""
    monkeypatch.setattr(desktop, "installed", lambda name: False)
    seen, failures = set(), []
    for intent, items in CASES.items():
        for text, _ in items:
            plan = local_plan(text)
            key = repr(plan and plan["actions"])
            if not plan or key in seen:
                continue
            seen.add(key)
            try:
                jobs = registry.build_jobs([dict(s, args=dict(s["args"])) for s in plan["actions"]], text)
            except (Clarify, apps.SearchOffer):
                continue  # e.g. Word isn't installed on this PC: Planet asks instead
            except Exception as error:  # noqa: BLE001 - any crash is a failure
                failures.append(f"{text!r}: {error!r}")
                continue
            if len(jobs) != sum(s["name"] != "power" for s in plan["actions"]):  # power: confirmed separately
                failures.append(f"{text!r}: {len(jobs)} jobs for {len(plan['actions'])} steps")
    assert not failures, "\n".join(failures[:15])
