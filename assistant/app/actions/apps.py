import os
import re
from datetime import datetime
from functools import partial
from urllib.parse import quote_plus, urlencode

from .targets import ALIASES, APPS, SITES, SEARCH, WEB_APPS, place


class Clarify(Exception):
    pass


class SearchOffer(Clarify):
    def __init__(self, reason, query):
        super().__init__(reason)
        self.query = query


def domain(value):
    host = value.casefold().strip().removeprefix("https://").removeprefix("http://").removesuffix("/")
    if (len(host) <= 253
            and re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host)
            and not host.endswith((".local", ".internal", ".localhost", ".lan", ".home", ".exe", ".cmd", ".bat"))):
        return host
    return None


def canonical(value):
    key = " ".join(value.casefold().split())
    return ALIASES.get(key, key)


def launch(target):
    os.startfile(str(target))
    return "opened"


def open_app(args, transcript):
    name = canonical(args["name"])
    if name == "spotify":
        for path in APPS[name]:
            if path.is_file():
                return partial(launch, path)
    if name in SITES:
        return partial(launch, SITES[name])
    target = place(name)
    if target:
        return partial(launch, target)
    if name not in APPS:
        from . import desktop
        if desktop.installed(name):
            return partial(desktop.start, name)
        if name in WEB_APPS:
            return partial(launch, WEB_APPS[name])
        raise SearchOffer(f"I couldn't find “{name[:55]}”. Which app or website did you mean?", args["name"])
    path = next((p for p in APPS[name] if p.is_file()), None)
    if not path:
        from . import desktop
        if name in ("word", "excel", "outlook", "powerpoint") and desktop.installed(name):
            return partial(desktop.start, name)
        raise Clarify(f"I couldn't find {name} on this PC. Which app should I open?")
    return partial(launch, path)


def open_website(args, transcript):
    name = canonical(args["name_or_url"])
    bare = canonical(re.sub(r"^(?:https?://)?(?:www\.)?|\.(?:com|in|co\.in|org|net)/?$", "", name))
    if name not in SITES and bare in SITES:
        name = bare  # “gmail.com” is the Gmail we know, not a search
    if name in SITES:
        return partial(launch, SITES[name])
    if name in WEB_APPS:
        return partial(launch, WEB_APPS[name])
    for url in SITES.values():
        if name.rstrip("/") in (url.rstrip("/"), url[8:-1]):
            return partial(launch, url)
    # Additional sites must be bare public domains explicitly spoken by the user.
    # Never pass model-supplied paths, protocols, credentials or parameters to Windows.
    host = domain(name)
    if host and re.search(r"(?<![\w.@-])" + re.escape(host) + r"(?![\w-]|\.\w)", transcript.casefold()):
        return partial(launch, "https://" + host + "/")
    if re.fullmatch(r"[\w .-]{1,90}", name):
        # No verified link: search Google for it rather than guessing a URL.
        return partial(launch, SEARCH["google"] + quote_plus(args["name_or_url"].strip()))
    raise Clarify("Which website should I open? Say its name or a domain like example.com.")


SOCIAL = {"instagram", "facebook", "x", "twitter", "linkedin", "pinterest"}


def social_query(query):
    """Instagram matches names and captions, mostly in English letters. Drop spoken
    extras like “की ID” or “wali reel” and romanise Hindi."""
    from ..planner.script import to_roman
    query = re.sub(r"(?:\s+(?:की|का|के|ki|ka|ke|वाली|वाला|वाले|wali|wala|wale|ki\s+insta|का\s+insta))?"
                   r"\s+(?:insta(?:gram)?\s+)?(?:id|आईडी|account|अकाउंट|अकॉउंट|profile|प्रोफाइल|प्रोफ़ाइल|page|पेज|"
                   r"handle|reels?|रील्?स?|videos?|वीडियो|posts?|पोस्ट|photos?|फोटो)$", "", query.strip(), flags=re.I)
    query = re.sub(r"\s+(?:की|का|के|ki|ka|ke|वाली|वाला|वाले|wali|wala|wale)$", "", query, flags=re.I)
    return to_roman(query).strip() or query


def web_search(args, transcript):
    engine = canonical(args["engine"])
    query = args["query"].strip()
    if engine == "spotify":
        from .spotify import search
        return partial(search, query)
    if engine in SOCIAL:
        query = social_query(query)
    if engine not in SEARCH:
        host = domain(engine)
        if host and host in transcript.casefold():
            return partial(launch, SEARCH["google"] + quote_plus(f"site:{host} {query}"))
        if not re.fullmatch(r"[\w .&'-]{1,60}", engine):
            raise Clarify("Which website should I search?")
        # No direct search page known: let Google find it on that site.
        return partial(launch, SEARCH["google"] + quote_plus(f"{args['engine'].strip()} {query}"))
    return partial(launch, SEARCH[engine] + quote_plus(query))


