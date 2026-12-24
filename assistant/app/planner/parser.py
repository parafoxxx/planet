import json
import re
from datetime import datetime

# Required fields, in presentation order. Values are nonempty strings except
# attendees (list of names) and count (positive integer).
FIELDS = {
    "open_app": ["name"],
    "open_website": ["name_or_url"],
    "web_search": ["query", "engine"],
    "play_music": ["query"],
    "draft_whatsapp": ["to", "body"],
    "whatsapp_chat": ["to"],
    "read_whatsapp": ["which", "who"],
    "open_email": ["which"],
    "app_volume": ["app", "level"],
    "agent_task": ["goal"],
    "calendar_draft": ["title", "start", "end"],
    "show_time_or_date": [],
    "draft_email": ["to", "subject", "body", "language"],
    "send_email": ["draft_id"],
    "summarise_unread_emails": ["count", "reply_language"],
    "set_reminder": ["when", "text"],
    "create_calendar_event": ["title", "start", "end", "attendees"],
    "system_control": ["command"],
    "close_app": ["name"],
    "write_document": ["app", "title", "content"],
    "answer": ["text", "language"],
    "power": ["command"],
    "browser_control": ["command", "target", "browser"],
    "window_control": ["command", "target"],
    "type_text": ["text"],
    "press_keys": ["keys"],
    "open_file": ["name", "kind"],
    "create_folder": ["name", "where"],
    "create_file": ["name", "kind", "where", "content"],
    "ask_clarification": ["question"],
}
# Fields that may be left empty.
OPTIONAL = {"calendar_draft": {"end"}, "browser_control": {"target", "browser"}, "window_control": {"target"}, "read_whatsapp": {"who"},
            "create_folder": {"name", "where"}, "create_file": {"name", "kind", "where", "content"}}
CONFIRM = {"send_email", "set_reminder", "create_calendar_event", "power"}
# Filled in when the planner leaves an optional argument out.
DEFAULTS = {
    "web_search": {"engine": "Google"},
    "summarise_unread_emails": {"count": 5, "reply_language": "en"},
    "create_calendar_event": {"attendees": []},
    "write_document": {"app": "notepad", "title": "Note"},
    "answer": {"language": "en"},
    "browser_control": {"target": "", "browser": ""},
    "window_control": {"target": ""},
    "open_file": {"kind": "file"},
    "draft_email": {"language": "en"},
    "read_whatsapp": {"which": "latest", "who": ""},
    "open_email": {"which": "1"},
    "calendar_draft": {"title": "Event", "end": ""},
    "create_folder": {"name": "", "where": ""},
    "create_file": {"name": "", "kind": "", "where": "", "content": ""},
}
# Argument names the planner sometimes uses instead of the real ones.
RENAMES = {
    "open_app": {"app": "name", "application": "name", "app_name": "name", "program": "name"},
    "open_website": {"name": "name_or_url", "url": "name_or_url", "website": "name_or_url",
                     "site": "name_or_url", "domain": "name_or_url"},
    "web_search": {"q": "query", "search": "query", "text": "query", "site": "engine",
                   "website": "engine", "service": "engine"},
    "play_music": {"song": "query", "name": "query", "track": "query"},
    "draft_whatsapp": {"name": "to", "contact": "to", "recipient": "to", "message": "body", "text": "body"},
    "whatsapp_chat": {"name": "to", "contact": "to", "recipient": "to"},
    "read_whatsapp": {"name": "who", "contact": "who", "from": "who", "sender": "who", "type": "which", "kind": "which"},
    "close_app": {"app": "name"},
    "calendar_draft": {"name": "title", "summary": "title", "event": "title", "when": "start", "time": "start",
                       "from": "start", "to": "end", "until": "end"},
    "app_volume": {"name": "app", "application": "app", "volume": "level", "percent": "level", "value": "level"},
    "open_email": {"index": "which", "number": "which", "position": "which", "n": "which", "email": "which"},
    "system_control": {"action": "command", "name": "command"},
    "answer": {"reply": "text", "content": "text"},
    "browser_control": {"action": "command", "tab": "target", "name": "target", "query": "target",
                        "app": "browser"},
    "window_control": {"action": "command", "name": "target", "app": "target", "window": "target"},
    "type_text": {"content": "text", "message": "text"},
    "press_keys": {"key": "keys", "shortcut": "keys", "combo": "keys"},
    "open_file": {"file": "name", "filename": "name", "query": "name", "type": "kind"},
    "create_folder": {"folder": "name", "folder_name": "name", "title": "name", "location": "where", "path": "where",
                      "place": "where", "parent": "where", "in": "where", "inside": "where"},
    "create_file": {"filename": "name", "file": "name", "file_name": "name", "title": "name", "type": "kind",
                    "extension": "kind", "ext": "kind", "format": "kind", "file_type": "kind", "location": "where",
                    "path": "where", "folder": "where", "place": "where", "parent": "where", "in": "where",
                    "inside": "where", "text": "content", "body": "content"},
}
REPEAT = "Sorry, phir se boliye?"
REFUSE = "I can't do that yet."


