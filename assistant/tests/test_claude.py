import json
import time
import pytest
from app import claude_hook as hooks
from app.actions import system
from app.planner.local import local_plan


def test_preserve_existing_claude_settings(tmp_path):
    f = tmp_path / 'settings.json'
    initial = {"theme":"light","hooks":{"Stop":[{"hooks":[{"type":"command","command":"other"}]}]}}
    f.write_text(json.dumps(initial))
    hooks.configure(True,f)
    hooks.configure(True,f)
    assert hooks.installed(f)
    assert len(json.loads(f.read_text())['hooks']['Stop'])==2
    hooks.configure(False,f)
    assert json.loads(f.read_text())==initial


@pytest.mark.parametrize("value", ["{","[]","{\"disableAllHooks\":true}"])
def test_invalid_settings_are_not_replaced(tmp_path,value):
    f = tmp_path / "settings.json"
    f.write_text(value)
    with pytest.raises((AttributeError,ValueError)):
        hooks.configure(True,f)
    assert f.read_text()==value


def test_permission_and_reply_do_not_leak_other_fields():
    payload={"hook_event_name":"PermissionRequest","tool_name":"Write","tool_input":{"content":"hello"},
             "transcript_path":"private","permission_suggestions":["always"]}
    assert hooks.packet(payload)==dict(event="PermissionRequest",cwd="",session="",tool="Write",args={"content":"hello"})
    assert hooks.packet({"hook_event_name":"Stop","last_assistant_message":"done"})["reply"]=="done"
    assert hooks.packet({"hook_event_name":"PermissionRequest"}) is None
    assert hooks.packet({"hook_event_name":"SessionStart"}) is None


@pytest.mark.parametrize("choice", ["allow","deny","defer","",None,"yes","allow always"])
def test_only_explicit_decision_returns_a_one_time_result(choice):
    for event in ("Stop","StopFailure"):
        assert hooks.decision(event,choice) is None
    result=hooks.decision("PermissionRequest",choice)
    if choice in ("allow","deny"):
        assert result["hookSpecificOutput"]=={"hookEventName":"PermissionRequest","decision":{"behavior":choice}}
    else:
        assert result is None


def test_timer_lifetime(monkeypatch):
    monkeypatch.setattr(system,"focus_until",0)
    for text in ("Start a 25 minute focus timer.","Set a timer for 25 minutes","Start a 25-minute timer"):
        step=local_plan(text)["actions"][0]
        system.control(step["args"]["command"])
        assert abs(system.focus_until-time.monotonic()-1500)<1
    system.control(local_plan('cancel my timer')['actions'][0]['args']['command'])
    assert system.focus_until==0
    with pytest.raises(system.Clarify):
        system.control("focus_999")


def test_marathi_site_search():
    item=local_plan("YouTube-वर गोव्याचे beach शोध.")["actions"][0]
    assert item["name"]=="web_search" and item["args"]["engine"].casefold()=="youtube"

