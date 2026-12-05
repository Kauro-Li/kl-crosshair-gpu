"""GLFW input state for the settings window (immediate-mode friendly).

Callbacks only *queue* events; :meth:`Input.new_frame` publishes them for the
frame that is about to be built, so widgets always see a consistent snapshot.
"""
from __future__ import annotations

import os
import time

_DEBUG = os.environ.get("KL_DEBUG_INPUT") == "1"

LEFT = 0
RIGHT = 1
MIDDLE = 2


class Input(object):
    def __init__(self, window):
        self.window = window
        self.lib = window.lib
        raw = getattr(window, "win", window)
        self.raw = raw
        self.mx = 0.0
        self.my = 0.0
        self.mouse = [False, False, False]
        self.pressed = [False, False, False]
        self.released = [False, False, False]
        self.scroll = 0.0
        self.chars = []
        self.keys_down = set()
        self.keys_pressed = set()
        self.keys_released = set()
        self.focused = True
        self.quit_requested = False
        self._pending = {
            "mx": 0.0, "my": 0.0, "mouse": [False, False, False],
            "pressed": [False, False, False], "released": [False, False, False],
            "scroll": 0.0, "chars": [], "keys_pressed": set(), "keys_released": set(),
            "keys_down": set(), "moved": False,
        }
        self._last_click_time = 0.0
        self._last_click_pos = (0.0, 0.0)
        self.double_click = False
        self._bind()

    # ------------------------------------------------------------------
    def _bind(self):
        lib = self.lib
        try:
            lib.set_cursor_pos_callback(self.raw, self._on_cursor)
            lib.set_mouse_button_callback(self.raw, self._on_button)
            lib.set_scroll_callback(self.raw, self._on_scroll)
            lib.set_key_callback(self.raw, self._on_key)
            lib.set_char_callback(self.raw, self._on_char)
            lib.set_focus_callback(self.raw, self._on_focus)
        except Exception:
            pass

    def _on_cursor(self, _win, x, y):
        if (float(x), float(y)) != (self._pending["mx"], self._pending["my"]):
            self._pending["moved"] = True
        self._pending["mx"] = float(x)
        self._pending["my"] = float(y)
        if _DEBUG:
            from ..log import log
            log("input: cursor %.0f,%.0f" % (float(x), float(y)))

    def _on_button(self, _win, button, action, _mods):
        if button > 2:
            return
        if _DEBUG:
            from ..log import log
            log("input: button=%s action=%s at %.0f,%.0f" % (button, action,
                self._pending["mx"], self._pending["my"]))
        down = action == 1  # GLFW_PRESS
        self._pending["mouse"][button] = down
        if down:
            self._pending["pressed"][button] = True
            now = time.perf_counter()
            pos = self._pending["mx"], self._pending["my"]
            dist = abs(pos[0] - self._last_click_pos[0]) + abs(pos[1] - self._last_click_pos[1])
            if button == LEFT and now - self._last_click_time < 0.32 and dist < 6:
                self.double_click = True
            self._last_click_time = now
            self._last_click_pos = pos
        else:
            self._pending["released"][button] = True

    def _on_scroll(self, _win, dx, dy):
        self._pending["scroll"] += float(dy)

    def _on_key(self, _win, key, scancode, action, mods):
        name = self._key_name(key)
        if action == 1:
            self._pending["keys_pressed"].add(name)
            self._pending["keys_down"].add(name)
        elif action == 0:
            self._pending["keys_released"].add(name)
            self._pending["keys_down"].discard(name)

    def _on_char(self, _win, codepoint):
        try:
            ch = chr(codepoint)
        except (ValueError, OverflowError):
            return
        if ch >= " ":
            self._pending["chars"].append(ch)

    def _on_focus(self, _win, focused):
        self.focused = bool(focused)
        if not focused:
            self._pending["mouse"] = [False, False, False]

    def _key_name(self, key):
        lib = self.lib
        special = {
            getattr(lib, "KEY_ESCAPE", 256): "ESC",
            getattr(lib, "KEY_ENTER", 257): "ENTER",
            getattr(lib, "KEY_TAB", 258): "TAB",
            getattr(lib, "KEY_BACKSPACE", 259): "BACKSPACE",
            getattr(lib, "KEY_DELETE", 261): "DELETE",
            getattr(lib, "KEY_RIGHT", 262): "RIGHT",
            getattr(lib, "KEY_LEFT", 263): "LEFT",
            getattr(lib, "KEY_DOWN", 264): "DOWN",
            getattr(lib, "KEY_UP", 265): "UP",
            getattr(lib, "KEY_PAGE_UP", 266): "PAGEUP",
            getattr(lib, "KEY_PAGE_DOWN", 267): "PAGEDOWN",
            getattr(lib, "KEY_HOME", 268): "HOME",
            getattr(lib, "KEY_END", 269): "END",
            getattr(lib, "KEY_LEFT_CONTROL", 341): "CTRL",
            getattr(lib, "KEY_RIGHT_CONTROL", 345): "CTRL",
            getattr(lib, "KEY_LEFT_SHIFT", 340): "SHIFT",
            getattr(lib, "KEY_RIGHT_SHIFT", 344): "SHIFT",
            getattr(lib, "KEY_LEFT_ALT", 342): "ALT",
            getattr(lib, "KEY_RIGHT_ALT", 346): "ALT",
            getattr(lib, "KEY_LEFT_SUPER", 343): "WIN",
            getattr(lib, "KEY_RIGHT_SUPER", 347): "WIN",
            getattr(lib, "KEY_SPACE", 32): "SPACE",
            getattr(lib, "KEY_MINUS", 45): "-",
            getattr(lib, "KEY_EQUAL", 61): "=",
            getattr(lib, "KEY_LEFT_BRACKET", 91): "[",
            getattr(lib, "KEY_RIGHT_BRACKET", 93): "]",
            getattr(lib, "KEY_SEMICOLON", 59): ";",
            getattr(lib, "KEY_APOSTROPHE", 39): "'",
            getattr(lib, "KEY_COMMA", 44): ",",
            getattr(lib, "KEY_PERIOD", 46): ".",
            getattr(lib, "KEY_SLASH", 47): "/",
            getattr(lib, "KEY_BACKSLASH", 92): "\\",
            getattr(lib, "KEY_GRAVE_ACCENT", 96): "`",
        }
        if key in special:
            return special[key]
        if 65 <= key <= 90:
            return chr(key)
        if 48 <= key <= 57:
            return chr(key)
        if getattr(lib, "KEY_F1", 290) <= key <= getattr(lib, "KEY_F25", 314):
            return "F%d" % (key - getattr(lib, "KEY_F1", 290) + 1)
        return "KEY%d" % key

    # ------------------------------------------------------------------
    def new_frame(self):
        self.mx = self._pending["mx"]
        self.my = self._pending["my"]
        self.mouse = list(self._pending["mouse"])
        self.pressed = list(self._pending["pressed"])
        self.released = list(self._pending["released"])
        self.scroll = self._pending["scroll"]
        self.moved = bool(self._pending.get("moved"))
        self.chars = list(self._pending["chars"])
        self.keys_down = set(self._pending["keys_down"])
        self.keys_pressed = set(self._pending["keys_pressed"])
        self.keys_released = set(self._pending["keys_released"])
        self._pending["pressed"] = [False, False, False]
        self._pending["released"] = [False, False, False]
        self._pending["scroll"] = 0.0
        self._pending["moved"] = False
        self._pending["chars"] = []
        self._pending["keys_pressed"] = set()
        self._pending["keys_released"] = set()

    def hover(self, x, y, w, h):
        return x <= self.mx <= x + w and y <= self.my <= y + h

    def has_pending(self):
        """True when the GLFW callbacks queued input that no frame consumed yet."""
        pend = self._pending
        try:
            return bool(pend.get("moved") or pend.get("scroll") or pend.get("chars")
                        or any(pend.get("pressed") or [False])
                        or any(pend.get("released") or [False])
                        or pend.get("keys_pressed") or pend.get("keys_released"))
        except Exception:
            return True

    def any_activity(self):
        return (self.scroll != 0.0 or bool(self.chars) or bool(self.keys_pressed)
                or any(self.pressed) or any(self.released)
                or bool(getattr(self, "moved", False)))
