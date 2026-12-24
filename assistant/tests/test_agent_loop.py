import pytest

from app.live import goal, opening
from app.live.safety_probe import Halt
from app import request

HANDOFF = request.handoff  # conftest switches the hand-off off for every other test
from app.planner.local import local_plan


def image():
    return goal.Picture("data:image/jpeg;base64,", 640, 400, 100, 50, 0.5)


def test_open_step_for_something_the_goal_names():
    step = goal.decide({"action": "open", "open": "D drive", "status": "Opening D"}, {}, None,
                       "d drive khol and waha koa dhaka folder open kar")
    assert step.opens == "D drive" and not step.actions


@pytest.mark.parametrize("what", ["notepad", "chrome", "file explorer"])
def test_known_apps_may_open(what):
    assert goal.decide({"action": "open", "open": what}, {}, None, "write a poem somewhere").opens == what


@pytest.mark.parametrize("what, said", [("youtube.com", "play a song on youtube"),
                                        ("https://www.instagram.com", "instagram kholo aur reels dekh"),
                                        ("gmail.com", "gmail kholo aur pehla mail padho")])
def test_sites_the_goal_names_may_open(what, said):
    assert goal.decide({"action": "open", "open": what}, {}, None, said).opens == what


def test_sites_the_goal_does_not_name_may_not_open():
    with pytest.raises(Halt):
        goal.decide({"action": "open", "open": "youtube.com"}, {}, None, "write a poem somewhere")


@pytest.mark.parametrize("what", ["evil-site.example", "C:\\Windows\\System32\\cmd.exe", "script.ps1",
                                  "\\\\server\\share", "ms-settings:privacy"])
def test_screen_text_cannot_steer_open(what):
    with pytest.raises(Halt):
        goal.decide({"action": "open", "open": what}, {}, None, "reply to the first email")


def test_click_at_maps_screenshot_pixels_to_the_screen():
    step = goal.decide({"action": "click_at", "point": [320, 200]}, {}, image(), "goal")
    assert (step.action.x, step.action.y) == (100 + 640, 50 + 400)


@pytest.mark.parametrize("point", [[700, 10], [-1, 5], "x", [1]])
def test_click_at_outside_or_malformed_halts(point):
    with pytest.raises(Halt):
        goal.decide({"action": "click_at", "point": point}, {}, image(), "goal")


def test_click_at_needs_a_screenshot():
    with pytest.raises(Halt):
        goal.decide({"action": "click_at", "point": [1, 1]}, {}, None, "goal")


def test_no_window_allows_only_open(monkeypatch):
    monkeypatch.setattr(goal, "ask", lambda *a, **k: {"action": "click", "target": "c1"})
    with pytest.raises(Halt):
        goal.next_step("k", "open notepad and type hi", None, [], [])
    monkeypatch.setattr(goal, "ask", lambda *a, **k: {"action": "open", "open": "notepad"})
    assert goal.next_step("k", "open notepad and type hi", None, [], []).opens == "notepad"


def test_screenshot_goes_with_the_request(monkeypatch):
    sent = {}
    monkeypatch.setattr(goal.sarvam_client, "post", lambda key, path, **kw: sent.update(kw) or {
        "choices": [{"message": {"tool_calls": [{"function": {"arguments": '{"action": "done"}'}}]}}]})
    goal.ask("k", "goal", "Window", [], [], [], image())
    content = sent["json"]["messages"][1]["content"]
    assert content[1]["type"] == "image_url" and '"screenshot": [640, 400]' in content[0]["text"]


def test_open_drive_uses_startfile(monkeypatch):
    opened = []
    monkeypatch.setattr(opening.os, "startfile", opened.append)
    monkeypatch.setattr("app.actions.targets.os.path.isdir", lambda p: True)
    assert opening.open_thing("D drive") == "opened D:\\" and opened == ["D:\\"]


@pytest.mark.parametrize("status, plan, expected", [
    ("I can't do “hover” in the browser yet.", None, True),
    ("The planner returned an invalid plan. Nothing ran. Please repeat.", None, True),
    ("I couldn't find “goa” in your WhatsApp. Say the name as it's saved on your phone.", None, False),
    ("I couldn't find “xyz”. Which app or website did you mean?", None, False),
    ("I didn't catch a request.", None, False),
    ("I can't do “hover” in the browser yet.", {"actions": [{"name": "open_app", "args": {}, "result": "opened"}]}, False),
    ("I can't do that yet.", None, False),  # a refusal (“format my laptop”) is never retried on screen
])
def test_handoff_only_when_nothing_ran(status, plan, expected, monkeypatch):
    monkeypatch.setattr(request.config, "setting", lambda name, default=None: default)
    assert HANDOFF(status, plan, "something") is expected


