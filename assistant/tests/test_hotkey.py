"""Ctrl + Win: hold both to talk. No key is ever blocked, and Windows' own Ctrl + Win shortcuts
are left alone."""
import time
from types import SimpleNamespace

import pytest

from app import hotkey

LCTRL, RCTRL, LWIN, D, LEFT = 0xA2, 0xA3, 0x5B, 0x44, 0x25


@pytest.fixture
def chord():
    pressed = []
    chord = hotkey.Chord(lambda: pressed.append(1))
    chord.pressed, chord.sent = pressed, []
    chord.inject = lambda keys: chord.sent.extend(keys)
    return chord


def key(chord, vk, down, flags=0):
    assert chord.handle(vk, down, flags) is False  # nothing is ever swallowed


def test_hold_ctrl_then_win_starts_listening(chord):
    key(chord, LCTRL, True)
    key(chord, LWIN, True)
    assert chord.pressed == [1] and chord.held()
    key(chord, LCTRL, True)                          # auto-repeat: no second press
    key(chord, LWIN, True)
    assert chord.pressed == [1]
    assert chord.sent == [(hotkey.MASK, False), (hotkey.MASK, True)]  # Start menu stays closed
    key(chord, LWIN, False)
    assert not chord.held()
    key(chord, LCTRL, False)


def test_win_then_ctrl_works_too(chord):
    key(chord, LWIN, True)
    key(chord, RCTRL, True)
    assert chord.pressed == [1] and chord.held()
    key(chord, RCTRL, False)
    assert not chord.held()


def test_windows_shortcuts_are_not_requests(chord):
    key(chord, LCTRL, True)
    key(chord, LWIN, True)
    key(chord, D, True)                              # Ctrl + Win + D: new desktop
    assert chord.interrupted
    key(chord, D, False)
    key(chord, LWIN, False)
    key(chord, LCTRL, False)
    key(chord, LCTRL, True)
    key(chord, LWIN, True)                           # the next real press starts clean
    assert chord.pressed == [1, 1] and not chord.interrupted


def test_a_key_before_the_pair_is_completed_means_a_shortcut(chord):
    key(chord, LCTRL, True)
    key(chord, LEFT, True)                           # Ctrl + Left: word jump
    key(chord, LWIN, True)                           # then Win: not a clean Ctrl + Win
    assert chord.pressed == []


def test_ctrl_or_win_alone_does_nothing(chord):
    key(chord, LCTRL, True)
    key(chord, LCTRL, False)
    key(chord, LWIN, True)
    key(chord, LWIN, False)
    assert chord.pressed == [] and chord.sent == []


def test_keys_planet_sends_itself_are_ignored(chord):
    key(chord, LCTRL, True, flags=hotkey.INJECTED)
    key(chord, LWIN, True, flags=hotkey.INJECTED)
    assert chord.pressed == []


@pytest.fixture
def lion(monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication
    from app import main, storage
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(storage, "LOG", tmp_path / "h.sqlite")
    monkeypatch.setattr(main.user, "RegisterHotKey", lambda *a: 1)
    monkeypatch.setattr(main.user, "UnregisterHotKey", lambda *a: 1)
    monkeypatch.setattr(main.user, "GetAsyncKeyState", lambda k: 0)  # Ctrl+Alt+Space not held
    lion = main.Lion()
    lion.scheduler.stop()
    lion.chord.inject = lambda keys: None
    yield lion
    lion.timer.stop()
    lion.tray.hide()
    lion.panel.close()
    lion.close()


def test_hold_to_talk_follows_ctrl_and_win(lion, monkeypatch):
    from PySide6.QtWidgets import QApplication
    began = []
    monkeypatch.setattr(lion, "begin", lambda: began.append(lion.source))
    lion.chord.handle(LCTRL, True, 0)
    lion.chord.handle(LWIN, True, 0)
    QApplication.processEvents()
    assert began == ["chord"] and lion.held()
    lion.chord.handle(LWIN, False, 0)
    assert not lion.held()


def test_a_windows_shortcut_drops_the_recording_silently(lion, monkeypatch):
    stopped = []
    lion.source = "chord"
    lion.recorder = SimpleNamespace(level=0, stop=lambda: stopped.append(1), microphone=None)
    lion.started = time.monotonic()
    lion.handsfree = False
    for vk in (LCTRL, LWIN, D):
        lion.chord.handle(vk, True, 0)
    monkeypatch.setattr(lion, "finish", lambda: pytest.fail("a shortcut was sent as a request"))
    lion.tick()
    assert stopped == [1] and lion.recorder is None
