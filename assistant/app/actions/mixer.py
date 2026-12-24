"""Per-app volume, as in the Windows Volume Mixer: set one app's level without touching the
system volume. Uses the Core Audio session API through comtypes."""
import ctypes
import re
from ctypes import POINTER, byref, c_float, c_int, c_uint32, c_void_p
from ctypes import wintypes

import comtypes
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

from .apps import Clarify

UNUSED = c_void_p


class IChannelAudioVolume(IUnknown):
    # ISimpleAudioVolume is refused by session objects on this Windows build; this one works.
    _iid_ = GUID("{1C158861-B533-4B30-B1CF-E853E51C59B8}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetChannelCount", (["out"], POINTER(c_uint32))),
        COMMETHOD([], HRESULT, "SetChannelVolume", (["in"], c_uint32), (["in"], c_float), (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "GetChannelVolume", (["in"], c_uint32), (["out"], POINTER(c_float))),
    ]


class IAudioSessionControl2(IUnknown):
    _iid_ = GUID("{bfb7ff88-7239-4fc9-8fa2-07c950be9c6d}")
    _methods_ = [  # IAudioSessionControl first, in vtable order
        COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(c_int))),
        COMMETHOD([], HRESULT, "GetDisplayName", (["out"], POINTER(c_void_p))),
        COMMETHOD([], HRESULT, "SetDisplayName", (["in"], UNUSED), (["in"], UNUSED)),
        COMMETHOD([], HRESULT, "GetIconPath", (["out"], POINTER(c_void_p))),
        COMMETHOD([], HRESULT, "SetIconPath", (["in"], UNUSED), (["in"], UNUSED)),
        COMMETHOD([], HRESULT, "GetGroupingParam", (["in"], UNUSED)),
        COMMETHOD([], HRESULT, "SetGroupingParam", (["in"], UNUSED), (["in"], UNUSED)),
        COMMETHOD([], HRESULT, "RegisterAudioSessionNotification", (["in"], UNUSED)),
        COMMETHOD([], HRESULT, "UnregisterAudioSessionNotification", (["in"], UNUSED)),
        COMMETHOD([], HRESULT, "GetSessionIdentifier", (["out"], POINTER(c_void_p))),
        COMMETHOD([], HRESULT, "GetSessionInstanceIdentifier", (["out"], POINTER(c_void_p))),
        COMMETHOD([], HRESULT, "GetProcessId", (["out"], POINTER(c_uint32))),
    ]


class IAudioSessionEnumerator(IUnknown):
    _iid_ = GUID("{E2F5BB11-0570-40CA-ACDD-3AA01277DEE8}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_int))),
        COMMETHOD([], HRESULT, "GetSession", (["in"], c_int), (["out"], POINTER(POINTER(IUnknown)))),
    ]


class IAudioSessionManager2(IUnknown):
    _iid_ = GUID("{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetAudioSessionControl", (["in"], UNUSED), (["in"], UNUSED), (["in"], UNUSED)),
        COMMETHOD([], HRESULT, "GetSimpleAudioVolume", (["in"], UNUSED), (["in"], UNUSED), (["in"], UNUSED)),
        COMMETHOD([], HRESULT, "GetSessionEnumerator", (["out"], POINTER(POINTER(IAudioSessionEnumerator)))),
    ]


class IMMDevice(IUnknown):
    _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
    _methods_ = [
        COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID)), (["in"], wintypes.DWORD),
                  (["in"], c_void_p), (["out"], POINTER(POINTER(IUnknown)))),
    ]


class IMMDeviceEnumerator(IUnknown):
    _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
    _methods_ = [
        COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], UNUSED), (["in"], UNUSED), (["in"], UNUSED)),
        COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], c_int), (["in"], c_int),
                  (["out"], POINTER(POINTER(IMMDevice)))),
    ]


