"""Preview canvases rendered on the GPU inside the settings UI.

Both previews reuse the exact same shaders as the overlay, so what the user sees
in the settings window is pixel-identical to what the overlay draws.
"""
from __future__ import annotations

from ..crosshair_gl import CrosshairRenderer, bounds_units
from ..spray_gpu import SprayGPU
from .theme import PREVIEW_BG, rgba


class Previewers(object):
    def __init__(self, ctx, mgl, patterns=None):
        self.ctx = ctx
        self.mgl = mgl
        self.cross = CrosshairRenderer(ctx, mgl)
        self.supports_compute = True
        try:
            self.spray = SprayGPU(ctx, mgl)
        except Exception:
            self.spray = None
            self.supports_compute = False
        self.spray_comp = SprayGPU(ctx, mgl)
        self.patterns = patterns

    def set_resolution(self, width, height):
        self.cross.set_resolution(width, height)
        self.spray.set_resolution(width, height)
        self.spray_comp.set_resolution(width, height)

    # ------------------------------------------------------------------
    def _begin_region(self, painter, x, y, w, h):
        ctx = self.ctx
        fb_w = painter.width
        fb_h = painter.height
        self.set_resolution(fb_w, fb_h)
        ctx.viewport = (0, 0, fb_w, fb_h)
        scale = painter.scale
        sx = int(round(x * scale))
        sw = int(round(w * scale))
        sh = int(round(h * scale))
        sy = int(round(fb_h - (y + h) * scale))
        ctx.scissor = (max(0, sx), max(0, sy), max(1, sw), max(1, sh))

    def _end_region(self, painter):
        self.ctx.scissor = None

    # ------------------------------------------------------------------
    def crosshair_canvas(self, painter, native, x, y, w, h, zoom=3.0, bg="dark",
                         grid_step=0.0):
        c0, c1 = PREVIEW_BG.get(bg, PREVIEW_BG["dark"])
        painter.canvas(x, y, w, h, c0, c1, radius=12.0,
                       grid_step=grid_step, grid_alpha=0.5 if grid_step else 0.0,
                       vignette=0.55)
        if native is None:
            return
        # Drawn with the painter's own SDF primitives (rect/line/circle).  The raw-GL
        # crosshair renderer used here before produced nothing inside the live window
        # (the overlay's context shares this thread), while it worked offscreen.
        try:
            fit = (min(w, h) * 0.40) / max(1.0, bounds_units(native))
            u = max(0.2, min(float(zoom), fit))          # logical px per config unit
        except Exception:
            u = max(0.2, float(zoom))
        cx, cy = x + w * 0.5, y + h * 0.5
        alpha = max(0.0, min(1.0, native.transparency / 255.0))
        col = rgba(native.color, alpha)
        ocol = rgba(native.outline_color, alpha)
        dot = rgba(native.center_dot_color,
                    max(0.0, min(1.0, native.center_dot_transparency / 255.0)))
        dot_ol = rgba(native.center_dot_outline_color,
                       max(0.0, min(1.0, native.center_dot_transparency / 255.0)))
        th = max(1.0, native.thickness * u)
        ow = max(0.0, native.outline_thickness * u)
        length = max(0.0, native.length * u)
        gap = max(0.0, native.gap * u)
        style = native.style
        outline = bool(native.outline) or style == "cross_outline"

        painter.push_clip(x, y, w, h)
        try:
            if style in ("square", "circle"):
                half = gap + length
                if style == "circle":
                    if outline:
                        painter.circle(cx, cy, half, fill=None, border=ocol,
                                       border_w=th + 2.0 * ow)
                    painter.circle(cx, cy, half, fill=None, border=col, border_w=th)
                else:
                    side = half * 2.0
                    if outline:
                        painter.rect(cx - half, cy - half, side, side, 0.0, fill=None,
                                     border=ocol, border_w=th + 2.0 * ow)
                    painter.rect(cx - half, cy - half, side, side, 0.0, fill=None,
                                 border=col, border_w=th)
            else:
                arms = [(cx - gap - length, cy, cx - gap, cy),
                        (cx + gap, cy, cx + gap + length, cy),
                        (cx, cy - gap - length, cx, cy - gap)]
                if not getattr(native, "t_style", False):
                    arms.append((cx, cy + gap, cx, cy + gap + length))
                if outline:
                    for (x0, y0, x1, y1) in arms:
                        painter.line(x0, y0, x1, y1, th + 2.0 * ow, ocol)
                for (x0, y0, x1, y1) in arms:
                    painter.line(x0, y0, x1, y1, th, col)
            if native.center_dot:
                r = max(0.5, native.center_dot_size * u)
                if native.center_dot_outline:
                    painter.circle(cx, cy, r + max(0.5, native.center_dot_outline_thickness * u),
                                   fill=None, border=dot_ol, border_w=max(1.0, u))
                if native.center_dot_style == "circle":
                    painter.circle(cx, cy, r, fill=dot)
                else:
                    painter.rect(cx - r, cy - r, r * 2.0, r * 2.0, 0.0, fill=dot)
        finally:
            painter.pop_clip()

    # ------------------------------------------------------------------
    def spray_canvas(self, painter, weapon_id, x, y, w, h, shots=30, compensation=True,
                     animate_t=1.0, bg="dark", scale=1.0, style="dotted",
                     trail_color=(1.0, 0.62, 0.24), shot_color=(1.0, 0.82, 0.54),
                     trail_width=1.2, shot_size=3.2, stretch=1.0):
        """Preview the spray path with exactly the colours/styles used on screen."""
        c0, c1 = PREVIEW_BG.get(bg, PREVIEW_BG["dark"])
        painter.canvas(x, y, w, h, c0, c1, radius=12.0, grid_step=0.0, vignette=0.6)
        if not self.patterns or self.spray is None:
            return
        points = self.patterns.pattern(weapon_id, shots)
        if len(points) < 2:
            return
        style = str(style or "dotted").lower()
        if style == "hidden":
            return
        if abs(stretch - 1.0) > 1e-6:
            points = [(pt[0] * stretch, pt[1]) for pt in points]
        # the first shot sits on the crosshair, at the bottom of the canvas
        margin = 26.0
        extent = (h - margin * 2.0) * max(0.2, float(scale)) * 0.62
        origin = ((x + w * 0.5) * painter.scale,
                  (y + h - margin) * painter.scale)
        k = extent * painter.scale / 1000.0
        trail_w = max(0.0, float(trail_width)) * painter.scale
        shot_r = max(0.5, float(shot_size)) * painter.scale
        if style == "solid":
            gap = 0.0
            for i in range(1, len(points)):
                step = ((points[i][0] - points[i - 1][0]) ** 2 +
                        (points[i][1] - points[i - 1][1]) ** 2) ** 0.5
                gap = max(gap, step)
            trail_w = max(trail_w, (gap / 12.0) * k * 0.5 + 1.0)
        elif style == "dots":
            trail_w = 0.0
        self._begin_region(painter, x, y, w, h)
        try:
            self.spray.update(points, origin, k, 0.95, False, shot_alpha=1.0)
            self.spray.draw(trail_radius=trail_w, shot_radius=shot_r,
                            color=trail_color, shot_color=shot_color)
            if compensation and self.spray_comp is not None:
                self.spray_comp.update(points, origin, k, 0.55, True, shot_alpha=0.85)
                self.spray_comp.draw(trail_radius=max(0.0, trail_w * 0.8),
                                     shot_radius=max(0.5, shot_r * 0.8),
                                     color=(0.35, 0.72, 1.0))
        finally:
            self._end_region(painter)
        # crosshair marker at the anchor (same relation as on screen)
        ax = origin[0] / painter.scale
        ay = origin[1] / painter.scale
        painter.circle(ax, ay, 7.0, fill=None, border=(0.35, 1.0, 0.45, 0.9),
                       border_w=1.4)
        painter.hline(ax - 13.0, ay, 26.0, (0.35, 1.0, 0.45, 0.9), 1.2)
        painter.vline(ax, ay - 13.0, 26.0, (0.35, 1.0, 0.45, 0.9), 1.2)


    def release(self):
        for obj in (self.cross, self.spray, self.spray_comp):
            try:
                obj.release()
            except Exception:
                pass
