import time
import winsound
from PySide6.QtCore import QThread, Signal

from . import config, sarvam_client, storage
from .actions import review, google_account
from .actions.apps import Clarify
from .actions.targets import BROWSER_NAMES
from .planner.parser import REFUSE, REPEAT, describe
from .planner.local import HINDI_REPLY, local_plan, make, refer
from .planner import planner, rewrite
from .wake import after_wake


HANDOFF = ("I couldn't find “", "I can't do", "The planner returned an invalid plan", "Planning failed")


def handoff(status, plan, transcript):
    """True when Planet's own actions couldn't do a real request: the agent loop gets a try."""
    if not transcript or not status.startswith(HANDOFF) or config.setting("agent", "on") == "off":
        return False
    if "WhatsApp" in status or "Which app or website did you mean" in status or status == REFUSE:
        return False  # a contact to name, a search already offered, or a refusal (never retried on screen)
    steps = plan["actions"] if plan else []
    return not any(s.get("result") not in (None, "skipped", "failed", "cancelled") for s in steps)


def elapsed(start):
    return round((time.monotonic() - start) * 1000)


class Request(QThread):
    heard = Signal(str)
    result = Signal(str, str, object)

    def __init__(self, key, audio=None, duration=0, pending=None, mode="listen", typed="", browser=None,
                 context=None, wake=False):
        super().__init__()
        self.wake = wake        # started by “Hey Planet”: the request follows the wake phrase
        self.handoff = False    # Planet couldn't do it: main hands it to the agent loop
        self.agent_goal = ""    # a task meant for the agent from the start (“do on screen: …”)
        self.ignored = False    # “Hey Planet” was a false alarm: nothing to show or run
        self.key, self.audio = key, audio
        self.pending, self.mode = pending, mode
        self.typed = typed
        self.sales_csv = None
        self.browser = browser
        self.timings = {"record": duration, "transcribe": None, "plan": None}
        self.context = context or []  # recent requests, so “close it” knows what “it” is

    def run(self):
        original, plan = self.pending or ("", None)
        raw = None
        transcript, status = "", REPEAT
        confirmed = False
        stage, start = "transcribe", time.monotonic()
        try:
            if self.mode in ("listen", "typed"):
                if self.mode == "typed":
                    transcript = self.typed
                else:
                    if not self.audio:
                        raise sarvam_client.Problem(REPEAT)
                    transcript = sarvam_client.stt(self.key, self.audio)
                    if self.wake:
                        command = after_wake(transcript)
                        if not command:
                            self.ignored = True  # not said to Planet, or nothing after “Hey Planet”
                            return
                        transcript = command
                self.audio = None
                self.timings[stage] = elapsed(start)
                if self.pending:
                    self.mode = review.decision(transcript)
                elif review.decision(transcript) != "repeat":
                    original = transcript
                    raise sarvam_client.Problem("Nothing is waiting for a yes or no. Say a command.")
                else:
                    original = transcript
                    self.heard.emit(transcript)
                    stage, start = "plan", time.monotonic()
                    if self.sales_csv:
                        from .actions import sales_report
                        if not sales_report.requested(transcript):
                            raise Clarify("Drop the CSV again and say “Build a sales report”.")
                    elif self.key and config.setting("understand_first", "auto") != "off":
                        # Sarvam first works out what was meant, then the quick rules run it.
                        plan, meaning = rewrite.plan(self.key, refer(transcript, self.context), self.context)
                        if plan is not None and meaning:
                            plan["meaning"] = meaning
                    else:
                        plan = local_plan(refer(transcript, self.context))
                        if not plan:
                            if not self.key:
                                raise sarvam_client.Problem("Add your Sarvam API key for this command.")
                            plan = planner.plan(self.key, transcript, self.context)
                    self.timings[stage] = elapsed(start)
            stage, start = "execute", time.monotonic()
            if self.sales_csv and self.mode in ("listen", "typed") and not self.pending:
                import os
                dest = sales_report.create(self.sales_csv)
                status = "Report saved beside the CSV"
                try:
                    os.startfile(str(dest))
                except OSError:
                    status += " · Open the HTML file manually"
            elif self.mode == "search":
                transcript = original = self.typed
                prefix = [("open_app", {"name": self.browser})] if self.browser else []
                plan = make(*prefix, ("web_search", {"engine": "Google", "query": self.typed}))
                status = review.prepare(plan, transcript, self.key)
            elif self.mode == "connect":
                google_account.connect()
                status = "Google connected"
            elif self.mode == "confirm" and self.pending:
                confirmed = True
                status = review.commit(plan, confirmed=True, transcript=original, key=self.key)
            elif self.mode == "cancel" and self.pending:
                for step in plan["actions"]:
                    step["result"] = "cancelled"
                status = "Cancelled"
            elif self.mode == "resume":
                status = review.prepare(plan, original, self.key)
            elif self.pending:
                status = "Say yes or cancel, or use the buttons."
            elif plan and any(s["name"] == "agent_task" for s in plan["actions"]):
                # A task inside a site or app: Planet Live's agent does the whole request on screen.
                for step in plan["actions"]:
                    step["result"] = "agent"
                if config.setting("agent", "on") == "off":
                    status = "This needs Planet Live on screen. Turn the agent on in settings."
                else:
                    status = "Planet Live will do this on screen"
                    self.agent_goal = transcript
            else:
                status = review.prepare(plan, transcript, self.key)
            if (HINDI_REPLY.search(transcript) and plan and plan["actions"]
                    and all(s.get("result") == "opened" and s["name"] in ("open_app", "open_website")
                            for s in plan["actions"])):
                steps = plan["actions"]
                if (len(steps) == 2 and steps[0]["args"].get("name") in BROWSER_NAMES
                        and steps[1]["name"] == "open_website"):
                    browser = steps[0]["args"]["name"].title()
                    site = steps[1]["args"]["name_or_url"].title()
                    status = f"{browser} में {site} खोलने का अनुरोध भेज दिया है।"
                else:
                    status = "खोलने का अनुरोध भेज दिया है।"
                plan["hindi_reply"] = status
        except (sarvam_client.Problem, Clarify) as error:
            status = str(error)
            raw = getattr(error, "raw", None)
        except Exception:
            status = {"transcribe": REPEAT, "plan": "Planning failed. Nothing ran. Please repeat.",
                      "execute": "Could not complete the request. Check the steps below."}[stage]
        finally:
            self.audio = self.key = None
            self.timings[stage] = elapsed(start)
        try:
            storage.record(transcript or original, plan if plan or not raw else {"planner_output": raw},
                           status, self.timings, confirmed)
        except Exception:
            status += " · History unavailable"
        self.handoff = bool(self.agent_goal) or (
            self.mode in ("listen", "typed") and not self.pending and handoff(status, plan, original))
        self.result.emit(status, original, plan)


class Reader(QThread):
    failed = Signal()

    def __init__(self, key, steps):
        super().__init__()
        self.key = key
        self.parts = []
        for step in steps:
            if step.get("result") in ("read", "draft"):
                args = step["args"]
                language = args.get("language", args.get("reply_language", "en"))
                hindi = language.casefold() in ("hi", "hi-in", "hindi", "हिंदी", "हिन्दी")
                if step["name"] == "answer" and not hindi and language.casefold()[:2] not in ("en", "हि"):
                    continue  # Text only: the voice speaks English and Hindi.
                self.parts.append((step.get("detail") or describe(step), hindi))

    def run(self):
        try:
            for text, hindi in self.parts:
                for audio in sarvam_client.speech(self.key, text, hindi):
                    if self.isInterruptionRequested():
                        return
                    winsound.PlaySound(audio, winsound.SND_MEMORY)
        except Exception:
            self.failed.emit()
        finally:
            self.key = None
