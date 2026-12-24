"""The AI planner, used when the local rules can't handle a command.

Recent requests are sent along only when the new one points back at them ("close it",
"search there", "usko bhejo"), so the AI can't replay earlier steps for a fresh command.
"""
import json
import re

from .. import sarvam_client

TURNS = 2  # earlier requests sent along as context
# Words that point back at something done before.
REFERS = re.compile(
    r"\b(?:it|its|that|this|those|these|there|them|same|again|previous|last\s+one|that\s+one|this\s+one|"
    r"isko|isse|ise|usko|usse|usme|usmein|isme|ismein|wahan|waha|yahan|wohi|wahi|dobara|phir\s+se)\b"
    r"|इसे|इसको|इससे|इसमें|उसे|उसको|उससे|उसमें|वहाँ|वहां|यहाँ|यहां|वही|दोबारा|फिर\s+से", re.I)


def earlier(context):
    """Steps Planet completed for recent requests: [(said, [(name, args)])], oldest first."""
    done = []
    for item in (context or [])[-TURNS:]:
        steps = [(name, args) for name, args, result in item.get("did", [])
                 if result not in ("skipped", "failed", "cancelled")]
        said = str(item.get("said", "")).strip()
        if said and steps:
            done.append((said, steps))
    return done


def note(context):
    """The recent history as one clearly marked note for the AI."""
    lines = []
    for said, steps in earlier(context):
        did = "; ".join(f"{name} {json.dumps(args, ensure_ascii=False)}" for name, args in steps)
        lines.append(f"- “{said[:200]}” → {did[:400]}")
    return ("Earlier requests, already completed. Use them only to understand words like it, that or "
            "there in the new request. Never repeat these steps:\n" + "\n".join(lines)) if lines else ""


def replayed(step, context, transcript):
    """True when a step only repeats an earlier one that the new request doesn't mention."""
    key = (step["name"], json.dumps(step["args"], sort_keys=True, ensure_ascii=False).casefold())
    if key not in {(name, json.dumps(args, sort_keys=True, ensure_ascii=False).casefold())
                   for _, steps in earlier(context) for name, args in steps}:
        return False
    said = transcript.casefold()
    return not any(isinstance(v, str) and v.strip() and v.casefold() in said for v in step["args"].values())


def plan(key, transcript, context=None):
    context = context if REFERS.search(transcript) else []
    result = sarvam_client.plan_with_llm(key, transcript, note(context))
    if context and result["actions"]:
        kept = [s for s in result["actions"] if not replayed(s, context, transcript)]
        if kept:
            result["actions"] = kept
    return result
