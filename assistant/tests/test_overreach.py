"""Requests the quick rules once garbled (from real screenshots) and the guard that hands them to Sarvam."""
import pytest

from app.planner.local import local_plan, overreached


def steps(text):
    plan = local_plan(text)
    return plan and [(s["name"], s["args"]) for s in plan["actions"]]


def test_open_brave_then_any_game():
    assert steps("Brave open कर, उसके बाद वहां पर कोई भी एक game चला दे।") == [
        ("open_app", {"name": "brave"}), ("web_search", {"engine": "Google", "query": "play snake"})]


def test_2048_opens_its_own_site():
    assert steps("2048 khelo") == [("open_website", {"name_or_url": "2048"})]


@pytest.mark.parametrize("text, query", [("play chess", "play chess"),
                                         ("शतरंज खेलो", "play chess"), ("start a game", "play snake"),
                                         ("koi bhi game chala do", "play snake")])
def test_games_search_google(text, query):
    assert steps(text) == [("web_search", {"engine": "Google", "query": query})]


@pytest.mark.parametrize("text", ["play Kesariya", "play game of thrones theme song", "play now and then"])
def test_songs_stay_songs(text):
    assert steps(text)[0][0] == "play_music"


@pytest.mark.parametrize("text", ["WhatsApp को छोड़ के सारे tab बंद कर दे।", "close all tabs except WhatsApp",
                                  "close every tab except whatsapp", "WhatsApp ke alawa sab tabs band karo"])
def test_close_all_tabs_but_one(text):
    [(name, args)] = steps(text)
    assert (name, args["command"], args["target"].casefold()) == ("browser_control", "close_other_tabs", "whatsapp")


def test_whatsapp_name_as_saved_and_message():
    text = ("WhatsApp open कर, WhatsApp पर मेरा chat मुकुंद search कर, जो मुकुंद सिंगल के नाम से chat है, "
            "उसको open करके text कर hi.")
    assert steps(text) == [("draft_whatsapp", {"to": "मुकुंद सिंगल", "body": "hi"})]


def test_sentence_swallowed_as_a_name_goes_to_sarvam():
    plan = {"actions": [{"name": "play_music", "args": {"query": "Brave open कर, उसके बाद वहां पर"}}]}
    assert overreached(plan)
    assert not overreached({"actions": [{"name": "play_music", "args": {"query": "तड़बन तड़बन तड़प तड़प के मारन ले लेट के मारन"}}]})


@pytest.mark.parametrize("text", ["Chrome पर YouTube Music बंद कर।", "Chrome का YouTube Music बंद करें।",
                                  "chrome pe youtube music band karo", "close youtube music in chrome",
                                  "क्रोम पर यूट्यूब म्यूजिक बंद करो"])
def test_site_in_a_browser_closes_its_tab(text):
    [(name, args)] = steps(text)
    assert (name, args["command"], args["target"].casefold(), args["browser"]) == (
        "browser_control", "close_tab", "youtube music", "chrome")


def test_closing_an_app_nobody_named_is_dropped():
    from app.planner.parser import sanitize
    plan = {"actions": [{"name": "close_app", "args": {"name": "Chrome"}}, {"name": "close_app", "args": {"name": "Spotify"}}],
            "clarification": None, "spoken_summary": ""}
    kept = sanitize(plan, "Chrome का YouTube Music बंद करें।")["actions"]
    assert [s["args"]["name"] for s in kept] == ["Chrome"]
    plan = {"actions": [{"name": "close_app", "args": {"name": "Notepad"}}], "clarification": None, "spoken_summary": ""}
    assert sanitize(plan, "isko band karo")["actions"]  # “it” was resolved from the last request
    plan = {"actions": [{"name": "close_app", "args": {"name": "Spotify"}}], "clarification": None, "spoken_summary": ""}
    assert sanitize(plan, "स्पॉटिफाई बंद करो")["actions"]


def test_closing_a_background_tab_without_a_close_button(monkeypatch):
    """A playing tab in the background shows only “Mute tab”: select it and press Ctrl+W."""
    from app.actions import control
    calls = []

    class Button:
        CurrentName = "Mute tab"

        def GetCurrentPattern(self, _):
            calls.append("muted")

    class Found:
        Length = 1

        def GetElement(self, _):
            return Button()

    class Selection:
        def QueryInterface(self, _):
            return self

        def Select(self):
            calls.append("selected")

    class Tab:
        def FindAll(self, *_):
            return Found()

        def GetCurrentPattern(self, _):
            return Selection()

    class Types:
        TreeScope_Descendants = UIA_ControlTypePropertyId = UIA_ButtonControlTypeId = 0
        UIA_SelectionItemPatternId = UIA_InvokePatternId = IUIAutomationSelectionItemPattern = 0
        IUIAutomationInvokePattern = 0

    class Uia:
        def CreatePropertyCondition(self, *_):
            return None

    monkeypatch.setattr(control, "focus", lambda hwnd: calls.append("focus") or True)
    monkeypatch.setattr(control, "press", lambda keys: calls.append(keys))
    monkeypatch.setattr(control.time, "sleep", lambda _: None)
    control.close_tab_element(Types, Uia(), Tab(), 42)
    assert calls == ["selected", "focus", "ctrl+w"]
