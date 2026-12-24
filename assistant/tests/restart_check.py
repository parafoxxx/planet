"""Two separate Windows processes, one temporary database, real wall clock."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta

from app import storage
from app.actions import reminders

if len(sys.argv) == 1:
    with tempfile.TemporaryDirectory() as folder:
        for mode in ("schedule", "deliver"):
            subprocess.run([sys.executable, "-m", "tests.restart_check", mode, folder], check=True)
else:
    storage.LOG = Path(sys.argv[2]) / "restart.sqlite"
    if sys.argv[1] == "schedule":
        reminders.schedule((datetime.now() + timedelta(minutes=2)).isoformat(), "Book tickets")
        print("Scheduled", os.getpid(), datetime.now(), flush=True)
    else:
        received = []
        deadline = time.monotonic() + 135
        while not reminders.deliver(received.append) and time.monotonic() < deadline:
            time.sleep(0.5)
        assert received == ["Book tickets"] and not reminders.deliver(received.append)
        print("Delivered once", os.getpid(), datetime.now())
