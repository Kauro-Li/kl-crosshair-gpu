"""Windows backend: transparent / click-through / always-on-top windows, hotkeys, clipboard.

All of this is plain ctypes on top of user32 / dwmapi -- no pywin32 dependency.

Verified on Windows 11 + NVIDIA 621.24:
* ``WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE`` makes the window
  click-through and keeps it out of the taskbar / alt-tab.
* ``DwmExtendFrameIntoClientArea(-1)`` lets DWM composite the OpenGL surface with
  **premultiplied per-pixel alpha**.  That is what gives the crosshair real
  transparency with zero CPU work (no UpdateLayeredWindow, no readback).
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import time

from .log import log, log_exc

IS_WINDOWS = True

_user32 = None
_dwmapi = None
_gdi32 = None
_kernel32 = None

GWL_EXSTYLE = -20
GWL_STYLE = -16
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOPMOST = 0x00000008
WS_EX_APPWINDOW = 0x00040000

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
HWND_TOPMOST = -1

DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWCP_DONOTROUND = 1
DWMWCP_ROUND = 2
DWMWCP_ROUNDSMALL = 3

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002


class MARGINS(ctypes.Structure):
    _fields_ = [("cxLeftWidth", ctypes.c_int), ("cxRightWidth", ctypes.c_int),
                ("cyTopHeight", ctypes.c_int), ("cyBottomHeight", ctypes.c_int)]


def _libs():
    global _user32, _dwmapi, _gdi32, _kernel32
    if _user32 is None:
        _user32 = ctypes.WinDLL("user32", use_last_error=True)
        _dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
        _gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
        _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _user32.GetWindowLongW.restype = ctypes.c_long
        _user32.SetWindowLongW.restype = ctypes.c_long
        _user32.SetWindowLongPtrW.restype = ctypes.c_void_p
        _user32.GetAsyncKeyState.restype = ctypes.c_short
        _user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    return _user32, _dwmapi, _gdi32, _kernel32


# --------------------------------------------------------------------------
# process setup
# --------------------------------------------------------------------------
def init_process():
    """Per-monitor-DPI-v2 awareness *before* GLFW/GL is initialised."""
    user32, _dw, _g, _k = _libs()
    try:
        # SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4)
        fn = getattr(user32, "SetProcessDpiAwarenessContext", None)
        if fn is not None:
            fn.argtypes = [ctypes.c_void_p]
            fn.restype = ctypes.c_bool
            if fn(ctypes.c_void_p(-4)):
                return "per-monitor-v2"
    except Exception:
        pass
    try:
        shcore = ctypes.WinDLL("shcore", use_last_error=True)
        # PROCESS_PER_MONITOR_DPI_AWARE = 2
        if shcore.SetProcessDpiAwareness(2) == 0:
            return "per-monitor"
    except Exception:
        pass
    try:
        if user32.SetProcessDPIAware():
            return "system"
    except Exception:
        pass
    return "none"


def _hwnd(window):
    """Accept a GLFW window, a :class:`GLWindow` wrapper, or an int handle."""
    if isinstance(window, int):
        return window
    raw = getattr(window, "win", window)  # GLWindow wrapper -> raw GLFW handle
    import glfw
    try:
        return int(glfw.get_win32_window(raw))
    except Exception:
        return raw


# --------------------------------------------------------------------------
# overlay window
# --------------------------------------------------------------------------
def make_overlay(window):
    """Click-through, no activation, no taskbar entry, per-pixel alpha."""
    user32, dwmapi, _g, _k = _libs()
    hwnd = _hwnd(window)
    ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    ex |= WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
    ex &= ~WS_EX_APPWINDOW
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)
    extend_glass(hwnd)
    set_topmost(hwnd)
    try:
        prefs = ctypes.c_int(DWMWCP_DONOTROUND)
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE,
                                     ctypes.byref(prefs), ctypes.sizeof(prefs))
    except Exception:
        pass
    return hwnd


def extend_glass(hwnd):
    """Let DWM composite this window with per-pixel alpha (premultiplied)."""
    _user32, dwmapi, _g, _k = _libs()
    margins = MARGINS(-1, -1, -1, -1)
    try:
        return dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
    except Exception:
        return -1


def make_ui_window(window, rounded=True):
    """Frameless settings window: per-pixel alpha + (optional) rounded corners."""
    user32, dwmapi, _g, _k = _libs()
    hwnd = _hwnd(window)
    ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    # a normal taskbar window (NOT WS_EX_TOOLWINDOW): the user must be able to
    # click its taskbar button to bring it back after minimising it
    ex = (ex | WS_EX_APPWINDOW) & ~WS_EX_TOOLWINDOW & ~WS_EX_TOPMOST
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)
    extend_glass(hwnd)
    dark = ctypes.c_int(1)
    try:
        dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE,
                                     ctypes.byref(dark), ctypes.sizeof(dark))
    except Exception:
        pass
    if rounded:
        try:
            prefs = ctypes.c_int(DWMWCP_ROUND)
            dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE,
                                         ctypes.byref(prefs), ctypes.sizeof(prefs))
        except Exception:
            pass
    return hwnd


def set_click_through(window, enabled=True):
    user32, _dw, _g, _k = _libs()
    hwnd = _hwnd(window)
    ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    if enabled:
        ex |= WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
    else:
        ex &= ~WS_EX_TRANSPARENT
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)


def set_topmost(hwnd, topmost=True):
    user32, _dw, _g, _k = _libs()
    try:
        user32.SetWindowPos(hwnd, HWND_TOPMOST if topmost else 0, 0, 0, 0, 0,
                            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW)
    except Exception:
        pass


def raise_window(hwnd):
    """Reliably bring a window to the front WITHOUT leaving it pinned on top.

    A background process cannot just call SetForegroundWindow (Windows' foreground
    lock): the standard workaround is to flash the window to topmost and immediately
    back, plus attach to the foreground thread so the focus change is allowed.
    """
    user32, _dw, _g, _k = _libs()
    HWND_TOPMOST = ctypes.c_void_p(-1)
    HWND_NOTOPMOST = ctypes.c_void_p(-2)
    SWP = SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW
    try:
        user32.ShowWindow(hwnd, 9)                      # SW_RESTORE
        # flash topmost -> not topmost: this raises the window in the normal z-order
        user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP | SWP_NOACTIVATE)
        user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP | SWP_NOACTIVATE)
        fg = user32.GetForegroundWindow()
        if fg and fg != hwnd:
            pid = ctypes.c_ulong(0)
            tid_fg = user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
            tid_me = _k.GetCurrentThreadId()
            if tid_fg and tid_me and tid_fg != tid_me and user32.AttachThreadInput(
                    tid_me, tid_fg, True):
                try:
                    user32.SetForegroundWindow(hwnd)
                    user32.BringWindowToTop(hwnd)
                finally:
                    user32.AttachThreadInput(tid_me, tid_fg, False)
        user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def set_app_user_model_id(app_id="KL.Crosshair.GPU.1"):
    """Give the process its own taskbar identity so it does not inherit Python's icon."""
    try:
        shell32 = ctypes.WinDLL("shell32", use_last_error=True)
        shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(app_id))
        return True
    except Exception:
        log_exc("icon: SetCurrentProcessExplicitAppUserModelID")
        return False


