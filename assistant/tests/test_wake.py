import json
import time
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

from app import audio, main, request, storage, wake
from app.wake import after_wake


@pytest.mark.parametrize("transcript, command", [
    ("Hey Planet, open Chrome.", "open Chrome"),
    ("hey planet open youtube and play kesariya", "open youtube and play kesariya"),
    ("Okay Planet. Battery kitni hai?", "Battery kitni hai"),
    ("Hi Planet, what time is it", "what time is it"),
    ("हे प्लैनेट, Chrome खोलो", "Chrome खोलो"),
    ("हे प्लेनेट, Chrome खोलो", "Chrome खोलो"),
    ("so I was saying. Hey Planet, mute", "mute"),  # talk before the wake phrase is dropped
    ("Planet, lock my PC", "lock my PC"),
    ("Hey Planet.", ""),
])
def test_request_after_the_wake_phrase(transcript, command):
    assert after_wake(transcript) == command


@pytest.mark.parametrize("transcript", [
    "Hey parent, how are you?", "Hello Paris is lovely", "hey bro", "pass the paper", "the paragraph is long",
    "नदी के पार जाना है", "", "Hey Para, open Chrome", "Hey planetary", "Our planet needs help",
])
def test_false_alarms_are_not_requests(transcript):
    assert after_wake(transcript) is None


def test_planet_name_and_query():
    from app.planner.local import clean
    assert clean("हे प्लैनेट, Chrome खोलो") == "Chrome खोलो"
    assert clean("Hey Planet, search for the largest planet") == "search for the largest planet"


def test_listener_reports_detections():
    listener = wake.Wake()
    got = []
    listener.detected.connect(lambda at, kind, text, ms: got.append((kind, text, ms)))
    for line in ['{"kind":"ready"}', "not json", json.dumps({"kind": "heard", "text": "hey planet", "ms": 0}),
                 json.dumps({"kind": "said", "text": "hey planet ...", "ms": 1870})]:
        listener.handle(line)
    assert got == [("heard", "hey planet", 0), ("said", "hey planet ...", 1870)]


def test_recording_starts_just_before_the_wake_phrase(monkeypatch):
    clock = iter(range(100))
    monkeypatch.setattr(audio.time, "monotonic", lambda: next(clock))
    mic = audio.Microphone(seconds=50)
    for value in (1, 2, 3):  # heard at times 0, 1 and 2
        mic.capture(bytes([value, 0]))
    recorder = audio.Recorder(mic, since=1)
    recorder.start()
    mic.capture(bytes([4, 0]))  # live audio after the wake phrase
    recorder.stop()
    mic.capture(bytes([5, 0]))  # after stopping: not recorded
    assert bytes(recorder.data) == bytes([2, 0, 3, 0, 4, 0])


def test_memory_keeps_only_the_last_seconds(monkeypatch):
    clock = iter(range(100))
    monkeypatch.setattr(audio.time, "monotonic", lambda: next(clock))
    mic = audio.Microphone(seconds=2)
    for value in range(6):
        mic.capture(bytes([value, 0]))
    assert [block for _, block in mic.blocks] == [bytes([3, 0]), bytes([4, 0]), bytes([5, 0])]


@pytest.fixture
def lion(monkeypatch, tmp_path):
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(storage, "LOG", tmp_path / "h.sqlite")
    monkeypatch.setattr(main.user, "RegisterHotKey", lambda *a: 1)
    monkeypatch.setattr(main.user, "UnregisterHotKey", lambda *a: 1)
    planet = main.Lion()
    planet.scheduler.stop()
    planet.key = "test-key"
    yield planet
    planet.timer.stop()
    planet.stop_wake()
    planet.tray.hide()
    planet.panel.close()
    planet.close()


def test_hands_free_is_off_by_default_so_the_microphone_stays_closed(lion):
    assert not lion.handsfree_action.isChecked() and not lion.wake and not lion.mic
    lion.handsfree_action.setChecked(True)
    assert lion.wake and lion.mic and main.config.setting("handsfree") is True
    lion.handsfree_action.setChecked(False)
    assert not lion.wake and not lion.mic
    assert main.config.setting("handsfree") is False