def string(value):
    return isinstance(value, str) and 0 < len(value.strip()) <= 4000


def parse(raw):
    if not isinstance(raw, str) or len(raw) > 32000:
        raise ValueError
    plan = json.loads(raw)
    if not isinstance(plan, dict) or "actions" not in plan:
        raise ValueError
    plan = {"actions": plan["actions"], "clarification": plan.get("clarification") or None,
            "spoken_summary": plan.get("spoken_summary") or "OK"}
    steps = plan["actions"]
    if not isinstance(steps, list) or len(steps) > 32 or not string(plan["spoken_summary"]):
        raise ValueError
    if len(steps) > 1:
        # A clarification can only stand alone. Keep the concrete steps.
        steps[:] = [s for s in steps if not (isinstance(s, dict) and s.get("name") == "ask_clarification")]
    if not steps:
        if not string(plan["clarification"]):
            plan["clarification"] = "Sorry, I didn't get a command. Please say what to do."
        return plan
    # Concrete steps win over a stray clarification.
    plan["clarification"] = None
    for i, step in enumerate(steps):
        if not isinstance(step, dict) or "name" not in step:
            raise ValueError
        step = steps[i] = {"name": step["name"], "args": step.get("args") or {}}
        name, args = step["name"], step["args"]
        if not string(name) or name not in FIELDS or not isinstance(args, dict):
            raise ValueError
        if name == "ask_clarification" and len(steps) != 1:
            raise ValueError
        for wrong, right in RENAMES.get(name, {}).items():
            if wrong in args and right not in args:
                args[right] = args.pop(wrong)
        for field, value in DEFAULTS.get(name, {}).items():
            if args.get(field) in (None, ""):
                args[field] = value
        if name == "app_volume" and isinstance(args.get("level"), (int, float, str)) and not isinstance(args.get("level"), bool):
            digits = re.sub(r"\D", "", str(int(args["level"]) if isinstance(args["level"], float) else args["level"]))
            if digits:
                args["level"] = str(min(100, int(digits)))
        if name == "open_email" and isinstance(args.get("which"), int):
            args["which"] = str(args["which"])
        if isinstance(args.get("count"), str) and args["count"].strip().isdigit():
            args["count"] = int(args["count"])
        missing = [f for f in FIELDS[name] if f not in args]
        extras = [k for k in args if k not in FIELDS[name]]
        if len(missing) == 1 and len(extras) == 1 and isinstance(args[extras[0]], str):
            args[missing[0]] = args.pop(extras[0])
        if name in ("draft_email", "draft_whatsapp") and string(args.get("to")) and not string(args.get("body")):
            # The planner wrote no message: ask for it rather than failing.
            return {"actions": [], "clarification": f"What should the message to {args['to'][:40]} say?",
                    "spoken_summary": plan["spoken_summary"]}
        if name == "draft_email" and not string(args.get("subject")):
            args["subject"] = " ".join(args["body"].split()[:6])[:80]
        for extra in set(args) - set(FIELDS[name]):
            del args[extra]
        if set(args) != set(FIELDS[name]):
            raise ValueError
        for key, value in args.items():
            if key == "count":
                valid = type(value) is int and value > 0
            elif key == "attendees":
                valid = isinstance(value, list) and all(map(string, value))
            else:
                valid = string(value) or (value == "" and key in OPTIONAL.get(name, ()))
            if not valid:
                raise ValueError
    # The model sometimes writes the same step twice: never set two reminders or open two searches.
    once = {"set_reminder", "web_search", "draft_whatsapp", "draft_email", "create_folder", "create_file",
            "calendar_draft", "open_app", "open_website", "play_music", "app_volume", "whatsapp_chat"}
    steps[:] = [st for i, st in enumerate(steps) if st["name"] not in once or st not in steps[:i]]
    if steps[0]["name"] == "ask_clarification":
        plan["clarification"] = steps[0]["args"]["question"]
        plan["actions"] = []
    return plan


