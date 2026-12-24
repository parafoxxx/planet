import base64
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import parseaddr
from urllib.parse import quote

from . import google_account
from .. import sarvam_client

MESSAGES = "https://gmail.googleapis.com/gmail/v1/users/me/messages"


def send_email(token, draft):
    message = EmailMessage(policy=SMTP)
    message["To"] = draft["to"]
    message["Subject"] = draft["subject"]
    message.set_content(draft["body"])
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    google_account.request(token, "POST", MESSAGES + "/send", json={"raw": raw})


def unread(token, key, args):
    listing = google_account.request(token, "GET", MESSAGES,
                                     params={"labelIds": ["INBOX", "UNREAD"], "maxResults": args["count"]})
    lines = []
    hindi = args["reply_language"].casefold() in ("hi", "hi-in", "hindi", "हिंदी", "हिन्दी")
    for item in listing.get("messages", [])[:args["count"]]:
        msg = google_account.request(token, "GET", MESSAGES + "/" + quote(item["id"], safe=""),
                                     params={"format": "full", "fields": "snippet,payload/headers"})
        headers = {h["name"].lower(): h["value"] for h in msg["payload"]["headers"]}
        sender = headers.get("from", "?")
        sender = parseaddr(sender)[0] or sender
        subject = headers.get("subject", "—")
        summary = sarvam_client.summary(key, msg.get("snippet", ""), hindi)
        lines.append(f"{sender} · {subject}\n{summary}")
    return "\n\n".join(lines) or ("कोई नया ईमेल नहीं है।" if hindi else "No unread inbox messages.")
