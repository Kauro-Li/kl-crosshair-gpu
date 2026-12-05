"""GPU crosshair rendering.

A single analytic signed-distance-field fragment shader draws the whole
crosshair (arms, outline, square/circle ring, centre dot, CS2 "T" style).
Geometry, units and alpha semantics follow ``MainWindow.xaml.cs`` of the C# app
exactly (config pixels == screen pixels, alpha == transparency / 255), but the
result is resolution independent and antialiased.

Output is premultiplied alpha; the GL context uses ``ONE, ONE_MINUS_SRC_ALPHA``.
"""
from __future__ import annotations

import array

from . import compat

STYLE_INDEX = {"cross": 0, "cross_outline": 1, "square": 2, "circle": 3}
DOT_INDEX = {"circle": 0, "cross": 1, "square": 2}

QUAD = array.array("f", [-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0])

VERTEX_SHADER = """#version 430
in vec2 in_pos;
uniform vec2 u_res;
uniform vec4 u_rect;
out vec2 v_uv;
void main() {
    vec2 uv = in_pos * 0.5 + 0.5;
    v_uv = uv;
    vec2 px = u_rect.xy + uv * u_rect.zw;
    gl_Position = vec4(px.x / u_res.x * 2.0 - 1.0, 1.0 - px.y / u_res.y * 2.0, 0.0, 1.0);
}
"""

FRAGMENT_SHADER = """#version 430
in vec2 v_uv;
out vec4 frag;

uniform vec4  u_rect;          // x, y, w, h in pixels
uniform float u_zoom;          // pixels per crosshair unit
uniform vec4  u_color;         // main rgba (straight alpha 0..1)
uniform vec4  u_outline_color;
uniform vec4  u_dot_color;
uniform vec4  u_dot_outline_color;
uniform vec4  u_geom;          // thickness, length, gap, outline_thickness
uniform vec4  u_dotgeom;       // dot_size, dot_outline_thickness, 0, 0
uniform ivec4 u_flags;         // style, outline_on, dot_on, dot_style
uniform ivec4 u_flags2;        // t_style (hide top arm), 0, 0, 0

float sd_box(vec2 p, vec2 b) {
    vec2 d = abs(p) - b;
    return length(max(d, vec2(0.0))) + min(max(d.x, d.y), 0.0);
}

float cov(float d, float w) { return clamp(0.5 - d / w, 0.0, 1.0); }

float arms(vec2 p, float len, float gap, float half_t, bool top_on) {
    float c = gap + len * 0.5;
    float d = min(sd_box(p - vec2(-c, 0.0), vec2(len * 0.5, half_t)),
                  sd_box(p - vec2( c, 0.0), vec2(len * 0.5, half_t)));
    d = min(d, sd_box(p - vec2(0.0, c), vec2(half_t, len * 0.5)));
    if (top_on) {
        d = min(d, sd_box(p - vec2(0.0, -c), vec2(half_t, len * 0.5)));
    }
    return d;
}

vec4 premul(vec4 c, float k) { return vec4(c.rgb * c.a * k, c.a * k); }
vec4 over(vec4 dst, vec4 src) { return src + dst * (1.0 - src.a); }

void main() {
    vec2 p = (v_uv - 0.5) * u_rect.zw / u_zoom;
    float w = 1.0 / u_zoom;

    float thick = max(u_geom.x, 1.0);
    float len = max(u_geom.y, 1.0);
    float gap = max(u_geom.z, 0.0);
    float oth = max(u_geom.w, 0.0);
    float ht = thick * 0.5;
    bool top_on = u_flags2.x == 0;
    int style = u_flags.x;
    bool outline_on = u_flags.y != 0;

    float main_cov = 0.0;
    float out_cov = 0.0;

    if (style == 0 || style == 1) {
        bool force = (style == 1);
        main_cov = cov(arms(p, len, gap, ht, top_on), w);
        if (outline_on || force) {
            out_cov = cov(arms(p, len, gap, ht + oth, top_on), w);
        }
    } else if (style == 2) {
        float d = sd_box(p, vec2(len));
        main_cov = cov(abs(d) - ht, w);
        if (outline_on) out_cov = cov(abs(d) - (ht + oth), w);
    } else {
        float r = length(p);
        main_cov = cov(abs(r - len) - ht, w);
        if (outline_on) out_cov = cov(abs(r - len) - (ht + oth), w);
    }

    float dot_cov = 0.0;
    float dot_out_cov = 0.0;
    if (u_flags.z != 0) {
        float ds = max(u_dotgeom.x, 0.5);
        float doth = max(u_dotgeom.y, 0.0);
        int dstyle = u_flags.w;
        if (doth > 0.0 && dstyle != 1) {
            if (dstyle == 0) {
                dot_out_cov = cov(abs(length(p) - (ds + doth)) - doth * 0.5, w);
            } else {
                dot_out_cov = cov(abs(sd_box(p, vec2(ds + doth))) - doth * 0.5, w);
            }
        }
        if (dstyle == 0) {
            dot_cov = cov(length(p) - ds, w);
        } else if (dstyle == 2) {
            dot_cov = cov(sd_box(p, vec2(ds)), w);
        } else {
            float hw = max(1.0, ds * 0.5) * 0.5;
            dot_cov = cov(min(sd_box(p, vec2(ds, hw)), sd_box(p, vec2(hw, ds))), w);
        }
    }

    vec4 acc = vec4(0.0);
    if (out_cov > 0.0) acc = over(acc, premul(u_outline_color, out_cov));
    if (main_cov > 0.0) acc = over(acc, premul(u_color, main_cov));
    if (dot_out_cov > 0.0) acc = over(acc, premul(u_dot_outline_color, dot_out_cov));
    if (dot_cov > 0.0) acc = over(acc, premul(u_dot_color, dot_cov));
    frag = acc;
}
"""