def site_searches(steps, transcript):
    """“Open YouTube and search X”: search on YouTube, not Google, unless Google was named.
    The site's search page replaces the separate open step, so only one tab opens."""
    from ..actions.apps import canonical
    from ..actions.targets import SEARCH
    if re.search(r"google|गूगल", transcript, re.I):
        return steps
    merged = []
    for step in steps:
        before = merged[-1] if merged else None
        if (step["name"] == "web_search" and canonical(step["args"].get("engine", "")) == "google"
                and before and before["name"] in ("open_website", "open_app")):
            site = canonical(before["args"].get("name_or_url") or before["args"].get("name") or "")
            if site in SEARCH and site != "google":
                step["args"]["engine"] = site
                merged[-1] = step
                continue
        merged.append(step)
    return merged


def named(app, transcript):
    """True when the transcript names the app to close (“Spotify”, “स्पॉटिफाई”), so the planner
    can't close one nobody mentioned. “It/this” requests are resolved before planning."""
    import re
    from .script import to_devanagari, to_roman
    if re.search(r"(?<!\S)(?:it|this|that|these|those|them|is|isko|ise|isse|use|usko|uss?e|ye|yeh|wo|woh|"
                 r"इसे|इसको|उसे|उसको|ये|यह|वो|वह|इस|उस)(?!\S)", transcript, re.I):
        return True  # “close it”: the planner resolved it from the last request
    words = [w for w in re.findall(r"\w+", (app or "").casefold()) if len(w) > 1 and w not in ("app", "the", "browser")]
    if not words:
        return False
    heard = (transcript + " " + to_roman(transcript)).casefold()
    squashed = re.sub(r"\W", "", heard)
    if any(w in heard or w in squashed or to_devanagari(w) in transcript for w in words):
        return True
    from difflib import SequenceMatcher  # “स्पॉटिफाई” → “spaॉtiphai” is close to “spotify”
    roman = re.sub(r"[^a-z\s]", "", to_roman(transcript).casefold()).replace("ph", "f")
    tokens = re.findall(r"[a-z]+", roman)
    return any(SequenceMatcher(None, w, t).ratio() >= 0.6 for w in words if len(w) > 3 for t in tokens)


def sanitize(plan, transcript):
    """Drop steps the planner added on its own: closing apps or power actions nobody asked
    for, and narration (“I have opened…”) alongside real actions."""
    import re
    steps = plan["actions"]
    if not steps:
        return plan
    close = re.search(r"close|quit|exit|kill|band|बंद|बन्द", transcript, re.I)
    typing = re.search(r"type|write|likh|लिख|टाइप|dictate", transcript, re.I)
    keys = re.search(r"press|dabao|दबा|key|shortcut|ctrl|control|alt|shift|enter|escape|save|copy|paste|undo|select",
                     transcript, re.I)
    power = re.search(r"shut|restart|reboot|sleep|sign\s*out|log\s*(?:out|off)|power|band|बंद|रीस्टार्ट|स्लीप", transcript, re.I)
    making = re.search(r"make|create|new|add|generate|bana|बना|क्रिएट|मेक|mkdir|folder|file|फोल्डर|फ़ोल्डर|फाइल|फ़ाइल",
                       transcript, re.I)
    steps = site_searches(steps, transcript)
    send = re.search(r"send|bhej|भेज|mail\s*kar|मेल\s*कर|e-?mail\s*kar|ईमेल\s*कर|deliver", transcript, re.I)
    if not send and any(s["name"] == "draft_email" for s in steps):
        steps = [s for s in steps if s["name"] != "send_email"]  # “write an email” is a draft only
    closing = {("window_control", "close"), ("browser_control", "close_tab"), ("browser_control", "close"),
               ("browser_control", "close_other_tabs")}
    kept = [s for s in steps if not (s["name"] == "close_app" and not (close and named(s["args"].get("name"), transcript)))
            and not ((s["name"], str(s["args"].get("command", "")).strip().casefold()) in closing and not close)
            and not (s["name"] == "power" and not power)
            and not (s["name"] == "type_text" and not typing)
            and not (s["name"] == "press_keys" and not keys)
            and not (s["name"] in ("create_folder", "create_file") and not making)]
    if any(s["name"] != "answer" for s in kept):
        kept = [s for s in kept if s["name"] != "answer"]
    if not kept:
        return {"actions": [], "clarification": "I'm not sure what to do. Please say it another way.",
                "spoken_summary": plan["spoken_summary"]}
    plan["actions"] = kept
    return plan