def play_music(args, transcript):
    from . import youtube
    return partial(youtube.play, args["query"], "youtube music", launch)


def already():
    """A step whose page another step opens (YouTube before its video)."""
    return "opened"


def chrome_tab(path, url):
    os.startfile(str(path), "open", url)
    return "opened"


MYSELF = ("me", "myself", "mujhe", "mere", "mera", "मुझे", "मेरे", "मेरा", "मैं")


def whatsapp_chat(args, transcript):
    from .contacts import phone_for
    from . import whatsapp
    phone = phone_for(args["to"])
    if phone:
        return partial(launch, "https://web.whatsapp.com/send?" + urlencode({"phone": phone}))
    if args["to"].strip().casefold() in MYSELF:
        raise Clarify("Save a WhatsApp number for Me in Contacts, then repeat.")
    return partial(whatsapp.open_chat, args["to"], None, "")  # search WhatsApp by name


def calendar_draft(args, transcript):
    from . import calendar_draft as calendar
    return partial(calendar.draft, args["title"], args["start"], args.get("end") or "")


def app_volume(args, transcript):
    from . import mixer
    level = int(args["level"]) if str(args["level"]).isdigit() else -1
    if not 0 <= level <= 100:
        raise Clarify("What volume, from 0 to 100?")
    return partial(mixer.set_volume, args["app"], level)


def open_email(args, transcript):
    from . import gmail
    return partial(gmail.open_email, args["which"])


def read_whatsapp(args, transcript):
    from . import whatsapp
    which = "unread" if re.search(r"unread|new|naye|नए", str(args.get("which", "")), re.I) else "latest"
    return partial(whatsapp.read_messages, which, str(args.get("who") or "").strip(), None)


def draft_whatsapp(args, transcript):
    from .contacts import phone_for
    from . import whatsapp
    phone = phone_for(args["to"])
    if phone:
        return partial(launch, "https://web.whatsapp.com/send?" + urlencode({"phone": phone, "text": args["body"]}))
    if args["to"].strip().casefold() in MYSELF:
        raise Clarify("Save a WhatsApp number for Me in Contacts, then repeat.")
    return partial(whatsapp.open_chat, args["to"], None, args["body"])  # types it, never sends


def show_time_or_date(args, transcript):
    return lambda: datetime.now().astimezone().strftime("%I:%M %p · %A, %d %B %Y")


def system_control(args, transcript):
    from . import system
    system.command_name(args["command"])  # validate before anything runs
    return partial(system.control, args["command"])


def close_app(args, transcript):
    from . import system
    return partial(system.close, args["name"])


def write_document(args, transcript):
    from . import system
    return partial(system.write_document, args["app"], args["title"], args["content"])


def browser_control(args, transcript):
    from . import control
    command = control.BROWSER_SYNONYMS.get(args["command"].strip().casefold().replace(" ", "_"),
                                           args["command"].strip().casefold().replace(" ", "_"))
    if command not in control.BROWSER_COMMANDS:
        raise Clarify(f"I can't do “{args['command'][:30]}” in the browser yet.")
    return partial(control.browser, command, args["target"], args["browser"])


def window_control(args, transcript):
    from . import control
    return partial(control.window, args["command"], args["target"])


def type_text(args, transcript):
    from . import control
    return partial(control.type_text, args["text"])


def press_keys(args, transcript):
    from . import control
    control.parse_keys(args["keys"])  # unknown keys are refused before anything runs
    return partial(control.press_keys, args["keys"])


def open_file(args, transcript):
    from . import control
    target = place(args["name"])
    if isinstance(target, str) and target.startswith("shell:"):
        return partial(launch, target)  # “Desktop”, “Downloads”: the place itself, not a file named like it
    return partial(control.open_file, args["name"], args["kind"])


def create_folder(args, transcript):
    from . import files
    return partial(files.create_folder, args["name"], args["where"])


def create_file(args, transcript):
    from . import files
    files.file_type(args["name"], args["kind"])  # unsupported types are refused before anything runs
    return partial(files.create_file, args["name"], args["kind"], args["where"], args["content"])


def answer(args, transcript):
    return lambda: "read"
