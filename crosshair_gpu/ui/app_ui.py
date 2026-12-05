"""Settings UI: the whole settings window content.

The class is deliberately independent from GLFW: it draws into whatever
:class:`~crosshair_gpu.ui.painter.Painter` it is handed and reads a
:class:`~crosshair_gpu.ui.input.Input`-like object, so the same code renders in
the real window and in the offline screenshot harness used for development.
"""
from __future__ import annotations

import os
import time

from .. import compat, cs2, presets as presets_mod
from ..spray import shared as spray_shared
from . import strings
from .theme import ACCENT_CHOICES, PREVIEW_BG, Theme, rgba
from .widgets import UI, alpha, clamp, hex_to_rgb, mix, rgb_to_hex

NAV = (
    ("crosshair", "crosshair", "nav_crosshair"),
    ("dot", "dot", "nav_dot"),
    ("cs2", "cs2", "nav_cs2"),
    ("spray", "spray", "nav_spray"),
    ("multi", "multi", "nav_multi"),
    ("settings", "gear", "nav_settings"),
)

_DEBUG_UI = os.environ.get("KL_DEBUG_UI") == "1"
MARGIN = 26.0
PANEL_W = 1180.0
PANEL_H = 800.0
SIDEBAR_W = 214.0
TITLEBAR_H = 56.0
ROW = 40.0


