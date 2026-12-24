"""Live mode: what commands become, and which actions need approval or are refused."""
import pytest

from app.live.intent_router import commands, intent_router, local_goal
from app.live.safety_probe import Halt, probe
from app.live.schema import Keys


def plan(text):
    return local_goal(text) or commands(text)


def test_spoken_intermediate_commas():
    _,line=intent_router("Click direct, then click morning, then click cheapest.", directed=True)
    assert [a.target_label for a in commands(line).actions]==["direct","morning","cheapest"]
    assert [a.target_label for a in commands("Click A, फिर click B, and then click C").actions]==["A","B","C"]
    assert commands("type bread, then tea").actions[0].text=="bread, then tea"
    assert commands("click 42, 19, then click Ok").actions[0].y==19


def test_puppetry_commands():
    assert [a.keys for a in plan("left, down, left, up").actions] == [["left"], ["down"], ["left"], ["up"]]
    assert len(plan("left 3 times").actions) == 3
    assert plan("scroll down 2").actions[0].dy == -2
    assert [a.tool for a in plan("find invoice on this page").actions] == ["hotkey", "type_text"]


@pytest.mark.parametrize("text, reason", [
    ("left", ""),                              # navigation runs at once
    ("highlight Send", ""),                    # marking never touches the app
    ("click Save", "Click Save"),              # every click waits for Ctrl+Alt+Y
    ("Send पे क्लिक करो", "Sensitive control · Send"),
    ("press ctrl+b", "Press CTRL+B"),
    ("type hello", "Type 'hello'"),
])
def test_what_needs_approval(text, reason):
    action = plan(text).actions[0]
    assert probe(action, getattr(action, "target_label", None) or "") == reason


@pytest.mark.parametrize("text", ["press win+r", "press ctrl+alt+delete", "press printscreen", "type hi\nthere"])
def test_refused(text):
    with pytest.raises(Halt):
        for action in commands(text).actions:
            probe(action)


def test_room_talk_is_ignored_and_stop_always_works():
    assert intent_router("hey planet click save") == ("DIRECT_COMMAND", "click save")
    assert intent_router("we should get lunch")[0] == "AMBIENT_CHATTER"
    assert intent_router("stop")[0] == "INTERRUPT_STOP"
    assert intent_router("ruko")[0] == "INTERRUPT_STOP"


def test_model_plans_are_strictly_validated():
    with pytest.raises(Exception):
        commands('{"actions": [{"tool": "run_shell", "cmd": "del *"}]}')
    with pytest.raises(Exception):
        commands('{"actions": [{"tool": "click", "x": 1}]}')  # half a coordinate


# ---------------------------------------------------------------- Sarvam goal mode

from app.live import goal, ocr
from app.live.perception import Node, Snapshot


def shot(*nodes):
    return Snapshot(1, (100, 100, 600, 500), tuple(nodes), 0, "", 0)


SAVE = Node("Save", "button", (120, 300, 200, 330))
NAME = Node("Name", "edit", (120, 200, 400, 230), focused=True, value="Ayu")
CLOSE = Node("Close", "button", (560, 101, 600, 130))
WIPE = Node("Delete everything", "button", (220, 300, 380, 330))


def test_items_number_controls_and_extra_screen_text():
    lines = [ocr.Line("Save", (120, 300, 200, 330)), ocr.Line("Skip for now", (130, 400, 260, 420))]
    controls, texts, table, focused = goal.items(shot(SAVE, NAME, CLOSE), lines)
    assert [c["name"] for c in controls] == ["Save", "Name"]          # title-bar Close is never offered
    assert controls[1]["value"] == "Ayu" and controls[1]["focused"]
    assert [t["text"] for t in texts] == ["Skip for now"]             # already-named text isn't repeated
    assert table["t1"] == ((195, 410), "Skip for now")
    assert controls[0]["at"] == [60, 215]                            # relative to the window


def test_password_fields_stop_goal_mode_before_anything_is_sent():
    secret = Node("", "edit", (120, 250, 400, 280), protected=True)
    with pytest.raises(Halt, match="password"):
        goal.next_step("key", "log in", shot(SAVE, secret), [], [])


def test_decisions():
    table = {"c1": ((160, 315), "Save"), "c2": ((300, 315), "Delete everything"), "t1": ((195, 410), "Skip for now")}
    step = goal.decide({"status": "saving", "action": "click", "target": "c1", "target_text": "Save"}, table)
    assert (step.action.x, step.action.y, step.hint) == (160, 315, "Save")
    # The model's text wins over a mistaken id
    assert goal.decide({"action": "click", "target": "c1", "target_text": "Skip for now"}, table).hint == "Skip for now"
    assert goal.decide({"action": "type", "text": "hello"}, table).action.text == "hello"
    assert goal.decide({"action": "press", "keys": "ctrl+b"}, table).action.keys == ["ctrl", "b"]
    assert goal.decide({"action": "scroll", "direction": "up"}, table).action.dy == 3
    assert goal.decide({"status": "all set", "action": "done"}, table).finished == "done"
    for bad in ({"action": "click", "target": "c9", "target_text": "Pay now"}, {"action": "type", "text": "a\x07b"},
                {"action": "run", "target": "c1"}, {"action": "press", "keys": ""}):
        with pytest.raises(Halt):
            goal.decide(bad, table)


@pytest.mark.parametrize("action, label, waits", [
    ({"action": "click", "target": "c1"}, "Save", False),
    ({"action": "click", "target": "c2"}, "Delete everything", True),
    ({"action": "type", "text": "hello"}, "Name", False),
    ({"action": "press", "keys": "down"}, "", False),
    ({"action": "press", "keys": "enter"}, "", True),
    ({"action": "press", "keys": "ctrl+s"}, "", True),
])
def test_goal_mode_runs_plain_steps_and_holds_risky_ones(action, label, waits):
    table = {"c1": ((160, 315), "Save"), "c2": ((300, 315), "Delete everything")}
    step = goal.decide(action, table)
    assert bool(probe(step.action, label, model=True, auto=True)) is waits


def test_ocr_output_parsing():
    lines = ocr.parse([{"text": "Skip for now", "words": [["Skip", 31, 37, 39, 22], ["now", 112, 43, 40, 11]]},
                       {"text": "OK", "words": ["OK", 5, 5, 20, 10]}], origin=(100, 200))
    assert lines[0] == ocr.Line("Skip for now", (131, 237, 252, 259))
    assert lines[1].rect == (105, 205, 125, 215)  # PowerShell flattens one-word lines


def test_multi_line_text_is_typed_line_by_line_with_shift_enter():
    step = goal.decide({"action": "type", "text": "Hi,\n\nThanks for the update.\n"}, {})
    assert [(a.tool, getattr(a, "text", None) or getattr(a, "keys", None)) for a in step.actions] == [
        ("type_text", "Hi,"), ("hotkey", ["shift", "enter"]), ("hotkey", ["shift", "enter"]),
        ("type_text", "Thanks for the update.")]
    assert all(probe(a, "Message Body", model=True, auto=True) == "" for a in step.actions)
    assert probe(Keys(keys=["enter"]), "", model=True, auto=True)  # a plain Enter may send: still asks
