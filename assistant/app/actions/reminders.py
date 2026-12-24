import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from .. import storage


def connect():
    storage.LOG.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(storage.LOG, timeout=1)
    db.execute("""CREATE TABLE IF NOT EXISTS reminders (
        id INTEGER PRIMARY KEY, due REAL NOT NULL, text TEXT NOT NULL, fired REAL)""")
    return db


def schedule(when, text):
    due = datetime.fromisoformat(when).timestamp()
    if due <= datetime.now().timestamp():
        raise ValueError("Reminder time has passed.")
    with closing(connect()) as db, db:
        db.execute("INSERT INTO reminders(due,text) VALUES(?,?)", (due, text))


def deliver(notify):
    now = datetime.now(timezone.utc).timestamp()
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT id,text FROM reminders WHERE fired IS NULL AND due<=?
                            ORDER BY due LIMIT 1""", (now,)).fetchone()
        if row:
            notify(row[1])
            db.execute("UPDATE reminders SET fired=? WHERE id=?", (now, row[0]))
            return True
    return False
