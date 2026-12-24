import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
LOG = Path(os.getenv("LOCALAPPDATA", Path.home())) / "LionAssistant" / "history.sqlite"
LIMIT = 120
SPEAK_REMINDERS = os.getenv("LION_SPEAK_REMINDERS", "0") == "1"
TARGET = "LionAssistant/SarvamApiKey"  # entry name in Windows Credential Manager
SETTINGS = LOG.parent / "settings.json"


def setting(name, default=None):
    try:
        import json
        return json.loads(SETTINGS.read_text(encoding="utf-8")).get(name, default)
    except Exception:
        return default


def save_setting(name, value):
    import json
    try:
        values = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except Exception:
        values = {}
    values[name] = value
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(values, indent=1), encoding="utf-8")


def saved_key():
    """The key saved with save_key, or "" when none is stored."""
    try:
        import win32cred
        credential = win32cred.CredRead(TARGET, win32cred.CRED_TYPE_GENERIC)
        blob = credential["CredentialBlob"]
        return (blob.decode("utf-16-le") if isinstance(blob, bytes) else str(blob)).strip()
    except Exception:
        return ""


def save_key(key):
    """Keep the key in Windows Credential Manager, encrypted for this Windows user."""
    import win32cred
    win32cred.CredWrite({
        "Type": win32cred.CRED_TYPE_GENERIC,
        "TargetName": TARGET,
        "UserName": "Planet",
        "CredentialBlob": key,
        "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
        "Comment": "Sarvam API key for the Planet assistant",
    }, 0)


def forget_key():
    try:
        import win32cred
        win32cred.CredDelete(TARGET, win32cred.CRED_TYPE_GENERIC, 0)
    except Exception:
        pass


KEY = os.getenv("SARVAM_API_KEY", "").strip() or saved_key()
