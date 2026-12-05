"""Linux / X11 backend.

GLFW already gives us an OpenGL context and an ARGB window (``GLFW_TRANSPARENT_FRAMEBUFFER``
picks a 32-bit visual when a compositing manager is running).  This module adds the
X11-specific behaviour the overlay needs:

* **click-through**   -- an empty X Shape input region (``XShapeCombineRectangles``)
* **always on top**   -- EWMH ``_NET_WM_STATE_ABOVE``
* **no taskbar entry**-- ``_NET_WM_STATE_SKIP_TASKBAR`` / ``_NET_WM_STATE_SKIP_PAGER``
* **global hotkeys**  -- ``XQueryKeymap`` polling (no grab, so games keep their keys)
* **clipboard**       -- xclip / xsel / wl-copy fallbacks

Everything degrades gracefully: if libX11 / libXext are unavailable the functions
become no-ops and the app still runs (just without click-through).
"""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import shutil
import subprocess
import time

IS_WINDOWS = False

# X11 constants
GWL_EXSTYLE = 0
ShapeBounding = 0
ShapeClip = 1
ShapeInput = 2
ShapeSet = 0
Unsorted = 0
PropModeReplace = 0
XA_ATOM = 4
XA_CARDINAL = 6
ClientMessage = 33
SubstructureNotifyMask = 0x00080000
SubstructureRedirectMask = 0x00100000

_x11 = None
_xext = None
_display = None
_failed = False
_keysym_cache = {}

KEY_NAMES = ("ESC", "TAB", "SPACE", "ENTER", "BACKSPACE", "INSERT", "DELETE", "HOME",
             "END", "PAGEUP", "PAGEDOWN", "LEFT", "UP", "RIGHT", "DOWN",
             "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12")
_KEYSYM_ALIASES = {
    "ESC": "Escape", "TAB": "Tab", "SPACE": "space", "ENTER": "Return",
    "BACKSPACE": "BackSpace", "INSERT": "Insert", "DELETE": "Delete",
    "HOME": "Home", "END": "End", "PAGEUP": "Prior", "PAGEDOWN": "Next",
    "LEFT": "Left", "UP": "Up", "RIGHT": "Right", "DOWN": "Down",
    "CTRL": "Control_L", "SHIFT": "Shift_L", "ALT": "Alt_L", "WIN": "Super_L",
}


class _XClientMessageData(ctypes.Union):
    _fields_ = [("b", ctypes.c_char * 20), ("s", ctypes.c_short * 10),
                ("l", ctypes.c_long * 5)]


class XClientMessageEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong),
                ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                ("window", ctypes.c_ulong), ("message_type", ctypes.c_ulong),
                ("format", ctypes.c_int), ("data", _XClientMessageData)]


class _XEvent(ctypes.Union):
    _fields_ = [("type", ctypes.c_int), ("xclient", XClientMessageEvent),
                ("pad", ctypes.c_long * 24)]


def _libs():
    """Load libX11 / libXext lazily and once.  Returns (None, None) if absent."""
    global _x11, _xext, _failed
    if _failed:
        return None, None
    if _x11 is not None:
        return _x11, _xext
    name = ctypes.util.find_library("X11") or "libX11.so.6"
    try:
        _x11 = ctypes.CDLL(name)
    except OSError:
        _failed = True
        return None, None
    _x11.XOpenDisplay.restype = ctypes.c_void_p
    _x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    _x11.XInternAtom.restype = ctypes.c_ulong
    _x11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    _x11.XDefaultRootWindow.restype = ctypes.c_ulong
    _x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    _x11.XFlush.argtypes = [ctypes.c_void_p]
    _x11.XStringToKeysym.restype = ctypes.c_ulong
    _x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
    _x11.XKeysymToKeycode.restype = ctypes.c_ubyte
    _x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    _x11.XQueryKeymap.argtypes = [ctypes.c_void_p, ctypes.c_char * 32]
    try:
        ext = ctypes.util.find_library("Xext") or "libXext.so.6"
        _xext = ctypes.CDLL(ext)
        _xext.XShapeCombineMask.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
        _xext.XShapeCombineRectangles.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
    except OSError:
        _xext = False
    return _x11, _xext


def _dpy():
    """The X display connection used by GLFW (so handles are compatible)."""
    global _display
    if _display:
        return _display
    try:
        import glfw
        dpy = glfw.get_x11_display()
        if dpy:
            _display = ctypes.c_void_p(dpy)
            return _display
    except Exception:
        pass
    try:
        x11, _ = _libs()
        _display = x11.XOpenDisplay(None)
    except Exception:
        _display = None
    return _display


def _win_handle(window):
    """X11 window id as an int, or 0 when the window is not an X11 window."""
    raw = getattr(window, "win", window)
    try:
        import glfw
        win = glfw.get_x11_window(raw)
        return int(win) if win else 0
    except Exception:
        return 0


