"""Sarvam first: turn what the user said (Hindi, English, mixed, rambling) into short, plain
English commands that Planet's quick rules understand, then plan those.

Message text and names stay exactly as spoken; only the instruction around them is rewritten.
"""
import json
import re

from .. import sarvam_client

SYSTEM = """You turn a spoken request for a Windows desktop assistant into short, plain English commands.
The user speaks Hindi, English or a mix, in any script, and may ramble or repeat themselves.
Work out what they want done and write one command per task, in order. Drop filler, repetition
and explanation. Use these forms (words in <> are filled from what they said; never use any
example words of your own):

open <app or website>
open <website> in <browser>
close <app>
close the <website> tab in <browser>
close the <website> tab
close all tabs except <website>
close other tabs | new tab | reopen closed tab | next tab | previous tab | show my tabs
side by side                                this browser window on the left, a new one on the right
switch to <app>                              a program window
switch to the <website> tab                  only for a website in a browser
play <song, artist or mood> on youtube music
play <video> on youtube                      only when they say video or YouTube
play <song> on spotify                       only when they say Spotify
play <game>  |  play a game
search google for <words>  |  search youtube for <words>  |  search gmail for <words>  |  search instagram for <words>  |  search linkedin for <words>
on whatsapp, text <name> saying <message>    (never sent automatically)
open whatsapp chat with <name>               also for "find <name>" or "search <name>" on WhatsApp
read my whatsapp messages  |  read whatsapp messages from <name>
open the first email in gmail  |  open the second email in gmail
make a folder named <name> on the desktop  |  make a <kind> file named <name> in the <folder> folder
(<kind> is txt, word, excel, powerpoint, python ...; a file in the folder just made: in it)
remind me to <task> at <time>
add a calendar event <title> on <day> from <time> to <time>   (title: Event if not said)
write an email to <name> about <topic>
type <text>  |  press <keys>
set <app> volume to <number>               only that app (Spotify, Chrome ...), never the system volume
volume up | volume down | volume <number> | mute | pause | next song | brightness up
take a screenshot | lock the pc | dark mode
minimize <app> | maximize <app> | minimize all other windows | show desktop
snap <app> to the left  |  snap <app> to the right
do on screen: <the whole task>             a task inside a website or app that needs clicking and
                                             typing there (write a LinkedIn post, reply to a mail,
                                             fill a form). Never for things the forms above can do.
<the question itself, in English>            for anything to answer

Rules:
- "Spotify volume 20" or "Spotify ka volume 20 kar" is set spotify volume to 20; keep the app.
- "Chrome pe X band karo" or "Chrome ka X band karo" closes the X tab in Chrome, never Chrome itself.
- Copy names, song titles, search words and message text exactly as said, in the same script.
  When they spell out how a contact is saved ("jo <name> ke naam se hai"), use that full name.
  "Me", "mujhe", "mere ko" as the person to text stays "me".
- Never add a task they did not ask for. Never close, send, delete or buy anything they did not ask for.
- If the words are not a request (noise, a half sentence, a complaint about what happened, talking to
  someone else), output exactly: UNCLEAR"""

TIMEOUT = 8  # seconds; past this the quick rules and the full planner take over

TOOL = {"type": "function", "function": {
    "name": "commands",
    "description": "The user's request as plain English commands, one per task, in order.",
    "parameters": {"type": "object", "properties": {
        "commands": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 8}},
        "required": ["commands"]}}}