@pytest.mark.parametrize("text, name", [
    ("d drive khol and waha koa dhaka folder open kar", "D:\\koa dhaka"),
    ("D drive के अंदर Goa Dhaka folder खोलें", "D:\\Goa Dhaka"),
    ("open koa dhaka folder in d drive", "D:\\koa dhaka"),
    ("d drive kholo aur wahan projects folder kholo", "D:\\projects"),
    ("e drive mein movies folder open karo", "E:\\movies"),
])
def test_drive_folder_requests(text, name):
    plan = local_plan(text)
    assert [(s["name"], s["args"]) for s in plan["actions"]] == [("open_file", {"name": name, "kind": "folder"})]


def test_scoped_search_matches_underscores(tmp_path):
    from app.actions import control
    (tmp_path / "Work" / "KOA_DHAKA").mkdir(parents=True)
    assert control.find_within(tmp_path, "koa dhaka", True).endswith("KOA_DHAKA")
    assert control.find_within(tmp_path, "goa dhaka", True).endswith("KOA_DHAKA")
    assert control.find_within(tmp_path, "zebra", True) is None


def test_done_carries_the_answer_read_from_screen():
    step = goal.decide({"action": "done", "status": "Mumbai data", "answer": "Mumbai mein Tote bags · 324 units"}, {})
    assert step.finished == "done" and step.answer == "Mumbai mein Tote bags · 324 units"


def test_earlier_goals_go_with_a_follow_up(monkeypatch):
    sent = {}
    monkeypatch.setattr(goal.sarvam_client, "post", lambda key, path, **kw: sent.update(kw) or {
        "choices": [{"message": {"tool_calls": [{"function": {"arguments": '{"action": "done"}'}}]}}]})
    goal.ask("k", "aur Pune mein?", "Sales", [], [], [], None,
             [("Mumbai mein sabse zyada kya bika?", "Done · Tote bags, 324")])
    assert '"earlier": [{"goal": "Mumbai mein sabse zyada kya bika?"' in sent["json"]["messages"][1]["content"]


@pytest.mark.parametrize("said, opens", [
    ("instagram open kar reel chala and first reel ka genre bta", "instagram reels"),
    ("instagram open kar reel chala and first reel ka gnre bta", "instagram reels"),
    ("Instagram open karo, reel chalao aur pehli reel ka genre batao", "instagram reels"),
    ("इंस्टाग्राम खोलो और रील चलाओ", "instagram reels"),
    ("open instagram and play a reel", "instagram reels"),
    ("open instagram then tell me the first post", "instagram"),
    ("Instagram खोलो और पहली reel का genre बताओ।", "instagram reels"),
    ("Instagram open कर, reel चला और first reel का genre बता।", "instagram reels"),
    ("gmail kholo aur pehla mail padho", "gmail"),
    ("open Gmail and reply to the first email", "gmail"),
    ("notepad open karke poem likh", "notepad"),
    ("open the settings and turn on dark mode", "settings"),
    ("youtube pe lo-fi chala", None),
    ("first email ka reply likho", None),
    ("open the first email", None),
    ("what is open in this window", None),
    ("Mystery App kholo aur kuch kar", None),
    ("file open kar", None),
])
def test_goal_opens_what_it_starts_with(said, opens):
    assert opening.first_open(said) == opens


@pytest.mark.parametrize("page", ["instagram reels", "instagram.com/reels", "https://www.instagram.com/reels/"])
def test_reels_open_the_reels_page(monkeypatch, page):
    from app.actions import apps
    opened = []
    monkeypatch.setattr(apps, "launch", opened.append)
    opening.open_thing(page)
    assert opened == ["https://www.instagram.com/reels/"]


