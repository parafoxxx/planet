import subprocess
import time
from functools import partial
from urllib.parse import quote_plus
from . import apps, spotify, whatsapp, youtube
from .targets import BROWSER_NAMES

# Only handlers that require no confirmation may be registered here.
ALLOWED_ACTIONS = {
    "open_app": apps.open_app,
    "open_website": apps.open_website,
    "web_search": apps.web_search,
    "play_music": apps.play_music,
    "draft_whatsapp": apps.draft_whatsapp,
    "whatsapp_chat": apps.whatsapp_chat,
    "read_whatsapp": apps.read_whatsapp,
    "open_email": apps.open_email,
    "app_volume": apps.app_volume,
    "calendar_draft": apps.calendar_draft,
    "show_time_or_date": apps.show_time_or_date,
    "system_control": apps.system_control,
    "close_app": apps.close_app,
    "write_document": apps.write_document,
    "answer": apps.answer,
    "browser_control": apps.browser_control,
    "window_control": apps.window_control,
    "type_text": apps.type_text,
    "press_keys": apps.press_keys,
    "open_file": apps.open_file,
    "create_folder": apps.create_folder,
    "create_file": apps.create_file,
}
# Steps whose own result text is the best status line.
OPENS = {"calendar_draft", "open_email", "open_app", "open_website", "web_search", "play_music", "draft_whatsapp", "whatsapp_chat", "open_file",
         "create_file"}
ACTS_ON_SCREEN = {"browser_control", "window_control", "type_text", "press_keys"}
REPORTS = {"app_volume", "calendar_draft", "open_email", "system_control", "close_app", "write_document", "browser_control", "window_control",
           "type_text", "press_keys", "open_file", "create_folder", "create_file"}


SITE_NAMES = {"gmail": "Gmail", "linkedin": "LinkedIn", "youtube": "YouTube", "google": "Google", "instagram": "Instagram",
              "github": "GitHub", "amazon": "Amazon", "flipkart": "Flipkart", "wikipedia": "Wikipedia"}


def build_jobs(steps, transcript):
    jobs = {}
    last_browser = None
    for i, step in enumerate(steps):
        if step["name"] == "open_app" and apps.canonical(step["args"]["name"]) in BROWSER_NAMES:
            last_browser = apps.canonical(step["args"]["name"])
        elif step["name"] == "browser_control" and not step["args"].get("browser") and last_browser:
            step["args"]["browser"] = last_browser  # “open Edge and open incognito” means Edge
        if step["name"] in ALLOWED_ACTIONS:
            try:
                jobs[i] = ALLOWED_ACTIONS[step["name"]](step["args"], transcript)
            except apps.SearchOffer as error:
                browser_first = any(s["name"] == "open_app" and apps.canonical(s["args"]["name"]) in BROWSER_NAMES
                                    for s in steps[:i])
                if step["name"] == "open_app" and browser_first:
                    # "Open Chrome and open myntra": treat the name as a website.
                    jobs[i] = partial(apps.launch, apps.SEARCH["google"] + quote_plus(step["args"]["name"]))
                    step["detail"] = "Search Google for “" + step["args"]["name"] + "”"
                    continue
                if len(error.query) <= 240 and error.query.isprintable():
                    step["search_offer"] = error.query
                raise
    chrome = None
    music = False  # Spotify was opened: play there
    service, video_site = "youtube music", None
    for i, step in enumerate(steps):
        name = step["name"]
        if i not in jobs:
            continue
        if (name in ("open_app", "open_website") and apps.canonical(
                step["args"].get("name") or step["args"].get("name_or_url") or "") == "whatsapp"):
            jobs[i] = partial(whatsapp.show, chrome)  # reuse an open WhatsApp tab
            continue
        if name == "open_app":
            target = apps.canonical(step["args"]["name"])
            if target in BROWSER_NAMES:
                chrome = jobs[i].args[0]
            elif chrome and target in apps.SITES and target != "spotify":
                jobs[i] = partial(apps.chrome_tab, chrome, apps.SITES[target])
            elif (chrome and jobs[i].func is apps.launch
                  and str(jobs[i].args[0]).startswith("https://")):
                jobs[i] = partial(apps.chrome_tab, chrome, jobs[i].args[0])
            if target in ("spotify", "youtube", "youtube music"):
                music = target == "spotify"
            if target in ("youtube", "youtube music"):
                service, video_site = target, i
        elif name == "play_music" and music:
            jobs[i] = partial(spotify.play, step["args"]["query"])
            step["detail"] = "Spotify · " + step["args"]["query"]
        elif name == "play_music":
            opener = partial(apps.chrome_tab, chrome) if chrome else apps.launch
            jobs[i] = partial(youtube.play, step["args"]["query"], service, opener)
            step["detail"] = ("YouTube" if service == "youtube" else "YouTube Music") + " · " + step["args"]["query"]
            if video_site == i - 1:
                # The video page opens YouTube itself. Skip the extra home page tab.
                jobs[video_site] = partial(apps.already)
        elif chrome and jobs[i].func is whatsapp.read_messages:
            jobs[i] = partial(whatsapp.read_messages, jobs[i].args[0], jobs[i].args[1], chrome)
        elif chrome and jobs[i].func is whatsapp.open_chat:
            jobs[i] = partial(whatsapp.open_chat, jobs[i].args[0], chrome, jobs[i].args[2])
        elif chrome and jobs[i].func is spotify.search:
            from urllib.parse import quote
            jobs[i] = partial(apps.chrome_tab, chrome, apps.SEARCH["spotify"] + quote(jobs[i].args[0], safe=""))
        elif chrome and name in ("open_website", "web_search", "draft_whatsapp", "whatsapp_chat"):
            jobs[i] = partial(apps.chrome_tab, chrome, jobs[i].args[0])
        if name == "open_website":
            site = apps.canonical(step["args"]["name_or_url"])
            if site in ("youtube", "youtube music"):
                music, service, video_site = False, site, i
    for i, step in enumerate(steps):
        # “Open WhatsApp, then Mukund's chat”: the chat search finds or opens WhatsApp itself.
        if (i in jobs and getattr(jobs[i], "func", None) is whatsapp.open_chat and i - 1 in jobs
                and steps[i - 1]["name"] in ("open_website", "open_app")
                and apps.canonical(steps[i - 1]["args"].get("name_or_url") or steps[i - 1]["args"].get("name") or "")
                == "whatsapp"):
            jobs[i - 1] = partial(apps.already)
        # “Open Edge, then incognito”: the private window replaces a plain one.
        if (i and i in jobs and i - 1 in jobs and step["name"] == "browser_control"
                and step["args"]["command"] in ("incognito", "new_window", "new_tab")
                and steps[i - 1]["name"] == "open_app"
                and apps.canonical(steps[i - 1]["args"]["name"]) == apps.canonical(step["args"].get("browser") or "")):
            jobs[i - 1] = partial(apps.already)
    return jobs