@pytest.fixture
def awake(lion):
    """Planet with hands-free switched on in the tray."""
    lion.handsfree_action.setChecked(True)
    return lion


def test_hey_para_starts_listening_without_keys(awake, monkeypatch):
    lion = awake
    began = []
    monkeypatch.setattr(lion, "begin", lambda since=None: began.append(since))
    lion.wake_heard(100.0, "heard", "hey planet", 0)
    assert began == [100.0 - wake.SETTLE] and lion.source == "wake" and not lion.held()


def test_hey_para_is_ignored_while_busy(awake, monkeypatch):
    lion = awake
    began = []
    monkeypatch.setattr(lion, "begin", lambda since=None: began.append(since))
    lion.reader = object()  # Planet is speaking: its own voice must not wake it
    lion.wake_heard(100.0, "heard", "hey planet", 0)
    lion.reader = None
    lion.worker = object()
    lion.wake_heard(100.0, "heard", "hey planet", 0)
    lion.worker = None
    assert began == []


def listening(lion, monkeypatch, said=None):
    """Start a wake session with a fake recorder; return a function that runs one tick at ms."""
    finished = []
    monkeypatch.setattr(lion, "finish", lambda: finished.append(True))
    lion.source, lion.voiced, lion.handsfree = "wake", None, True
    lion.recorder = SimpleNamespace(level=0, stop=lambda: None, microphone=None)
    lion.started = time.monotonic() - 0.5  # half a second into the session
    lion.wake_tail = said

    def tick(ms, level=0.0):
        lion.wake_tick(level, ms)
        return bool(finished)
    return tick


def test_request_after_a_pause_is_recorded_until_the_speaker_stops(awake, monkeypatch):
    lion = awake
    tick = listening(lion, monkeypatch, ("plain", 300))
    assert not tick(500, level=0.9)    # still the tail of “Planet”
    assert not tick(2500)              # thinking…
    assert not tick(3000, level=0.8)   # “open Chrome”
    assert not tick(4000)
    assert tick(4500)                  # 1.5 s of quiet: done


def test_request_in_the_same_breath_ends_quickly(awake, monkeypatch):
    lion = awake
    tick = listening(lion, monkeypatch)
    assert not tick(300, level=0.9)
    lion.wake_heard(0, "said", "hey planet ...", 900)  # the recogniser: more speech came with it
    assert not tick(700)
    assert tick(1300)


def test_hey_para_with_nothing_after_goes_quiet(awake, monkeypatch):
    lion = awake
    tick = listening(lion, monkeypatch, ("plain", 400))
    assert not tick(4000)
    assert not tick(5100)  # no request was sent anywhere
    assert lion.recorder is None and not lion.panel.isVisible()


def run_request(monkeypatch, heard):
    monkeypatch.setattr(request.sarvam_client, "stt", lambda key, audio: heard)
    monkeypatch.setattr(request.review, "prepare", lambda plan, transcript, key: "prepared")
    job = request.Request("key", b"RIFF", 1000, wake=True)
    results = []
    job.result.connect(lambda status, transcript, plan: results.append((status, transcript, plan)))
    job.run()
    return job, results


def test_false_alarm_runs_nothing_and_shows_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "LOG", tmp_path / "h.sqlite")
    job, results = run_request(monkeypatch, "Hey parent, dinner is ready")
    assert job.ignored and results == []


def test_wake_request_runs_without_the_wake_phrase(monkeypatch, tmp_path):
    monkeypatch.setattr(storage, "LOG", tmp_path / "h.sqlite")
    job, [(status, transcript, plan)] = run_request(monkeypatch, "Hey Planet, open Chrome.")
    assert not job.ignored and status == "prepared" and transcript == "open Chrome"
    assert [(s["name"], s["args"]) for s in plan["actions"]] == [("open_app", {"name": "chrome"})]