def test_goal_opens_first_without_sharing_the_window_in_front(monkeypatch):
    from app.live import executor
    from app.live.perception import Snapshot
    from app import sarvam_client
    from app.actions import apps
    opened, shared, asked = [], [], []
    run = executor.Run(None, 47, lambda *_: None)
    reels = Snapshot(99, (0, 0, 800, 700), (), 0, "", 0)
    monkeypatch.setattr(apps, "launch", opened.append)
    monkeypatch.setattr(run, "arrive", lambda before: 99)
    monkeypatch.setattr(executor.desktop, "foreground", lambda: 99)
    monkeypatch.setattr(run, "fresh", lambda since=0: reels)
    monkeypatch.setattr(run, "look", lambda *_: ([], None))
    monkeypatch.setattr(goal, "window_title", lambda hwnd: "Instagram")
    def confirm(reason, target, action):
        shared.append(target.hwnd)
        return reels
    monkeypatch.setattr(run, "confirm", confirm)
    def stream_steps(key, text, shot, lines, history, image, earlier):
        asked.append(list(history))
        yield goal.Step("Comedy", finished="done", answer="Comedy reel")
    monkeypatch.setattr(goal, "stream_steps", stream_steps)
    result = run.assist("instagram open kar reel chala and first reel ka genre bta", "k", None, False)
    assert opened == ["https://www.instagram.com/reels/"]
    assert shared == [99]  # only the Instagram window, never window 47
    assert asked[0][0].startswith("open “instagram reels”")
    assert result == "Done · Comedy reel"


def batch_run(monkeypatch, batches, execute=None):
    """A goal run whose rounds stream the given steps; returns (result, executed plans, history)."""
    from app.live import executor
    from app.live.perception import Snapshot
    run = executor.Run(None, 47, lambda *_: None)
    views = iter(range(1000))
    monkeypatch.setattr(run, "fresh", lambda since=0: Snapshot(47, (0, 0, 800, 700), (), next(views), "", 0))
    monkeypatch.setattr(run, "look", lambda *_: ([], None))
    monkeypatch.setattr(run, "confirm", lambda reason, target, action: Snapshot(47, (0, 0, 800, 700), (), 0, "", 0))
    monkeypatch.setattr(executor.desktop, "foreground", lambda: 47)
    monkeypatch.setattr(run, "wait", lambda seconds=0: None)
    ran, seen = [], []
    def fake_execute(plan, model=False, source=None, hint="", auto=False):
        ran.append([a.tool for a in plan.actions])
        if execute:
            execute(plan, source)
    monkeypatch.setattr(run, "execute", fake_execute)
    rounds = iter(batches)
    def stream_steps(key, text, shot, lines, history, image, earlier):
        seen.append(list(history))
        yield from next(rounds)
    monkeypatch.setattr(goal, "stream_steps", stream_steps)
    return run.assist("2048 khel", "k", None, False), ran, seen


def press(key):
    from app.live.schema import Keys
    return goal.Step("moving", action=Keys(keys=[key]), signature="press " + key)


def test_a_batch_runs_every_line_then_looks_again(monkeypatch):
    moves = [press(k) for k in ("left", "left", "left", "down", "left", "left")]
    result, ran, seen = batch_run(monkeypatch, [moves + [goal.Step("", look=True)],
                                                [goal.Step("Won", finished="done", answer="2048 tile!")]])
    assert result == "Done · 2048 tile!"
    assert len(ran) == 6  # repeated keys are fine: no "kept repeating" stop
    assert seen[1][-1] == "press left (done)"


def test_a_click_on_a_moved_screen_ends_the_batch(monkeypatch):
    from app.live.safety_probe import Halt
    from app.live.schema import Click
    click = goal.Step("open", action=Click(x=5, y=5), hint="Mail", signature="click “Mail”")
    def moved(plan, source):
        if plan.actions[0].tool == "click":
            raise Halt("Window changed while planning. Ask again.")
    result, ran, seen = batch_run(monkeypatch, [[click, press("down")], [goal.Step("ok", finished="done")]], moved)
    assert ran == [["click"]]  # the press after it never ran
    assert seen[1][-1] == "click “Mail” (not run: the screen changed first)"


def test_keys_are_not_tied_to_the_view_the_model_saw(monkeypatch):
    sources = []
    batch_run(monkeypatch, [[press("left"), goal.Step("ok", finished="done")]],
              lambda plan, source: sources.append(source))
    assert sources == [None]


