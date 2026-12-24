"""Classify the concrete action, never the model's description of its risk."""
import re
from ..actions.control import VK, KEY_WORDS

RISK = re.compile(r"send|submit|post\b|publish|share|invite|confirm|purchase|buy|pay|order|transfer|checkout|"
                  r"delete|remove|erase|discard|trash|format|sign out|permissions|install|allow|settings|"
                  r"भेज|हटा|मिटा|खरीद|भुगतान|डिलीट|सेटिंग", re.I)
NAV = {"left", "right", "up", "down", "tab", "home", "end", "pageup", "pagedown"}
MODIFIERS = {"ctrl", "alt", "shift", "win"}


class Halt(Exception):
    """Stop this entire batch without dispatching anything further."""


def key_names(action):
    keys = [KEY_WORDS.get(k.casefold(), k.casefold()) for k in action.keys]
    if (any(k not in VK for k in keys) or len(set(keys)) != len(keys)
            or not set(keys[:-1]) <= MODIFIERS or keys[-1] in MODIFIERS):
        raise Halt("Use a single key or a shortcut such as Ctrl+B.")
    if "win" in keys or {"ctrl", "alt"} <= set(keys) or keys[-1] == "printscreen":
        raise Halt("System shortcuts and screen recording are unavailable in Live.")
    return keys


def probe(action, label="", model=False, auto=False):
    """The reason an action needs approval (Enter), or "" to run it now. auto (goal mode) lets plain
    clicks, single-line typing, arrow keys and drags or drawn strokes run; risky targets and other keys still wait."""
    tool = action.tool
    if tool in {"overlay_draw", "overlay_clear", "highlight", "move_mouse", "scroll"}:
        return ""
    if tool == "request_confirmation":
        return action.risk_reason
    if tool == "hotkey":
        keys = key_names(action)
        if len(keys) == 1 and keys[0] in NAV and (auto or not model) and not RISK.search(label):
            return ""
        if auto and keys == ["shift", "enter"]:
            return ""  # a new line inside a text box
        return "Press " + "+".join(keys).upper() + (" on " + label[:48] if label else "")
    if tool == "click":
        if RISK.search(label):
            return "Sensitive control · " + label[:78]
        if auto:
            return ""
        return "Click " + (label[:78] or "an unlabelled position")
    if tool == "type_text":
        if any(ord(ch) < 32 for ch in action.text):
            raise Halt("Type a single line. Use a separate, confirmed Enter action.")
        if auto and not RISK.search(label):
            return ""
        return "Type " + repr(action.text[:95]) + ("…" if len(action.text)>95 else "")
    if tool == "drag":
        if auto and not RISK.search(label):
            return ""  # a stroke or drag inside the window approved for this goal
        return f"Drag {action.start_x}, {action.start_y} to {action.end_x}, {action.end_y}"
    raise Halt("Unsupported action blocked.")