def _atom(name):
    x11, _ = _libs()
    if not x11:
        return 0
    dpy = _dpy()
    if not dpy:
        return 0
    return x11.XInternAtom(dpy, name.encode("ascii"), 0)


def _send_state(window, action, atoms):
    """EWMH _NET_WM_STATE client message to the root window."""
    x11, _ = _libs()
    if not x11:
        return False
    dpy = _dpy()
    win = _win_handle(window)
    if not dpy or not win:
        return False
    ev = _XEvent()
    ev.xclient.type = ClientMessage
    ev.xclient.serial = 0
    ev.xclient.send_event = 1
    ev.xclient.display = ctypes.cast(dpy, ctypes.c_void_p)
    ev.xclient.window = win
    ev.xclient.message_type = _atom("_NET_WM_STATE")
    ev.xclient.format = 32
    ev.xclient.data.l[0] = action           # 0 remove, 1 add, 2 toggle
    for i, atom in enumerate(atoms[:2]):
        ev.xclient.data.l[1 + i] = atom
    ev.xclient.data.l[3] = 1                # source indication: application
    ev.xclient.data.l[4] = 0
    root = x11.XDefaultRootWindow(dpy)
    mask = SubstructureNotifyMask | SubstructureRedirectMask
    try:
        x11.XSendEvent(dpy, root, 0, mask, ctypes.byref(ev))
        x11.XFlush(dpy)
        return True
    except Exception:
        return False


def _set_property(window, prop, atoms):
    x11, _ = _libs()
    if not x11:
        return False
    dpy = _dpy()
    win = _win_handle(window)
    if not dpy or not win or not atoms:
        return False
    try:
        arr = (ctypes.c_ulong * len(atoms))(*atoms)
        x11.XChangeProperty(dpy, win, _atom(prop), XA_ATOM, 32, PropModeReplace,
                            ctypes.byref(arr), len(atoms))
        x11.XFlush(dpy)
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------
def init_process():
    # GLFW is forced onto X11 by gl_windows.glfw() (see the PLATFORM init hint);
    # these variables help NVIDIA/PRIME and XWayland pick sensible defaults.
    if os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland":
        # XWayland: keep DISPLAY as the session provides it
        pass
    if (not os.environ.get("DISPLAY") and
            not os.environ.get("WAYLAND_DISPLAY")):
        os.environ.setdefault("DISPLAY", ":0")
    return "x11"


def make_overlay(window):
    """Always-on-top, no taskbar, no input (click-through) transparent window."""
    atoms_above = (_atom("_NET_WM_STATE_ABOVE"), _atom("_NET_WM_STATE_STICKY"))
    skip = (_atom("_NET_WM_STATE_SKIP_TASKBAR"), _atom("_NET_WM_STATE_SKIP_PAGER"))
    # initial state as a property (honoured at map time) + the EWMH messages
    _set_property(window, "_NET_WM_STATE", atoms_above + skip)
    _send_state(window, 1, atoms_above)
    _send_state(window, 1, skip)
    set_click_through(window, True)
    return _win_handle(window)


def make_ui_window(window, rounded=True):
    _send_state(window, 1, (_atom("_NET_WM_STATE_ABOVE"), 0))
    return _win_handle(window)


def extend_glass(hwnd):
    return 0


def set_click_through(window, enabled=True):
    """Empty X Shape input region -> the window never receives pointer events."""
    try:
        x11, xext = _libs()
        if not x11 or not xext:
            return False
        dpy = _dpy()
        win = _win_handle(window)
        if not dpy or not win or not xext:
            return False
        if enabled:
            # empty input region -> the window cannot be hit by the pointer
            xext.XShapeCombineRectangles(dpy, win, ShapeInput, 0, 0, None, 0,
                                        ShapeSet, Unsorted)
        else:
            # None mask removes the input shape -> normal hit testing again
            try:
                xext.XShapeCombineMask(dpy, win, ShapeInput, 0, 0, None, ShapeSet)
            except Exception:
                xext.XShapeCombineRectangles(dpy, win, ShapeInput, 0, 0, None, 0,
                                            ShapeSet, Unsorted)
        x11.XFlush(dpy)
        return True
    except Exception:
        return False


def set_topmost(hwnd, topmost=True):
    return _send_state(hwnd, 1 if topmost else 0, (_atom("_NET_WM_STATE_ABOVE"), 0))


def keep_topmost(hwnd):
    return set_topmost(hwnd, True)


def raise_window(hwnd):
    """Raise without pinning above everything (drops EWMH _NET_WM_STATE_ABOVE)."""
    try:
        import ctypes as _ct
        x11, _ = _libs()
        dpy = _dpy()
        if not x11 or not dpy or not hwnd:
            return
        _set_state(dpy, int(hwnd), ABOVE, False)
        x11.XRaiseWindow(dpy, _ct.c_ulong(int(hwnd)))
        x11.XFlush(dpy)
    except Exception:
        pass


def apply_window_icon(window, ico_path):
    # GLFW already installed a default icon; PNG icons need _NET_WM_ICON
    return False


