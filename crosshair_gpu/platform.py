"""Platform backend selection.

The rest of the app talks to a single namespace of functions:

    init_process()
    make_overlay(glfw_window) / make_ui_window(glfw_window)
    set_click_through(glfw_window, on) / set_topmost(hwnd)
    poll_keys() -> set[str]
    clipboard_set(text) / clipboard_get()
    apply_window_icon(glfw_window, ico_path)
    extend_glass(hwnd) / keep_topmost(hwnd)

Windows -> :mod:`crosshair_gpu.platform_win`
Linux   -> :mod:`crosshair_gpu.platform_linux` (X11 tweaks; falls back gracefully)
"""
from __future__ import annotations

import sys

from .log import log, log_exc

IS_WINDOWS = sys.platform.startswith("win")
IS_LINUX = sys.platform.startswith("linux")
IS_MAC = sys.platform == "darwin"

_backend = None


def backend():
    global _backend
    if _backend is not None:
        return _backend
    if IS_WINDOWS:
        from . import platform_win as mod
    elif IS_LINUX:
        try:
            from . import platform_linux as mod
        except Exception as exc:  # pragma: no cover - defensive
            log("platform: linux backend unavailable (%s), using fallback", exc)
            from . import platform_stub as mod
    else:
        from . import platform_stub as mod
    _backend = mod
    return mod


def __getattr__(name):
    return getattr(backend(), name)


# ---------------------------------------------------------------------------
# global hotkeys: event driven where the platform supports it
# ---------------------------------------------------------------------------
def install_hotkeys(hwnd):
    fn = getattr(backend(), "install_hotkeys", None)
    try:
        return bool(fn(hwnd)) if fn else False
    except Exception:
        log_exc("platform: install_hotkeys")
        return False


def poll_key_events():
    fn = getattr(backend(), "poll_key_events", None)
    try:
        return fn() if fn else []
    except Exception:
        return []


def keys_down():
    fn = getattr(backend(), "keys_down", None)
    try:
        return set(fn()) if fn else set()
    except Exception:
        return set()


def hotkeys_event_driven():
    fn = getattr(backend(), "hotkeys_event_driven", None)
    try:
        return bool(fn()) if fn else False
    except Exception:
        return False


def set_app_user_model_id():
    fn = getattr(backend(), "set_app_user_model_id", None)
    try:
        return bool(fn()) if fn else False
    except Exception:
        return False