def in_browser(job):
    """True when the job opens its page in an already chosen browser."""
    func = getattr(job, "func", None)
    if func is youtube.play:
        func = getattr(job.args[2], "func", None)
    if func is whatsapp.open_chat:
        return bool(job.args[1])
    if func is whatsapp.show:
        return bool(job.args[0])
    return func is apps.chrome_tab


def execute(plan, transcript):
    steps = plan["actions"]
    for step in steps:
        step["result"] = "skipped"
    if plan["clarification"]:
        return plan["clarification"]
    if any(step["name"] not in ALLOWED_ACTIONS for step in steps):
        return "Preview only · This request includes an unavailable action."
    try:
        jobs = build_jobs(steps, transcript)
    except apps.Clarify as error:
        return str(error)

    clock = None
    ordered = list(jobs.values())
    for index, (step, job) in enumerate(zip(steps, ordered), 1):
        # A browser can open the destination in one call, avoiding a blank tab.
        upcoming = next((j for j in ordered[index:] if getattr(j, "func", None) is not apps.already), None)
        if (step["name"] == "open_app" and upcoming
                and apps.canonical(step["args"]["name"]) in BROWSER_NAMES and in_browser(upcoming)):
            continue
        if step["name"] in ACTS_ON_SCREEN and any(
                s["name"] in OPENS and s["result"] not in ("skipped", "failed") for s in steps[:index-1]):
            time.sleep(1.5)  # let the window or page that just opened appear
        try:
            step["result"] = job()
            if in_browser(job):
                for earlier in steps[:index-1]:
                    if (earlier["result"] == "skipped" and earlier["name"] == "open_app"
                            and apps.canonical(earlier["args"]["name"]) in BROWSER_NAMES):
                        earlier["result"] = "opened"
        except apps.Clarify as error:
            step["result"] = "failed"
            return str(error) if len(steps) == 1 else f"Step {index}: {error} Stopped here."
        except (OSError, ValueError, subprocess.SubprocessError):
            step["result"] = "failed"
            verb = "open" if step["name"] in ("open_app", "open_website", "web_search", "play_music") else "complete"
            return f"Windows couldn't {verb} step {index}. Stopped here."
        if step["name"] == "read_whatsapp":
            step["detail"] = clock = step["result"]
            step["result"] = "read"  # spoken aloud
            if any("\u0900" <= c <= "\u097f" for c in clock):
                step["args"]["language"] = "hi"
        elif step["name"] in REPORTS:
            step["detail"] = clock = step["result"]
        elif step["name"] == "answer":
            clock = "Here you go"
        elif step["name"] == "show_time_or_date":
            clock = step["result"]
        elif step["name"] in ("whatsapp_chat", "draft_whatsapp") and step["result"] != "opened":
            step["detail"] = clock = step["result"]  # what the name search found
        elif step["name"] == "whatsapp_chat":
            clock = "WhatsApp chat opened"
        elif step["name"] == "draft_whatsapp":
            clock = "WhatsApp draft requested · Review and send in WhatsApp"
        elif step.get("detail") and step["name"] == "play_music":
            clock = step["result"]
        elif (step["name"] == "web_search" and step["result"] == "opened" and len(steps) == 1
              and apps.canonical(step["args"]["engine"]) in apps.SEARCH):  # its own search page, not Google
            site = SITE_NAMES.get(step["args"]["engine"].casefold(), step["args"]["engine"].strip().title())
            clock = f"Searching {site} for “{step['args']['query'][:60]}”"
    return clock or ("Done" if len(steps) == 1 else f"Done · {len(steps)} steps")