def apply_window_icon(window, ico_path):
    """Set the small/large/class window icons from a multi-size .ico file.

    The taskbar takes the icon from the window (WM_SETICON) *and* from the window
    class, and it asks for the shell's own sizes -- so we load the exact pixel sizes
    instead of LR_DEFAULTSIZE and set all three places.
    """
    user32, _dw, _g, _k = _libs()
    hwnd = _hwnd(window)
    try:
        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x0010
        u = ctypes.WinDLL("user32", use_last_error=True)
        try:
            u.GetSystemMetricsForDpi.argtypes = [ctypes.c_int, ctypes.c_uint]
            u.GetSystemMetricsForDpi.restype = ctypes.c_int
        except Exception:
            pass
        try:
            dpi = u.GetDpiForWindow(ctypes.c_void_p(hwnd)) or 96
        except Exception:
            dpi = 96

        def metrics(index, fallback):
            try:
                v = u.GetSystemMetricsForDpi(index, dpi)
                if v:
                    return int(v)
            except Exception:
                pass
            return int(fallback)

        big = metrics(11, 32)       # SM_CXICON
        small = metrics(49, 16)     # SM_CXSMICON
        path = ctypes.c_wchar_p(ico_path)
        hicon_big = u.LoadImageW(None, path, IMAGE_ICON, big, big, LR_LOADFROMFILE)
        hicon_small = u.LoadImageW(None, path, IMAGE_ICON, small, small, LR_LOADFROMFILE)
        if not hicon_big:
            hicon_big = u.LoadImageW(None, path, IMAGE_ICON, 0, 0,
                                     LR_LOADFROMFILE | 0x0040)
        if not hicon_small:
            hicon_small = hicon_big
        WM_SETICON = 0x0080
        if hicon_small:
            u.SendMessageW(ctypes.c_void_p(hwnd), WM_SETICON, 0, hicon_small)
        if hicon_big:
            u.SendMessageW(ctypes.c_void_p(hwnd), WM_SETICON, 1, hicon_big)
        # the window class icon is what the shell uses for new/derived windows
        try:
            setc = (u.SetClassLongPtrW if hasattr(u, "SetClassLongPtrW")
                    else u.SetClassLongW)
            setc.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
            setc.restype = ctypes.c_void_p
            if hicon_big:
                setc(ctypes.c_void_p(hwnd), -14, ctypes.c_void_p(hicon_big))   # GCLP_HICON
            if hicon_small:
                setc(ctypes.c_void_p(hwnd), -34, ctypes.c_void_p(hicon_small))  # GCLP_HICONSM
        except Exception:
            pass
        # ask the shell to refresh the taskbar button
        try:
            SWP_NOMOVE, SWP_NOSIZE, SWP_NOZORDER, SWP_FRAMECHANGED = 0x2, 0x1, 0x4, 0x20
            u.SetWindowPos(ctypes.c_void_p(hwnd), None, 0, 0, 0, 0,
                           SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED)
        except Exception:
            pass
        log("icon: window icon set (%dx%d / %dx%d icons)", big, big, small, small)
        return bool(hicon_big or hicon_small)
    except Exception:
        log_exc("icon: apply_window_icon")
    return False


