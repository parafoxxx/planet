"""The agent's "open" step: open an app, website, folder, drive or file with Planet's own actions."""
import os
import re

from .safety_probe import Halt

OPENERS = {"open_app", "open_website", "open_file", "web_search"}
REELS = "https://www.instagram.com/reels/"
# Fixed pages inside sites Planet knows. Model-supplied paths are never opened, only these.
DEEP = {"instagram reels": REELS, "instagram reel": REELS, "instagram.com/reels": REELS,
        "instagram.com/reel": REELS, "reels": REELS, "reel": REELS,
        "youtube shorts": "https://www.youtube.com/shorts/", "youtube.com/shorts": "https://www.youtube.com/shorts/"}

OPEN_WORD = r"(?:open|khol|kholo|kholna|खोल|खोलो|ओपन)"
DO_WORD = r"(?:\s+(?:kar|karo|kr|kro|karke|kar\s*ke|kar\s*do|kar\s*de|kardo|karde|karna|do|de|please|कर|करो|करके|कर\s*के|कर\s*दो|कर\s*दे))?"
THEN = r"(?:\s*[,.।]\s*|\s+)(?:and\s+then|and|then|aur|or|phir|fir|और|फिर|ke\s+baad|के\s+बाद)\b"
PLAY_REEL = re.compile(r"\b(?:reels?)\b|रील", re.I)  # any reel after “instagram open”: the Reels page


def first_open(goal):
    """The app or site a goal starts by opening (“instagram open kar …”, “open Gmail and …”),
    so Planet can open it at once instead of first sharing the window that happens to be in front.
    Instagram with a reel to play opens the Reels page, where the first reel starts by itself."""
    from ..planner.local import known
    from ..actions.apps import canonical
    text = " ".join(goal.split()).strip()
    m = (re.match(r"(?:please\s+)?(?P<x>[\w.ऀ-ॿ]+(?:\s+[\w.ऀ-ॿ]+){0,2}?)\s+(?:pe\s+|par\s+)?"
                  + OPEN_WORD + DO_WORD + r"(?P<rest>(?:" + THEN + r"|[,.।]|\s).*)?$", text, re.I)
         or re.match(r"(?:please\s+)?" + OPEN_WORD + r"\s+(?P<x>[\w.ऀ-ॿ]+(?:\s+[\w.ऀ-ॿ]+){0,2}?)"
                     + r"(?P<rest>(?:" + THEN + r"|[,.।]).*)?$", text, re.I))
    if not m:
        return None
    name = canonical(re.sub(r"^(?:the|my)\s+", "", m["x"].casefold().strip(" .,")))
    rest = (m["rest"] or "").strip()
    if name in DEEP:
        return name
    if not known(name):
        from ..actions.desktop import installed
        match = installed(name)  # Start menu apps such as Paint (a Store app), by their exact name
        if not match or str(match).casefold() != name.casefold():
            return None
    if name == "instagram" and PLAY_REEL.search(rest):
        return "instagram reels"
    return name


def open_thing(what):
    from ..actions import apps, registry
    from ..actions.targets import place
    from ..planner.local import local_plan

    text = " ".join(what.split())
    page = re.sub(r"^(?:https?://)?(?:www\.)?|/+$", "", text.casefold())
    if page in DEEP:
        apps.launch(DEEP[page])
        return "opened " + DEEP[page].split("://")[1].removeprefix("www.").rstrip("/")
    from ..actions.targets import SITES
    site = apps.canonical(page)
    if site in SITES:
        apps.launch(SITES[site])
        return "opened " + SITES[site].split("://")[1].removeprefix("www.").rstrip("/")
    target = place(text)
    if isinstance(target, str) and re.fullmatch(r"[A-Z]:\\", target):
        os.startfile(target)
        return f"opened {target}"
    if re.fullmatch(r"[a-zA-Z]:\\.+", text):
        if os.path.exists(text):
            if os.path.isfile(text) and os.path.splitext(text)[1].casefold() in apps_blocked():
                raise Halt("Planet doesn't run programs or scripts by path.")
            os.startfile(text)
            return "opened " + os.path.basename(text.rstrip("\\"))
        name = text[3:]
        return run_steps(registry, apps, [{"name": "open_file", "args": {"name": text, "kind": "folder"}}], text) \
            if "." not in name else run_steps(registry, apps, [{"name": "open_file", "args": {"name": text, "kind": "file"}}], text)
    plan = local_plan("open " + text)
    steps = plan["actions"] if plan else []
    if not steps or any(step["name"] not in OPENERS for step in steps):
        raise Halt(f"I couldn't open “{text[:50]}”.")
    return run_steps(registry, apps, steps, text)


def apps_blocked():
    from ..actions.control import BLOCKED_TYPES
    return BLOCKED_TYPES


def run_steps(registry, apps, steps, text):
    try:
        jobs = registry.build_jobs(steps, "open " + text)
        results = [str(jobs[i]()) for i in sorted(jobs)]
    except (apps.Clarify, apps.SearchOffer) as error:
        raise Halt(str(error)) from None
    except OSError as error:
        raise Halt(f"I couldn't open “{text[:50]}”: {error}") from None
    return "; ".join(r for r in results if r) or "opened"
