"""Only a separate confirmation of the displayed, locally resolved plan can commit it."""
from datetime import datetime
import re

from . import contacts, google_account, email_actions, calendar_actions, reminders, registry, system
from .apps import Clarify
from ..planner.parser import CONFIRM
from ..planner.timeparse import parse_time
from ..sarvam_client import Problem


def decision(text):
    answer = " ".join(re.sub(r"[.,!?।]", " ", text.casefold()).split())
    if answer in ("haan", "ha", "han", "हाँ", "हां", "yes", "bhej do", "भेज दो",
                  "haan bhej do", "हाँ भेज दो", "हां भेज दो", "yes send it"):
        return "confirm"
    if answer in ("cancel", "no", "nahi", "नहीं", "रहने दो", "rehne do", "कैंसल"):
        return "cancel"
    return "repeat"


def preview_message(steps, transcript):
    return (len(steps) == 1 and steps[0]["name"] == "draft_whatsapp"
            and re.search(r"\bdraft\b", transcript, re.I) is not None)


def prepare(plan, transcript, key):
    steps = plan["actions"]
    if preview_message(steps, transcript):
        steps[0]["result"] = "pending"
        return "Open draft in WhatsApp?"
    if not google_account.CLIENT.is_file():
        for step in steps:  # no Google connection: fill in Calendar's own new-event page instead
            if step["name"] == "create_calendar_event" and not step["args"].get("attendees"):
                args = step["args"]
                step["name"], step["args"] = "calendar_draft", {"title": args.get("title") or "Event",
                                                                "start": args["start"], "end": args.get("end") or ""}
    if not steps or all(s["name"] in registry.ALLOWED_ACTIONS for s in steps):
        return registry.execute(plan, transcript)
    # Resolve all dependencies before allowing any part of a mixed request to run.
    registry.build_jobs(steps, transcript)
    now = datetime.now()
    draft = None
    for step in steps:
        name, args = step["name"], step["args"]
        if name == "summarise_unread_emails":
            if args["count"] > 20:
                raise Clarify("How many messages should I read, up to 20?")
        elif name == "draft_email":
            args["to"] = contacts.resolve(args["to"])
            if "\n" in args["subject"] or "\r" in args["subject"]:
                raise Clarify("What single-line subject should I use?")
            draft = args
        elif name == "send_email":
            if not draft or args["draft_id"] != "current":
                raise Clarify("Please dictate the recipient and email first.")
            draft = None
        elif name == "create_calendar_event":
            args["attendees"] = [contacts.resolve(a) for a in args["attendees"]]
            for field in ("start", "end"):
                args[field] = resolve_time(args[field], now)
            if args["end"] <= args["start"]:
                raise Clarify("When should the meeting end? Repeat both dates and times.")
        elif name == "set_reminder":
            args["when"] = resolve_time(args["when"], now)
        elif name == "power":
            args["command"] = system.power_name(args["command"])
    if any(s["name"] in CONFIRM for s in steps):
        for step in steps:
            step["result"] = "draft" if step["name"] == "draft_email" else "pending"
        return "Review before confirming"
    return run_steps(steps, transcript, key)


def resolve_time(value, now):
    try:
        return parse_time(value, now).astimezone().isoformat(timespec="seconds")
    except (ValueError, OverflowError):
        raise Clarify("Please repeat with a future date and time, including AM or PM.")


def commit(plan, *, confirmed=False, transcript="", key=""):
    steps = plan["actions"]
    if not confirmed or not steps or any(s.get("result") not in ("pending", "draft") for s in steps):
        raise Problem("A fresh confirmation is required.")
    if not any(s["name"] in CONFIRM for s in steps) and not preview_message(steps, transcript):
        raise Problem("Nothing to confirm.")
    selected = []
    for step in steps:
        if step.get("selected", True):
            selected.append(step)
        else:
            step["result"] = "skipped"
    if not selected:
        return "Nothing selected"
    return run_steps(selected, transcript, key)


def run_steps(steps, transcript, key):
    for step in steps:
        step["result"] = "draft" if step["name"] == "draft_email" else "skipped"
    jobs = registry.build_jobs(steps, transcript)
    google = {"send_email", "create_calendar_event", "summarise_unread_emails"}
    token = google_account.connect() if any(s["name"] in google for s in steps) else None
    for step in steps:
        args = step["args"]
        when = args.get("when") or args.get("start")
        if when and datetime.fromisoformat(when).timestamp() <= datetime.now().timestamp():
            raise Problem("Time has passed. Repeat the request.")
    draft = None
    for i, step in enumerate(steps):
        name, args = step["name"], step["args"]
        if name == "draft_email":
            draft = args
            continue
        step["result"] = "failed"
        try:
            if i in jobs:
                step["result"] = jobs[i]()
                if name == "show_time_or_date" or name in registry.REPORTS:
                    step["detail"] = step["result"]
            elif name == "summarise_unread_emails":
                step["detail"] = email_actions.unread(token, key, args)
                step["result"] = "read"
            elif name == "send_email":
                if not draft:
                    raise Problem("Email draft missing.")
                email_actions.send_email(token, draft)
                step["result"] = "sent"
                draft = None
            elif name == "create_calendar_event":
                calendar_actions.create_event(token, args)
                step["result"] = "created"
            elif name == "set_reminder":
                reminders.schedule(args["when"], args["text"])
                step["result"] = "scheduled"
            elif name == "power":
                step["detail"] = system.power(args["command"])
                step["result"] = "done"
        except Problem:
            raise
        except Exception:
            raise Problem("Could not complete this step. Check the results before retrying.") from None
    if len(steps) == 1:
        if steps[0]["name"] == "draft_email":
            return "Local draft · Nothing sent"
        if steps[0]["name"] == "summarise_unread_emails":
            return "Unread inbox"
    return f"Done · {len(steps)} steps"