class IAudioEndpointVolume(IUnknown):
    _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
    _methods_ = [
        COMMETHOD([], HRESULT, "RegisterControlChangeNotify", (["in"], UNUSED)),
        COMMETHOD([], HRESULT, "UnregisterControlChangeNotify", (["in"], UNUSED)),
        COMMETHOD([], HRESULT, "GetChannelCount", (["out"], POINTER(c_uint32))),
        COMMETHOD([], HRESULT, "SetMasterVolumeLevel", (["in"], c_float), (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "SetMasterVolumeLevelScalar", (["in"], c_float), (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevel", (["out"], POINTER(c_float))),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], POINTER(c_float))),
    ]


ENUMERATOR = GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")


def speakers():
    """The default speakers' master volume."""
    comtypes.CoInitialize()
    enumerator = comtypes.CoCreateInstance(ENUMERATOR, IMMDeviceEnumerator, comtypes.CLSCTX_ALL)
    device = enumerator.GetDefaultAudioEndpoint(0, 1)
    return device.Activate(byref(IAudioEndpointVolume._iid_), comtypes.CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)
ALIASES = {"youtube music": "chrome", "yt music": "chrome", "youtube": "chrome", "browser": "chrome",
           "google chrome": "chrome", "ms edge": "msedge", "edge": "msedge", "teams": "ms-teams",
           "vlc player": "vlc", "groove": "music.ui", "media player": "microsoft.media.player"}


def exe_name(pid):
    process = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # query limited information
    if not process:
        return ""
    try:
        size = wintypes.DWORD(520)
        buffer = ctypes.create_unicode_buffer(520)
        if ctypes.windll.kernel32.QueryFullProcessImageNameW(process, 0, buffer, byref(size)):
            return buffer.value.rsplit("\\", 1)[-1].casefold().removesuffix(".exe")
        return ""
    finally:
        ctypes.windll.kernel32.CloseHandle(process)


def sessions():
    """(exe name, IChannelAudioVolume) for every audio session on the default speakers."""
    comtypes.CoInitialize()
    enumerator = comtypes.CoCreateInstance(ENUMERATOR, IMMDeviceEnumerator, comtypes.CLSCTX_ALL)
    device = enumerator.GetDefaultAudioEndpoint(0, 1)  # render, multimedia
    manager = device.Activate(byref(IAudioSessionManager2._iid_), comtypes.CLSCTX_ALL, None)
    found = []
    listing = manager.QueryInterface(IAudioSessionManager2).GetSessionEnumerator()
    for i in range(listing.GetCount()):
        session = listing.GetSession(i)
        control = session.QueryInterface(IAudioSessionControl2)
        pid = control.GetProcessId()
        if pid:
            found.append((exe_name(pid), session.QueryInterface(IChannelAudioVolume)))
    return found


def key(app):
    name = " ".join(re.sub(r"\.exe\b|\b(?:app|ka|ki|ke|का|की|के)\b", " ", app.casefold()).split())
    return ALIASES.get(name, name).replace(" ", "")


BROWSER_EXES = ("chrome", "msedge", "brave", "firefox", "opera")


def browser_showing(app):
    """The browser whose window title names the app (Spotify or YouTube Music in a tab)."""
    words = " ".join(re.sub(r"\b(?:app|ka|ki|ke)\b", " ", app.casefold()).split())
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        if ctypes.windll.user32.IsWindowVisible(hwnd):
            buffer = ctypes.create_unicode_buffer(300)
            ctypes.windll.user32.GetWindowTextW(hwnd, buffer, 300)
            if words and words in buffer.value.casefold():
                pid = wintypes.DWORD()
                ctypes.windll.user32.GetWindowThreadProcessId(hwnd, byref(pid))
                name = exe_name(pid.value)
                if name in BROWSER_EXES:
                    found.append(name)
        return True

    ctypes.windll.user32.EnumWindows(visit, 0)
    return found[0] if found else ""


def matching(app):
    want = key(app)
    if not want:
        raise Clarify("Which app's volume?")
    every = sessions()
    hits = [volume for name, volume in every if name and (name == want or name.startswith(want))]
    if not hits and want not in BROWSER_EXES:
        browser = browser_showing(app)
        hits = [volume for name, volume in every if name == browser]
    if not hits:
        raise Clarify(f"{app.strip().title()} isn't playing sound right now, so it has no volume to set. "
                      "Start it playing and ask again.")
    return hits


def set_volume(app, level):
    level = max(0, min(100, int(level)))
    for volume in matching(app):
        for channel in range(volume.GetChannelCount()):
            volume.SetChannelVolume(channel, level / 100, None)
    label = " ".join(app.split())
    browser = key(app) in BROWSER_EXES or not any(n == key(app) or n.startswith(key(app)) for n, _ in sessions())
    note = " · this sets the whole browser" if browser and label.casefold() not in ("chrome", "edge", "brave", "firefox", "opera", "browser") else ""
    return f"{label[:1].upper() + label[1:]} volume {level}%{note}"