class SettingsUI(object):
    def __init__(self, painter, inp, theme, cfg, app, previewers=None, lang="zh"):
        self.p = painter
        self.inp = inp
        self.th = theme
        self.cfg = cfg
        self.app = app
        self.preview = previewers
        self.lang = lang
        self.ui = UI(painter, inp, theme, lang)
        self.patterns = spray_shared()
        self.page = cfg.ui.get("tab") or "crosshair"
        if self.page not in [n[0] for n in NAV]:
            self.page = "crosshair"
        self.want_close = False
        self.want_minimize = False
        self.drag_delta = (0, 0)
        self.drag_target = None
        self.dragging = False
        self._last_hot = None
        self._anchor = None
        self._anchor_win = (0, 0)
        self._drag_offset = None
        self._lang = lang

    # ------------------------------------------------------------------
    # geometry
    # ------------------------------------------------------------------
    @property
    def W(self):
        return PANEL_W

    @property
    def H(self):
        return PANEL_H

    def content_rect(self):
        return (MARGIN + SIDEBAR_W, MARGIN + TITLEBAR_H,
                PANEL_W - SIDEBAR_W, PANEL_H - TITLEBAR_H)

    # ------------------------------------------------------------------
    # profile helpers
    # ------------------------------------------------------------------
    def profiles(self):
        return self.cfg.all_profiles()

    def active_index(self):
        return int(self.cfg.active_profile)

    def active_profile(self):
        return self.cfg.profile_at(self.active_index())

    def active_native(self):
        idx = self.active_index()
        if idx == 0:
            return self.cfg.primary
        return self.cfg.profiles[idx - 1].native

    def busy(self):
        """True while the UI still needs repainting (animations / toasts / popups)."""
        try:
            if self.ui.anim_busy():
                return True
            if getattr(self.ui, "toasts", None):
                return True
            if getattr(self.ui, "popup_open", False):
                return True
            if getattr(self.ui, "edit", None):
                return True      # inline number editor: keep the caret blinking
            if self.dragging:
                return True
        except Exception:
            return True
        return False

    def touch(self):
        self.cfg.dirty = True
        if self.app is not None:
            self.app.mark_dirty()
        win = getattr(self, "window", None)
        if win is not None and hasattr(win, "invalidate"):
            win.invalidate()

    def _toggle(self, wid, x, y, value, label=None, label_size=None, disabled=False):
        """Toggle that always persists the change and refreshes the overlay."""
        new = self.ui.toggle(wid, x, y, value, label, label_size, disabled)
        if new != value:
            self.touch()
        return new

    # ------------------------------------------------------------------
    # top level
    # ------------------------------------------------------------------
    def draw(self, dt):
        self.ui.begin(dt)
        self.want_close = False
        self.want_minimize = False
        self.drag_delta = (0, 0)
        self.drag_target = None
        self.ui.window_surface(MARGIN, MARGIN, PANEL_W, PANEL_H)
        self._titlebar()
        self._sidebar()
        cx, cy, cw, ch = self.content_rect()
        handler = getattr(self, "_page_" + self.page, self._page_crosshair)
        handler(cx, cy, cw, ch)
        self.ui.end()
        if _DEBUG_UI:
            hot = self.ui.hot
            if hot != self._last_hot or (hot and int(self.ui.time * 4) % 4 == 0):
                self._last_hot = hot
                from ..log import log
                log("ui: hot=%r cursor=%.0f,%.0f scale=%.3f" % (
                    hot, self.inp.mx, self.inp.my, self.ui.scale))
        self.p.flush()
        return {"close": self.want_close, "minimize": self.want_minimize,
                "move_to": self.drag_target}

    # ------------------------------------------------------------------
    def _titlebar(self):
        th = self.th
        ui = self.ui
        p = self.p
        x, y, w, h = MARGIN, MARGIN, PANEL_W, TITLEBAR_H
        # ---- window drag (offset based: new_pos = cursor_screen - drag_offset) ----
        hover, _a, _c, pressed = ui._hit("titlebar", x, y, w - 120, h)
        if pressed:
            self.dragging = True
            # constant offset of the cursor inside the window, in physical pixels
            self._drag_offset = (self.inp.mx, self.inp.my)
            if self.app is not None:
                pos = self.app.window_position()
                cur = self.app.cursor_screen()
                if cur is not None and pos is not None:
                    # resync so the window does not jump on the first frame
                    self._drag_offset = (cur[0] - pos[0], cur[1] - pos[1])
        if self.dragging:
            still_down = bool(self.inp.mouse[0])
            if still_down and self.app is not None:
                # the physical button is the source of truth: a missed mouse-up
                # must never leave the window in a permanent drag loop
                still_down = self.app.mouse_left_down()
            if still_down and self.app is not None:
                cur = self.app.cursor_screen()
                if cur is not None and self._drag_offset is not None:
                    self.drag_target = (cur[0] - self._drag_offset[0],
                                        cur[1] - self._drag_offset[1])
            else:
                self.dragging = False
                self._drag_offset = None
                self.drag_target = None
        # app mark
        mx, my = x + 28, y + h * 0.5
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            p.rect(mx + dx * 9 - 1.6, my + dy * 9 - 1.6, 3.2, 3.2, 1.6,
                   fill=th.accent_v)
        p.circle(mx, my, 2.3, fill=th.success)
        ui.text(ui.t("app_title"), x + 52, y + 9, th.fs_h1, th.text, "bold")
        ui.text(ui.t("app_subtitle"), x + 52, y + 34, th.fs_small, th.text_faint)
        # gpu chip
        gpu_class = str(getattr(self.app, "gpu_class", "") or "")
        gpu_ok = bool(getattr(self.app, "gpu_hw", False))
        chip_key = {"nvidia": "gpu_chip_nvidia", "amd": "gpu_chip_amd",
                    "intel": "gpu_chip_intel", "other": "gpu_chip_other",
                    "software": "gpu_chip_software"}.get(gpu_class, "gpu_chip_other")
        chip_text = ui.t(chip_key)
        cw = p.measure(chip_text, th.fs_small) + 34
        cwx = x + w - cw - 96
        p.rect(cwx, y + 16, cw, 24, 12, fill=alpha(th.success[:3] if gpu_ok else th.warning[:3], 0.14),
               border=alpha(th.success[:3] if gpu_ok else th.warning[:3], 0.35), border_w=1)
        p.circle(cwx + 14, y + 28, 3.2, fill=th.success if gpu_ok else th.warning)
        ui.text(chip_text, cwx + 24, y + 20, th.fs_small,
                th.success if gpu_ok else th.warning)
        # window buttons
        if ui.icon_button("win:min", x + w - 84, y + 14, 28, "minimize"):
            self.want_minimize = True
        if ui.icon_button("win:close", x + w - 50, y + 14, 28, "close", kind="close"):
            self.want_close = True

    def _sidebar(self):
        th = self.th
        ui = self.ui
        p = self.p
        x = MARGIN
        y = MARGIN + TITLEBAR_H
        w, h = SIDEBAR_W, PANEL_H - TITLEBAR_H
        p.rect(x, y, w, h, (0, 0, 16, 16), fill=alpha((0, 0, 0), 0.22))
        p.rect(x + w - 1, y, 1, h, 0, fill=alpha((1, 1, 1), 0.05))
        # 1) input pass: hit-testing must run every frame
        clicked_page = None
        hovers = []
        iy = y + 16
        for page_id, icon_name, label_key in NAV:
            hov = ui._in(x + 12, iy, w - 24, 42)
            if ui.pressed_now(x + 12, iy, w - 24, 42):
                clicked_page = page_id
            hovers.append((page_id, hov))
            iy += 46
        if clicked_page and self.page != clicked_page:
            self.page = clicked_page
            self.cfg.ui["tab"] = clicked_page
            self.touch()
        # 2) retained drawing pass (skipped entirely when nothing changed)
        sig = (self.page, tuple(hovers), ui.language if hasattr(ui, "language") else "")
        with self.p.cached_block("ui:sidebar", sig):
            iy = y + 16
            for page_id, icon_name, label_key in NAV:
                ui.nav_item("nav:" + page_id, x + 12, iy, w - 24, 42, icon_name,
                            ui.t(label_key), self.page == page_id, draw_only=True)
                iy += 46
        # footer
        fy = y + h - 74
        p.rect(x + 14, fy, w - 28, 1, 0, fill=alpha((1, 1, 1), 0.06))
        ui.text("v%s" % getattr(self.app, "version", "1.0.0"), x + 16, fy + 12,
                th.fs_small, th.text_faint)
        ui.text(ui.t("footer_hint"), x + 16, fy + 32, th.fs_small, th.text_faint,
                max_width=w - 32)

    # ------------------------------------------------------------------
    # shared page pieces
    # ------------------------------------------------------------------
    def _page_header(self, title_key, sub_key, extra_buttons=None, show_save=True):
        th = self.th
        ui = self.ui
        cx, cy, cw, ch = self.content_rect()
        x = cx + 24
        y = cy + 16
        ui.text(ui.t(title_key), x, y, th.fs_title, th.text, "bold")
        ui.text(ui.t(sub_key), x, y + 27, th.fs_small, th.text_dim)
        # profile picker
        profiles = self.profiles()
        if len(profiles) > 1:
            names = []
            for i, prof in enumerate(profiles):
                label = prof.name or ui.t("primary_crosshair")
                names.append(label)
            idx = ui.combo("hdr:profile", x, y + 52, 220, 28, names,
                           self.active_index(), item_h=28)
            if idx != self.active_index():
                self.cfg.active_profile = idx
                self.touch()
        # right side buttons
        bx = cx + cw - 24
        if show_save:
            bx -= 96
            if ui.button("hdr:save", bx, y + 4, 96, 34, ui.t("save"), "primary",
                         icon_name="save"):
                self._save()
            bx -= 116
            if ui.button("hdr:reset", bx, y + 4, 108, 34, ui.t("restore_defaults"),
                         "ghost", icon_name="refresh"):
                self._reset_native()
        for spec in (extra_buttons or []):
            wid, label, kind, icon_name, cb = spec
            bw = self.p.measure(label, th.fs_body) + 54
            bx -= bw + 8
            if ui.button(wid, bx, y + 4, bw, 34, label, kind, icon_name=icon_name):
                cb()
        p = self.p
        p.rect(x, cy + 68, cw - 48, 1, 0, fill=th.hair)
        return x, y + 78

    def _save(self):
        if self.app is not None:
            self.app.save_config(toast=True)
        else:
            self.cfg.save()
        self.ui.toast(self.ui.t("saved"))

    def _reset_native(self):
        native = self.active_native()
        fresh = compat.NativeCrosshair()
        for name in compat.FIELD_NAMES:
            setattr(native, name, getattr(fresh, name))
        for name, default in compat.EXTENDED_DEFAULTS.items():
            setattr(native, name, default)
        self.touch()
        self.ui.toast(self.ui.t("restored"))

    def _card(self, x, y, w, h, title_key=None, accent=None):
        title = self.ui.t(title_key) if title_key else None
        ix, iy, iw = self.ui.card(x, y, w, h, title, accent=accent)
        return ix, iy, iw

    def _toast(self, message):
        try:
            self.ui.toast(message)
        except Exception:
            pass

    def _label(self, x, y, w, key_or_text, literal=False, color=None):
        th = self.th
        text = key_or_text if literal else self.ui.t(key_or_text)
        lh = self.p.line_height(th.fs_body)
        self.ui.text(text, x, y + (26 - lh) * 0.5, th.fs_body, color or th.text_dim)
        return text

    # ------------------------------------------------------------------
    # preview panel (right column)
    # ------------------------------------------------------------------
    def _preview_panel(self, x, y, w, h, native=None, spray_weapon=None):
        th = self.th
        ui = self.ui
        p = self.p
        native = native if native is not None else self.active_native()
        card_h = h if spray_weapon is None else 300.0
        ui.card(x, y, w, card_h, ui.t("preview"))
        canvas_pad = 14.0
        cv_x = x + canvas_pad
        cv_y = y + 46
        cv_w = w - canvas_pad * 2
        cv_h = card_h - 46 - 96
        zoom_key = "preview_zoom"
        if self.preview is not None:
            self.preview.crosshair_canvas(p, native, cv_x, cv_y, cv_w, cv_h,
                                          zoom=float(self.cfg.ui.get(zoom_key, 3.0)),
                                          bg=self.cfg.ui.get("preview_style", "dark"))
        # zoom slider
        zy = cv_y + cv_h + 14
        self._label(cv_x, zy, 60, "zoom")
        zoom = ui.slider("prev:zoom", cv_x + 64, zy, cv_w - 130, float(self.cfg.ui.get(zoom_key, 3.0)),
                         1.0, 8.0, step=0.5, decimals=1, suffix="x")
        if abs(zoom - float(self.cfg.ui.get(zoom_key, 3.0))) > 1e-6:
            self.cfg.ui[zoom_key] = zoom
            self.touch()
        py = zy + 36
        styles = [("dark", "bg_dark"), ("light", "bg_light"), ("dust", "bg_dust"), ("grid", "bg_grid")]
        labels = [ui.t(k) for (_v, k) in styles]
        cur_style = self.cfg.ui.get("preview_style", "dark")
        index = [v for (v, _k) in styles].index(cur_style) if cur_style in [v for (v, _k) in styles] else 0
        sel = ui.segmented("prev:bg", cv_x, py, cv_w, 28, labels, index)
        if sel != index:
            self.cfg.ui["preview_style"] = styles[sel][0]
            self.touch()
        if spray_weapon is not None:
            return y + card_h + 12
        return y + card_h

    # ==================================================================
    # PAGE: crosshair
    # ==================================================================
    def _page_crosshair(self, cx, cy, cw, ch):
        th = self.th
        ui = self.ui
        native = self.active_native()
        x, top = self._page_header("nav_crosshair", "page_crosshair_sub")
        left_w = 552.0
        right_x = x + left_w + 16
        right_w = cw - (right_x - cx) - 24
        self._preview_panel(right_x, top, right_w, ch - 96)

        def content(scroll):
            yy = top - scroll
            # --- shape card
            card_h = 300.0
            ix, iy, iw = self._card(x, yy, left_w, card_h, "section_shape")
            native.enabled = self._toggle("x:enabled", ix, iy, native.enabled, ui.t("enable"))
            if bool(self.cfg.overlay.get("visible", True)) != bool(native.enabled):
                self.cfg.overlay["visible"] = bool(native.enabled)
            row = iy + 44
            self._label(ix, row, 90, "style")
            styles = ["cross", "cross_outline", "square", "circle"]
            labels = [ui.t("style_" + s) for s in styles]
            si = styles.index(native.style) if native.style in styles else 0
            sel = ui.segmented("x:style", ix + 92, row - 2, iw - 92, 30, labels, si)
            if sel != si:
                native.style = styles[sel]
                self.touch()
            row += ROW
            self._label(ix, row, 90, "thickness")
            thick = ui.slider("x:thick", ix + 92, row, iw - 180, native.thickness,
                              *compat.RANGES["thickness"])
            if int(thick) != native.thickness:
                native.thickness = int(thick)
                self.touch()
            row += ROW
            self._label(ix, row, 90, "length")
            length = ui.slider("x:len", ix + 92, row, iw - 180, native.length,
                               *compat.RANGES["length"])
            if int(length) != native.length:
                native.length = int(length)
                self.touch()
            row += ROW
            self._label(ix, row, 90, "gap")
            gap = ui.slider("x:gap", ix + 92, row, iw - 180, native.gap,
                            *compat.RANGES["gap"])
            if int(gap) != native.gap:
                native.gap = int(gap)
                self.touch()
            row += ROW + 6
            native.t_style = self._toggle("x:tstyle", ix, row, bool(getattr(native, "t_style", False)),
                                       ui.t("t_style"))
            # --- colour card
            yy2 = yy + card_h + 12
            card2 = 132.0
            ix2, iy2, iw2 = self._card(x, yy2, left_w, card2, "section_colors")
            self._label(ix2, iy2, 90, "color")
            col = ui.color_button("x:color", ix2 + 92, iy2, 210, 30, native.color)
            if col.upper() != native.color.upper():
                native.color = col.upper()
                self.touch()
            row2 = iy2 + 44
            self._label(ix2, row2, 90, "transparency")
            trans = ui.slider("x:trans", ix2 + 92, row2, iw2 - 180, native.transparency,
                              0, 255, step=1, unit="")
            if int(trans) != native.transparency:
                native.transparency = int(trans)
                self.touch()
            # --- outline card
            yy3 = yy2 + card2 + 12
            card3 = 168.0
            ix3, iy3, iw3 = self._card(x, yy3, left_w, card3, "section_outline")
            native.outline = self._toggle("x:outline", ix3, iy3, native.outline, ui.t("outline"))
            row3 = iy3 + 44
            self._label(ix3, row3, 90, "outline_color")
            ocol = ui.color_button("x:ocolor", ix3 + 92, row3, 210, 30, native.outline_color)
            if ocol.upper() != native.outline_color.upper():
                native.outline_color = ocol.upper()
                self.touch()
            row3 += ROW
            self._label(ix3, row3, 90, "outline_thickness")
            oth = ui.slider("x:othick", ix3 + 92, row3, iw3 - 180, native.outline_thickness,
                            *compat.RANGES["outline_thickness"])
            if int(oth) != native.outline_thickness:
                native.outline_thickness = int(oth)
                self.touch()
            return yy3 + card3 + 12 - top

        content_h = 300 + 132 + 168 + 36
        ui.scroll_area("scroll:crosshair", x, top, left_w, ch - 96, content_h, content)

    # ==================================================================
    # PAGE: center dot
    # ==================================================================
    def _page_dot(self, cx, cy, cw, ch):
        ui = self.ui
        native = self.active_native()
        x, top = self._page_header("nav_dot", "page_dot_sub")
        left_w = 552.0
        right_x = x + left_w + 16
        right_w = cw - (right_x - cx) - 24
        self._preview_panel(right_x, top, right_w, ch - 96)

        def content(scroll):
            yy = top - scroll
            card_h = 316.0
            ix, iy, iw = self._card(x, yy, left_w, card_h, "enable_dot")
            native.center_dot = self._toggle("d:enabled", ix, iy, native.center_dot,
                                          ui.t("enable_dot"))
            row = iy + 44
            self._label(ix, row, 90, "style")
            dot_styles = ["circle", "cross", "square"]
            labels = [ui.t("dot_" + s) for s in dot_styles]
            si = dot_styles.index(native.center_dot_style) if native.center_dot_style in dot_styles else 0
            sel = ui.segmented("d:style", ix + 92, row - 2, iw - 92, 30, labels, si)
            if sel != si:
                native.center_dot_style = dot_styles[sel]
                self.touch()
            row += ROW
            self._label(ix, row, 90, "size")
            size = ui.slider("d:size", ix + 92, row, iw - 180, native.center_dot_size,
                             1, 40, step=1)
            if int(size) != native.center_dot_size:
                native.center_dot_size = int(size)
                self.touch()
            row += ROW
            self._label(ix, row, 90, "transparency")
            trans = ui.slider("d:trans", ix + 92, row, iw - 180,
                              native.center_dot_transparency, 0, 255, step=1)
            if int(trans) != native.center_dot_transparency:
                native.center_dot_transparency = int(trans)
                self.touch()
            row += ROW
            self._label(ix, row, 90, "color")
            col = ui.color_button("d:color", ix + 92, row, 210, 30, native.center_dot_color)
            if col.upper() != native.center_dot_color.upper():
                native.center_dot_color = col.upper()
                self.touch()
            yy2 = yy + card_h + 12
            card2 = 168.0
            ix2, iy2, iw2 = self._card(x, yy2, left_w, card2, "dot_outline")
            native.center_dot_outline = self._toggle("d:ol", ix2, iy2,
                                                  native.center_dot_outline,
                                                  ui.t("dot_outline"))
            row2 = iy2 + 44
            self._label(ix2, row2, 90, "outline_color")
            ocol = ui.color_button("d:ocolor", ix2 + 92, row2, 210, 30,
                                   native.center_dot_outline_color)
            if ocol.upper() != native.center_dot_outline_color.upper():
                native.center_dot_outline_color = ocol.upper()
                self.touch()
            row2 += ROW
            self._label(ix2, row2, 90, "outline_thickness")
            oth = ui.slider("d:othick", ix2 + 92, row2, iw2 - 180,
                            native.center_dot_outline_thickness,
                            *compat.RANGES["center_dot_outline_thickness"])
            if int(oth) != native.center_dot_outline_thickness:
                native.center_dot_outline_thickness = int(oth)
                self.touch()
            return yy2 + card2 + 12 - top

        ui.scroll_area("scroll:dot", x, top, left_w, ch - 96, 316 + 168 + 36, content)

    # ==================================================================
    # PAGE: CS2
    # ==================================================================
    def _page_cs2(self, cx, cy, cw, ch):
        th = self.th
        ui = self.ui
        x, top = self._page_header("nav_cs2", "page_cs2_sub", show_save=False)
        state = self.ui.st("cs2")
        cvars = dict(self.cfg.cs2.get("cvars") or {})
        era = cs2.era_of(cvars)
        # era selector + actions
        era_labels = [ui.t("cs2_current"), ui.t("cs2_legacy")]
        sel = ui.segmented("cs2:era", x, top - 2, 200, 28, era_labels, 0 if era == "current" else 1)
        if (sel == 1) != (era == "legacy"):
            target = "legacy" if sel == 1 else "current"
            cvars = cs2.defaults(target)
            self.cfg.cs2["cvars"] = cvars
            self.touch()
            era = target
        btns = [
            ("cs2:copy", ui.t("cs2_copy"), "ghost", "copy", self._cs2_copy),
            ("cs2:paste", ui.t("cs2_paste"), "ghost", "edit", self._cs2_paste),
            ("cs2:apply", ui.t("cs2_apply"), "primary", "check", self._cs2_apply),
        ]
        bx = x + cw - 48
        for wid, label, kind, icon_name, cb in reversed(btns):
            bw = self.p.measure(label, th.fs_body) + 54
            bx -= bw + 8
            if ui.button(wid, bx, top - 2, bw, 30, label, kind, icon_name=icon_name):
                cb()
        merged = cs2.merged(cvars)
        left_w = 552.0
        right_x = x + left_w + 16
        right_w = cw - (right_x - cx) - 24
        mapped = cs2.to_native(merged, self._screen_height())
        # right column: preview + presets
        self._preview_panel(right_x, top + 34, right_w, 330, native=mapped)
        presets_top = top + 34 + 330 + 12
        ui.card(right_x, presets_top, right_w, ch - (presets_top - cy) - 24, ui.t("cs2_pro_presets"))
        plist = cs2.preset_list()
        row_h = 32.0
        list_y = presets_top + 44

        def preset_content(scroll):
            for i, preset in enumerate(plist):
                iy = list_y - scroll + i * row_h
                pw = right_w - 28
                hover, _a, clicked, _p = ui._hit("cs2:p:" + preset["id"], right_x + 14, iy, pw, row_h - 2)
                if hover:
                    self.p.rect(right_x + 14, iy, pw, row_h - 2, 6,
                                fill=alpha(th.accent_rgb, 0.16))
                lh = self.p.line_height(th.fs_small)
                label = preset["name_zh"] if self.lang == "zh" else preset["name_en"]
                ui.text(label, right_x + 24, iy + (row_h - 2 - lh) * 0.5, th.fs_small,
                        th.text if hover else th.text_dim, max_width=pw - 40)
                if clicked:
                    self.cfg.cs2["cvars"] = cs2.preset_cvars(preset["id"])
                    self.cfg.cs2["preset"] = preset["id"]
                    self.touch()
                    ui.toast(preset["name_zh"] if self.lang == "zh" else preset["name_en"])

        ui.scroll_area("cs2:presets", right_x + 8, list_y, right_w - 16,
                       ch - (list_y - cy) - 40, len(plist) * row_h + 8, preset_content)
        # left column: cvar editors
        groups = cs2.LEGACY_UI_GROUPS if era == "legacy" else cs2.UI_GROUPS
        group_titles = {"style": "cs2_style_label", "shape": "cs2_geometry",
                        "color": "section_colors", "outline": "section_outline",
                        "dot": "enable_dot", "dynamic": "cs2_dynamic"}

        def content(scroll):
            yy = top + 34 - scroll
            total = 0.0
            for group, names in groups:
                rows = [n for n in names if n in merged]
                if not rows:
                    continue
                card_h = 44 + len(rows) * ROW + 6
                ix, iy, iw = self._card(x, yy, left_w, card_h, group_titles.get(group))
                row = iy
                for name in rows:
                    self._cs2_cvar_row(ix, row, iw, name, merged, era)
                    row += ROW
                yy += card_h + 12
                total += card_h + 12
            return total

        n_rows = sum(len([n for n in names if n in merged]) for _g, names in groups)
        content_h = sum(44 + len([n for n in names if n in merged]) * ROW + 6 + 12
                        for _g, names in groups)
        ui.scroll_area("scroll:cs2", x, top + 34, left_w, ch - 130, content_h, content)

    def _cs2_cvar_row(self, x, y, w, name, cvars, era):
        th = self.th
        ui = self.ui
        meta = cs2.cvar_meta(name)
        label = cs2.cvar_label(name, self.lang)
        self._label(x, y, 120, label, literal=True, color=th.text)
        kind = meta.get("kind")
        value = cvars.get(name, meta.get("default", 0))
        if kind == "bool":
            new = self._toggle("cs2:" + name, x + 124, y + 1, bool(int(value)), None)
            if bool(int(value)) != new:
                cvars[name] = 1 if new else 0
                self._cs2_commit(cvars)
        elif kind == "enum":
            options = []
            if name == "cl_crosshairstyle":
                options = cs2.style_options(era)
                labels = [o[1] for o in options]
                values = [o[0] for o in options]
                idx = values.index(int(value)) if int(value) in values else 0
                sel = ui.combo("cs2:combo:" + name, x + 124, y + 1, w - 130, 28, labels, idx, item_h=28)
                if sel != idx:
                    cvars[name] = values[sel]
                    self._cs2_commit(cvars)
            else:
                options = cs2.enum_options(name, era)
                if options:
                    values = [o[0] for o in options]
                    labels = [o[1] if self.lang == "zh" else o[2] for o in options]
                    idx = values.index(int(value)) if int(value) in values else 0
                    sel = ui.combo("cs2:combo:" + name, x + 124, y + 1, w - 130, 28, labels,
                                   idx, item_h=28)
                    if sel != idx:
                        cvars[name] = values[sel]
                        self._cs2_commit(cvars)
                else:
                    new = ui.slider("cs2:" + name, x + 124, y, w - 190, float(value),
                                    float(meta.get("min", 0)), float(meta.get("max", 10)), step=1)
                    if int(new) != int(value):
                        cvars[name] = int(new)
                        self._cs2_commit(cvars)
        else:
            lo = float(meta.get("min", 0))
            hi = float(meta.get("max", 255))
            step = 1.0
            decimals = 0
            if kind == "float" and hi <= 64:
                step = 0.5
                decimals = 1
            new = ui.slider("cs2:" + name, x + 124, y, w - 190, float(value), lo, hi,
                            step=step, decimals=decimals)
            if abs(float(new) - float(value)) > 1e-6:
                cvars[name] = round(float(new), 2) if kind == "float" else int(round(new))
                self._cs2_commit(cvars)

    def _cs2_commit(self, cvars):
        self.cfg.cs2["cvars"] = cs2.normalise(cvars)
        self.touch()

    def _screen_height(self):
        try:
            from .. import gl_windows
            for mon in gl_windows.monitors():
                if mon["primary"]:
                    return float(mon["h"])
        except Exception:
            pass
        return 1080.0

    def _cs2_copy(self):
        cvars = cs2.merged(self.cfg.cs2.get("cvars") or {})
        text = cs2.console_text(cvars)
        if self.app is not None:
            self.app.copy_text(text)
        self.ui.toast(self.ui.t("copied"))

    def _cs2_paste(self):
        text = ""
        if self.app is not None:
            text = self.app.get_clipboard() or ""
        parsed = cs2.parse_console(text)
        if parsed:
            self.cfg.cs2["cvars"] = cs2.merged({**self.cfg.cs2.get("cvars", {}), **parsed})
            self.touch()
            self.ui.toast(self.ui.t("cs2_paste") + " ✓")
        else:
            self.ui.toast(self.ui.t("none"))

    def _cs2_apply(self):
        cvars = cs2.merged(self.cfg.cs2.get("cvars") or {})
        native = cs2.to_native(cvars, self._screen_height())
        target = self.active_native()
        for name in compat.FIELD_NAMES:
            setattr(target, name, getattr(native, name))
        for name in compat.EXTENDED_DEFAULTS:
            setattr(target, name, getattr(native, name))
        self.touch()
        self.ui.toast(self.ui.t("apply_done"))

    # ==================================================================
    # PAGE: spray
    # ==================================================================
    def _page_spray(self, cx, cy, cw, ch):
        th = self.th
        ui = self.ui
        x, top = self._page_header("nav_spray", "page_spray_sub")
        scfg = self.cfg.spray
        weapon = scfg.get("weapon") or "ak47"
        if not self.patterns.has_pattern(weapon):
            weapon = "ak47"
            scfg["weapon"] = weapon
        left_w = 552.0
        right_x = x + left_w + 16
        right_w = cw - (right_x - cx) - 24
        canvas_h = 430.0
        ui.card(right_x, top, right_w, canvas_h, None)
        ui.text("%s · %s" % (ui.t("weapon"), self.patterns.name(weapon, self.lang)),
                right_x + 16, top + 14, th.fs_h2, th.text, "bold")
        if self.preview is not None:
            from ..compat import color_to_rgb as _rgb
            from ..overlay import _aspect_stretch as _stretch
            try:
                from .. import gl_windows as _gl
                _fw, _fh = 1920, 1080
                for _m in _gl.monitors():
                    if _m["primary"]:
                        _fw, _fh = _m["w"], _m["h"]
                        break
            except Exception:
                _fw, _fh = 1920, 1080
            self.preview.spray_canvas(
                self.p, weapon, right_x + 12, top + 44,
                right_w - 24, canvas_h - 116,
                shots=int(scfg.get("bullets", 30)),
                compensation=bool(scfg.get("compensation")),
                scale=float(scfg.get("scale", 1.0)),
                style=str(scfg.get("line_style", "dotted")),
                trail_color=_rgb(scfg.get("trail_color", "#FF9E3D")),
                shot_color=_rgb(scfg.get("shot_color", "#FFD08A")),
                trail_width=float(scfg.get("trail_width", 1.2)),
                shot_size=float(scfg.get("shot_size", 3.2)),
                stretch=_stretch(scfg.get("aspect", "16:9"), _fw, _fh))
        info = self.patterns.weapon(weapon)
        dots = len(self.patterns.pattern(weapon))
        mag = info.get("mag") or "-"
        conf = info.get("confidence") or ""
        ui.text("%s %s  ·  %s %s  ·  %s" % (ui.t("mag_size"), mag,
                                            ui.t("shot_count"), dots, conf),
                right_x + 16, top + canvas_h - 66, th.fs_small, th.text_faint)
        ui.text_block(ui.t("compensation_hint"), right_x + 16, top + canvas_h - 52,
                      right_w - 32, th.fs_small, th.text_faint, line_gap=1.3)
        ui.text_block(ui.t("spray_calibrate"), right_x + 16, top + canvas_h + 8,
                      right_w - 32, th.fs_small, th.text_faint, line_gap=1.3)

        cats = self.patterns.categories()
        per_row = 4
        grid_rows = sum((len(ids) + per_row - 1) // per_row for _c, ids in cats)
        grid_h = 44 + len(cats) * 24 + grid_rows * 34 + 8

        def content(scroll):
            yy = top - scroll
            ix, iy, iw = self._card(x, yy, left_w, 690.0, "spray_card")
            adv_open = bool(self.cfg.ui.get("spray_advanced", False))
            scfg["show"] = self._toggle("sp:show", ix, iy, bool(scfg.get("show")),
                                      ui.t("show_on_screen"))
            row = iy + 44
            self._label(ix, row, 110, "spray_opacity")
            val = ui.slider("sp:opacity", ix + 112, row, iw - 210,
                            float(scfg.get("opacity", 210)), 10, 255, step=1)
            if int(val) != int(scfg.get("opacity", 210)):
                scfg["opacity"] = int(val)
                self.touch()
            row += ROW
            self._label(ix, row, 110, "shot_count")
            info_w = self.patterns.weapon(weapon) or {}
            mag = int(info_w.get("mag") or 0)
            have = len(self.patterns.pattern(weapon) or [])
            # the slider follows the real magazine capacity; when the chart has fewer
            # decoded shots the panel says so instead of silently capping the range
            max_shots = max(2, mag or have or 60)
            cur_shots = min(int(scfg.get("bullets", 30) or 30), max_shots)
            if cur_shots != int(scfg.get("bullets", 30) or 30):
                scfg["bullets"] = cur_shots
                self.touch()
            val = ui.slider("sp:shots", ix + 112, row, iw - 300,
                            float(cur_shots), 2, max_shots, step=1,
                            suffix=" / %d" % max_shots)
            if int(val) != cur_shots:
                scfg["bullets"] = int(val)
                self.touch()
            if have and have < max_shots and int(scfg.get("bullets", cur_shots)) > have:
                ui.text(ui.t("shot_data_only") % have, ix, row + 22, th.fs_small,
                        th.warning)
            row += ROW
            self._label(ix, row, 110, "profile_offset_x")
            val = ui.slider("sp:ox", ix + 112, row, iw - 300, float(scfg.get("offset_x", 0)),
                            -900, 900, step=10)
            if int(val) != int(scfg.get("offset_x", 0)):
                scfg["offset_x"] = int(val)
                self.touch()
            row += ROW
            self._label(ix, row, 110, "profile_offset_y")
            val = ui.slider("sp:oy", ix + 112, row, iw - 300, float(scfg.get("offset_y", 0)),
                            -900, 900, step=10)
            if int(val) != int(scfg.get("offset_y", 0)):
                scfg["offset_y"] = int(val)
                self.touch()
            row += ROW
            if ui.button("sp:offzero", ix + iw - 160, row - 6, 160, 26,
                         ui.t("offset_reset")):
                scfg["offset_x"] = 0
                scfg["offset_y"] = 0
                scfg.setdefault("weapon_offset", {}).pop(weapon, None)
                self.touch()
            row += ROW
            self._label(ix, row, 110, "spray_aspect")
            aspects = ["auto", "16:9", "16:10", "21:9", "4:3s", "4:3b", "5:4s"]
            akeys = ["aspect_auto", "aspect_16_9", "aspect_16_10", "aspect_21_9",
                     "aspect_4_3s", "aspect_4_3b", "aspect_5_4"]
            from ..overlay import normalize_aspect as _norm_aspect
            try:
                from .. import gl_windows as _gl2
                _sw, _sh = 1920, 1080
                for _m in _gl2.monitors():
                    if _m["primary"]:
                        _sw, _sh = int(_m["w"]), int(_m["h"])
                        break
            except Exception:
                _sw, _sh = 1920, 1080
            raw_aspect = str(scfg.get("aspect", "auto") or "auto").strip().lower()
            auto_mode = raw_aspect in ("auto", "", "\u81ea\u52a8")
            cur_aspect = _norm_aspect(raw_aspect, _sw, _sh)
            labels = [ui.t(k) for k in akeys]
            # in auto mode the detected ratio is shown next to the option
            shown_key = {"16:9": "16:9", "16:10": "16:10", "21:9": "21:9",
                         "4:3s": "4:3", "4:3b": "4:3", "5:4s": "5:4"}.get(
                             cur_aspect, cur_aspect)
            labels[0] = "%s · %s" % (labels[0], shown_key)
            if auto_mode:
                ai = 0
            else:
                ai = aspects.index(cur_aspect) if cur_aspect in aspects else 0
                if ai == 0:
                    ai = 1
            sel = ui.combo("sp:aspect", ix + 112, row - 3, min(240.0, iw - 130), 30,
                           labels, ai)
            if sel != ai:
                scfg["aspect"] = aspects[sel]
                self.touch()
            row += ROW
            self._label(ix, row, 132, "spray_trail_color")
            col = ui.color_button("sp:trailcol", ix + 136, row - 2, 150, 28,
                                  scfg.get("trail_color", "#FF9E3D"))
            if col.upper() != str(scfg.get("trail_color", "#FF9E3D")).upper():
                scfg["trail_color"] = col.upper()
                self.touch()
            self._label(ix + 268, row, 96, "spray_shot_color")
            col2 = ui.color_button("sp:shotcol", ix + 366, row - 2, 130, 28,
                                   scfg.get("shot_color", "#FFD08A"))
            if col2.upper() != str(scfg.get("shot_color", "#FFD08A")).upper():
                scfg["shot_color"] = col2.upper()
                self.touch()
            row += ROW
            self._label(ix, row, 132, "spray_trail_width")
            tw = ui.slider("sp:tw", ix + 136, row, 190, float(scfg.get("trail_width", 1.2)),
                           0.0, 8.0, step=0.1, decimals=1)
            if abs(float(tw) - float(scfg.get("trail_width", 1.2))) > 1e-6:
                scfg["trail_width"] = round(float(tw), 2)
                self.touch()
            row += ROW
            self._label(ix, row, 132, "spray_shot_size")
            ss = ui.slider("sp:ss", ix + 136, row, iw - 250, float(scfg.get("shot_size", 3.2)),
                           0.5, 10.0, step=0.1, decimals=1)
            if abs(float(ss) - float(scfg.get("shot_size", 3.2))) > 1e-6:
                scfg["shot_size"] = round(float(ss), 2)
                self.touch()
            row += ROW
            self._label(ix, row, 132, "spray_line_style")
            styles = ["dotted", "solid", "dots", "hidden"]
            skeys = ["style_dotted", "style_solid", "style_dots", "style_hidden"]
            cur_style = str(scfg.get("line_style", "dotted")).lower()
            si2 = styles.index(cur_style) if cur_style in styles else 0
            sel2 = ui.segmented("sp:lstyle", ix + 136, row - 2, iw - 250, 30,
                                [ui.t(k) for k in skeys], si2)
            if sel2 != si2:
                scfg["line_style"] = styles[sel2]
                self.touch()
            row += ROW
            scfg["trail"] = self._toggle("sp:trail", ix, row, bool(scfg.get("trail", True)),
                                       ui.t("trail"))
            scfg["compensation"] = self._toggle("sp:comp", ix + 250, row,
                                              bool(scfg.get("compensation")),
                                              ui.t("compensation"))
            row += ROW
            # ---- follow the weapon CS2 reports through Game State Integration ----
            scfg["auto_weapon"] = self._toggle("sp:auto_w", ix, row,
                                              bool(scfg.get("auto_weapon", True)),
                                              ui.t("spray_auto_weapon"))
            gsi_note = ""
            gsi_need_setup = False
            try:
                from .. import gsi as _gsi
                _dirs, _installed = _gsi.cfg_status()
                if not _dirs:
                    gsi_note = ui.t("gsi_missing")
                elif not _installed:
                    gsi_note = ui.t("gsi_setup")
                    gsi_need_setup = True
                    if ui.button("sp:gsi_setup", ix + 250, row - 2, 150, 26,
                                 ui.t("gsi_setup")):
                        if _gsi.install_config():
                            gsi_note = ""
                            self._toast(ui.t("gsi_setup") + " ✓")
                elif _gsi.STATE.fresh():
                    live = _gsi.STATE.weapon
                    sid = _gsi.STATE.spray_id()
                    if sid is None:
                        gsi_note = ui.t("gsi_nopattern") % live
                    else:
                        gsi_note = ui.t("gsi_live") % (
                            self.patterns.short_name(sid), live)
                else:
                    gsi_note = ui.t("gsi_none")
            except Exception:
                gsi_note = ""
            row += ROW
            if gsi_note:
                ui.text(gsi_note, ix, row, th.fs_small,
                        th.warning if ("没有" in gsi_note or "未" in gsi_note) else th.text_faint,
                        max_width=iw)
            row += 18
            adv_label = ("- " if adv_open else "+ ") + ui.t("advanced")
            row += ROW
            try:
                from .. import winstate as _ws
                _game, _fso_off = _ws.status()
                if _fso_off:
                    _fs_state = ui.t("fix_fullscreen_bad")
                elif _game and _game["fullscreen"]:
                    _fs_state = ui.t("fix_fullscreen_ok")
                else:
                    _fs_state = ui.t("fix_fullscreen_info")
            except Exception:
                _fso_off = False
                _fs_state = ""
            if ui.button("fix:fullscreen", ix + iw - 190, row - 6, 190, 26,
                         ui.t("fix_fullscreen_btn")):
                _app = getattr(self, "app", None)
                if _app is not None and hasattr(_app, "_fix_fullscreen"):
                    _app._fix_fullscreen()
                else:
                    try:
                        from .. import winstate as _ws2
                        _ws2.enable_fso()
                    except Exception:
                        pass
            if _fs_state:
                ui.text(_fs_state, ix, row, th.fs_small,
                        th.warning if _fso_off else th.text_faint,
                        max_width=iw - 210)
            row += ROW
            if ui.button("sp:adv", ix, row, 180, 30, adv_label):
                adv_open = not adv_open
                self.cfg.ui["spray_advanced"] = adv_open
                self.touch()
            adv_h = 0.0
            if adv_open:
                yy_adv = yy + 690.0 + 12
                ax, ay, aw = self._card(x, yy_adv, left_w, 470.0, "advanced")
                try:
                    from .. import gl_windows as _gl
                    screen_h = mon_h = 1080
                    for _mon in _gl.monitors():
                        if _mon["primary"]:
                            screen_h = int(_mon["h"])
                            break
                except Exception:
                    screen_h = 1080
                base_pct = float(scfg.get("height_pct", 0.0644) or 0.0644)
                self._label(ax, ay, 132, "adv_global_scale")
                # the slider edits the fraction of the screen height directly, so the
                # number means "how big the whole spray looks on this screen"
                pct_now = base_pct * float(scfg.get("scale", 1.0) or 1.0)
                val = ui.slider("sp:scale", ax + 136, ay, aw - 250, pct_now * 100.0,
                                1.0, 30.0, step=0.1, decimals=1, suffix="%")
                if abs(val / 100.0 - pct_now) > 1e-6:
                    scfg["height_pct"] = round(float(val) / 100.0, 5)
                    scfg["scale"] = 1.0
                    self.touch()
                    pct_now = float(val) / 100.0
                gpx = int(round(screen_h * pct_now))
                ui.text(ui.t("spray_size_px") % (gpx, screen_h), ax + 136, ay + 20,
                        th.fs_small, th.text_faint)
                ay += ROW + 8
                # saved default sizes: every revision can be restored with one click
                hist = scfg.get("size_history")
                if isinstance(hist, list) and hist:
                    self._label(ax, ay, 132, "adv_size_defaults")
                    n_hist = min(3, len(hist))
                    bw2 = max(90.0, min(190.0, (aw - 150) / n_hist - 8))
                    for hi2 in range(n_hist):
                        rev = hist[hi2] if isinstance(hist[hi2], dict) else {}
                        try:
                            hp2 = float(rev.get("height_pct") or 0.0)
                            sc2 = float(rev.get("scale") or 1.0)
                        except (TypeError, ValueError):
                            hp2, sc2 = 0.0, 1.0
                        active2 = abs(hp2 - base_pct) < 1e-5
                        label2 = "%s %.1f%%" % (rev.get("label") or "", hp2 * 100.0)
                        if ui.button("sp:sizehist:%d" % hi2, ax + 136 + hi2 * (bw2 + 8),
                                     ay - 3, bw2, 26, label2,
                                     "primary" if active2 else None):
                            scfg["height_pct"] = round(hp2, 5)
                            scfg["scale"] = round(sc2, 3)
                            tbl2 = rev.get("weapon_scale")
                            if isinstance(tbl2, dict) and tbl2:
                                # never wipe the calibration with an empty snapshot
                                scfg["weapon_scale"] = dict(tbl2)
                            self.touch()
                    ay += ROW + 8
                table = scfg.get("weapon_scale")
                if not isinstance(table, dict):
                    table = scfg["weapon_scale"] = {}
                pw = float(table.get(weapon, 1.0) or 1.0)
                self._label(ax, ay, 132, "adv_weapon_scale")
                val = ui.slider("sp:pw", ax + 136, ay, aw - 330, pw,
                                0.3, 3.0, step=0.01, decimals=2, suffix="x")
                if abs(val - pw) > 1e-6:
                    table[weapon] = round(float(val), 3)
                    self.touch()
                    pw = float(val)
                if ui.button("sp:pwreset", ax + aw - 152, ay - 3, 152, 26,
                             ui.t("adv_reset")):
                    changed_reset = False
                    if weapon in table:
                        table.pop(weapon, None)
                        changed_reset = True
                    ocfg_reset = scfg.get("weapon_offset")
                    if isinstance(ocfg_reset, dict) and weapon in ocfg_reset:
                        ocfg_reset.pop(weapon, None)
                        changed_reset = True
                    mir_reset = scfg.get("weapon_mirror")
                    if isinstance(mir_reset, dict) and weapon in mir_reset:
                        mir_reset.pop(weapon, None)
                        changed_reset = True
                    if changed_reset:
                        self.touch()
                    pw = 1.0
                ui.text("%s  %d px" % (self.patterns.short_name(weapon),
                                       int(round(gpx * pw))),
                        ax + 136, ay + 20, th.fs_small, th.text_faint)
                ay += ROW + 8
                otab = scfg.get("weapon_offset")
                if not isinstance(otab, dict):
                    otab = scfg["weapon_offset"] = {}
                pair = otab.get(weapon) or [0, 0]
                try:
                    cur_dx, cur_dy = float(pair[0] or 0), float(pair[1] or 0)
                except (TypeError, ValueError, IndexError):
                    cur_dx = cur_dy = 0.0
                self._label(ax, ay, 132, "adv_weapon_offset")
                self.p.text("X", ax + 136, ay + 6, th.fs_small, th.text_faint)
                dx = ui.slider("sp:wdx", ax + 156, ay, (aw - 240) * 0.5, cur_dx,
                               -200, 200, step=1)
                if int(dx) != int(cur_dx):
                    cur_dx = float(int(dx))
                    otab[weapon] = [int(cur_dx), int(cur_dy)]
                    self.touch()
                self.p.text("Y", ax + 168 + (aw - 240) * 0.5, ay + 6, th.fs_small,
                            th.text_faint)
                dy = ui.slider("sp:wdy", ax + 188 + (aw - 240) * 0.5, ay,
                               (aw - 240) * 0.5, cur_dy, -200, 200, step=1)
                if int(dy) != int(cur_dy):
                    cur_dy = float(int(dy))
                    otab[weapon] = [int(cur_dx), int(cur_dy)]
                    self.touch()
                ay += ROW
                self._label(ax, ay, 132, "adv_anchor")
                modes = ["first", "mean"]
                mkeys = ["adv_anchor_first", "adv_anchor_mean"]
                cur_mode = str(scfg.get("center_mode", "first")).lower()
                mi = 0 if cur_mode not in ("mean", "centre", "center") else 1
                sel = ui.segmented("sp:anchor", ax + 136, ay - 2, aw - 250, 30,
                                   [ui.t(k) for k in mkeys], mi)
                if sel != mi:
                    scfg["center_mode"] = modes[sel]
                    self.touch()
                ay += ROW
                scfg["show_anchor"] = self._toggle("sp:anchor_mark", ax, ay,
                                                   bool(scfg.get("show_anchor")),
                                                   ui.t("adv_show_anchor"))
                ui.text(ui.t("adv_anchor_tip"), ax + 250, ay + 6, th.fs_small,
                        th.text_faint, max_width=aw - 250)
                mtab = scfg.get("weapon_mirror")
                if not isinstance(mtab, dict):
                    mtab = scfg["weapon_mirror"] = {}
                mir = self._toggle("sp:mirror", ax, ay, bool(mtab.get(weapon)),
                                   ui.t("adv_mirror"))
                if mir != bool(mtab.get(weapon)):
                    if mir:
                        mtab[weapon] = True
                    else:
                        mtab.pop(weapon, None)
                ay += ROW + 4
                adjusted = sorted(k for k, v in table.items()
                                  if abs(float(v or 1.0) - 1.0) > 1e-4)
                if adjusted:
                    names = ", ".join("%s x%.2f" % (self.patterns.short_name(k),
                                                    float(table[k]))
                                      for k in adjusted[:8])
                    ui.text(ui.t("adv_adjusted") % names, ax, ay, th.fs_small,
                            th.text_faint, max_width=aw)
                else:
                    ui.text(ui.t("adv_no_adjust"), ax, ay, th.fs_small,
                            th.text_faint, max_width=aw)
                adv_h = 482.0
            # weapon grid
            yy2 = yy + 690.0 + 12 + adv_h
            ix2, iy2, iw2 = self._card(x, yy2, left_w, grid_h, "weapon")
            # 1) input pass
            cells = []          # (wid, bx, by)
            gy = iy2
            clicked_wid = None
            for cat, ids in cats:
                gy += 24
                bw = (iw2 - (per_row - 1) * 6) / per_row
                for index, wid in enumerate(ids):
                    bx = ix2 + (index % per_row) * (bw + 6)
                    by = gy + (index // per_row) * 34
                    cells.append((wid, bx, by))
                    if ui.pressed_now(bx, by, bw, 30):
                        clicked_wid = wid
                gy += ((len(ids) + per_row - 1) // per_row) * 34 + 6
            if clicked_wid and clicked_wid != weapon:
                scfg["weapon"] = clicked_wid
                try:
                    _info = self.patterns.weapon(clicked_wid) or {}
                    _mag = int(_info.get("mag") or 0)
                    _have = len(self.patterns.pattern(clicked_wid) or [])
                    scfg["bullets"] = max(2, _mag or _have or 30)
                except Exception:
                    pass
                self.touch()
            # 2) retained drawing pass (re-read: the click may have changed it)
            grid_weapon = scfg.get("weapon") or weapon
            hovered = tuple(w for (w, bx, by) in cells if ui._in(bx, by, 200, 30))
            sig = (grid_weapon, hovered, round(yy2, 1), round(iw2, 1))
            with self.p.cached_block("spray:grid", sig):
                gy = iy2
                for cat, ids in cats:
                    ui.text(strings_cat(cat, self.lang), ix2, gy, th.fs_small,
                            th.text_faint)
                    gy += 24
                    bw = (iw2 - (per_row - 1) * 6) / per_row
                    lh = self.p.line_height(th.fs_small)
                    for index, wid in enumerate(ids):
                        bx = ix2 + (index % per_row) * (bw + 6)
                        by = gy + (index // per_row) * 34
                        selected = wid == grid_weapon
                        hov = wid in hovered
                        fill = (alpha(th.accent_rgb, 0.85) if selected
                                else alpha((1, 1, 1), 0.075 if hov else 0.045))
                        self.p.rect(bx, by, bw, 30, 7, fill=fill,
                                    border=alpha(th.accent_rgb, 0.6) if selected else th.hair,
                                    border_w=1)
                        ui.text(self.patterns.short_name(wid), bx + bw * 0.5,
                                by + (30 - lh) * 0.5, th.fs_small,
                                th.text if selected else th.text_dim,
                                "bold" if selected else "regular", align="center",
                                max_width=bw - 8)
                    gy += ((len(ids) + per_row - 1) // per_row) * 34 + 6
            return 690.0 + 12 + (482.0 if self.cfg.ui.get('spray_advanced') else 0.0) + grid_h + 12

        ui.scroll_area("scroll:spray", x, top, left_w, ch - 100,
                       690.0 + 12 + (482.0 if self.cfg.ui.get('spray_advanced') else 0.0) + grid_h + 12, content)

    # ==================================================================
    # PAGE: multi
    # ==================================================================
    def _page_multi(self, cx, cy, cw, ch):
        th = self.th
        ui = self.ui
        x, top = self._page_header("nav_multi", "page_multi_sub", show_save=False)
        if ui.button("multi:add", x + cw - 48 - 140, top - 2, 140, 30, ui.t("add_crosshair"),
                     "primary", icon_name="plus"):
            if len(self.cfg.profiles) < 7:
                self.cfg.add_profile(self.cfg.primary)
                self.cfg.active_profile = len(self.cfg.all_profiles()) - 1
                self.touch()
                ui.toast(ui.t("add_crosshair"))
        profiles = self.profiles()
        card_h = 128.0
        note_h = 64.0
        total = len(profiles) * (card_h + 12) + note_h + 20

        def content(scroll):
            yy = top - scroll
            for index, prof in enumerate(profiles):
                native = prof.native if index > 0 else self.cfg.primary
                is_primary = index == 0
                selected = index == self.active_index()
                ix, iy, iw = self._card(x, yy, cw - 48, card_h, None,
                                        accent=th.accent_v if selected else None)
                self.p.rect(x, yy, 4, card_h, (2, 0, 0, 2),
                            fill=alpha(th.accent_rgb, 0.9 if selected else 0.15))
                # enable + name
                enabled = native.enabled if is_primary else prof.enabled
                key = "main" if is_primary else prof.uid
                new_enabled = self._toggle("multi:en:" + key, ix, iy, enabled, None)
                if new_enabled != enabled:
                    if is_primary:
                        native.enabled = new_enabled
                    else:
                        prof.enabled = new_enabled
                    self.touch()
                name = ui.t("primary_crosshair") if is_primary else (prof.name or "Crosshair")
                ui.text(name, ix + 60, iy, th.fs_h2, th.text, "bold")
                ui.text(native.style_label(self.lang) + " · " + native.color.upper(),
                        ix + 60, iy + 20, th.fs_small, th.text_faint)
                if is_primary:
                    chip_w = self.p.measure(ui.t("primary"), th.fs_small) + 20
                    self.p.rect(ix + 60 + self.p.measure(name, th.fs_h2, "bold") + 10, iy + 2,
                                chip_w, 20, 10, fill=alpha(th.success[:3], 0.16),
                                border=alpha(th.success[:3], 0.35), border_w=1)
                    ui.text(ui.t("primary"),
                            ix + 60 + self.p.measure(name, th.fs_h2, "bold") + 10 + chip_w * 0.5,
                            iy + 4, th.fs_small, th.success, align="center")
                # preview swatch
                if self.preview is not None:
                    self.preview.crosshair_canvas(self.p, native, ix + iw - 226, iy - 2, 92, 92,
                                                  zoom=1.6, bg="dark")
                # buttons
                bx = ix + iw - 122
                if ui.button("multi:edit:" + key, bx, iy, 118, 30,
                             ui.t("edit") if selected else ui.t("edit"), "soft", icon_name="edit"):
                    self.cfg.active_profile = index
                    self.page = "crosshair"
                    self.cfg.ui["tab"] = "crosshair"
                    self.touch()
                if not is_primary:
                    if ui.button("multi:dup:" + key, bx, iy + 38, 56, 28, ui.t("duplicate"),
                                 "ghost"):
                        clone = self.cfg.add_profile(native, (prof.name or "") + " +")
                        self.cfg.active_profile = len(self.cfg.all_profiles()) - 1
                        self.touch()
                    if ui.button("multi:del:" + key, bx + 62, iy + 38, 56, 28, ui.t("delete"),
                                 "danger"):
                        self.cfg.remove_profile(index)
                        self.touch()
                # placement controls for extra profiles
                if not is_primary:
                    row = iy + 52
                    self._label(ix + 60, row, 70, "profile_offset_x")
                    val = ui.slider("multi:ox:" + key, ix + 130, row, 150, prof.offset_x,
                                    -1200, 1200, step=4)
                    if int(val) != prof.offset_x:
                        prof.offset_x = int(val)
                        self.touch()
                    self._label(ix + 300, row, 60, "profile_offset_y")
                    val = ui.slider("multi:oy:" + key, ix + 366, row, 130, prof.offset_y,
                                    -900, 900, step=4)
                    if int(val) != prof.offset_y:
                        prof.offset_y = int(val)
                        self.touch()
                    self._label(ix + 520, row, 40, "profile_scale")
                    val = ui.slider("multi:sc:" + key, ix + 566, row, 90, prof.scale,
                                    0.2, 3.0, step=0.05, decimals=2)
                    if abs(val - prof.scale) > 1e-6:
                        prof.scale = val
                        self.touch()
                    name_field = ui.text_field("multi:name:" + key, ix + 60, iy + 84, 240, 28,
                                               prof.name, max_len=18,
                                               placeholder=ui.t("profile_name"))
                    if name_field != prof.name:
                        prof.name = name_field
                        self.touch()
                yy += card_h + 12
            # note
            ix, iy, iw = self._card(x, yy, cw - 48, note_h, None)
            ui.text(ui.t("multi_note"), ix, iy, th.fs_small, th.text_faint, max_width=iw)
            return (yy + note_h) - (top - scroll)

        ui.scroll_area("scroll:multi", x, top, cw - 48, ch - 130, total, content)

    # ==================================================================
    # PAGE: settings
    # ==================================================================
    def _page_settings(self, cx, cy, cw, ch):
        th = self.th
        ui = self.ui
        x, top = self._page_header("nav_settings", "page_settings_sub", show_save=True)
        left_w = 552.0
        right_x = x + left_w + 16
        right_w = cw - (right_x - cx) - 24
        hk_rows = (
            ("open_settings", "hk_open_settings"),
            ("quit", "hk_quit"),
            ("toggle_crosshair", "hk_toggle_crosshair"),
            ("toggle_spray", "hk_toggle_spray"),
            ("next_profile", "hk_next_profile"),
            ("spray_step", "hk_spray_step"),
            ("reload", "hk_reload"),
        )
        cards = []
        cards.append(("hotkeys", 48 + len(hk_rows) * 38, "section_hotkeys"))
        cards.append(("overlay", 48 + 5 * 38, "section_overlay"))
        cards.append(("general", 48 + 2 * 38, "section_general"))
        cards.append(("config", 48 + 4 * 40, "section_config"))
        total = sum(c[1] + 12 for c in cards)

        def content(scroll):
            yy = top - scroll
            for kind, card_h, title in cards:
                ix, iy, iw = self._card(x, yy, left_w, card_h, title)
                if kind == "hotkeys":
                    row = iy
                    for field, label_key in hk_rows:
                        self._label(ix, row, 150, label_key)
                        chord = ui.key_capture("hk:" + field, ix + 160, row, iw - 170, 28,
                                               self.cfg.hotkeys.get(field, ""))
                        if chord != self.cfg.hotkeys.get(field):
                            self.cfg.hotkeys[field] = chord
                            self.touch()
                        row += 38
                elif kind == "overlay":
                    row = iy
                    ocfg = self.cfg.overlay
                    ocfg["grid"] = self._toggle("ov:grid", ix, row, bool(ocfg.get("grid")),
                                             ui.t("overlay_grid"))
                    row += 38
                    self._label(ix, row, 150, "overlay_grid_step")
                    val = ui.slider("ov:step", ix + 160, row, iw - 240, float(ocfg.get("grid_step", 128)),
                                    16, 512, step=8)
                    if int(val) != int(ocfg.get("grid_step", 128)):
                        ocfg["grid_step"] = int(val)
                        self.touch()
                    row += 38
                    self._label(ix, row, 150, "overlay_grid_alpha")
                    val = ui.slider("ov:alpha", ix + 160, row, iw - 240,
                                    float(ocfg.get("grid_alpha", 34)), 4, 160, step=2)
                    if int(val) != int(ocfg.get("grid_alpha", 34)):
                        ocfg["grid_alpha"] = int(val)
                        self.touch()
                    row += 38
                    ocfg["center_marker"] = self._toggle("ov:center", ix, row,
                                                      bool(ocfg.get("center_marker")),
                                                      ui.t("overlay_center"))
                    row += 38
                    ocfg["safe_zone"] = self._toggle("ov:safe", ix, row,
                                                  bool(ocfg.get("safe_zone")),
                                                  ui.t("overlay_safe"))
                elif kind == "general":
                    row = iy
                    self._label(ix, row, 150, "language")
                    langs = ["中文", "English"]
                    cur = 0 if self.lang == "zh" else 1
                    sel = ui.segmented("gen:lang", ix + 160, row - 2, 200, 28, langs, cur)
                    if sel != cur:
                        self.cfg.ui["language"] = "zh" if sel == 0 else "en"
                        self.lang = self.cfg.ui["language"]
                        ui.lang = self.lang
                        self.touch()
                    row += 38
                    self._label(ix, row, 150, "accent")
                    ax = ix + 160
                    for color_hex, _name in ACCENT_CHOICES:
                        hover, _a, clicked, _p = ui._hit("gen:accent:" + color_hex,
                                                         ax, row, 26, 26)
                        rgb = hex_to_rgb(color_hex)
                        ring = alpha((1, 1, 1), 0.9) if self.th.accent.upper() == color_hex.upper() else alpha((0, 0, 0), 0.3)
                        self.p.rect(ax - 2, row - 2, 30, 30, 9, border=ring, border_w=2)
                        self.p.rect(ax, row, 26, 26, 8, fill=alpha(rgb, 1.0))
                        if clicked:
                            self.cfg.ui["accent"] = color_hex
                            self.th.with_accent(color_hex)
                            self.touch()
                        ax += 34
                elif kind == "config":
                    row = iy
                    ui.text(ui.t("config_file"), ix, row, th.fs_small, th.text_faint)
                    ui.text(self.cfg.path, ix, row + 18, th.fs_small, th.text,
                            max_width=iw)
                    row += 48
                    bw = (iw - 16) / 3.0
                    if ui.button("cfg:folder", ix, row, bw - 8, 30, ui.t("open_folder"),
                                 "ghost", icon_name="folder"):
                        if self.app is not None:
                            self.app.open_config_folder()
                    if ui.button("cfg:reload", ix + bw, row, bw - 8, 30, ui.t("reload_config"),
                                 "ghost", icon_name="refresh"):
                        if self.app is not None:
                            self.app.reload_config()
                        ui.toast(ui.t("reloaded"))
                    if ui.button("cfg:imp", ix + bw * 2, row, bw - 8, 30, ui.t("import_cs"),
                                 "ghost", icon_name="copy"):
                        if self.app is not None:
                            self.app.import_cs_config()
                        ui.toast(ui.t("loaded"))
                yy += card_h + 12
            return total

        ui.scroll_area("scroll:settings", x, top, left_w, ch - 130, total, content)
        # right: GPU + about
        gpu = getattr(self.app, "gpu_info", {}) or {}
        card_h = 250.0
        ix, iy, iw = self._card(right_x, top, right_w, card_h, "section_gpu",
                                accent=th.success if gpu.get("nvidia") else th.warning)
        rows = (
            ("gpu_renderer", gpu.get("renderer", "-")),
            ("gpu_vendor", gpu.get("vendor", "-")),
            ("gl_version", gpu.get("gl_version", "-")),
            ("gpu_compute", ui.t("gpu_compute_ok") if gpu.get("compute") else "-"),
            ("startup_time", "%.0f %s" % (getattr(self.app, "startup_ms", 0.0), ui.t("milliseconds"))),
            ("frame_time", "%.1f %s" % (getattr(self.app, "first_frame_ms", 0.0), ui.t("milliseconds"))),
        )
        row = iy
        for key, value in rows:
            ui.text(ui.t(key), ix, row, th.fs_small, th.text_faint)
            ui.text(str(value), ix, row + 16, th.fs_small, th.text, max_width=iw)
            row += 38
        about_h = 196.0
        iy2 = top + card_h + 12
        ix2, iy2, iw2 = self._card(right_x, iy2, right_w, about_h, "about_title")
        ui.text_block(ui.t("about_text"), ix2, iy2, iw2, th.fs_small, th.text_dim,
                      line_gap=1.5)
        ui.text("%s %s" % (ui.t("version"), getattr(self.app, "version", "1.0.0")),
                ix2, iy2 + 86, th.fs_small, th.text_faint)
        if not gpu.get("nvidia"):
            ui.text_block(ui.t("gpu_hint"), ix2, iy2 + 108, iw2, th.fs_small, th.warning,
                          line_gap=1.4)


def strings_cat(cat, lang):
    from ..spray import ZH_CATEGORY
    if lang == "zh":
        return ZH_CATEGORY.get(cat, cat)
    return cat.upper()