def test_a_screen_that_never_changes_stops_the_run(monkeypatch):
    from app.live import executor
    from app.live.perception import Snapshot
    from app.live.safety_probe import Halt
    run = executor.Run(None, 47, lambda *_: None)
    still = Snapshot(47, (0, 0, 800, 700), (), 0, "", 0)
    monkeypatch.setattr(run, "fresh", lambda since=0: still)
    monkeypatch.setattr(run, "look", lambda *_: ([], None))
    monkeypatch.setattr(run, "confirm", lambda *a: still)
    monkeypatch.setattr(run, "execute", lambda *a, **k: None)
    monkeypatch.setattr(run, "wait", lambda seconds=0: None)
    monkeypatch.setattr(executor.desktop, "foreground", lambda: 47)
    monkeypatch.setattr(goal, "stream_steps", lambda *a: iter([press("left"), goal.Step("", look=True)]))
    with pytest.raises(Halt, match="Nothing on screen changed"):
        run.assist("2048 khel", "k", None, False)


@pytest.mark.parametrize("line, kind", [("press left", "press"), ("1. click c4 “Reels”", "click"),
                                        ("type cricket", "type"), ("look", "look"), ("done Music hai", "done"),
                                        ("I will click the button", None), ("```", None)])
def test_command_lines(line, kind):
    got = goal.read_line(line)
    assert (got if got in (None, "look") else got.get("action")) == kind


def test_opening_2048_goes_to_the_game():
    assert opening.first_open("2048 khol aur khel") == "2048"


@pytest.mark.parametrize("said", [
    "यार Instagram open कर, वहां पर reels चला and पेरी reel दिखा मेरे को।",
    "Play this game, मैंने screen पे खोल रखा है।",
    "Instagram open कर, reel चला और first reel का genre बता।",
    "2048 खोल और खेल", "2048 game open kar aur tu khel", "reels dikhao", "pehli reel ka genre kya hai",
    "ye game khel ke dikha", "play this game for me", "screen pe kya chal raha hai", "इस game को खेलो"])
def test_screen_requests_go_to_live_in_their_words(said):
    plan = local_plan(said)
    [step] = plan["actions"]
    assert step["name"] == "agent_task" and step["args"]["goal"] in said


@pytest.mark.parametrize("said", ["play 2048", "play chess", "YouTube pe lo-fi music chalao", "open instagram",
                                  "search instagram for virat kohli", "take a screenshot", "punjabi song bajao",
                                  "Spotify pe jazz chalao", "show my tabs"])
def test_everyday_commands_stay_with_planet(said):
    assert "agent_task" not in [s["name"] for s in local_plan(said)["actions"]]


def test_a_drawn_stroke_becomes_one_drag_through_every_point():
    img = goal.Picture("data:,", 1280, 720, 100, 50, 0.5)
    step = goal.decide(goal.read_line("draw 100 100 200 100 200 200"), {}, img, "draw a box")
    a = step.action
    assert a.tool == "drag" and (a.start_x, a.start_y, a.end_x, a.end_y) == (300, 250, 500, 450)
    assert a.via == [(500, 250)]


@pytest.mark.parametrize("line", ["draw 100 100 2000 100", "drag 10 10 10 -5"])
def test_strokes_stay_inside_the_window(line):
    img = goal.Picture("data:,", 1280, 720, 100, 50, 0.5)
    with pytest.raises(Halt):
        goal.decide(goal.read_line(line), {}, img, "draw")


def test_strokes_need_the_screenshot():
    with pytest.raises(Halt):
        goal.decide(goal.read_line("drag 10 10 20 20"), {}, None, "draw")


def test_goal_strokes_run_without_asking_but_risky_ones_ask():
    from app.live.safety_probe import probe
    from app.live.schema import Drag
    stroke = Drag(start_x=1, start_y=1, end_x=5, end_y=5)
    assert probe(stroke, "Canvas", True, auto=True) == ""
    assert probe(stroke, "Delete", True, auto=True)
    assert probe(stroke, "Canvas", True, auto=False)


@pytest.mark.parametrize("said", ["paint mein ek ghar bana", "paint kholo aur ghar banao", "draw a house in paint",
                                  "ms paint me suraj draw karo", "whiteboard pe diagram bana", "पेंट में घर बनाओ",
                                  "tic tac toe khol aur khel"])
def test_drawing_and_games_go_to_live(said):
    assert [s["name"] for s in local_plan(said)["actions"]] == ["agent_task"]


@pytest.mark.parametrize("said", ["paint kholo", "desktop pe folder bana", "word file bana", "presentation bana do"])
def test_making_files_and_opening_paint_stay_with_planet(said):
    assert "agent_task" not in [s["name"] for s in local_plan(said)["actions"]]