def place_words(where):
    """“on the Desktop”, “inside the folder above”: where a new folder or file goes."""
    from ..actions import files
    low = " ".join(str(where or "").casefold().split())
    low = re.sub(r"^(?:on|in|at|inside|into|within|to|under)\s+", "", low)
    low = re.sub(r"^(?:the|my)\s+", "", low)
    if not low:
        return "on the Desktop"
    if files.THAT.fullmatch(low):
        return "inside the folder above"
    key = files.PLACES.get(low) or files.PLACES.get(re.sub(r"\s+folder$", "", low))
    return files.WHERE[key] if key else f"in “{str(where).strip()[:60]}”"


def file_words(name, kind):
    from ..actions import files
    try:
        stem, ext = files.file_type(name, kind)
    except Exception:
        return name or kind or "file"
    return f"{stem or 'New ' + files.TYPES[ext][0]}.{ext}"


def describe(step):
    name, args = step["name"], step["args"]
    formats = {
        "open_app": "Open {name}",
        "draft_whatsapp": "WhatsApp draft for {to}\n{body}",
        "whatsapp_chat": "Open WhatsApp chat with {to}",
        "read_whatsapp": "Read WhatsApp · {which}",
        "open_email": "Open the {which} email in Gmail",
        "app_volume": "{app} volume {level}%",
        "agent_task": "On screen with Planet Live · {goal}",
        "calendar_draft": "Calendar event “{title}” · {start}{end}",
        "open_website": "Visit {name_or_url}",
        "web_search": "Search {engine} for “{query}”",
        "play_music": "Search YouTube Music for “{query}”",
        "show_time_or_date": "Show the time or date",
        "draft_email": "Draft email to {to} · {language}\n{subject}\n{body}",
        "send_email": "Send the email above",
        "summarise_unread_emails": "Summarise {count} unread emails in {reply_language}",
        "set_reminder": "Remind me {when} · {text}",
        "create_calendar_event": "{title} · {start} to {end} · {attendees}",
        "system_control": "{command}",
        "close_app": "Close {name}",
        "write_document": "New {app} document · {title}\n{content}",
        "answer": "{text}",
        "power": "{command}",
        "browser_control": "{command}",
        "window_control": "{command}",
        "type_text": "Type “{text}”",
        "press_keys": "Press {keys}",
        "open_file": "Open {kind} “{name}”",
        "create_folder": "New folder “{name}” {where}",
        "create_file": "New file “{name}” {where}",
    }
    values = {k: ", ".join(v) if isinstance(v, list) else v for k, v in args.items()}
    if name in ("system_control", "power"):
        from ..actions import system
        try:
            values["command"] = (system.describe_command(args["command"]) if name == "system_control"
                                 else system.POWER[system.power_name(args["command"])])
        except Exception:
            pass
    if name in ("browser_control", "window_control"):
        values["command"] = (("Browser" if name == "browser_control" else "Window") + " · "
                             + args["command"].replace("_", " ") + (" · " + args["target"] if args["target"] else "")
                             + (" · " + args["browser"].title() if args.get("browser") else ""))
    if name == "calendar_draft":
        values["end"] = " to " + args["end"] if args.get("end") else ""
    if name == "open_email":
        from ..actions.gmail import position
        number = position(args["which"])
        values["which"] = {1: "first", 2: "second", 3: "third"}.get(number, f"#{number}")
    if name == "read_whatsapp":
        values["which"] = ("message from " + args["who"] if args.get("who") else
                           "unread messages" if args.get("which") == "unread" else "latest message")
    if name in ("create_folder", "create_file"):
        values["where"] = place_words(args["where"])
        if name == "create_folder":
            values["name"] = args["name"] or "New folder"
        else:
            values["name"] = file_words(args["name"], args["kind"])
    if name == "write_document" and len(values["content"]) > 400:
        values["content"] = values["content"][:400].rstrip() + "…"
    for field in ("when", "start", "end"):
        if field in values:
            try:
                values[field] = datetime.fromisoformat(values[field]).strftime("%a, %d %b %Y at %I:%M %p")
            except ValueError:
                pass
    return formats[name].format(**values) + (" (confirmation required)" if name in CONFIRM else "")
