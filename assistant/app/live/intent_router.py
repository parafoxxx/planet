"""Deterministic command routing for low latency. No network fallback."""
import re
from ..wake import after_wake
from .schema import Click, Move, Keys, Scroll, Drag, Type, Clear, Draw, Mark, Plan
from .safety_probe import Halt

STOP = re.compile(r"(?:please )?(?:stop|pause|wait|abort|cancel|halt|ruk jao|ruko|रुको|रुक जाओ|बस|रुक)", re.I)
DIRECTIONS = {"ऊपर":"up","नीचे":"down","बाएं":"left","बाएँ":"left","दाएं":"right","दाएँ":"right",
              "upar":"up","neeche":"down","niche":"down","spacebar":"space","space bar":"space"}


def intent_router(text, directed=False):
    command = after_wake(text)
    if command is None:
        command = text.strip() if directed else ""
    command = command.strip().rstrip(".!?।, ")
    if STOP.fullmatch(command) or STOP.fullmatch(text.strip().rstrip(".!?।, ")):
        return "INTERRUPT_STOP", ""
    if not command:
        return "AMBIENT_CHATTER", ""
    return "DIRECT_COMMAND", command


def action_for(part):
    value = part.casefold()
    if value in {"clear", "clear overlay", "clear labels", "hide numbers"}:
        return Clear(ids=["all"])
    if value in {"show numbers", "number controls", "show labels", "show controls", "नंबर दिखाओ"}:
        return Draw(elements=[Mark(id="numbers",type="label",x=0,y=0,text="numbers")])
    if value in {"show timer", "timer", "start timer", "show clock"}:
        return Draw(elements=[Mark(id="timer",type="counter",x=0,y=0,text="Session")])
    if value.startswith("type ") and part[5:].strip():
        return Type(text=part[5:])
    m = re.fullmatch(r"(click|double click|right click|point to|move to|highlight|show me|mark|क्लिक|दिखाओ) (?:on )?(.+)", part, re.I)
    if m:
        verb, target = m.groups()
        verb = verb.casefold()
        pos = re.fullmatch(r"(-?\d+)\s*[, ]\s*(-?\d+)",target)
        where = dict(x=int(pos[1]),y=int(pos[2])) if pos else dict(target_label=target)
        if verb in {"click","double click","right click","क्लिक"}:
            return Click(**where,button="right" if verb=="right click" else "left",
                         clicks=2 if verb=="double click" else 1)
        return Move(**where,tool="move_mouse" if verb in {"point to","move to"} else "highlight")
    m = re.fullmatch(r"(?:drag|draw arrow) (?:from )?(-?\d+)[, ]+(-?\d+) to (-?\d+)[, ]+(-?\d+)",value)
    if m:
        x,y,u,v=map(int,m.groups())
        if value.startswith("draw"):
            return Draw(elements=[Mark(id="arrow",type="arrow",x=x,y=y,w=u-x,h=v-y)])
        return Drag(start_x=x,start_y=y,end_x=u,end_y=v)
    m = re.fullmatch(r"scroll (up|down|left|right)(?: (\d+))?",value)
    if m:
        n=int(m[2] or 3)*(-1 if m[1] in ("down","left") else 1)
        return Scroll(dy=n) if m[1] in ("up","down") else Scroll(dx=n)
    m = re.fullmatch(r"(.+?) (?:पे |पर )?(?:क्लिक करो|click karo)",part,re.I)
    if m:
        return Click(target_label=m[1])
    key = value.removeprefix("press ").removeprefix("arrow ").removesuffix(" arrow")
    key = DIRECTIONS.get(key,key)
    if key in {"up","down","left","right","space","enter","tab","escape","page up","page down"}:
        return Keys(keys=[key])
    if value.startswith("press "):
        return Keys(keys=re.split(r"\s*\+\s*|\s+",key))
    raise Halt("Try “show numbers”, “highlight Save”, “left, down” or “goal …” with a local model.")


def commands(text, fast=False):
    text=text.strip()
    highlight = re.fullmatch(r"(?:(?:और अब|aur ab|and now),?\s+)?(.+?)\s+button,?\s+highlight\s+(?:करो|karo)[.।!]?",text,re.I)
    if highlight:
        return Plan(actions=[Move(tool="highlight",target_label=highlight[1])])
    if text.startswith("{"):
        if len(text)>24000:
            raise Halt("Action plan too large.")
        return Plan.model_validate_json(text)
    if text.casefold().startswith("type "):
        pieces=[text]
    elif re.fullmatch(r"(?:left|right|up|down)(?:[, ]+(?:left|right|up|down))+",text,re.I):
        pieces=re.split(r"[, ]+",text)
    else:
        # Speech recognition often inserts a comma before "then". Consume
        # both as one separator without splitting coordinates or dictation.
        pieces=re.split(r"(?:,\s*|\s+)(?:and then|then|फिर|phir)\s+|\s*;\s*|,(?!\s*-?\d)\s*",text,flags=re.I)
    tasks=[]
    for part in pieces:
        match=re.fullmatch(r"(left|right|up|down|scroll up|scroll down) (\d{1,2}) times",part,re.I)
        item = action_for(match[1] if match else part.strip())
        tasks.extend([item]*(int(match[2]) if match else 1))
    if not 1<=len(tasks)<=32:
        raise Halt("Use 1 to 32 actions.")
    return Plan(actions=tasks,speed_tier="FASTEST" if fast else "DEFAULT")


def local_goal(text,fast=False):
    """Common bounded workflows that do not require a generative model."""
    find=re.fullmatch(r"find (.+?) (?:on (?:this|the) page|in this document)",text,re.I)
    fmt=re.fullmatch(r"(?:make|format) (the selection|selected text|all text) (.+)",text,re.I)
    if find:
        tasks=[Keys(keys=["ctrl","f"]),Type(text=find[1])]
    elif fmt:
        styles={"bold":"b","italic":"i","underlined":"u","underline":"u"}
        requested=re.split(r"(?:,? and |,\s*)",fmt[2].lower())
        if not all(key in styles for key in requested):
            return None
        tasks=[Keys(keys=["ctrl","a"])] if fmt[1].lower()=="all text" else []
        tasks+=[Keys(keys=["ctrl",styles[k]]) for k in dict.fromkeys(requested)]
    else:
        return None
    return Plan(actions=tasks,autonomy_mode="GOAL_DIRECTED",speed_tier="FASTEST" if fast else "DEFAULT")

