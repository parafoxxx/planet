"""Interruptible Windows input. All input passes through one revalidating dispatcher."""
import ctypes
from ctypes import wintypes as wt
from dataclasses import dataclass
import time
from threading import Event

from ..actions import control
from . import perception as desktop
from .safety_probe import probe, Halt, key_names
from .schema import Target, Mark, Plan
from . import models


def pointer(x,y):
    if not desktop.win.SetCursorPos(int(x),int(y)):
        raise Halt("Windows blocked the pointer.")


def mouse(flags,data=0):
    event=control.MOUSEINPUT(mouseData=data & 0xffffffff,dwFlags=flags)
    control.send([control.INPUT(type=0,u=control._INPUTUNION(mi=event))])


def position():
    point=wt.POINT()
    if not desktop.win.GetCursorPos(ctypes.byref(point)):
        raise Halt("Pointer unavailable.")
    return point.x,point.y


def guard(hwnd, point=None):
    if not hwnd or desktop.foreground()!=hwnd:
        raise Halt("Focus changed. Stopped.")
    if point is not None:
        x,y=point
        l,t,r,b=desktop.bounds(hwnd)
        hit=desktop.win.WindowFromPoint(wt.POINT(x,y))
        if not (l<=x<r and t<=y<b and hit and desktop.win.GetAncestor(hit,2)==hwnd):
            raise Halt("The target is covered or outside this window.")


@dataclass(frozen=True)
class Binding:
    hwnd: int
    point: tuple | None
    node: object
    rect: tuple
    focus: object

    def mark(self,amber=False):
        if self.point:
            x,y=self.point
            rect=self.node.rect if self.node else (x-17,y-17,x+17,y+17)
        elif self.focus:
            rect=self.focus.rect
        else:
            rect=self.rect
        x,y,r,b=rect
        return Mark(id="target",type="bbox",x=x,y=y,w=r-x,h=b-y,
                    label="Review" if amber else (self.node.name[:42] if self.node else ""),
                    color="#FFB656" if amber else "#78E9FF")


def bind(action,shot):
    point=node=None
    if isinstance(action,Target):
        if action.target_label:
            node=shot.resolve(action.target_label)
            point=node.center
        else:
            point=(action.x,action.y)
    elif action.tool=="drag":
        point=(action.start_x,action.start_y)
    elif action.tool=="request_confirmation":
        point=(action.target_x,action.target_y)
    if point and not node:
        node=shot.at(*point)
    focused=shot.focus()
    if (node and node.protected or focused and focused.protected) and action.tool not in ("highlight","overlay_clear"):
        raise Halt("Protected field. Take over manually.")
    if action.tool=="type_text" and not focused:
        raise Halt("Focus a visible text field first.")
    return Binding(shot.hwnd,point,node,shot.rect,focused)


def short(action):
    label=getattr(action,"target_label",None)
    if label:
        return action.tool.replace("_"," ").title()+" "+label[:30]
    if action.tool=="hotkey":
        return " + ".join(action.keys)
    return action.tool.replace("_"," ").title()


