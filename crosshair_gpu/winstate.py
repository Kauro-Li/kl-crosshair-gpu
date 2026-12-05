"""Windows-side helpers around CS2's fullscreen mode.

An external overlay can only draw over a game that is composited by the desktop
("borderless" / fullscreen-optimizations).  CS2 defaults to that, but plenty of
players disable *Fullscreen Optimizations* for cs2.exe (the classic stutter advice),
which turns the game into a true exclusive-fullscreen swapchain -- after that no
desktop window can appear on top of it.

This module detects that and can flip the per-application compatibility flag back so
the overlay works again (the game has to be restarted once).
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os

from .log import log, log_exc

IS_WINDOWS = os.name == "nt"

#: process names CS2 can run under
CS2_EXES = ("cs2.exe", "cs2", "counter-strike 2")
FSO_FLAG = "DISABLEDXMAXIMIZEDWINDOWEDMODE"
LAYERS_KEY = r"Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers"


def _user32():
    return ctypes.WinDLL("user32", use_last_error=True)


def _keywords():
    try:
        import winreg
        return winreg
    except Exception:
        return None


# ---------------------------------------------------------------------------
# per-application compatibility flags (Fullscreen Optimizations)
# ---------------------------------------------------------------------------
def _layer_entries(user32=None):
    winreg = _keywords()
    if winreg is None:
        return {}
    out = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, LAYERS_KEY) as key:
            index = 0
            while True:
                try:
                    name, value, _kind = winreg.EnumValue(key, index)
                except OSError:
                    break
                index += 1
                out[name] = str(value or "")
    except OSError:
        pass
    return out


def fso_disabled(exe_hint="cs2.exe"):
    """True when *Fullscreen Optimizations* are disabled for the CS2 executable."""
    target = os.path.basename(exe_hint or "cs2.exe").lower()
    for name, flags in _layer_entries().items():
        if os.path.basename(name).lower() == target:
            if FSO_FLAG.lower() in flags.lower():
                return True, name
            return False, name
    return False, ""


def enable_fso(exe_hint="cs2.exe"):
    """Remove the 'disable fullscreen optimizations' flag for CS2.

    Returns ``(ok, changed_path)``.  The game must be restarted afterwards.
    """
    disabled, path = fso_disabled(exe_hint)
    if not disabled or not path:
        return True, path
    winreg = _keywords()
    if winreg is None:
        return False, path
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, LAYERS_KEY, 0,
                            winreg.KEY_READ | winreg.KEY_WRITE) as key:
            value, kind = winreg.QueryValueEx(key, path)
            tokens = [t for t in str(value or "").split()
                      if t.upper() != FSO_FLAG]
            new_value = " ".join(tokens) if tokens else ""
            if new_value:
                winreg.SetValueEx(key, path, 0, kind, new_value)
            else:
                winreg.DeleteValue(key, path)
        log("fullscreen: enabled fullscreen optimizations for %s", path)
        return True, path
    except OSError:
        log_exc("fullscreen: cannot change compat flags")
        return False, path


# ---------------------------------------------------------------------------
# the game window
# ---------------------------------------------------------------------------
def _rect(hwnd):
    user32 = _user32()
    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]
    r = RECT()
    user32.GetClientRect(ctypes.c_void_p(hwnd), ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


def _monitor_size(user32):
    try:
        return (user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))
    except Exception:
        return (1920, 1080)


def find_game_window():
    """Locate the CS2 window.  -> dict or None."""
    if not IS_WINDOWS:
        return None
    user32 = _user32()
    try:
        user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(ctypes.c_bool,
                                                          wt.HWND, wt.LPARAM),
                                       wt.LPARAM]
        user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
        user32.IsWindowVisible.argtypes = [wt.HWND]
    except Exception:
        pass
    found = []

    def callback(hwnd, _lparam):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 2)
            user32.GetWindowTextW(hwnd, buf, length + 2)
            title = buf.value or ""
            if "counter-strike" not in title.lower():
                return True
            found.append((hwnd, title))
            return False
        except Exception:
            return True

    try:
        user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(callback), 0)
    except Exception:
        return None
    if not found:
        return None
    hwnd, title = found[0]
    style = user32.GetWindowLongW(ctypes.c_void_p(hwnd), -16)     # GWL_STYLE
    exstyle = user32.GetWindowLongW(ctypes.c_void_p(hwnd), -20)   # GWL_EXSTYLE
    left, top, right, bottom = _rect(hwnd)
    mw, mh = _monitor_size(user32)
    width, height = right - left, bottom - top
    fullscreen = width >= mw - 2 and height >= mh - 2
    has_caption = bool(style & 0x00C00000)                        # WS_CAPTION
    return {
        "hwnd": hwnd,
        "title": title,
        "width": width,
        "height": height,
        "fullscreen": fullscreen,
        "borderless": fullscreen and not has_caption,
        "topmost": bool(exstyle & 0x00000008),                    # WS_EX_TOPMOST
    }


_STATUS = {"at": 0.0, "value": None}


def status(max_age=2.0):
    """Cached (game window dict or None, fso_disabled flag) for the UI."""
    now = __import__("time").perf_counter()
    if (now - _STATUS["at"]) > max_age:
        _STATUS["at"] = now
        try:
            win = find_game_window()
        except Exception:
            win = None
        try:
            fso_off = fso_disabled()[0]
        except Exception:
            fso_off = False
        _STATUS["value"] = (win, fso_off)
    return _STATUS["value"]


def describe():
    """Human readable summary used by the log / diagnostics."""
    win = find_game_window()
    if not win:
        return "cs2: not running"
    disabled, path = fso_disabled()
    return ("cs2: %dx%d fullscreen=%s borderless=%s fso_disabled=%s"
            % (win["width"], win["height"], win["fullscreen"],
               win["borderless"], disabled))