def rewrite(key, transcript, history=""):
    """[“open brave”, “play a game”] for “Brave open कर, उसके बाद वहां पर कोई भी एक game चला दे”."""
    content = f"{history}\n\nNew request: {transcript}" if history else transcript
    result = sarvam_client.post(key, "/v2/chat/completions", timeout=TIMEOUT, retries=1, json={
        **sarvam_client.brain(), "tools": [TOOL], "tool_choice": "required",
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}]})
    try:
        raw = result["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]
        commands = (raw if isinstance(raw, dict) else json.loads(raw))["commands"]
    except (KeyError, IndexError, TypeError, ValueError):
        return []
    clean = []
    for command in commands if isinstance(commands, list) else []:
        command = re.sub(r"\s+", " ", str(command)).strip(" .")
        command = re.sub(r"^open (.+?) in \1$", r"open \1", command, flags=re.I)  # “open youtube in youtube”
        if command and len(command) <= 400 and not re.search(r"[\x00-\x1f]", command):
            clean.append(command)
    return clean[:8]


def tidy(steps):
    """Drop steps a later one already covers: “open WhatsApp”, “open Mukund's chat”, “text Mukund hi”
    is just the draft, which opens WhatsApp and the chat itself."""
    from ..actions.apps import canonical
    drafts = {str(a.get("to", "")).casefold() for n, a in steps if n == "draft_whatsapp"}
    chats = drafts | {str(a.get("to", "")).casefold() for n, a in steps if n == "whatsapp_chat"}
    kept = []
    for name, args in steps:
        if name == "whatsapp_chat" and str(args.get("to", "")).casefold() in drafts:
            continue
        if (name in ("open_website", "open_app") and chats
                and str(args.get("name_or_url") or args.get("name") or "").casefold() in ("whatsapp", "whatsapp web")):
            continue
        if (name in ("open_app", "open_website") and any(n == "open_email" for n, _ in steps)
                and re.search(r"gmail|mail\.google", str(args.get("name_or_url") or args.get("name") or ""), re.I)):
            continue  # opening an email opens Gmail itself
        if (name, args) in kept:
            continue
        if name in ("open_app", "open_website"):  # “open youtube”, then “play X on youtube”
            opened = canonical(args.get("name_or_url") or args.get("name") or "")
            if any(n in ("open_app", "open_website")
                   and canonical(a.get("name_or_url") or a.get("name") or "") == opened for n, a in kept):
                continue
        kept.append((name, args))
    return kept


# The words in a step that must come from what the user said, not from Sarvam's imagination.
SAID = {"draft_whatsapp": ("to", "body"), "whatsapp_chat": ("to",), "read_whatsapp": ("who",),
        "play_music": ("query",), "web_search": ("query",), "close_app": ("name",), "browser_control": ("target",),
        "window_control": ("target",), "create_folder": ("name",), "create_file": ("name",), "type_text": (),
        "open_file": ("name",), "open_app": ("name",), "open_website": ("name_or_url",)}
GENERIC = {"a", "an", "the", "song", "songs", "music", "video", "videos", "app", "tab", "file", "folder", "on", "in",
           "of", "and", "my", "game", "play", "snake", "online", "chat", "any", "some", "google", "pc", "drive"}
ME = re.compile(r"(?<!\S)(?:me|my|myself|mujhe|mere|mera|meri|muje|मुझे|मेरे|मेरा|मेरी|मुझको)(?!\S)", re.I)


def skeleton(word):
    """Consonants only, repeats collapsed: Hindi and English spellings of one name agree on these."""
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouyw]", "", word))


def grounded(value, transcript):
    """True when every meaningful word of value was said (in any script): “Me” needs “mere/मुझे”."""
    from difflib import SequenceMatcher
    from .script import to_devanagari, to_roman
    value = str(value or "").strip()
    if not value:
        return True
    if re.search(r"[<>]", value):
        return False  # a template placeholder echoed back
    if value.casefold() in ("me", "myself"):
        return bool(ME.search(transcript))
    drive = re.match(r"([a-z]):\\", value, re.I)
    if drive:  # “D:\\folder” needs “d drive” or “D:” said
        if not re.search(rf"(?<![\w]){drive[1]}\s*(?:drive|ड्राइव|:)", transcript, re.I):
            return False
        value = value[3:]
    heard = transcript.casefold()
    roman = re.sub(r"[^a-z0-9\s]", "", to_roman(transcript).casefold()).replace("ph", "f")
    tokens = set(re.findall(r"[a-z0-9]+", roman)) | set(re.findall(r"\w+", heard))
    from ..actions.apps import canonical  # “क्रोम” is Chrome, “यूट्यूब” is YouTube
    tokens |= {w for word in transcript.split() for w in re.findall(r"[a-z0-9]+", canonical(word.strip(",.।!?")).casefold())}
    for word in re.findall(r"\w+", value.casefold()):
        if word in GENERIC or len(word) < 2:
            continue
        if word in heard or to_devanagari(word) in transcript:
            continue
        plain = re.sub(r"[^a-z0-9]", "", to_roman(word).casefold()).replace("ph", "f")
        bones = skeleton(plain)  # “mummy” and “मम्मी” → “mammi” share “mm”
        if not any(t == plain or len(t) >= 4 and plain.startswith(t)  # “insta” for Instagram
                   or len(plain) > 3 and SequenceMatcher(None, plain, t).ratio() >= 0.75
                   or bones and skeleton(t) == bones and SequenceMatcher(None, plain, t).ratio() >= 0.6
                   for t in tokens):
            return False
    return True