class Run:
    def __init__(self, sensor, hwnd, report):
        self.sensor,self.hwnd,self.report=sensor,hwnd,report
        self.stop=Event()
        self.allow=Event()
        self.waiting=False
        self.fast=False
        self.numbered=None

    def cancel(self):
        self.stop.set()

    def approve(self):
        if self.waiting and not self.stop.is_set():
            self.allow.set()

    def wait(self,seconds=0):
        if self.stop.wait(seconds):
            raise Halt("Stopped.")

    def fresh(self,since=0):
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            self.wait()
            guard(self.hwnd)
            shot=self.sensor.latest(self.hwnd,since)
            if shot:
                return shot
            self.wait(.016)
        raise Halt("No fresh window snapshot. Stopped.")

    def confirm(self,reason,target,action):
        self.allow.clear()
        self.waiting=True
        self.report("confirm",(reason,target.mark(True),action))
        deadline=time.monotonic()+20
        try:
            while not self.allow.is_set():
                self.wait(.015)
                guard(self.hwnd)
                if time.monotonic()>=deadline:
                    raise Halt("Approval expired.")
            now=self.fresh(time.monotonic())
            if bind(action,now)!=target:
                raise Halt("The target changed. Please ask again.")
            self.wait()
            self.report("approved",None)
            return now
        finally:
            self.waiting=False
            self.allow.clear()

    def glide(self,point,duration,dragging=False):
        before=position()
        started=time.monotonic()
        while True:
            self.wait()
            f=min(1,(time.monotonic()-started)/max(.001,duration))
            q=f*f*(3-2*f)
            xy=tuple(round(a+(b-a)*q) for a,b in zip(before,point))
            guard(self.hwnd,xy if dragging or f==1 else None)
            pointer(*xy)
            if f>=1:
                return
            self.wait(.009)

    def dispatch(self,a,target):
        self.wait()
        guard(self.hwnd,target.point)
        if a.tool=="hotkey":
            keys=[control.VK[k] for k in key_names(a)]
            control.send([control.key_input(k) for k in keys]+[control.key_input(k,True) for k in reversed(keys)])
        elif a.tool=="type_text":
            stride=1 if a.interval else 12
            for i in range(0,len(a.text),stride):
                self.wait()
                guard(self.hwnd)
                if bind(a,self.fresh()).focus!=target.focus:
                    raise Halt("Text focus changed.")
                control.type_unicode(a.text[i:i+stride])
                self.wait(a.interval)
        elif a.tool=="scroll":
            guard(self.hwnd,position())
            if a.dy:
                mouse(0x800,120*a.dy)
            if a.dx:
                mouse(0x1000,120*a.dx)
        elif a.tool in ("click","drag","move_mouse"):
            self.glide(target.point,.018 if self.fast else .24)
            if a.tool=="move_mouse":
                return
            self.wait()
            guard(self.hwnd,target.point)
            if position()!=target.point or bind(a,self.fresh(time.monotonic()))!=target:
                raise Halt("Target moved. Stopped before clicking.")
            guard(self.hwnd,target.point)
            if position()!=target.point:
                raise Halt("The pointer moved.")
            self.wait()
            if a.tool=="drag":
                path=[*a.via,(a.end_x,a.end_y)]
                for point in path:
                    guard(self.hwnd,point)  # every point of the stroke is inside this window
                mouse(2)
                try:
                    for point in path:
                        self.glide(point,max(.012,a.duration/len(path)),dragging=True)
                finally:
                    mouse(4)
            else:
                down,up=(8,16) if a.button=="right" else (2,4)
                for i in range(a.clicks):
                    if i:
                        self.wait(.053)
                    guard(self.hwnd,target.point)
                    if position()!=target.point:
                        raise Halt("The pointer moved.")
                    self.wait()
                    mouse(down)
                    mouse(up)

    def execute(self,plan,model=False,source=None,hint="",auto=False):
        self.fast=plan.speed_tier=="FASTEST"
        names=[short(a) for a in plan.actions]
        self.report("plan",names)
        for index,a in enumerate(plan.actions):
            self.wait()
            start=time.monotonic()
            self.report("step",index)
            if a.tool in ("overlay_draw","overlay_clear"):
                probe(a,model=model)
                self.report("overlay",a)
                continue
            shot=self.fresh()
            try:
                target=bind(a,shot)
            except Halt:
                if not getattr(a,"target_label",None):
                    raise
                # A menu can still be opening. Re-resolve before issuing any input.
                self.wait(.17)
                shot=self.fresh(time.monotonic())
                target=bind(a,shot)
            if source and bind(a,source)!=target:
                raise Halt("Window changed while planning. Ask again.")
            label_text=(getattr(a,"target_label",None) or "").casefold()
            if label_text.removeprefix("number ").removeprefix("#").isdecimal():
                if not self.numbered or bind(a,self.numbered)!=target:
                    raise Halt("Refresh the labels with “show numbers” first.")
            if a.tool=="highlight":
                probe(a,model=model)
                self.report("mark",target.mark())
                continue
            if a.tool=="scroll":
                guard(self.hwnd,position())
            label=target.node or target.focus
            words=" · ".join(dict.fromkeys(w for w in (hint,label.name if label else "") if w))
            risk=probe(a,words,model,auto)
            if risk:
                shot=self.confirm(risk,target,a)
            elif target.point:
                self.report("mark",target.mark())
            before=self.sensor.frame(self.hwnd,shot.rect)
            self.dispatch(a,target)
            if a.tool in ("click","drag"):
                # Never replay a potentially committed click when visual evidence is ambiguous.
                end=time.monotonic()+.85
                while True:
                    after=self.fresh(time.monotonic())
                    frame=self.sensor.frame(self.hwnd,shot.rect)
                    if after.nodes!=shot.nodes or (before and frame and before!=frame):
                        break
                    if time.monotonic()>end:
                        raise Halt("No visible change. Check the last action before continuing.")
            self.wait(max(0,(.20 if self.fast else .47)-(time.monotonic()-start)))
        self.report("step",len(names))

    def assist(self,text,key,reader,fast,limit=20,earlier=()):
        """Sarvam goal mode (the agent loop): look at the window, and Sarvam writes the next few
        commands, one per line; each runs as soon as its line arrives (after Freefall). A batch ends
        at "look", when the screen moves under a planned click, or after an open; then Planet looks
        again. limit counts looks, not actions, so a game can make many moves."""
        from .. import config, sarvam_client
        from . import goal as planner, opening
        # A downscaled window image goes with the window text, named in the share approval.
        # Setting agent_vision to "off" keeps images out.
        vision=config.setting("agent_vision","on")!="off"
        from .schema import Confirm
        history=[]
        self.history=history  # kept for the Live log
        approved_window=None
        first=opening.first_open(text)
        if first:
            # “instagram open kar …”: open it now. The window that happened to be in front is
            # never shared, and the model starts in the window the goal is about.
            self.report("status","Opening "+first+"…")
            before=self.hwnd
            result=opening.open_thing(first)
            self.hwnd=self.arrive(before)
            note="; the first reel plays by itself" if first in opening.DEEP else ""
            history.append(f"open “{first}” ({result}{note}; in front now: “{planner.window_title(self.hwnd)[:80]}”)"
                           if self.hwnd else f"open “{first}” ({result}; no window came to the front)")
            self.wait(.8 if first in opening.DEEP else .4)
        same=0
        seen=None
        for number in range(1,limit+1):
            shot=self.fresh(time.monotonic()) if self.hwnd else None
            if shot and self.hwnd!=approved_window:
                shared="window text and a screenshot" if vision else "window text"
                challenge=Confirm(risk_reason="Share "+shared+" with Sarvam for this goal?",
                                  target_x=shot.rect[0]+1,target_y=shot.rect[1]+1)
                shot=self.confirm(challenge.risk_reason,bind(challenge,shot),challenge)
                approved_window=shot.hwnd
            lines,image=self.look(shot,reader,vision) if shot else ([],None)
            self.wait()
            if shot and desktop.foreground()!=shot.hwnd:
                raise Halt("Window changed before planning. Stopped.")
            # Stuck means the screen stopped changing, not that a key repeats (2048 repeats keys).
            view=(shot.hwnd,tuple((n.role,n.name,n.value) for n in shot.nodes),
                  tuple(l.text for l in lines)) if shot else None
            same=same+1 if view is not None and view==seen and number>1 else 0
            seen=view
            if same>=3:
                raise Halt("Nothing on screen changed for three rounds. Check the window.")
            self.report("status",f"Round {number} · Thinking with Sarvam…")
            self.rounds=number
            try:
                result=self.batch(planner.stream_steps(key,text,shot,lines,history,image,earlier),
                                  shot,history,fast,opening,planner)
            except sarvam_client.Problem as error:
                raise Halt(str(error))
            if result:
                return result
            self.wait(.25)
        return f"{limit} rounds reached. Check the result before continuing."

    def batch(self,steps,shot,history,fast,opening,planner):
        """Run streamed steps until the batch ends. Returns the final message when the goal ended."""
        ran=0
        try:
            for step in steps:
                self.wait()
                if step.finished=="done":
                    return "Done · "+(step.answer or step.status)
                if step.finished=="stuck":
                    return "Stuck · "+step.status
                if step.look:
                    break
                if not (step.action or step.opens):
                    self.report("status",step.status)  # a status line
                    continue
                if step.signature.startswith(("click","double_click","right_click")) and sum(
                        h==step.signature+" (no visible change)" for h in history)>=2:
                    raise Halt("Planet kept repeating “"+step.signature+"”. Check the window.")
                self.report("status",step.status)
                self.report("trace",step.signature)
                if step.opens:
                    before=self.hwnd
                    result=opening.open_thing(step.opens)
                    self.hwnd=self.arrive(before)
                    history.append(f"{step.signature} ({result}; in front now: “{planner.window_title(self.hwnd)[:80]}”)"
                                   if self.hwnd else f"{step.signature} ({result}; no window came to the front)")
                    self.wait(.4)
                    break
                if shot is None:
                    break
                plan=Plan(actions=list(step.actions),autonomy_mode="GOAL_DIRECTED",
                          speed_tier="FASTEST" if fast else "DEFAULT")
                # Clicks were aimed at the view the model saw: if that spot changed, stop and look
                # again. Keys and typing go to whatever has focus, so an earlier click in the batch
                # (into a search box) doesn't void them.
                pointed=any(a.tool in ("click","drag") for a in plan.actions)
                try:
                    self.execute(plan,True,shot if pointed else None,hint=step.hint,auto=True)
                except Halt as error:
                    if str(error).startswith(("Window changed while planning","Target moved")):
                        history.append(step.signature+" (not run: the screen changed first)")
                        self.wait(.3)
                        break
                    if str(error).startswith("No visible change"):
                        history.append(step.signature+" (no visible change)")
                        break
                    raise
                ran+=1
                history.append(step.signature+(" (the window changed)" if pointed else " (done)"))
        finally:
            steps.close() if hasattr(steps,"close") else None
        return None

    def arrive(self,before,limit=8):
        """The window an open brought to the front: a new one, or the same one with a new title."""
        from .goal import window_title
        title=window_title(before) if before else ""
        start=time.monotonic()
        while time.monotonic()-start<limit:
            self.wait(.12)
            w=desktop.foreground()
            if w and w!=before and self.sensor.latest(w):
                self.wait(.5)  # let it finish drawing
                return desktop.foreground() or w
            if w and w==before and window_title(w)!=title and time.monotonic()-start>.6:
                self.wait(.5)
                return w
        return desktop.foreground() or before

    def look(self,shot,reader,vision):
        """OCR lines and (when vision is on) a downscaled screenshot of the window."""
        from .goal import picture
        if any(n.protected for n in shot.nodes):
            return [],None
        try:
            import mss
            from PIL import Image
            with mss.mss() as grabber:
                l,t,r,b=shot.rect
                raw=grabber.grab({"left":l,"top":t,"width":r-l,"height":b-t})
                image=Image.frombytes("RGB",raw.size,raw.bgra,"raw","BGRX")
        except Exception:
            return [],None
        lines=[]
        if reader is not None:
            try:
                lines=reader.read(image,(shot.rect[0],shot.rect[1]))
            except Exception:
                lines=[]
        return lines,(picture(image,(shot.rect[0],shot.rect[1])) if vision else None)

    def read_text(self,shot,reader):
        """On-screen text for apps whose controls have no names. Empty when OCR is unavailable."""
        if reader is None or any(n.protected for n in shot.nodes):
            return []
        try:
            import mss
            from PIL import Image
            with mss.mss() as grabber:
                l,t,r,b=shot.rect
                raw=grabber.grab({"left":l,"top":t,"width":r-l,"height":b-t})
                image=Image.frombytes("RGB",raw.size,raw.bgra,"raw","BGRX")
            return reader.read(image,(l,t))
        except Exception:
            return []

    def goal(self,text,fast):
        history=[]
        for _ in range(6):
            shot=self.fresh(time.monotonic())
            jpeg=self.sensor.frame(self.hwnd,shot.rect)
            self.report("status","Planning locally…")
            plan=models.propose(text,shot,jpeg,history)
            self.wait()
            if not plan.actions:
                return "Model stopped · "+(plan.summary or "Check the result.")
            action=plan.actions[0]
            signature=action.model_dump_json()
            if signature in history:
                raise Halt("Repeated action blocked. Check the result.")
            if action.tool in ("overlay_draw","request_confirmation"):
                raise Halt("Goal mode cannot draw prompts or request approval directly.")
            self.execute(plan.model_copy(update={"speed_tier":"FASTEST" if fast else "DEFAULT"}),True,shot)
            history.append(signature)
            self.wait(.26)
        return "Six steps reached. Review before continuing."

