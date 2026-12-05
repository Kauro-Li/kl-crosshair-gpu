"""The transparent crosshair overlay window.

One borderless, click-through window covering the whole virtual desktop renders
every enabled crosshair profile, the optional alignment grid and the optional
spray overlay.  Because the content is static most of the time the overlay only
re-renders when something changes -- idle cost is literally zero GPU work.
"""
from __future__ import annotations

from . import gl_windows, platform
from .crosshair_gl import CrosshairRenderer
from .log import log, log_exc


def normalize_aspect(value, screen_w=0, screen_h=0):
    """Map any stored aspect value (new key, legacy Chinese or mojibake) to a key.

    ``auto`` follows the monitor: a 16:10 panel gets 16:10, a 21:9 one gets 21:9.
    """
    mode = str(value or "auto").strip().lower().replace(" ", "")
    if mode in ("auto", "\u81ea\u52a8", ""):
        try:
            ratio = float(screen_w) / float(screen_h)
        except (TypeError, ValueError, ZeroDivisionError):
            ratio = 0.0
        if ratio <= 0:
            return "16:9"
        for key, target in (("16:9", 16.0 / 9.0), ("16:10", 16.0 / 10.0),
                            ("4:3s", 4.0 / 3.0), ("5:4s", 5.0 / 4.0),
                            ("21:9", 64.0 / 27.0)):
            if abs(ratio - target) < 0.02:
                return key
        return "custom:%.4f" % (w / h if (w := 0) else ratio)
    if mode in ("16:9", "169", "native", "off", "1", "1.0"):
        return "16:9"
    if mode in ("16:10", "1610", "16:10native"):
        return "16:10"
    if mode in ("16:10s", "1610s", "16:10stretched"):
        return "16:10s"
    if mode in ("16:9s", "169s", "16:9stretched"):
        return "16:9s"
    if mode in ("21:9", "219", "21:9s"):
        return "21:9"
    if mode in ("4:3s", "43s", "4:3stretched", "43stretched"):
        return "4:3s"
    if mode in ("4:3b", "43b", "4:3pillar", "pillarbox", "blackbars", "4:3"):
        return "4:3b"
    if mode in ("5:4s", "54s", "5:4stretched", "5:4"):
        return "5:4s"
    # legacy text (proper Chinese or a mis-decoded copy of it)
    if mode.startswith("5:4") or mode.startswith("54"):
        return "5:4s"
    if mode.startswith("16:10") or mode.startswith("1610"):
        return "16:10"
    if mode.startswith("16:9") or mode.startswith("169"):
        return "16:9"
    if mode.startswith("4:3") or mode.startswith("43"):
        black = any(tok in mode for tok in ("b", "\u9ed1", "\u69b2", "pillar", "bar"))
        return "4:3b" if black else "4:3s"
    try:
        float(mode)
        return "custom:" + mode
    except ValueError:
        return "16:9"


#: game aspect -> the aspect ratio the game actually renders at
_ASPECT_RATIO = {
    "16:9": 16.0 / 9.0,
    "16:10": 16.0 / 10.0,
    "16:10s": 16.0 / 10.0,
    "21:9": 64.0 / 27.0,
    "4:3s": 4.0 / 3.0,
    "4:3b": 4.0 / 3.0,
    "5:4s": 5.0 / 4.0,
}


def _aspect_geometry(aspect, w, h):
    """-> (image_height_px, horizontal_stretch) for the game image on the monitor.

    The game image never covers more than the screen; depending on the aspect the
    player picked in CS2 it is

    * **stretched** (`4:3s` / `5:4s` / `16:9s`) -> fills the screen, squashed,
      so horizontal pixels are `screen_ratio / game_ratio` times denser
    * **native/black bars** -> keeps its own ratio, centred:
        - narrower than the screen  -> pillarbox, full height, square pixels
        - wider than the screen     -> letterbox, image height < screen height
    """
    try:
        w = max(1.0, float(w))
        h = max(1.0, float(h))
    except (TypeError, ValueError):
        return 1.0, 1.0
    key = normalize_aspect(aspect, w, h)
    if key.startswith("custom:"):
        try:
            return h, max(0.2, min(4.0, float(key.split(":", 1)[1])))
        except ValueError:
            return h, 1.0
    ratio = _ASPECT_RATIO.get(key) or (16.0 / 9.0)
    screen = w / h
    if key in _STRETCHED:
        return h, screen / ratio
    if abs(screen - ratio) < 0.01:
        return h, 1.0                 # matches the screen exactly
    if screen > ratio:
        return h, 1.0                 # pillarbox: full height, bars left/right
    return w / ratio, 1.0             # letterbox: bars top/bottom


#: modes where the game image is blown up to fill the whole screen
_STRETCHED = {"4:3s", "5:4s", "16:9s", "16:10s", "21:9s"}


