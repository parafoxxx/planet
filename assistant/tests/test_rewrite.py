"""Sarvam-first understanding: the rewritten commands are planned by the quick rules."""
import pytest

from app.planner import rewrite

REAL = rewrite.rewrite  # conftest swaps it out for offline tests


def run(monkeypatch, commands, transcript="anything", full=None):
    monkeypatch.setattr(rewrite, "rewrite", lambda key, text, history="": commands)
    import app.planner.planner as planner
    monkeypatch.setattr(planner, "plan", full or (lambda key, text, context=None: {"actions": [], "clarification": f"full:{text}",
                                                                                  "spoken_summary": ""}))
    plan, meaning = rewrite.plan("key", transcript)
    return plan, meaning


def steps(plan):
    return [(s["name"], s["args"]) for s in plan["actions"]]


def test_clean_commands_run_through_quick_rules(monkeypatch):
    plan, meaning = run(monkeypatch, ["open brave", "play a game"], "ब्रेव पे जाके कुछ भी खेलने वाला लगा दे")
    assert steps(plan) == [("open_app", {"name": "brave"}), ("web_search", {"engine": "Google", "query": "play snake"})]
    assert meaning == "open brave · play a game"


def test_repeated_opens_collapse(monkeypatch):
    plan, _ = run(monkeypatch, ["open chrome", "open instagram in chrome", "search instagram for Sneha"],
                  "क्रोम में इंस्टा पे Sneha की आईडी देख")
    assert [s[0] for s in steps(plan)] == ["open_app", "open_website", "web_search"]


def test_whatsapp_draft_covers_open_and_chat(monkeypatch):
    plan, _ = run(monkeypatch, ["open whatsapp", "open whatsapp chat with Mukund Singal",
                                "on whatsapp, text Mukund Singal saying hi"],
                  "WhatsApp पे मुकुंद, जो Mukund Singal नाम से है, उसको hi भेज")
    assert steps(plan) == [("draft_whatsapp", {"to": "Mukund Singal", "body": "hi"})]


def test_unclear_noise_asks_again(monkeypatch):
    plan, _ = run(monkeypatch, ["UNCLEAR"], transcript="जैसे घर छोई")
    assert plan["actions"] == [] and "didn't catch" in plan["clarification"]


def test_unclear_but_terse_command_still_works(monkeypatch):
    plan, _ = run(monkeypatch, ["UNCLEAR"], transcript="open chrome")
    assert steps(plan) == [("open_app", {"name": "chrome"})]


def test_what_quick_rules_cannot_do_goes_to_full_planner_cleaned(monkeypatch):
    plan, _ = run(monkeypatch, ["open chrome", "write an email to Rahul about the meeting"], "राहुल को meeting का mail")
    assert plan["clarification"] == "full:राहुल को meeting का mail"


def test_quick_rules_first_when_they_understand(monkeypatch):
    plan, meaning = run(monkeypatch, ["something else entirely"], "open chrome")
    assert steps(plan) == [("open_app", {"name": "chrome"})] and meaning == ""


@pytest.mark.parametrize("commands, said", [
    (["on whatsapp, text me saying Hi"], "WhatsApp पे मम्मी को text करो Hi"),        # the recipient changed
    (["play <song, artist or mood> on spotify"], "Spotify पर कोई गाना चला दो यार"),   # a placeholder came back
    (["on whatsapp, text Priya saying hi"], "WhatsApp पे राहुल को hi भेजो यार"),
])
def test_rewrite_that_changes_what_was_said_is_rejected(monkeypatch, commands, said):
    from app import config
    monkeypatch.setattr(config, "setting", lambda name, default=None: "always" if name == "understand_first" else default)
    from app.planner.local import local_plan
    plan, meaning = run(monkeypatch, commands, said)
    quick = local_plan(said)  # the quick rules' reading of the exact words wins, else the full planner
    assert meaning == "" and (plan == quick if quick else plan["clarification"] == f"full:{said}")


def test_sarvam_unreachable_falls_back(monkeypatch):
    def down(*a, **k):
        raise rewrite.sarvam_client.Problem("Cannot reach Sarvam.")
    monkeypatch.setattr(rewrite, "rewrite", down)
    plan, meaning = rewrite.plan("key", "open chrome")
    assert steps(plan) == [("open_app", {"name": "chrome"})] and meaning == ""


@pytest.mark.parametrize("raw, want", [({"commands": ["open chrome", " ", "x" * 500, "bad\x07"]}, ["open chrome"]),
                                       ('{"commands": ["mute."]}', ["mute"]), ("not json", [])])
def test_rewrite_output_is_cleaned(monkeypatch, raw, want):
    monkeypatch.setattr(rewrite.sarvam_client, "post", lambda *a, **k: {"choices": [{"message": {"tool_calls": [
        {"function": {"name": "commands", "arguments": raw}}]}}]})
    assert REAL("key", "x") == want


def test_service_nobody_said_is_dropped(monkeypatch):
    from app import config
    monkeypatch.setattr(config, "setting", lambda name, default=None: "always" if name == "understand_first" else default)
    plan, meaning = run(monkeypatch, ["open chrome", "play snake game on youtube"],
                        "अ Chrome पर एक tab open कर and वहां पर snake game चालू कर।")
    assert steps(plan) == [("open_app", {"name": "chrome"}), ("web_search", {"engine": "Google", "query": "play snake"})]
    assert meaning == "open chrome · play snake game"
    assert rewrite.unsaid_service("play Ashke on youtube", "YouTube पर Ashke song") == "play Ashke on youtube"


def test_open_email_needs_no_separate_gmail_step(monkeypatch):
    plan, _ = run(monkeypatch, ["open gmail", "open the first email in gmail"], "मेरा Gmail open कर and पहला mail खोल।")
    assert steps(plan) == [("open_email", {"which": "1"})]
