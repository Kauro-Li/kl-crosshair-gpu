"""Immediate-mode widget toolkit on top of :class:`Painter`.

Widgets are plain functions of (state, rect, input) -> (new state, draw calls).
Interaction state (hover animation, drag, focus, scroll) lives in a per-id dict,
so the UI can be rebuilt from scratch every frame.
"""
from __future__ import annotations

import colorsys
import math
import time

from . import icons, strings


# --------------------------------------------------------------------------
# colour helpers
# --------------------------------------------------------------------------
def hex_to_rgb(value, fallback=(1.0, 1.0, 1.0)):
    if not isinstance(value, str):
        return fallback
    v = value.strip().lstrip("#")
    if len(v) < 6:
        return fallback
    try:
        return (int(v[0:2], 16) / 255.0, int(v[2:4], 16) / 255.0, int(v[4:6], 16) / 255.0)
    except ValueError:
        return fallback


def rgb_to_hex(rgb):
    return "#%02X%02X%02X" % (int(round(rgb[0] * 255)), int(round(rgb[1] * 255)),
                              int(round(rgb[2] * 255)))


def mix(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(c1[i] + (c2[i] - c1[i]) * t for i in range(len(c1)))


def alpha(c, a):
    return (c[0], c[1], c[2], a)


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def fmt_value(value, decimals=0, suffix="", unit=""):
    if decimals <= 0:
        text = "%d" % int(round(value))
    else:
        text = ("%." + str(decimals) + "f") % value
    return text + (unit or "") + suffix


# --------------------------------------------------------------------------
class UI(object):
    def __init__(self, painter, inp, theme, lang="zh"):
        self.p = painter
        self.inp = inp
        self.th = theme
        self.lang = lang
        self.scale = getattr(painter, "scale", 1.0)
        self.time = 0.0
        self.dt = 1.0 / 60.0
        self.state = {}
        self.hot = None
        self.click_taken = False
        self.popup_open = False
        self.popup_consumed = False
        self.deferred = []
        self.toasts = []
        self.focus_id = None
        self.edit = None
        self.capture_id = None
        self.last_active = time.perf_counter()
        self.modal_text = None

    # -- lifecycle -----------------------------------------------------
    def begin(self, dt):
        try:
            self._anim_touched = set()
        except Exception:
            pass
        self.dt = max(1e-4, min(0.1, dt))
        self.time += self.dt
        self.hot = None
        self.click_taken = False
        self.popup_open = False
        self.popup_consumed = False
        self.deferred = []
        if self.inp.any_activity():
            self.last_active = time.perf_counter()

    def end(self):
        # popups and overlays draw on top of the page
        for fn in list(self.deferred):
            try:
                fn()
            except Exception:
                from ..log import log_exc
                log_exc("ui: deferred draw")
        self.deferred = []
        self._draw_toasts()
        if "ESC" in self.inp.keys_pressed:
            self.capture_id = None
            self.focus_id = None

    # -- helpers -------------------------------------------------------
    def t(self, key):
        return strings.t(key, self.lang)

    def st(self, wid):
        state = self.state.get(wid)
        if state is None:
            state = {}
            self.state[wid] = state
        return state

    def anim(self, wid, target, speed=16.0):
        state = self.st(wid)
        current = state.get("v", float(target))
        if abs(current - target) < 0.002:
            current = float(target)
        else:
            current += (target - current) * clamp(self.dt * speed, 0.0, 1.0)
            # diagnostics: count how often each widget is still animating
            try:
                self._anim_hits[wid] = self._anim_hits.get(wid, 0) + 1
                self._anim_last[wid] = (round(current, 4), round(float(target), 4),
                                        round(self.dt, 5))
            except Exception:
                pass
        state["v"] = current
        try:
            self._anim_targets[wid] = float(target)
            self._anim_touched.add(wid)
        except Exception:
            pass
        return current

    def anim_busy(self):
        """True while an animation drawn in this frame has not settled yet."""
        for wid in list(self._anim_touched):
            cur = self._anim.get(wid)
            target = self._anim_targets.get(wid)
            if target is None:
                continue
            try:
                if abs(float(cur) - float(target)) > 1e-3:
                    return True
            except (TypeError, ValueError):
                continue
        return False

    def text(self, text, x, y, size, color, weight="regular", align="left",
             max_width=None, shadow=None):
        return self.p.text(text, x, y, size, color, weight, align, max_width, shadow)

    def text_center(self, text, cx, cy, size, color, weight="regular"):
        lh = self.p.line_height(size, weight)
        return self.p.text(text, cx, cy - lh * 0.5, size, color, weight, align="center")

    def icon(self, name, x, y, size, color, thickness=1.6):
        icons.draw(self.p, name, x, y, size, color, thickness)

    def text_block(self, text, x, y, w, size, color, weight="regular", line_gap=1.35):
        return self.p.text_block(text, x, y, w, size, color, weight, line_gap)

    def line_height(self, size, weight="regular", factor=1.0):
        return self.p.line_height(size, weight, factor)

    def measure(self, text, size, weight="regular"):
        return self.p.measure(text, size, weight)

    def _in(self, x, y, w, h):
        mx = self.inp.mx / self.scale
        my = self.inp.my / self.scale
        return x <= mx <= x + w and y <= my <= y + h

    def pressed_now(self, x, y, w, h):
        """Input helper for retained blocks: was the left button pressed here?"""
        if self.popup_open:
            return False
        return bool(self.inp.pressed[0] and self._in(x, y, w, h)
                    and not self.click_taken and self._claim())

    def _claim(self):
        self.click_taken = True
        return True

    def _hit(self, wid, x, y, w, h, force=False):
        """-> (hover, active, clicked, pressed_now)"""
        state = self.st(wid)
        blocked = self.popup_open and not force
        hover = self._in(x, y, w, h) and not blocked
        if hover:
            self.hot = wid
        pressed = self.inp.pressed[0] and hover and not self.click_taken
        clicked = False
        if pressed:
            state["drag"] = True
            self.click_taken = True
            state["press_xy"] = (self.inp.mx, self.inp.my)
            self.focus_id = None
        active = bool(state.get("drag")) and self.inp.mouse[0]
        if state.get("drag") and not self.inp.mouse[0]:
            state["drag"] = False
            if hover:
                clicked = True
        return hover, active, clicked, pressed

    # ==================================================================
    # surfaces
    # ==================================================================
    def window_surface(self, x, y, w, h):
        th = self.th
        self.p.shadow(x, y, w, h, th.r_window, alpha((0, 0, 0), 0.62), softness=38, spread=8)
        self.p.rect(x, y, w, h, th.r_window, fill=alpha(th.window[:3], 0.985),
                    fill2=alpha(th.window_2[:3], 0.985), border=th.hair_strong, border_w=1)
        # subtle top highlight
        self.p.rect(x + 1, y + 1, w - 2, 1, 0, fill=alpha((1, 1, 1), 0.06))

    def card(self, x, y, w, h, title=None, pad=16.0, accent=None):
        th = self.th
        self.p.rect(x, y, w, h, th.r_card, fill=th.card, border=th.hair, border_w=1)
        iy = y + pad
        if title:
            if accent:
                self.p.rect(x + pad, iy + 3, 3, 14, 1.5, fill=accent)
                self.text(title, x + pad + 12, iy, th.fs_h2, th.text, "bold")
            else:
                self.text(title, x + pad, iy, th.fs_h2, th.text, "bold")
            iy += 30
        return x + pad, iy, w - pad * 2

    def section_label(self, text, x, y, color=None):
        th = self.th
        self.text(text, x, y, th.fs_small, color or th.text_faint)
        return y + 22

    def divider(self, x, y, w, alpha_=0.07):
        self.p.rect(x, y, w, 1, 0, fill=alpha((1, 1, 1), alpha_))

    # ==================================================================
    # controls
    # ==================================================================
    def toggle(self, wid, x, y, value, label=None, label_size=None, disabled=False):
        th = self.th
        w, h = 46.0, 26.0
        hover, _active, clicked, _p = self._hit(wid, x, y, w, h)
        knob = self.anim(wid + ":k", 1.0 if value else 0.0, 20.0)
        hover_a = self.anim(wid + ":h", 1.0 if (hover and not disabled) else 0.0, 14.0)
        track_off = alpha((1, 1, 1), 0.10 + 0.03 * hover_a)
        track_on = mix(alpha(th.accent_rgb, 0.95), th.accent_hover, hover_a * 0.4)
        self.p.rect(x, y, w, h, h * 0.5, fill=mix(track_off, track_on, knob))
        kx = x + h * 0.5 + knob * (w - h)
        self.p.circle(kx, y + h * 0.5, h * 0.5 - 3.2, fill=alpha((1, 1, 1), 0.96),
                      border=alpha((0, 0, 0), 0.25), border_w=1)
        if label:
            size = label_size or th.fs_body
            lh = self.p.line_height(size)
            self.text(label, x + w + 11, y + (h - lh) * 0.5, size,
                      th.text_dim if disabled else th.text)
        if clicked and not disabled:
            value = not value
        return value

    def _retained(self, wid, signature):
        """Cache the drawing of one widget (retained mode, replay = memcpy)."""
        return self.p.cached_block("w:" + str(wid), signature)

    def slider(self, wid, x, y, w, value, lo, hi, step=1.0, decimals=0, suffix="",
               height=26.0, unit="", color=None, disabled=False):
        th = self.th
        # ---------------------------------------------------------------- value box
        # The number on the right is an inline editor: click it and type a value.
        # (Drag the track to adjust; the mouse wheel deliberately does nothing.)
        vw, vx = 82.0, x + w + 8
        vhover, _va, vclick, _vp = self._hit(wid + ":v", vx, y - 3, vw, height)
        edit = getattr(self, "edit", None)
        if edit and edit.get("wid") == wid:
            vhover2 = self._in(vx, y - 3, vw, height)
            # typed characters are consumed here (self-contained inline editor)
            for ch in self.inp.chars:
                if (ch.isdigit() or ch in "-.") and len(edit["text"]) < 9:
                    edit["text"] += ch
            if "BACKSPACE" in self.inp.keys_pressed:
                edit["text"] = edit["text"][:-1]
            cancel = "ESC" in self.inp.keys_pressed
            commit = ("ENTER" in self.inp.keys_pressed
                      or (self.inp.pressed[0] and not vhover2))
            # draw the field
            self.p.rect(vx, y - 3, vw, height, 8.0,
                        fill=alpha((0, 0, 0), 0.35),
                        border=alpha(th.accent_rgb, 0.95), border_w=1.5)
            shown = edit["text"] or "-"
            lh = self.p.line_height(th.fs_value)
            tw = self.p.measure(shown, th.fs_value)
            tx = vx + (vw - tw) * 0.5
            self.text(shown, tx, y + (height - lh) * 0.5, th.fs_value, th.text,
                      "bold")
            if int(self.time * 2) % 2 == 0:
                self.p.rect(tx + tw + 2, y + height * 0.5 - lh * 0.42, 1.5,
                            lh * 0.84, 0, fill=alpha(th.accent_rgb, 0.95))
            if cancel:
                self.edit = None
                return value
            if commit:
                self.edit = None
                try:
                    raw = (float(edit["text"]) if edit["text"] not in ("", "-", ".", "-.")
                           else float(value))
                except ValueError:
                    raw = float(value)
                if step:
                    raw = round(raw / step) * step
                return clamp(raw, lo, hi)
            return value
        if vclick and not disabled:
            self.edit = {"wid": wid,
                         "text": ("%d" % int(round(float(value)))) if not decimals
                                 else ("%.*f" % (int(decimals), float(value)))}
            return value

        hover, active, _clicked, _p = self._hit(wid, x, y, w, height)
        bar_y = y + height * 0.5 - 3.0
        accent = color or th.accent_v
        if active and self.inp.mouse[0]:
            mx = self.inp.mx / self.scale
            t_ = clamp((mx - x) / max(w, 1), 0.0, 1.0)
            raw = lo + t_ * (hi - lo)
            if step:
                raw = round(raw / step) * step
            value = clamp(raw, lo, hi)
        t = 0.0 if hi == lo else clamp((value - lo) / (hi - lo), 0.0, 1.0)
        hover_a = self.anim(wid + ":h", 1.0 if hover or active else 0.0, 14.0)
        vh_a = self.anim(wid + ":vh", 1.0 if vhover else 0.0, 16.0)
        text = fmt_value(value, decimals, suffix, unit)
        sig = ("slider", round(float(t), 5), round(hover_a, 2), round(vh_a, 2),
               bool(hover or active), bool(vhover), round(w, 1), round(height, 1),
               text, tuple(round(c, 3) for c in accent))
        with self._retained(wid, sig):
            self.p.rect(x, bar_y, w, 6, 3, fill=alpha((1, 1, 1), 0.09))
            if t > 0.001:
                self.p.rect(x, bar_y, max(6.0, w * t), 6, 3, fill=accent)
            knob_r = 7.0 + 1.6 * hover_a
            kx = x + w * t
            self.p.circle(kx, bar_y + 3, knob_r + 1.0, fill=alpha((0, 0, 0), 0.35))
            self.p.circle(kx, bar_y + 3, knob_r,
                          fill=alpha((1, 1, 1), 0.97 if (hover or active) else 0.88))
            self.p.rect(vx, y - 3, vw, height, 8.0,
                        fill=alpha((1, 1, 1), 0.075 + 0.07 * vh_a),
                        border=mix(alpha(th.accent_rgb, 0.45),
                                   alpha(th.accent_rgb, 1.0), vh_a),
                        border_w=1)
            lh = self.p.line_height(th.fs_value)
            tw = self.p.measure(text, th.fs_value)
            self.text(text, vx + (vw - tw) * 0.5, y + (height - lh) * 0.5,
                      th.fs_value,
                      th.text if (hover or active or vhover) else th.text_dim,
                      "bold" if (hover or active) else "regular")
        return value

    def segmented(self, wid, x, y, w, h, options, index, gap=3.0):
        th = self.th
        hover, _active, clicked, _p = self._hit(wid, x, y, w, h)
        self.p.rect(x - 2, y - 2, w + 4, h + 4, (h + 4) * 0.5, fill=alpha((0, 0, 0), 0.28),
                    border=th.hair, border_w=1)
        n = max(1, len(options))
        seg_w = (w - gap * 2) / n
        seg = None
        mx = self.inp.mx / self.scale
        for i in range(n):
            bx = x + gap + i * seg_w
            if bx <= mx <= bx + seg_w - gap:
                seg = i
        for i, label in enumerate(options):
            bx = x + gap + i * seg_w
            selected = i == index
            pill = self.anim(wid + ":%d" % i, 1.0 if selected else 0.0, 18.0)
            if pill > 0.01:
                self.p.rect(bx, y + gap * 0.5, seg_w - gap, h - gap,
                            (h - gap) * 0.5,
                            fill=alpha(mix((0.10, 0.13, 0.20), th.accent_rgb, 0.55), 0.35 + 0.55 * pill),
                            fill2=alpha(mix((0.10, 0.13, 0.20), th.accent_rgb, 0.85), 0.35 + 0.55 * pill),
                            border=alpha(th.accent_rgb, 0.85 * pill), border_w=1)
            if i == seg and not selected:
                self.p.rect(bx, y + gap * 0.5, seg_w - gap, h - gap, (h - gap) * 0.5,
                            fill=alpha((1, 1, 1), 0.06))
            lh = self.p.line_height(th.fs_small)
            self.text(label, bx + (seg_w - gap) * 0.5, y + (h - lh) * 0.5,
                      th.fs_small, th.text if selected else th.text_dim,
                      "bold" if selected else "regular", align="center")
        if clicked and seg is not None:
            index = seg
        return index

    def button(self, wid, x, y, w, h, label, kind="primary", icon_name=None,
               enabled=True, size=None, radius=None, bold=True):
        th = self.th
        hover, active, clicked, _p = self._hit(wid, x, y, w, h)
        hover_a = self.anim(wid + ":h", 1.0 if (hover and enabled) else 0.0, 15.0)
        press = self.anim(wid + ":p", 1.0 if active else 0.0, 26.0)
        r = radius if radius is not None else th.r_ctrl
        if kind == "primary":
            base = mix(alpha(th.accent_rgb, 0.90), th.accent_hover, hover_a)
            fill, fill2, border, text_col = base, mix(base, (0.0, 0.0, 0.0, 0.9), 0.35), None, th.text_on_accent
        elif kind == "danger":
            base = mix(alpha(th.danger[:3], 0.88), th.danger, hover_a)
            fill, fill2, border, text_col = base, base, None, th.text_on_accent
        elif kind == "success":
            base = mix(alpha(th.success[:3], 0.88), th.success, hover_a)
            fill, fill2, border, text_col = base, base, None, (0.03, 0.06, 0.05, 1.0)
        elif kind == "soft":
            fill = alpha(th.accent_rgb, 0.16 + 0.08 * hover_a)
            fill2, border, text_col = fill, alpha(th.accent_rgb, 0.45), th.text
        else:  # ghost
            fill = alpha((1, 1, 1), 0.055 + 0.045 * hover_a)
            fill2, border, text_col = fill, th.hair_strong, th.text
        if not enabled:
            fill = alpha((1, 1, 1), 0.04)
            fill2 = fill
            text_col = alpha(th.text_faint[:3], 0.8)
        inset = press * 1.0
        bx, by, bw, bh = x + inset, y + inset, w - inset * 2, h - inset * 2
        self.p.rect(bx, by, bw, bh, r, fill=fill, fill2=fill2, border=border, border_w=1)
        fsize = size or th.fs_body
        lh = self.p.line_height(fsize, "bold" if bold else "regular")
        tx = bx + bw * 0.5
        if icon_name:
            icon_size = min(16.0, h * 0.5)
            label_w = self.p.measure(label, fsize, "bold" if bold else "regular") if label else 0
            total = icon_size + (6 + label_w if label else 0)
            ix = bx + bw * 0.5 - total * 0.5
            self.icon(icon_name, ix, by + (bh - icon_size) * 0.5, icon_size,
                      text_col, thickness=1.5)
            if label:
                self.text(label, ix + icon_size + 6, by + (bh - lh) * 0.5, fsize,
                          text_col, "bold" if bold else "regular")
        elif label:
            self.text(label, tx, by + (bh - lh) * 0.5, fsize, text_col,
                      "bold" if bold else "regular", align="center")
        return bool(clicked and enabled)

    def icon_button(self, wid, x, y, size, icon_name, kind="ghost", enabled=True,
                    tooltip=None):
        th = self.th
        hover, active, clicked, _p = self._hit(wid, x, y, size, size)
        hover_a = self.anim(wid + ":h", 1.0 if hover else 0.0, 18.0)
        if kind == "close":
            fill = mix(alpha((1, 1, 1), 0.0), alpha(th.danger[:3], 0.85), hover_a)
            col = mix(th.text_dim, (1, 1, 1, 1), hover_a)
        else:
            fill = alpha((1, 1, 1), 0.06 * hover_a)
            col = mix(th.text_dim, th.text, hover_a)
        if hover_a > 0.01:
            self.p.rect(x, y, size, size, size * 0.28, fill=fill)
        pad = size * 0.26
        self.icon(icon_name, x + pad, y + pad, size - pad * 2, col, thickness=1.5)
        return bool(clicked and enabled)

    def swatch(self, wid, x, y, size, color_hex, radius=None):
        th = self.th
        hover, _active, clicked, _p = self._hit(wid, x, y, size, size)
        hover_a = self.anim(wid + ":h", 1.0 if hover else 0.0, 18.0)
        rgb = hex_to_rgb(color_hex)
        r = radius if radius is not None else size * 0.3
        self.p.rect(x - 1.5, y - 1.5, size + 3, size + 3, r + 1.5,
                    fill=alpha((1, 1, 1), 0.10 + 0.10 * hover_a))
        self.p.rect(x, y, size, size, r, fill=alpha(rgb, 1.0),
                    border=alpha((0, 0, 0), 0.35), border_w=1)
        return bool(clicked)

    def text_field(self, wid, x, y, w, h, value, max_len=16, hex_mode=False,
                   placeholder="", align="left"):
        th = self.th
        hover, _active, clicked, _p = self._hit(wid, x, y, w, h)
        state = self.st(wid)
        focused = self.focus_id == wid
        if clicked:
            self.focus_id = wid
            self.capture_id = None
            focused = True
        if focused:
            for ch in self.inp.chars:
                if hex_mode:
                    if ch.upper() in "0123456789ABCDEF" and len(value) < max_len:
                        value += ch.upper()
                elif ch >= " " and len(value) < max_len:
                    value += ch
            if "BACKSPACE" in self.inp.keys_pressed and value:
                value = value[:-1]
            if "ENTER" in self.inp.keys_pressed:
                self.focus_id = None
                focused = False
        focus_a = self.anim(wid + ":f", 1.0 if focused else 0.0, 20.0)
        self.p.rect(x, y, w, h, th.r_ctrl - 2,
                    fill=alpha((0, 0, 0), 0.28),
                    border=mix(th.hair, alpha(th.accent_rgb, 0.9), focus_a), border_w=1)
        lh = self.p.line_height(th.fs_body)
        shown = value if value else placeholder
        col = th.text if value else th.text_faint
        if hex_mode and value:
            shown = "#" + value if not value.startswith("#") else value
        tw = self.p.measure(shown, th.fs_body)
        tx = x + 10 if align == "left" else x + w - 10 - tw
        self.text(shown, tx, y + (h - lh) * 0.5, th.fs_body, col)
        if focused and int(self.time * 2) % 2 == 0:
            caret_x = tx + (tw if value or shown else 0) + 1
            self.p.rect(caret_x, y + h * 0.5 - lh * 0.45, 1.5, lh * 0.9, 0,
                        fill=alpha(th.accent_rgb, 0.95))
        return value

    def combo(self, wid, x, y, w, h, items, index, item_h=30.0, label=None):
        th = self.th
        hover, _active, clicked, _p = self._hit(wid, x, y, w, h)
        state = self.st(wid)
        picked = state.pop("picked", None)
        if picked is not None:
            index = picked
        hover_a = self.anim(wid + ":h", 1.0 if hover else 0.0, 15.0)
        self.p.rect(x, y, w, h, th.r_ctrl - 2,
                    fill=alpha((1, 1, 1), 0.055 + 0.03 * hover_a),
                    border=th.hair_strong, border_w=1)
        if index < 0 or index >= len(items):
            index = 0
        label_text = label if label is not None else (items[index] if items else "")
        lh = self.p.line_height(th.fs_body)
        self.text(label_text, x + 12, y + (h - lh) * 0.5, th.fs_body, th.text,
                  max_width=w - 42)
        self.icon("chevron_down", x + w - 26, y + (h - 18) * 0.5, 18, th.text_dim,
                  thickness=1.4)
        if clicked:
            state["open"] = not state.get("open", False)
            self.popup_consumed = False
        if state.get("open"):
            self.popup_open = True
            self._combo_popup(wid, x, y + h + 6, w, items, item_h, index)
        return index

    def _combo_popup(self, wid, x, y, w, items, item_h, index):
        th = self.th
        state = self.st(wid)
        p = self.p
        height = min(len(items) * item_h + 8, 300.0)
        width = max(w, 160.0)

        def draw():
            p.rect(x, y, width, height, 10, fill=alpha(th.card_solid[:3], 0.99),
                   border=th.hair_strong, border_w=1)
            p.push_clip(x, y, width, height)
            mx = self.inp.mx / self.scale
            my = self.inp.my / self.scale
            for i, text in enumerate(items):
                iy = y + 4 + i * item_h
                if iy > y + height:
                    break
                inside = x <= mx <= x + width and iy <= my <= iy + item_h
                selected = (i == index)
                if inside or selected:
                    p.rect(x + 4, iy, width - 8, item_h - 2, 6,
                           fill=alpha(th.accent_rgb, 0.24 if (inside or selected) else 0.0))
                lh = p.line_height(th.fs_body)
                self.text(text, x + 12, iy + (item_h - lh) * 0.5, th.fs_body,
                          th.text if (inside or selected) else th.text_dim,
                          "bold" if selected else "regular", max_width=width - 24)
                if inside and self.inp.pressed[0] and not self.popup_consumed:
                    state["picked"] = i
                    state["open"] = False
                    self.popup_consumed = True
                    self.popup_open = False
            p.pop_clip()
            if self.inp.pressed[0] and not self.popup_consumed:
                if not (x <= mx <= x + width and y <= my <= y + height):
                    state["open"] = False
                    self.popup_open = False

        self.deferred.append(draw)

    def key_capture(self, wid, x, y, w, h, chord):
        th = self.th
        hover, _active, clicked, _p = self._hit(wid, x, y, w, h)
        state = self.st(wid)
        capturing = self.capture_id == wid
        if clicked:
            if capturing:
                self.capture_id = None
            else:
                self.capture_id = wid
                self.focus_id = None
            capturing = self.capture_id == wid
        display = chord
        if capturing:
            display = self.t("press_key")
            for key in list(self.inp.keys_pressed):
                if key in ("CTRL", "SHIFT", "ALT", "WIN", "ESC"):
                    if key == "ESC":
                        self.capture_id = None
                        capturing = False
                    continue
                mods = []
                if "CTRL" in self.inp.keys_down:
                    mods.append("Ctrl")
                if "SHIFT" in self.inp.keys_down:
                    mods.append("Shift")
                if "ALT" in self.inp.keys_down:
                    mods.append("Alt")
                chord = "+".join(mods + [key])
                self.capture_id = None
                capturing = False
                break
        focus_a = self.anim(wid + ":f", 1.0 if capturing else (0.55 if hover else 0.0), 18.0)
        self.p.rect(x, y, w, h, th.r_ctrl - 2, fill=alpha((0, 0, 0), 0.28),
                    border=mix(th.hair, alpha(th.accent_rgb, 0.95), focus_a), border_w=1)
        lh = self.p.line_height(th.fs_body)
        self.text(display, x + 12, y + (h - lh) * 0.5, th.fs_body,
                  th.text if not capturing else th.accent_v, "bold" if capturing else "regular")
        self.icon("keyboard", x + w - 26, y + (h - 17) * 0.5, 17,
                  alpha(th.text_faint[:3], 0.9), 1.4)
        return chord

    # -- color picker ---------------------------------------------------
    def color_button(self, wid, x, y, w, h, color_hex, label=None):
        th = self.th
        hover, _active, clicked, _p = self._hit(wid, x, y, w, h)
        state = self.st(wid)
        hover_a = self.anim(wid + ":h", 1.0 if hover else 0.0, 15.0)
        current = color_hex
        if state.get("open"):
            current = self.hue_target(state, color_hex)
        self.p.rect(x, y, w, h, th.r_ctrl - 2,
                    fill=alpha((1, 1, 1), 0.055 + 0.03 * hover_a),
                    border=alpha(th.accent_rgb, 0.55) if state.get("open") else th.hair_strong,
                    border_w=1)
        size = min(h - 10, 18.0)
        self.p.rect(x + 6, y + (h - size) * 0.5, size * 1.6, size, 4,
                    fill=alpha(hex_to_rgb(current), 1.0),
                    border=alpha((0, 0, 0), 0.35), border_w=1)
        lh = self.p.line_height(th.fs_body)
        text_x = x + 16 + size * 1.6
        self.text(label or current.upper(), text_x, y + (h - lh) * 0.5, th.fs_body, th.text)
        if clicked:
            opening = not state.get("open", False)
            state["open"] = opening
            self.popup_consumed = False
            if opening:
                r, g, b = hex_to_rgb(current)
                state["hsv"] = list(colorsys.rgb_to_hsv(r, g, b))
        if state.get("open"):
            self.popup_open = True
            self._color_popup(wid, x, y + h + 8, current)
        return current

    def _color_popup(self, wid, x, y, color_hex):
        th = self.th
        p = self.p
        state = self.st(wid)
        size = 184.0
        panel_w = size + 24
        panel_h = size * 0.72 + 82

        def draw():
            hsv = state.get("hsv") or list(colorsys.rgb_to_hsv(*hex_to_rgb(color_hex)))
            h_, s_, v_ = hsv
            p.rect(x, y, panel_w, panel_h, 12, fill=alpha(th.card_solid[:3], 0.995),
                   border=th.hair_strong, border_w=1)
            sx, sy = x + 12, y + 12
            sw, sh = size, size * 0.72
            p.hsv(sx, sy, sw, sh, h_, radius=8, mode=0)
            p.circle(sx + s_ * sw, sy + (1.0 - v_) * sh, 6.5,
                     border=alpha((1, 1, 1), 0.95), border_w=2)
            hy = sy + sh + 9
            p.hsv(sx, hy, sw, 10, 0.0, radius=5, mode=1)
            p.rect(sx + h_ * sw - 2, hy - 3, 4, 16, 2, fill=alpha((1, 1, 1), 1.0),
                   border=alpha((0, 0, 0), 0.45), border_w=1)
            py = hy + 20
            rgb = colorsys.hsv_to_rgb(h_, s_, v_)
            p.rect(sx, py, 36, 22, 5, fill=alpha(rgb, 1.0),
                   border=alpha((0, 0, 0), 0.45), border_w=1)
            lh = p.line_height(th.fs_body)
            self.text(rgb_to_hex(rgb), sx + 46, py + (22 - lh) * 0.5, th.fs_body, th.text)
            # quick presets
            preset_cols = ("#FF3B30", "#FF9500", "#FFE100", "#34C759", "#00E5D0",
                           "#0A84FF", "#AF52DE", "#FFFFFF", "#9AA4B8", "#000000")
            for i, col in enumerate(preset_cols):
                bx = sx + i * 17.4
                p.rect(bx, py + 28, 13, 13, 3.5, fill=alpha(hex_to_rgb(col), 1.0),
                       border=alpha((1, 1, 1), 0.18), border_w=1)
            mxl = self.inp.mx / self.scale
            myl = self.inp.my / self.scale
            if self.inp.mouse[0] and not self.popup_consumed:
                if sx <= mxl <= sx + sw and sy <= myl <= sy + sh:
                    state["hsv"] = [h_, clamp((mxl - sx) / sw, 0, 1),
                                    clamp(1.0 - (myl - sy) / sh, 0, 1)]
                    self.popup_consumed = True
                elif sx <= mxl <= sx + sw and hy - 9 <= myl <= hy + 20:
                    state["hsv"] = [clamp((mxl - sx) / sw, 0, 1), s_, v_]
                    self.popup_consumed = True
            if self.inp.pressed[0]:
                hit_preset = None
                if py + 26 <= myl <= py + 44:
                    idx = int((mxl - sx) / 17.4)
                    if 0 <= idx < len(preset_cols) and sx + idx * 17.4 <= mxl <= sx + idx * 17.4 + 14:
                        hit_preset = preset_cols[idx]
                if hit_preset and not self.popup_consumed:
                    state["hsv"] = list(colorsys.rgb_to_hsv(*hex_to_rgb(hit_preset)))
                    self.popup_consumed = True
                elif not self.popup_consumed:
                    if not (x <= mxl <= x + panel_w and y <= myl <= y + panel_h):
                        state["open"] = False
                        self.popup_open = False
                        self.popup_consumed = True

        self.deferred.append(draw)

    def hue_target(self, state, fallback):
        hsv = state.get("hsv")
        if not hsv:
            return fallback
        return rgb_to_hex(colorsys.hsv_to_rgb(hsv[0], hsv[1], hsv[2]))

    # ==================================================================
    # navigation
    # ==================================================================
    def nav_item(self, wid, x, y, w, h, icon_name, label, active,
                 draw_only=False):
        th = self.th
        if draw_only:
            hover = self._in(x, y, w, h)
            clicked = False
        else:
            hover, _active, clicked, _p = self._hit(wid, x, y, w, h)
        hover_a = self.anim(wid + ":h", 1.0 if hover else 0.0, 16.0)
        sel = self.anim(wid + ":s", 1.0 if active else 0.0, 18.0)
        if max(hover_a, sel) > 0.01:
            self.p.rect(x, y, w, h, 10,
                        fill=alpha(th.accent_rgb, 0.16 * sel + 0.06 * hover_a),
                        border=alpha(th.accent_rgb, 0.35 * sel), border_w=1)
        if sel > 0.02:
            self.p.rect(x + 1.5, y + h * 0.28, 3, h * 0.44, 1.5,
                        fill=alpha(th.accent_rgb, 0.95 * sel))
        icon_col = mix(th.text_dim, th.text, max(sel, hover_a))
        self.icon(icon_name, x + 14, y + (h - 18) * 0.5, 18, icon_col, 1.5)
        lh = self.p.line_height(th.fs_body)
        self.text(label, x + 42, y + (h - lh) * 0.5, th.fs_body,
                  mix(th.text_dim, th.text, max(sel, hover_a)), "bold" if active else "regular")
        return bool(clicked)

    def scroll_area(self, wid, x, y, w, h, content_h, draw_fn):
        th = self.th
        state = self.st(wid)
        max_scroll = max(0.0, content_h - h)
        scroll = float(state.get("scroll", 0.0))
        if self._in(x, y, w, h) and not self.popup_open and self.inp.scroll:
            scroll -= self.inp.scroll * 64.0
        if not self._in(x, y, w, h):
            pass
        scroll = clamp(scroll, 0.0, max_scroll)
        state["scroll"] = scroll
        self.p.push_clip(x, y, w, h)
        draw_fn(scroll)
        self.p.pop_clip()
        if max_scroll > 1.0:
            bar_h = max(40.0, h * (h / max(content_h, 1.0)))
            bar_y = y + (h - bar_h) * (scroll / max_scroll if max_scroll else 0.0)
            self.p.rect(x + w - 5, y + 2, 3.5, h - 4, 2, fill=alpha((1, 1, 1), 0.05))
            self.p.rect(x + w - 5, bar_y, 3.5, bar_h, 2, fill=alpha((1, 1, 1), 0.22))
        return scroll

    # ==================================================================
    # feedback
    # ==================================================================
    def toast(self, text):
        self.toasts.append([text, self.time, 2.4])

    def _draw_toasts(self):
        th = self.th
        p = self.p
        alive = []
        y = 18.0
        for text, t0, dur in reversed(self.toasts):
            age = self.time - t0
            if age > dur:
                continue
            alive.append([text, t0, dur])
            fade = min(1.0, age / 0.16) * min(1.0, max(0.0, (dur - age) / 0.35))
            w = 34 + p.measure(text, th.fs_body) + 20
            x = self.width - w - 24
            p.rect(x, y, w, 38, 10, fill=alpha(th.success[:3], 0.20 * fade),
                   border=alpha(th.success[:3], 0.55 * fade), border_w=1)
            self.icon("check", x + 12, y + 11, 16, alpha(th.success[:3], fade), 1.8)
            lh = p.line_height(th.fs_body)
            self.text(text, x + 34, y + (38 - lh) * 0.5, th.fs_body,
                      alpha(th.text[:3], fade))
            y += 46
        self.toasts = list(reversed(alive))

    # ==================================================================
    # misc
    # ==================================================================
    def tooltip(self, text, x, y):
        th = self.th
        w = self.p.measure(text, th.fs_small) + 18
        self.p.rect(x, y, w, 24, 6, fill=alpha(th.card_solid[:3], 0.98),
                    border=th.hair_strong, border_w=1)
        lh = self.p.line_height(th.fs_small)
        self.text(text, x + 9, y + (24 - lh) * 0.5, th.fs_small, th.text)

    @property
    def width(self):
        return self.p.width / self.scale

    @property
    def height(self):
        return self.p.height / self.scale
