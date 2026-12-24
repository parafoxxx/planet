import json
import sqlite3
from contextlib import closing

from .config import LOG


def record(transcript, plan, status, timings, confirmed=False):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(LOG)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS history (
            created TEXT DEFAULT CURRENT_TIMESTAMP, transcript TEXT,
            plan TEXT, confirmed INTEGER DEFAULT 0, status TEXT, timings_ms TEXT)""")
        db.execute("INSERT INTO history(transcript, plan, status, timings_ms, confirmed) VALUES(?,?,?,?,?)",
                   (transcript, json.dumps(plan, ensure_ascii=False), status, json.dumps(timings), int(confirmed)))