# --------------------------------------------------------------------------
def _keycode(name):
    if name in _keysym_cache:
        return _keysym_cache[name]
    x11, _ = _libs()
    if not x11:
        return 0
    dpy = _dpy()
    if not dpy:
        return 0
    keysym_name = _KEYSYM_ALIASES.get(name, name)
    if len(name) == 1:
        keysym_name = name
    try:
        ks = x11.XStringToKeysym(keysym_name.encode("ascii"))
        code = x11.XKeysymToKeycode(dpy, ks) if ks else 0
    except Exception:
        code = 0
    _keysym_cache[name] = code
    return code


def poll_keys():
    """Currently pressed key names via XQueryKeymap (polling, no key grabs)."""
    x11, _ = _libs()
    dpy = _dpy() if x11 else None
    if not x11 or not dpy:
        return set()
    try:
        buf = (ctypes.c_char * 32)()
        x11.XQueryKeymap(dpy, buf)
        pressed = set()
        raw = bytes(buf)
        names = list(KEY_NAMES) + ["CTRL", "SHIFT", "ALT", "WIN"]
        for name in names + list("ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
            code = _keycode(name)
            if code and code // 8 < len(raw) and (raw[code // 8] >> (code % 8)) & 1:
                pressed.add(name)
        return pressed
    except Exception:
        return set()


def mouse_left_down():
    """True while the physical left mouse button is held (XQueryPointer)."""
    try:
        import ctypes as _ct
        x11, _ = _libs()
        dpy = _dpy()
        if not x11 or not dpy:
            return True     # unknown: do not cancel a drag
        x11.XQueryPointer.restype = _ct.c_int
        root = x11.XDefaultRootWindow(dpy)
        root_ret = _ct.c_ulong()
        child = _ct.c_ulong()
        rx = _ct.c_int(); ry = _ct.c_int(); wx = _ct.c_int(); wy = _ct.c_int()
        mask = _ct.c_uint()
        x11.XQueryPointer(dpy, root, _ct.byref(root_ret), _ct.byref(child),
                          _ct.byref(rx), _ct.byref(ry), _ct.byref(wx), _ct.byref(wy),
                          _ct.byref(mask))
        return bool(mask.value & 0x0100)   # Button1Mask
    except Exception:
        return True


def key_layout_ok():
    x11, _ = _libs()
    return bool(x11) and bool(_dpy())


def key_down(name):
    return _fake_key(name, True)


def key_up(name):
    return _fake_key(name, False)


def send_key(name, hold_ms=40):
    if not key_down(name):
        return False
    time.sleep(hold_ms / 1000.0)
    return key_up(name)


def _fake_key(name, down):
    """Best effort key synthesis through XTest (used by the self test only)."""
    try:
        lib = ctypes.CDLL(ctypes.util.find_library("Xtst") or "libXtst.so.6")
        lib.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                          ctypes.c_int, ctypes.c_ulong]
        lib.XTestFakeKeyEvent.restype = ctypes.c_int
        x11, _ = _libs()
        dpy = _dpy()
        code = _keycode(name)
        if not dpy or not code:
            return False
        # NB: dpy is already a c_void_p; ctypes.c_void_p(dpy) raises TypeError
        lib.XTestFakeKeyEvent(dpy, ctypes.c_uint(code),
                              ctypes.c_int(1 if down else 0), ctypes.c_ulong(0))
        x11.XFlush(dpy)
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------
def _clipboard_tool():
    for tool, args in (("xclip", ["-selection", "clipboard"]),
                       ("xsel", ["--clipboard"]),
                       ("wl-copy", [])):
        if shutil.which(tool):
            return tool, args
    return None, []


def clipboard_set(text):
    tool, args = _clipboard_tool()
    if not tool:
        return False
    try:
        cmd = [tool] + args
        if tool == "xsel":
            cmd.append("--input")
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, close_fds=True)
        proc.communicate(text.encode("utf-8"), timeout=3)
        return proc.returncode == 0
    except Exception:
        return False


def clipboard_get():
    for cmd in (["xclip", "-selection", "clipboard", "-o"],
                ["xsel", "--clipboard", "--output"],
                ["wl-paste", "-n"]):
        if not shutil.which(cmd[0]):
            continue
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, close_fds=True)
            out, _ = proc.communicate(timeout=3)
            if proc.returncode == 0:
                return out.decode("utf-8", "replace")
        except Exception:
            continue
    return ""


def beep():
    try:
        print("\a", end="", flush=True)
    except Exception:
        pass


def flash_window(window):
    return None


def set_process_gpu_preference_high():
    # NVIDIA: __NV_PRIME_RENDER_OFFLOAD=1 makes the GL/driver pick the NVIDIA GPU
    os.environ.setdefault("__NV_PRIME_RENDER_OFFLOAD", "1")
    os.environ.setdefault("__GLX_VENDOR_LIBRARY_NAME", "nvidia")
    return True