def set_process_gpu_preference_high():
    """Best effort: high-performance GPU preference is per-app in the driver panel;
    returning False tells the UI to show a hint instead of silently running on iGPU."""
    return False


# --------------------------------------------------------------------------
# keyboard polling (global hotkeys without a message loop)
# --------------------------------------------------------------------------
VK_NAMES = {
    "ESC": 0x1B, "TAB": 0x09, "SPACE": 0x20, "ENTER": 0x0D, "BACKSPACE": 0x08,
    "INSERT": 0x2D, "DELETE": 0x2E, "HOME": 0x24, "END": 0x23,
    "PAGEUP": 0x21, "PAGEDOWN": 0x22,
    "LEFT": 0x25, "UP": 0x26, "RIGHT": 0x27, "DOWN": 0x28,
    "F1": 0x70, "F2": 0x71, "F3": 0x72, "F4": 0x73, "F5": 0x74, "F6": 0x75,
    "F7": 0x76, "F8": 0x77, "F9": 0x78, "F10": 0x79, "F11": 0x7A, "F12": 0x7B,
}
_VK_MODS = {"CTRL": 0x11, "SHIFT": 0x10, "ALT": 0x12, "WIN": 0x5B}

for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    VK_NAMES[_c] = ord(_c)
for _d in "0123456789":
    VK_NAMES[_d] = ord(_d)


_VK_TO_NAME = {}


def _vk_name(vk):
    """VK code -> key name used by the hotkey chords (built from VK_NAMES)."""
    if not _VK_TO_NAME:
        for nm, code in VK_NAMES.items():
            _VK_TO_NAME[int(code)] = nm
        for nm, code in _VK_MODS.items():
            _VK_TO_NAME[int(code)] = nm
    return _VK_TO_NAME.get(int(vk))


def poll_keys():
    """Return the set of currently pressed key names (polled, no message loop)."""
    user32, _dw, _g, _k = _libs()
    down = set()
    try:
        gas = user32.GetAsyncKeyState
        for name, vk in VK_NAMES.items():
            if gas(vk) & 0x8000:
                down.add(name)
        for name, vk in _VK_MODS.items():
            if gas(vk) & 0x8000:
                down.add(name)
    except Exception:
        pass
    return down




# ---------------------------------------------------------------------------
# global hotkeys: Raw Input (event driven, non intrusive)
# ---------------------------------------------------------------------------
_RID_INPUT = 0x10000003
_RIM_TYPEKEYBOARD = 1
_RIDEV_INPUTSINK = 0x00000100
_WM_INPUT = 0x00FF
_WM_KEYDOWN = 0x0100
_WM_KEYUP = 0x0101
_WM_SYSKEYDOWN = 0x0104
_WM_SYSKEYUP = 0x0105
_GWLP_WNDPROC = -4