def faithful(steps, transcript):
    if any(isinstance(v, str) and re.search(r"<[^>]*>", v) for _, args in steps for v in args.values()):
        return False  # “type <text> in MS Word”: a template placeholder came back
    return all(grounded(args.get(field), transcript) for name, args in steps for field in SAID.get(name, ()))


def closing(steps):
    return sorted((name, str(args.get("command", "")), str(args.get("target") or args.get("name") or "").casefold())
                  for name, args in steps
                  if name == "close_app" or str(args.get("command", "")) in ("close", "close_tab", "close_other_tabs"))


def agrees(steps, quick):
    """Sarvam's reading must not drop a task the quick rules saw in the same words, nor close
    something different (“close other tabs” when they said “except WhatsApp”)."""
    if not quick:
        return True
    theirs = [(s["name"], dict(s["args"])) for s in quick["actions"]]
    if {n for n, _ in theirs} - {n for n, _ in steps}:
        return False
    return closing(theirs) == closing(steps) or not closing(theirs) and not closing(steps)


SERVICES = {"youtube music": ("youtube music", "यूट्यूब म्यूजिक", "यूट्यूब म्यूज़िक", "yt music"),
            "youtube": ("youtube", "यूट्यूब", "यू ट्यूब", "yt"), "spotify": ("spotify", "स्पॉटिफाई", "स्पोटिफाई"),
            "instagram": ("instagram", "insta", "इंस्टाग्राम", "इंस्टा")}


def unsaid_service(command, transcript):
    """“play snake game on youtube” when YouTube was never said → “play snake game”."""
    heard = transcript.casefold()
    for service, words in SERVICES.items():
        if not any(w in heard for w in words):
            command = re.sub(r"\s+(?:on|in)\s+" + service + r"\b", "", command, flags=re.I)
    return command


def plan(key, transcript, context=None):
    """Quick rules when they clearly understand; otherwise Sarvam's rewrite, checked against what was
    said; otherwise the full planner. Returns (plan, meaning): meaning is the rewrite, for the panel."""
    from .. import config
    from .local import local_plan, make
    from .planner import REFERS, note, plan as full_plan
    always = config.setting("understand_first", "auto") == "always"
    quick = local_plan(transcript)
    if quick and [s["name"] for s in quick["actions"]] == ["agent_task"]:
        return quick, ""  # needs the screen (reels, playing a game, what's shown): Live, in their words
    # Don't rewrite an exact Settings destination or a dictated search/draft.
    if quick and len(quick["actions"]) == 1:
        from ..actions.targets import place
        step = quick["actions"][0]
        if (step["name"] == "open_app" and (place(step["args"]["name"]) or "").startswith("ms-settings:")
                or step["name"] == "web_search" and step["args"]["engine"].casefold() in {"gmail", "youtube", "spotify"}
                or step["name"] == "draft_whatsapp" and re.search(r"\bdraft\b", transcript, re.I)):
            return quick, ""
    if quick and not always:
        return quick, ""
    history = note(context) if context and REFERS.search(transcript) else ""
    try:
        commands = rewrite(key, transcript, history)
    except sarvam_client.Problem:
        commands = []
    if commands and all(c.upper() == "UNCLEAR" for c in commands):
        if quick:  # a terse command Sarvam didn't recognise still works
            return quick, ""
        return {"actions": [], "clarification": "I didn't catch a request. Please say it again.",
                "spoken_summary": ""}, ""
    # “do on screen: search Gmail for X” is a plain site search, not a job for the screen agent.
    commands = [re.sub(r"^do on screen:\s*(?=search (?:gmail|youtube|google|instagram|linkedin) for )", "", c, flags=re.I)
                for c in commands]
    commands = [unsaid_service(c, transcript) for c in commands if c.upper() != "UNCLEAR"]
    if commands:
        meaning = " · ".join(commands)
        steps = []
        for command in commands:
            each = local_plan(command)
            if not each or each.get("clarification"):
                steps = None
                break
            steps += [(s["name"], dict(s["args"])) for s in each["actions"]]
        if steps:
            steps = tidy(steps)
            if faithful(steps, transcript) and agrees(steps, quick):
                return make(*steps), meaning
    # The rewrite changed a name, dropped a task or needs more than the quick rules: what the quick
    # rules read in the exact words comes first, then the full planner.
    return quick or full_plan(key, transcript, context), ""
