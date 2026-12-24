import json
import os
from pathlib import Path

import httpx
import win32cred
import pywintypes
from google_auth_oauthlib.flow import InstalledAppFlow
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google.auth.exceptions import RefreshError

from ..sarvam_client import Problem

SCOPES = ["https://www.googleapis.com/auth/" + s for s in
          ("gmail.readonly", "gmail.send", "calendar.events.owned")]
CLIENT = Path(os.getenv("GOOGLE_CLIENT_FILE") or Path(__file__).resolve().parents[2] / "credentials.json")


def connect():
    if not CLIENT.is_file():
        raise Problem("Add Google Desktop OAuth credentials.json to the assistant folder. See README.")
    try:
        client = json.loads(CLIENT.read_text(encoding="utf8"))["installed"]
        target = "LionAssistant/" + client["client_id"]
        try:
            blob = win32cred.CredRead(target, win32cred.CRED_TYPE_GENERIC)["CredentialBlob"]
        except pywintypes.error as error:
            if error.winerror != 1168:
                raise
            blob = None
        if blob:
            creds = Credentials(None, refresh_token=blob.decode("utf8"),
                                token_uri="https://oauth2.googleapis.com/token",
                                client_id=client["client_id"], client_secret=client["client_secret"],
                                scopes=SCOPES)
            try:
                creds.refresh(Request())
                return creds.token
            except RefreshError:
                pass
        flow = InstalledAppFlow.from_client_config({"installed": client}, SCOPES,
                                                   autogenerate_code_verifier=True)
        creds = flow.run_local_server(host="127.0.0.1", port=0, timeout_seconds=150,
                                      authorization_prompt_message=None, prompt="consent")
        if not creds.refresh_token or not creds.has_scopes(SCOPES):
            raise Problem("Google access incomplete. Grant all requested permissions.")
        win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": target,
                             "UserName": "Planet", "CredentialBlob": creds.refresh_token.encode("utf8"),
                             "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE}, 0)
        return creds.token
    except Problem:
        raise
    except Exception:
        raise Problem("Google sign-in failed. Check the Desktop client file, browser consent and network.") from None


def request(token, method, url, **kwargs):
    try:
        response = httpx.request(method, url, headers={"Authorization": "Bearer " + token},
                                 timeout=20, **kwargs)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError):
        if method == "POST":
            raise Problem("Google did not confirm the change. Check Sent or Calendar before retrying.") from None
        raise Problem("Couldn't read Gmail. Check access and your connection.") from None