def bounds_units(cfg):
    """Half-extent of the crosshair in config units (plus AA/glow margin)."""
    thick = max(cfg.thickness, 1)
    length = max(cfg.length, 1)
    gap = max(cfg.gap, 0)
    oth = max(cfg.outline_thickness, 0)
    radius = gap + length + thick * 0.5 + oth * 2.0
    if cfg.style in ("square", "circle"):
        radius = max(radius, length + thick * 0.5 + oth * 2.0)
    if cfg.center_dot:
        dot_out = max(cfg.center_dot_outline_thickness, 0) if cfg.center_dot_outline else 0
        radius = max(radius, cfg.center_dot_size + dot_out + thick * 0.5)
    return max(4.0, radius + 3.0)


def _rgba(hex_color, alpha):
    r, g, b = compat.color_to_rgb(hex_color)
    return (r, g, b, max(0.0, min(1.0, alpha)))


class CrosshairRenderer(object):
    """Draws one crosshair at a given centre; reusable in the overlay and in the UI."""

    def __init__(self, ctx, mgl=None):
        self.ctx = ctx
        self.mgl = mgl
        self.prog = ctx.program(vertex_shader=VERTEX_SHADER, fragment_shader=FRAGMENT_SHADER)
        self.quad = ctx.buffer(QUAD)
        self.vao = ctx.vertex_array(self.prog, [(self.quad, "2f", "in_pos")])
        self._res = None

    def set_resolution(self, width, height):
        size = (float(width), float(height))
        if self._res != size:
            self._res = size
            _set(self.prog, "u_res", size)

    def draw(self, cfg, center, zoom=1.0, alpha_scale=1.0, cover=None):
        """Draw *cfg* (NativeCrosshair) centred at *center* (pixels).

        ``cover`` optionally gives (x, y, w, h) of the rect the fragment shader
        should evaluate; it defaults to the crosshair bounding box.
        """
        if not cfg.enabled:
            return
        zoom = max(0.05, float(zoom))
        radius = bounds_units(cfg) * zoom
        if cover is None:
            cx, cy = center
            x = cx - radius
            y = cy - radius
            side = radius * 2.0
            rect = (x, y, side, side)
        else:
            rect = cover
        style = STYLE_INDEX.get(cfg.style, 0)
        dot_style = DOT_INDEX.get(cfg.center_dot_style, 0)
        outline_on = 1 if (cfg.outline or cfg.style == "cross_outline") else 0
        dot_on = 1 if cfg.center_dot else 0

        _set(self.prog, "u_rect", tuple(float(v) for v in rect))
        _set(self.prog, "u_zoom", zoom)
        _set(self.prog, "u_color",
             _rgba(cfg.color, (cfg.transparency / 255.0) * alpha_scale))
        _set(self.prog, "u_outline_color",
             _rgba(cfg.outline_color, (cfg.transparency / 255.0) * alpha_scale))
        _set(self.prog, "u_dot_color",
             _rgba(cfg.center_dot_color, (cfg.center_dot_transparency / 255.0) * alpha_scale))
        _set(self.prog, "u_dot_outline_color",
             _rgba(cfg.center_dot_outline_color,
                   (cfg.center_dot_transparency / 255.0) * alpha_scale))
        _set(self.prog, "u_geom", (float(cfg.thickness), float(cfg.length),
                                   float(cfg.gap), float(cfg.outline_thickness)))
        _set(self.prog, "u_dotgeom", (float(cfg.center_dot_size),
                                      float(cfg.center_dot_outline_thickness) if cfg.center_dot_outline else 0.0,
                                      0.0, 0.0))
        _set(self.prog, "u_flags", (int(style), int(outline_on), int(dot_on), int(dot_style)))
        _set(self.prog, "u_flags2", (1 if getattr(cfg, "t_style", False) else 0, 0, 0, 0))
        self.vao.render((self.mgl or self.ctx).TRIANGLE_STRIP, vertices=4)

    def release(self):
        try:
            self.vao.release()
            self.prog.release()
            self.quad.release()
        except Exception:
            pass


def _set(prog, name, value):
    try:
        if name not in prog:
            return
        prog[name].value = value
    except Exception:
        pass