class _RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", ctypes.c_ushort), ("usUsage", ctypes.c_ushort),
                ("dwFlags", ctypes.c_uint), ("hwndTarget", ctypes.c_void_p)]


class _RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", ctypes.c_uint), ("dwSize", ctypes.c_uint),
                ("hDevice", ctypes.c_void_p), ("wParam", ctypes.c_void_p)]


class _RAWKEYBOARD(ctypes.Structure):
    _fields_ = [("MakeCode", ctypes.c_ushort), ("Flags", ctypes.c_ushort),
                ("Reserved", ctypes.c_ushort), ("VKey", ctypes.c_ushort),
                ("Message", ctypes.c_uint), ("ExtraInformation", ctypes.c_ulong)]


class _RAWINPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("keyboard", _RAWKEYBOARD)]
    _anonymous_ = ("u",)
    _fields_ = [("header", _RAWINPUTHEADER), ("u", _U)]


_HOTKEY = {"hwnd": None, "proc": None, "old": None, "down": set(),
           "events": [], "ok": False, "warned": False}

_WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_uint,
                              ctypes.c_size_t, ctypes.c_ssize_t)


def _declared_user32():
    """Set the ctypes signatures once (missing argtypes caused pointer overflow)."""
    user32, _dw, _g, _k = _libs()
    if getattr(_declared_user32, "done", False):
        return user32
    try:
        user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                             ctypes.c_void_p]
        user32.SetWindowLongPtrW.restype = ctypes.c_void_p
        user32.CallWindowProcW.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                           ctypes.c_uint, ctypes.c_size_t,
                                           ctypes.c_ssize_t]
        user32.CallWindowProcW.restype = ctypes.c_ssize_t
        user32.DefWindowProcW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                          ctypes.c_size_t, ctypes.c_ssize_t]
        user32.DefWindowProcW.restype = ctypes.c_ssize_t
        user32.GetRawInputData.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                           ctypes.c_void_p,
                                           ctypes.POINTER(ctypes.c_uint),
                                           ctypes.c_uint]
        user32.GetRawInputData.restype = ctypes.c_uint
        user32.RegisterRawInputDevices.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                                   ctypes.c_uint]
        user32.RegisterRawInputDevices.restype = ctypes.c_int
    except Exception:
        pass
    _declared_user32.done = True
    return user32


def _wnd_proc(hwnd, msg, wparam, lparam):
    user32 = _declared_user32()
    try:
        if msg == _WM_INPUT and _HOTKEY["ok"]:
            size = ctypes.c_uint(0)
            user32.GetRawInputData(ctypes.c_void_p(lparam), _RID_INPUT, None,
                                   ctypes.byref(size), ctypes.sizeof(_RAWINPUTHEADER))
            if size.value >= ctypes.sizeof(_RAWINPUT):
                buf = ctypes.create_string_buffer(size.value)
                got = user32.GetRawInputData(ctypes.c_void_p(lparam), _RID_INPUT, buf,
                                             ctypes.byref(size),
                                             ctypes.sizeof(_RAWINPUTHEADER))
                if got:
                    raw = ctypes.cast(buf, ctypes.POINTER(_RAWINPUT)).contents
                    if raw.header.dwType == _RIM_TYPEKEYBOARD:
                        vk = int(raw.keyboard.VKey)
                        msg_id = int(raw.keyboard.Message)
                        name = _vk_name(vk)
                        if msg_id in (_WM_KEYDOWN, _WM_SYSKEYDOWN):
                            if name:
                                _HOTKEY["down"].add(name)
                                _HOTKEY["events"].append((name, True))
                        elif msg_id in (_WM_KEYUP, _WM_SYSKEYUP):
                            if name:
                                _HOTKEY["down"].discard(name)
                                _HOTKEY["events"].append((name, False))
    except Exception:
        pass
    old = _HOTKEY.get("old")
    try:
        if old:
            return int(user32.CallWindowProcW(old, ctypes.c_void_p(hwnd), ctypes.c_uint(msg),
                                              ctypes.c_size_t(wparam),
                                              ctypes.c_ssize_t(lparam)))
        return int(user32.DefWindowProcW(ctypes.c_void_p(hwnd), ctypes.c_uint(msg),
                                         ctypes.c_size_t(wparam),
                                         ctypes.c_ssize_t(lparam)))
    except Exception:
        return 0


