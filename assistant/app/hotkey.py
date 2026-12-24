"""The Ctrl + Win shortcut: hold both to talk, release to stop.

Windows hotkeys need a key besides the modifiers, so holding Ctrl + Win alone needs a low-level
keyboard hook. No key is ever swallowed: Ctrl + Win + D, Ctrl + Win + arrows and other Windows
shortcuts keep working. When a third key joins the chord, the press was one of those shortcuts,
so Planet drops that recording without a word (see interrupted).
Releasing Win alone would open the Start menu; Planet sends a harmless unassigned key while
the chord is held so it doesn't.
"""
import ctypes
from ctypes import wintypes

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

WH_KEYBOARD_LL = 13
DOWN, SYSDOWN = 0x100, 0x104
INJECTED = 0x10
CTRL = {0x11, 0xA2, 0xA3}  # Ctrl, left Ctrl, right Ctrl
WIN = {0x5B, 0x5C}         # left and right Win
MASK = 0xE8                # unassigned: tells Windows the Win press was “used”, so Start stays closed

LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.CallNextHookEx.restype = LRESULT
user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class Chord:
    def __init__(self, on_press):
        self.on_press = on_press  # called when Ctrl + Win are both down; must return quickly
        self.ctrl = set()         # which Ctrl keys are down
        self.win = set()          # which Win keys are down
        self.active = False       # the chord fired and both keys are still held
        self.interrupted = False  # a third key joined: it was a Windows shortcut, not a request
        self.clean = True         # nothing else was pressed since the first of the pair went down
        self.hook = None
        self._proc = HOOKPROC(self._callback)  # keep a reference, or Windows calls freed memory

    def install(self):
        self.hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
        return bool(self.hook)

    def remove(self):
        if self.hook:
            user32.UnhookWindowsHookEx(self.hook)
            self.hook = None

    def held(self):
        """True while Ctrl and Win are both still held after the shortcut fired."""
        return self.active and bool(self.ctrl) and bool(self.win)

    def inject(self, keys):
        """Send keys for real: [(virtual key, released?)]."""
        from .actions import control
        control.send([control.key_input(vk, up) for vk, up in keys])

    def _callback(self, code, wparam, lparam):
        if code == 0:
            info = KBDLLHOOKSTRUCT.from_address(lparam)
            try:
                self.handle(info.vkCode, wparam in (DOWN, SYSDOWN), info.flags)
            except Exception:
                pass  # never break the keyboard
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def handle(self, vk, down, flags):
        """Follow one key event. Keys always pass through; returns False (never swallowed)."""
        if flags & INJECTED:
            return False  # keys Planet sends itself, including the Start-menu mask
        group = self.ctrl if vk in CTRL else self.win if vk in WIN else None
        if group is None:
            if down and (self.ctrl or self.win):
                self.clean = False
                if self.active:
                    self.interrupted = True  # Ctrl + Win + D and friends
            return False
        if down:
            if not self.ctrl and not self.win:
                self.clean, self.interrupted = True, False  # a fresh press begins
            group.add(vk)
            if self.ctrl and self.win and not self.active and self.clean:
                self.active, self.interrupted = True, False
                self.inject([(MASK, False), (MASK, True)])
                self.on_press()
        else:
            group.discard(vk)
            if not self.ctrl or not self.win:
                self.active = False
        return False
