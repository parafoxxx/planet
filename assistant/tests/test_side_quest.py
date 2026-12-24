from types import SimpleNamespace
import pytest
from app.live import executor, goal
from app.live.intent_router import commands
from app.live.perception import Snapshot
from app.live.safety_probe import Halt
from app.planner.local import local_plan
from app import config


def test_spoken_volume_filler():
    assert local_plan("बस Spotify का volume 20 कर दो।")["actions"] == [
        {"name":"app_volume","args":{"app":"spotify","level":"20"}}]


def test_mark_does_not_click():
    [item]=commands("और अब, send button highlight करो।").actions
    assert item.tool=="highlight" and item.target_label=="send"


@pytest.mark.parametrize("images",[True,False])
def test_rejecting_cloud_screen_access_does_not_sample_or_request(monkeypatch,images):
    run=executor.Run(None,47,lambda *_:None)
    shot=Snapshot(47,(0,0,800,700),(),0,"",0)
    monkeypatch.setattr(config,"setting",lambda key,default:"on" if images else "off")
    monkeypatch.setattr(run,"fresh",lambda since:shot)
    monkeypatch.setattr(run,"look",lambda *_:pytest.fail("Unexpected screenshot or OCR"))
    monkeypatch.setattr(goal,"next_step",lambda *_:pytest.fail("Unexpected network request"))
    def refuse(reason,target,action):
        assert ("screenshot" in reason)==images
        raise Halt("cancel")
    monkeypatch.setattr(run,"confirm",refuse)
    with pytest.raises(Halt,match="cancel"):
        run.assist("example","test",None,False)