def _aspect_stretch(aspect, w, h):
    """Horizontal stretch factor that reproduces the in-game view for *aspect*."""
    return _aspect_geometry(aspect, w, h)[1]


class Overlay(object):
    def __init__(self, cfg):
        self.cfg = cfg
        self.bounds = gl_windows.virtual_bounds()
        self.window = None
        self.renderers_ready = False
        self.dirty = True
        self._last_hash = None
        self._anim_time = 0.0
        self.spray_points = []
        self.spray_compensation = []
        self.spray_ghosts = []
        self._create()

    # ------------------------------------------------------------------
    def _create(self):
        x, y, w, h = self.bounds
        self.window = gl_windows.GLWindow(
            w, h, title="KL Crosshair Overlay", transparent=True, decorated=False,
            resizable=False, position=(x, y), vsync=False, visible=False, floating=True,
            passthrough=True)
        platform.make_overlay(self.window)
        ctx = self.window.ctx
        self.cross = CrosshairRenderer(ctx, self.window.mgl)
        if not getattr(self.window, "supports_compute", True):
            log("overlay: compute shaders unavailable -> spray overlay disabled")
        self.cross.set_resolution(w, h)
        self._patterns_cached = None
        self._grid = None
        self._spray = None
        self._spray_comp = None
        self.renderers_ready = True
        self.dirty = True

    # effect renderers are created on first use: startup only pays for the
    # crosshair shader, which is what the user actually sees first
    def _patterns(self):
        from .spray import shared as spray_shared
        return spray_shared()

    @property
    def grid(self):
        if self._grid is None:
            from .effects_gl import GridRenderer
            self._grid = GridRenderer(self.window.ctx)
            self._grid.set_resolution(*self.window.framebuffer_size())
        return self._grid

    @property
    def spray(self):
        if not getattr(self.window, "supports_compute", True):
            return None
        if self._spray is None:
            from .spray_gpu import SprayGPU
            self._spray = SprayGPU(self.window.ctx, self.window.mgl)
            self._spray.set_resolution(*self.window.framebuffer_size())
        return self._spray

    @property
    def spray_comp(self):
        if not getattr(self.window, "supports_compute", True):
            return None
        if self._spray_comp is None:
            from .spray_gpu import SprayGPU
            self._spray_comp = SprayGPU(self.window.ctx, self.window.mgl)
            self._spray_comp.set_resolution(*self.window.framebuffer_size())
        return self._spray_comp

    # ------------------------------------------------------------------
    def sync_environment(self):
        """Follow monitor hot-plug / resolution changes."""
        bounds = gl_windows.virtual_bounds()
        if bounds != self.bounds:
            log("overlay: display layout changed %r -> %r", self.bounds, bounds)
            self.bounds = bounds
            try:
                self.window.set_position(bounds[0], bounds[1])
                self.window.set_size(bounds[2], bounds[3])
                w, h = self.window.framebuffer_size()
                self.cross.set_resolution(w, h)
            except Exception:
                log_exc("overlay: resize")
            self.dirty = True

    def primary_center(self):
        """Centre of the primary monitor in overlay-local pixels."""
        for mon in gl_windows.monitors():
            if mon["primary"]:
                cx = mon["x"] + mon["w"] * 0.5 - self.bounds[0]
                cy = mon["y"] + mon["h"] * 0.5 - self.bounds[1]
                return cx, cy
        return self.bounds[2] * 0.5, self.bounds[3] * 0.5

    def monitor_center(self, index):
        mons = gl_windows.monitors()
        if index is None or index < 0 or index >= len(mons):
            return self.primary_center()
        mon = mons[index]
        return (mon["x"] + mon["w"] * 0.5 - self.bounds[0],
                mon["y"] + mon["h"] * 0.5 - self.bounds[1])

    # ------------------------------------------------------------------
    def render(self, probe_rect=None, hide_crosshair=False):
        """Draw the current state.

        ``hide_crosshair`` blanks the overlay (used while the settings window is the
        foreground window, so the crosshair does not float over the settings panel).
        """
        if not self.renderers_ready or self.window is None:
            return None
        wnd = self.window
        wnd.make_current()
        ctx = wnd.ctx
        w, h = wnd.framebuffer_size()
        if w <= 0 or h <= 0:
            return None
        self.cross.set_resolution(w, h)
        data = None
        try:
            ctx.viewport = (0, 0, w, h)
            ctx.scissor = None
            ctx.clear(0.0, 0.0, 0.0, 0.0)
            visible = bool(self.cfg.overlay.get("visible", True)) and not hide_crosshair
            if visible:
                self._draw_crosshairs()
                self._draw_grid()
                self._draw_spray()
            if probe_rect is not None:
                data = ctx.screen.read(viewport=probe_rect, components=4, alignment=1)
            wnd.swap()
        except Exception:
            log_exc("overlay: render")
        if not wnd.shown:
            # a window that becomes visible only after the first present has
            # nothing to composite -- show it and present one more frame
            wnd.show(activate=False)
            platform.set_topmost(wnd.native(), True)
            try:
                ctx.clear(0.0, 0.0, 0.0, 0.0)
                if bool(self.cfg.overlay.get("visible", True)):
                    self._draw_crosshairs()
                    self._draw_grid()
                    self._draw_spray()
                wnd.swap()
            except Exception:
                log_exc("overlay: first present")
        self.dirty = False
        return data

    # ------------------------------------------------------------------
    def _draw_crosshairs(self):
        pcx, pcy = self.primary_center()
        for index, profile in enumerate(self.cfg.all_profiles()):
            native = profile.native
            if index > 0 and not profile.enabled:
                continue
            if index == 0 and not native.enabled:
                continue
            cx = pcx + profile.offset_x
            cy = pcy + profile.offset_y
            zoom = 1.0 if index == 0 else max(0.1, profile.scale)
            self.cross.draw(native, (cx, cy), zoom=zoom)

    def _draw_grid(self):
        ocfg = self.cfg.overlay
        if not (ocfg.get("grid") or ocfg.get("center_marker") or ocfg.get("safe_zone")):
            return
        pcx, pcy = self.primary_center()
        step = float(max(8, int(ocfg.get("grid_step", 128))))
        alpha = max(0.0, min(1.0, float(ocfg.get("grid_alpha", 34)) / 255.0))
        safe = None
        if ocfg.get("safe_zone"):
            w, h = self.window.framebuffer_size()
            safe = (pcx - w * 0.5 + 32, pcy - h * 0.5 + 32, w - 64, h - 64)
        self.grid.draw(self.bounds[:2], (pcx, pcy), step, alpha,
                       marker=bool(ocfg.get("center_marker", False)), safe_zone=safe)

    def _active_weapon(self):
        """Weapon id to draw: the manual choice, or the one CS2 reports via GSI."""
        scfg = self.cfg.spray
        manual = scfg.get("weapon") or ak47
        if not scfg.get("auto_weapon"):
            return manual, None
        try:
            from . import gsi
        except Exception:
            return manual, None
        if not gsi.STATE.fresh():
            return manual, None
        live = gsi.STATE.weapon
        if not live:
            return manual, None
        wid = gsi.STATE.spray_id()
        if wid is None:
            # knife / grenade / bomb / zeus: a weapon that has no spray pattern
            return None, live
        return wid, live

    def _draw_spray(self):
        scfg = self.cfg.spray
        if not scfg.get("show"):
            return
        weapon, live = self._active_weapon()
        if weapon is None:
            # no pattern for what the player is holding -> trail hidden, crosshair stays
            if getattr(self, "_last_live", None) != live:
                self._last_live = live
                log("spray: weapon %s has no pattern -> trail hidden", live)
            return
        if live and getattr(self, "_last_live", None) != live:
            self._last_live = live
            log("spray: following game weapon %s -> %s", live, weapon)
        shots = int(scfg.get("bullets", 30) or 30)
        if self._patterns_cached is None:
            self._patterns_cached = self._patterns()
        if live:
            info = (self._patterns_cached.weapon(weapon) or {})
            mag = int(info.get("mag") or 0)
            have = len(self._patterns_cached.pattern(weapon) or [])
            if mag or have:
                shots = max(2, min(mag or have, have or mag))
        points = self._patterns_cached.pattern(weapon, shots)
        if len(points) < 2:
            return
        pcx, pcy = self.primary_center()
        per_dx = per_dy = 0.0
        try:
            otab = scfg.get("weapon_offset") or {}
            if isinstance(otab, dict):
                pair = otab.get(weapon) or (0, 0)
                per_dx = float(pair[0] or 0.0)
                per_dy = float(pair[1] or 0.0)
        except (TypeError, ValueError, IndexError):
            per_dx = per_dy = 0.0
        ox = pcx + float(scfg.get("offset_x", 0)) + per_dx
        oy = pcy + float(scfg.get("offset_y", 0)) + per_dy
        # The whole pattern (1000 chart units) is drawn as a fraction of the screen
        # height: predictable, resolution independent, directly comparable with the
        # in-game bullet holes.  ``scale`` (and the per-weapon value) multiplies it.
        fw, fh = self.window.framebuffer_size()
        pct = float(scfg.get("height_pct", 0.14) or 0.14)
        pct = max(0.02, min(0.60, pct))
        # scale against the height of the *game image*, not always the whole screen:
        # on a 16:10 monitor running 16:9 letterboxed the image is 1080 tall, not 1200
        image_h, sx_now = _aspect_geometry(scfg.get("aspect", "auto"), fw, fh)
        base = (max(1.0, image_h) * pct) / 1000.0
        # global size control times an optional per-weapon correction
        per_weapon = 1.0
        try:
            table = scfg.get("weapon_scale") or {}
            if isinstance(table, dict):
                per_weapon = float(table.get(weapon, 1.0) or 1.0)
        except (TypeError, ValueError):
            per_weapon = 1.0
        scale = base * float(scfg.get("scale", 1.0)) * per_weapon
        sx = sx_now
        mirrored = False
        try:
            mtab = scfg.get("weapon_mirror") or {}
            if isinstance(mtab, dict):
                mirrored = bool(mtab.get(weapon))
        except (TypeError, ValueError):
            mirrored = False
        if mirrored:
            sx = -sx
        if sx != 1.0:
            points = [(p[0] * sx, p[1]) for p in points]
        # anchor: the first shot (default) or the pattern's horizontal centroid
        center_mode = str(scfg.get("center_mode", "first") or "first").lower()
        shift_x = 0.0
        if center_mode in ("mean", "centre", "center", "居中"):
            try:
                shift_x = -sum(p[0] for p in points) / max(1, len(points))
            except (TypeError, ValueError, IndexError):
                shift_x = 0.0
        if abs(shift_x) > 1e-6:
            points = [(p[0] + shift_x, p[1]) for p in points]
        alpha = max(0.0, min(1.0, float(scfg.get("opacity", 210)) / 255.0))
        self.spray.set_resolution(*self.window.framebuffer_size())
        self.spray_comp.set_resolution(*self.window.framebuffer_size())
        try:
            from .log import log as _log
            _log("spray geometry: weapon=%s off=(%.0f,%.0f) center=%s shift=%.0f "
                 "height_pct=%.3f image_h=%.0f scale=%.3f pw=%.2f "
                 "px_per_unit=%.4f aspect=%s sx=%.3f trail_h=%.0fpx",
                 weapon, per_dx, per_dy, center_mode, shift_x,
                 float(scfg.get("height_pct", 0.14)),
                float(image_h),
                 float(scfg.get("scale", 1.0)), per_weapon, scale,
                 scfg.get("aspect", "16:9"), sx,
                 (max(p[1] for p in points) - min(p[1] for p in points)) * scale)
        except Exception:
            pass
        if scfg.get("show_anchor"):
            try:
                self.grid.draw(self.bounds[:2], (ox, oy), 0.0, 0.0, marker=True)
            except Exception:
                pass
        from .compat import color_to_rgb
        spray = self.spray
        spray_comp = self.spray_comp
        style = str(scfg.get("line_style", "dotted") or "dotted").lower()
        if style != "hidden" and spray is not None:
            trail_w = max(0.0, float(scfg.get("trail_width", 1.2) or 0.0))
            shot_r = max(0.5, float(scfg.get("shot_size", 3.2) or 3.2))
            if style == "solid":
                # the renderer splines each segment into u_sub mid points, so the gap
                # between consecutive drawn dots is (segment length / u_sub)
                gap = 0.0
                for i in range(1, len(points)):
                    step = ((points[i][0] - points[i - 1][0]) ** 2 +
                            (points[i][1] - points[i - 1][1]) ** 2) ** 0.5
                    gap = max(gap, step)
                sub = 12.0
                dot = (gap / sub) * scale
                trail_w = max(trail_w, dot * 0.5 + 0.8)
            elif style == "dots":
                trail_w = 0.0
            trail_rgb = color_to_rgb(scfg.get("trail_color", "#FF9E3D"))
            shot_rgb = color_to_rgb(scfg.get("shot_color", "#FFD08A"))
            spray.update(points, (ox, oy), scale, alpha * 0.55, False, shot_alpha=alpha)
            spray.draw(trail_radius=trail_w, shot_radius=shot_r,
                       color=trail_rgb, shot_color=shot_rgb)
        if scfg.get("compensation") and style != "hidden" and spray_comp is not None:
            spray_comp.update(points, (ox, oy), scale, alpha * 0.42, True, shot_alpha=alpha * 0.8)
            spray_comp.draw(trail_radius=trail_w, shot_radius=max(0.5, shot_r * 0.8),
                            color=(0.35, 0.72, 1.0))

    def _animation_alpha(self):
        return 1.0

    # ------------------------------------------------------------------
    def set_spray_path(self, points, compensation=None):
        self.spray_points = list(points or [])
        self.spray_compensation = list(compensation or [])
        self.dirty = True

    def invalidate(self):
        self.dirty = True

    def hide(self):
        if self.window is not None:
            self.window.hide()

    def show(self):
        if self.window is not None:
            self.window.show(activate=False)
            platform.set_topmost(self.window.native(), True)
        self.dirty = True

    def close(self):
        try:
            if self.window is not None:
                self.window.destroy()
        except Exception:
            pass
        self.window = None