def install_hotkeys(hwnd):
    """Start listening for global key events (no key is consumed)."""
    if _HOTKEY["ok"]:
        return True
    user32 = _declared_user32()
    try:
        dev = _RAWINPUTDEVICE(0x01, 0x06, _RIDEV_INPUTSINK, ctypes.c_void_p(hwnd))
        if not user32.RegisterRawInputDevices(ctypes.byref(dev), 1,
                                              ctypes.sizeof(_RAWINPUTDEVICE)):
            log("hotkeys: RegisterRawInputDevices failed")
            return False
        _HOTKEY["proc"] = _WNDPROC(_wnd_proc)
        old = user32.SetWindowLongPtrW(ctypes.c_void_p(hwnd), _GWLP_WNDPROC,
                                       ctypes.cast(_HOTKEY["proc"], ctypes.c_void_p))
        if not old:
            log("hotkeys: could not subclass the window procedure")
            return False
        _HOTKEY["old"] = ctypes.c_void_p(int(old))
        _HOTKEY["hwnd"] = hwnd
        _HOTKEY["ok"] = True
        log("hotkeys: raw-input listener installed (event driven)")
        return True
    except Exception:
        log_exc("hotkeys: install")
        return False


def poll_key_events():
    """Drain (key name, is_down) events collected since the last call."""
    events = _HOTKEY["events"]
    if not events:
        return []
    _HOTKEY["events"] = []
    return events


def keys_down():
    return set(_HOTKEY["down"])


def hotkeys_event_driven():
    return bool(_HOTKEY["ok"])


def mouse_left_down():
    """True while the physical left mouse button is held (safety net for dragging)."""
    user32, _dw, _g, _k = _libs()
    try:
        return bool(user32.GetAsyncKeyState(0x01) & 0x8000)
    except Exception:
        return False


def key_layout_ok():
    return True


# --------------------------------------------------------------------------
# clipboard
# --------------------------------------------------------------------------
def clipboard_set(text):
    user32, _dw, _g, kernel32 = _libs()
    try:
        CF_UNICODETEXT_ = CF_UNICODETEXT
        data = ctypes.create_unicode_buffer(text)
        size = ctypes.sizeof(data)
        h = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
        if not h:
            return False
        ptr = kernel32.GlobalLock(h)
        if not ptr:
            kernel32.GlobalFree(h)
            return False
        ctypes.memmove(ptr, data, size)
        kernel32.GlobalUnlock(h)
        if not user32.OpenClipboard(None):
            kernel32.GlobalFree(h)
            return False
        try:
            user32.EmptyClipboard()
            user32.SetClipboardData(CF_UNICODETEXT_, h)
        finally:
            user32.CloseClipboard()
        return True
    except Exception:
        return False


def clipboard_get():
    user32, _dw, _g, kernel32 = _libs()
    try:
        if not user32.OpenClipboard(None):
            return ""
        try:
            handle = user32.GetClipboardData(CF_UNICODETEXT)
            if not handle:
                return ""
            ptr = kernel32.GlobalLock(handle)
            if not ptr:
                return ""
            try:
                return ctypes.wstring_at(ptr)
            finally:
                kernel32.GlobalUnlock(handle)
        finally:
            user32.CloseClipboard()
    except Exception:
        return ""


# --------------------------------------------------------------------------
# misc
# --------------------------------------------------------------------------
def keep_topmost(hwnd):
    set_topmost(hwnd, True)


def flash_window(window):
    """No-op on this backend (kept for API parity)."""


def key_down(name):
    user32, _dw, _g, _k = _libs()
    vk = VK_NAMES.get(str(name).upper())
    if not vk:
        return False
    try:
        user32.keybd_event(vk, 0, 0, 0)
        return True
    except Exception:
        return False


def key_up(name):
    user32, _dw, _g, _k = _libs()
    vk = VK_NAMES.get(str(name).upper())
    if not vk:
        return False
    try:
        user32.keybd_event(vk, 0, 0x0002, 0)
        return True
    except Exception:
        return False


def send_key(name, hold_ms=40):
    """Synthesise a key press (used by the automated self test)."""
    user32, _dw, _g, _k = _libs()
    vk = VK_NAMES.get(str(name).upper())
    if not vk:
        return False
    KEYEVENTF_KEYUP = 0x0002
    try:
        user32.keybd_event(vk, 0, 0, 0)
        time.sleep(hold_ms / 1000.0)
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        return True
    except Exception:
        return False


def beep():
    try:
        user32, _dw, _g, _k = _libs()
        user32.MessageBeep(0)
    except Exception:
        pass
