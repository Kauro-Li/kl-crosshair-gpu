"""Fallback backend for platforms without native tweaks (keeps the app usable)."""
from __future__ import annotations

import os

IS_WINDOWS = False

_state = {"keys": set()}


def init_process():
    return "none"


def _hwnd(window):
    return window


def make_overlay(window):
    return _hwnd(window)


def make_ui_window(window, rounded=True):
    return _hwnd(window)


def extend_glass(hwnd):
    return -1


def set_click_through(window, enabled=True):
    return None


def set_topmost(hwnd, topmost=True):
    return None


def keep_topmost(hwnd):
    return None


def apply_window_icon(window, ico_path):
    return False


def poll_keys():
    return set()


def key_layout_ok():
    return True


def clipboard_set(text):
    try:
        import subprocess
        for cmd in (["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"],
                    ["wl-copy"]):
            try:
                proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
                proc.communicate(text.encode("utf-8"), timeout=2)
                if proc.returncode == 0:
                    return True
            except (OSError, ValueError):
                continue
    except Exception:
        pass
    return False


def clipboard_get():
    try:
        import subprocess
        for cmd in (["xclip", "-selection", "clipboard", "-o"], ["xsel", "--clipboard", "--output"],
                    ["wl-paste", "-n"]):
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
                out, _ = proc.communicate(timeout=2)
                if proc.returncode == 0:
                    return out.decode("utf-8", "replace")
            except (OSError, ValueError):
                continue
    except Exception:
        pass
    return ""


def beep():
    try:
        import sys
        sys.stdout.write("\a")
        sys.stdout.flush()
    except Exception:
        pass


def flash_window(window):
    return None


def set_process_gpu_preference_high():
    return False
