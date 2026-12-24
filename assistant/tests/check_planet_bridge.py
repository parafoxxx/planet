"""Interactive Windows integration check using an isolated local pipe and synthetic events."""
import subprocess
import sys
import time
import json
import os
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from app.ui.claude import Bridge

if __name__ == "__main__":
    app = QApplication([])
    channel = "planet-test-" + str(os.getpid())
    bridge = Bridge(channel=channel)
    assert bridge.server.isListening()
    def spin(seconds):
        until = time.monotonic()+seconds
        while time.monotonic()<until:
            app.processEvents()
            time.sleep(.01)
    def request():
        event=dict(hook_event_name='PermissionRequest',tool_name='Read',tool_input=dict(file_path='sample.txt'))
        cmd = "from app.claude_hook import send;import json;print(json.dumps(send("+repr(event)+","+repr(channel)+")))"
        proc = subprocess.Popen([sys.executable,'-c',cmd],stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(120):
            spin(.05)
            if bridge.card:
                return proc
        raise RuntimeError("Card not seen")
    for action in ('allow','deny','defer'):
        proc=request()
        card=bridge.card
        assert card.permission
        spin(.84)
        if action=='defer':
            card.close()
        else:
            QTest.mouseClick(getattr(card,action),Qt.LeftButton)
        spin(.42)
        data=json.loads(proc.communicate(timeout=5)[0])
        assert data is None if action=='defer' else data['hookSpecificOutput']['decision']=={'behavior':action}
        assert not bridge.card
    print('Isolated allow, deny and dismissal checks passed')

