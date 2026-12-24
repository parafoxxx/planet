from . import google_account


def create_event(token, args):
    event = {"summary": args["title"], "start": {"dateTime": args["start"]},
             "end": {"dateTime": args["end"]},
             "attendees": [{"email": email} for email in args["attendees"]]}
    google_account.request(token, "POST",
                           "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                           params={"sendUpdates": "all"}, json=event)
