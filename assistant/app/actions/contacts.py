import re
import sqlite3
from contextlib import closing

from .. import storage
from .apps import Clarify


def connect():
    storage.LOG.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(storage.LOG)
    db.execute("""CREATE TABLE IF NOT EXISTS contacts (
        nickname TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL)""")
    db.execute("CREATE TABLE IF NOT EXISTS phones (nickname TEXT PRIMARY KEY, phone TEXT NOT NULL)")
    return db


def valid(address):
    return bool(re.fullmatch(r"[a-zA-Z0-9_+.-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+", address))


def normalize_phone(value):
    digits = re.sub(r"[\s()-]", "", value).removeprefix("+")
    if not re.fullmatch(r"[1-9][0-9]{6,14}", digits):
        raise ValueError("Include the country code, for example +91 followed by ten digits.")
    return digits


def phone_for(nickname):
    with closing(connect()) as db:
        row = db.execute("SELECT phone FROM phones WHERE nickname=?", (nickname.strip().casefold(),)).fetchone()
        return row[0] if row else None


def save(nickname, name, email, phone=None):
    if not nickname or not (email or phone) or (email and not valid(email)):
        raise ValueError("Enter a nickname and a valid email or WhatsApp number.")
    with closing(connect()) as db, db:
        db.execute("INSERT OR REPLACE INTO contacts VALUES(?,?,?)",
                   (nickname.casefold(), name or nickname, email))
        if phone is not None:
            db.execute("INSERT OR REPLACE INTO phones VALUES(?,?)",
                       (nickname.casefold(), normalize_phone(phone) if phone else ""))


def save_phone(nickname, phone):
    with closing(connect()) as db, db:
        key = nickname.strip().casefold()
        db.execute("INSERT OR IGNORE INTO contacts VALUES(?,?,?)", (key, nickname, ""))
        db.execute("INSERT OR REPLACE INTO phones VALUES(?,?)", (key, normalize_phone(phone)))


def all_contacts():
    with closing(connect()) as db:
        return db.execute("SELECT * FROM contacts ORDER BY nickname").fetchall()


def resolve(value):
    key = value.strip().casefold()
    if valid(value.strip()):
        return value.strip()
    rows = [row for row in all_contacts() if row[2]]
    for nick, _, address in rows:
        if nick == key:
            return address
    matches = [(name, email) for nick, name, email in rows
               if key in (name.casefold(), name.casefold().split()[0], nick.split()[0])]
    if len(matches) == 1 and matches[0][0].casefold() == key:
        return matches[0][1]
    if matches:
        raise Clarify("Which contact did you mean? " + " / ".join(n for n, _ in matches[:4]))
    raise Clarify(f"Who is {value[:60]}? Add their email under Contacts, then repeat.")
