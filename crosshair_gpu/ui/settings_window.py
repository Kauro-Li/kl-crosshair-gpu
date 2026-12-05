"""The frameless, GPU-rendered settings window."""
from __future__ import annotations

import os
import time

from .. import gl_windows, platform
from ..log import log, log_exc
from ..spray import shared as spray_shared
from .app_ui import MARGIN, PANEL_H, PANEL_W, SettingsUI
from .font import FontAtlas
from .input import Input
from .painter import Painter
from .preview import Previewers
from .theme import Theme


class SettingsWindow(object):
    def __init__(self, app, cfg, assets_dir, theme=None, lang="zh"):
        self.app = app
        self.cfg = cfg
        self.assets_dir = assets_dir
        self.theme = theme or Theme(cfg.ui.get("accent", "#3D7BFF"))
        self.lang = lang
        self.visible = True
        self.closed = False
        self._first_present = True
        self._anchor = None
        self._win_pos = (0, 0)
        scale = gl_windows.primary_scale()
        # never build a window that is larger than the usable desktop: on a
        # 1080p screen at 150 % (or a VM guest at 175 %) the nominal 1180x800
        # logical panel would not fit, so shrink the UI scale instead
        try:
            for mon in gl_windows.monitors():
                if mon["primary"]:
                    avail_w = max(640, mon["work_w"] - 32)
                    avail_h = max(480, mon["work_h"] - 32)
                    scale = min(scale,
                                avail_w / float(PANEL_W + MARGIN * 2),
                                avail_h / float(PANEL_H + MARGIN * 2))
                    break
        except Exception:
            pass
        scale = max(0.75, scale)
        self.scale = scale
        win_w = int(round((PANEL_W + MARGIN * 2) * scale))
        win_h = int(round((PANEL_H + MARGIN * 2) * scale))
        log("settings: ui scale %.3f -> window %dx%d", scale, win_w, win_h)
        pos = self._initial_position(win_w, win_h)
        self.window = gl_windows.GLWindow(
            win_w, win_h, title="KL Crosshair Settings", transparent=True,
            decorated=False, resizable=False, position=pos, vsync=True, visible=False,
            floating=False)
        platform.make_ui_window(self.window.win, rounded=True)
        # defensive: make sure a previously pass-through window is interactive again
        try:
            self.window.set_passthrough(False)
        except Exception:
            pass
        ico = os.path.join(assets_dir, "app.ico")
        if os.path.isfile(ico):
            platform.apply_window_icon(self.window.win, ico)
        self.input = Input(self.window)
        self.atlas = FontAtlas(assets_dir)
        self.painter = Painter(self.window.ctx, self.atlas, scale)
        self.previewers = Previewers(self.window.ctx, self.window.mgl,
                                     spray_shared(assets_dir))
        self.ui = SettingsUI(self.painter, self.input, self.theme, cfg, app,
                             self.previewers, lang)
        self._frame_count = 0
        self._last_interaction = time.perf_counter()
        self._content_hash = None
        self._hash_changes = 0
        self._diag_t = time.perf_counter()
        self._force_frames = 3
        self._invalidate = True
        self._was_iconified = False
        self._awake_until = 0.0

    # ------------------------------------------------------------------
    def _initial_position(self, w, h):
        try:
            for mon in gl_windows.monitors():
                if mon["primary"]:
                    x = mon["work_x"] + (mon["work_w"] - w) // 2
                    y = mon["work_y"] + (mon["work_h"] - h) // 2
                    return (max(mon["work_x"], x), max(mon["work_y"], y))
        except Exception:
            pass
        return (120, 90)

    # ------------------------------------------------------------------
    def invalidate(self):
        """Request one repaint (config change, window restored, ...)."""
        self._invalidate = True

    def needs_frame(self):
        now = time.perf_counter()
        if self._force_frames > 0 or self._invalidate:
            return True
        if now < self._awake_until:
            return True
        if self.input is not None:
            if getattr(self.input, "has_pending", lambda: False)():
                # stay awake briefly so a burst of messages is processed together
                self._awake_until = now + 0.12
                return True
            if self.input.any_activity():
                self._awake_until = now + 0.12
                return True
        try:
            if self.ui is not None and self.ui.busy():
                return True
        except Exception:
            return True
        return False

    def frame(self, dt):
        """Build and present one frame.  Returns True if another is needed soon."""
        if not self.visible or self.closed:
            return False
        if not self.needs_frame():
            return False                     # idle: no CPU work at all
        self._invalidate = False
        if self._force_frames > 0:
            self._force_frames -= 1
        self.input.new_frame()
        wnd = self.window
        iconified = bool(wnd.is_iconified())
        if iconified != self._was_iconified:
            self._was_iconified = iconified
            if not iconified:
                # the driver may have dropped the surface: repaint a few frames
                self._force_frames = 3
                self._invalidate = True
        if iconified:
            return False
        # the overlay shares the thread and may have made its own context current
        # right before this frame -- always bind ours before drawing
        wnd.make_current()
        if wnd.should_close():
            # taskbar 'close window' / Alt+F4 -> quit the whole app
            self.closed = True
            if self.app is not None:
                self.app.quit()
            return False
        fb = wnd.framebuffer_size()
        if fb[0] <= 0 or fb[1] <= 0:
            return False
        try:
            self.painter.begin(fb[0], fb[1])
            signals = self.ui.draw(dt)
        except Exception:
            log_exc("settings: frame")
            return False
        # window management
        move_to = signals.get("move_to")
        if move_to:
            wnd.set_position(int(move_to[0]), int(move_to[1]))
        if signals.get("close"):
            # 'x' quits the whole app (the overlay goes away too), like the C# build
            self.closed = True
            if self.app is not None:
                self.app.quit()
            return False
        if signals.get("minimize"):
            # real minimise: the window keeps its taskbar button so it can be restored
            wnd.iconify()
            return True
        if self.input.scroll or self.input.pressed[0]:
            self._last_interaction = time.perf_counter()
        # always present: skipping frames made the panel go blank after the
        # window was minimised/restored (the surface is not restored by the driver)
        wnd.swap()
        if self._first_present and not wnd.shown:
            self._first_present = False
            self._force_frames = 3
            wnd.show(activate=True)
            platform.raise_window(wnd.native())
            try:
                self.painter.begin(fb[0], fb[1])
                self.ui.draw(dt)
                self.painter.flush()
                wnd.swap()
            except Exception:
                log_exc("settings: first present")
        self._frame_count += 1
        self._diagnostics(wnd)
        return True

    def _content_hash_now(self):
        try:
            p = self.painter
            return hash(bytes(p._shape_data) + bytes(p._text_data) + bytes(p._line_data))
        except Exception:
            return None

    def _diagnostics(self, wnd):
        """1 Hz self check: catches any per-frame content oscillation."""
        try:
            h = self._content_hash_now()
            if self._content_hash is not None and h != self._content_hash:
                self._hash_changes += 1
            self._content_hash = h
            now = time.perf_counter()
            if now - self._diag_t >= 1.0:
                ui = self.ui
                app = self.app
                wid_ui = getattr(ui, "ui", None)
                anim = getattr(wid_ui, "_anim_hits", {}) or {}
                hot = sorted(anim.items(), key=lambda kv: -kv[1])[:3]
                last = getattr(wid_ui, '_anim_last', {}) or {}
                detail = [(k, last.get(k)) for k, _n in hot]
                if wid_ui is not None:
                    wid_ui._anim_hits = {}
                    wid_ui._anim_last = {}
                log("diag: pos=%s page=%s popup=%s drag=%s focus=%s changed=%d/s "
                    "renders=%d dirty=%d saves=%d xhair=%s anim_hot=%s detail=%s",
                    wnd.position(), getattr(ui, "page", "?"),
                    getattr(wid_ui, "popup_open", "?"), getattr(ui, "dragging", "?"),
                    getattr(ui, "focus_id", None), self._hash_changes,
                    getattr(app, "_render_count", -1), getattr(app, "_dirty_count", -1),
                    getattr(app, "_save_count", -1),
                    "off" if getattr(app, "_ui_foreground", False) else "on", hot, detail)
                self._hash_changes = 0
                self._diag_t = now
                if app is not None:
                    app._render_count = 0
                    app._dirty_count = 0
                    app._save_count = 0
        except Exception:
            pass

    def idle(self):
        """True when nothing is animating and no input arrived for a while."""
        return (time.perf_counter() - self._last_interaction) > 0.4

    # ------------------------------------------------------------------
    def show(self):
        self.visible = True
        self._first_present = True
        self._last_interaction = time.perf_counter()
        if self.window is not None:
            self.window.show(activate=True)
            platform.raise_window(self.window.native())
            self.window.focus()

    def hide(self):
        self.visible = False
        if self.window is not None:
            self.window.hide()

    def raise_above(self):
        """Keep the settings window above the always-on-top overlay."""
        if self.visible and self.window is not None:
            platform.raise_window(self.window.native())

    def toggle(self):
        if self.visible:
            self.hide()
        else:
            self.show()
        return self.visible

    def apply_theme(self):
        self.theme.with_accent(self.cfg.ui.get("accent", "#3D7BFF"))

    def set_language(self, lang):
        self.lang = lang
        self.ui.lang = lang
        self.ui.ui.lang = lang

    def destroy(self):
        self.closed = True
        try:
            self.previewers.release()
            self.painter.release()
            self.window.destroy()
        except Exception:
            log_exc("settings: destroy")
