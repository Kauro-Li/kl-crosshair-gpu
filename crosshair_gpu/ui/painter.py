"""GPU immediate-mode painter.

Every pixel the UI shows is produced by three small OpenGL programs:

* **shapes**  - instanced rounded rectangles / circles with per-corner radii,
  vertical or horizontal gradients, 1-px antialiased borders and soft shadows;
* **text**    - instanced SDF glyph quads sampled from the baked font atlas;
* **canvas**  - gradient / grid / vignette background for preview panels.

All coordinates go in as *logical* pixels and are multiplied by the display
scale on the way in, so the same layout renders identically at 100 %, 150 % or
175 % DPI.  Nothing is drawn on the CPU.
"""
from __future__ import annotations

import array

SHAPE_VS = """#version 430
in vec2 in_pos;              // (-1..1) quad corner
in vec4 in_rect;             // x, y, w, h  (physical px)
in vec4 in_radii;            // tl, tr, br, bl
in vec4 in_fill;             // premultiplied rgba
in vec4 in_fill2;            // premultiplied rgba (gradient target)
in vec4 in_border;           // premultiplied rgba
in vec4 in_params;           // border_w, kind, softness, gradient_axis
uniform vec2 u_res;
out vec2 v_local;
flat out vec4 v_rect;
flat out vec2 v_size;
flat out vec4 v_radii;
flat out vec4 v_fill;
flat out vec4 v_fill2;
flat out vec4 v_border;
flat out vec4 v_params;
void main() {
    vec2 uv = in_pos * 0.5 + 0.5;
    vec2 px = in_rect.xy + uv * in_rect.zw;
    v_local = px - in_rect.xy;
    v_rect = in_rect;
    v_size = in_rect.zw;
    v_radii = in_radii;
    v_fill = in_fill;
    v_fill2 = in_fill2;
    v_border = in_border;
    v_params = in_params;
    gl_Position = vec4(px.x / u_res.x * 2.0 - 1.0, 1.0 - px.y / u_res.y * 2.0, 0.0, 1.0);
}
"""

SHAPE_FS = """#version 430
in vec2 v_local;
flat in vec4 v_rect;
flat in vec2 v_size;
flat in vec4 v_radii;
flat in vec4 v_fill;
flat in vec4 v_fill2;
flat in vec4 v_border;
flat in vec4 v_params;
uniform vec4 u_clip;         // x, y, w, h
out vec4 frag;

float sd_round_box(vec2 p, vec2 half_size, vec4 r) {
    float rad;
    if (p.x >= 0.0) rad = (p.y >= 0.0) ? r.z : r.y;
    else            rad = (p.y >= 0.0) ? r.w : r.x;
    rad = clamp(rad, 0.0, min(half_size.x, half_size.y));
    vec2 q = abs(p) - half_size + rad;
    return min(max(q.x, q.y), 0.0) + length(max(q, vec2(0.0))) - rad;
}

void main() {
    vec2 world = v_rect.xy + v_local;
    if (world.x < u_clip.x || world.y < u_clip.y ||
        world.x > u_clip.x + u_clip.z || world.y > u_clip.y + u_clip.w) {
        discard;
    }
    vec2 half_size = v_size * 0.5;
    vec2 p = v_local - half_size;
    float sd = sd_round_box(p, half_size, v_radii);
    int kind = int(v_params.y + 0.5);

    if (kind == 1) {                     // soft shadow / glow
        float soft = max(v_params.z, 1.0);
        float t = clamp(0.5 - sd / soft, 0.0, 1.0);
        float a = v_fill.a * t * t * (3.0 - 2.0 * t);
        frag = vec4(v_fill.rgb * a, a);
        return;
    }

    float c_out = clamp(0.5 - sd, 0.0, 1.0);
    float border_w = v_params.x;
    float c_in = (border_w > 0.0) ? clamp(0.5 - (sd + border_w), 0.0, 1.0) : c_out;

    float axis = v_params.w;
    float t = (axis < 0.5) ? (v_local.y / max(v_size.y, 1.0)) : (v_local.x / max(v_size.x, 1.0));
    vec3 body_rgb = mix(v_fill.rgb, v_fill2.rgb, clamp(t, 0.0, 1.0));
    float body_a = v_fill.a * c_in;

    float ring_a = v_border.a * max(c_out - c_in, 0.0);
    vec4 body = vec4(body_rgb * body_a, body_a);
    vec4 ring = vec4(v_border.rgb * ring_a, ring_a);
    frag = body + ring * (1.0 - body.a);
}
"""

TEXT_VS = """#version 430
in vec2 in_pos;
in vec4 in_rect;
in vec4 in_uv;               // u0, v0, u1, v1
in vec4 in_color;            // straight rgba
in vec4 in_params;           // px_per_texel, 0, 0, 0
uniform vec2 u_res;
out vec2 v_uv;
out vec2 v_local;
flat out vec4 v_rect;
flat out vec4 v_color;
flat out float v_scale;
void main() {
    vec2 uv = in_pos * 0.5 + 0.5;
    vec2 px = in_rect.xy + uv * in_rect.zw;
    v_uv = mix(in_uv.xy, in_uv.zw, uv);
    v_local = px - in_rect.xy;
    v_rect = in_rect;
    v_color = in_color;
    v_scale = in_params.x;
    gl_Position = vec4(px.x / u_res.x * 2.0 - 1.0, 1.0 - px.y / u_res.y * 2.0, 0.0, 1.0);
}
"""

TEXT_FS = """#version 430
in vec2 v_uv;
in vec2 v_local;
flat in vec4 v_rect;
flat in vec4 v_color;
flat in float v_scale;
uniform sampler2D u_atlas;
uniform float u_spread;
uniform vec4 u_clip;
uniform int u_debug;      // diagnostics: 0 normal, 1 = show SDF, 2 = show alpha
out vec4 frag;
void main() {
    vec2 world = v_rect.xy + v_local;
    if (world.x < u_clip.x || world.y < u_clip.y ||
        world.x > u_clip.x + u_clip.z || world.y > u_clip.y + u_clip.w) {
        discard;
    }
    float d = texture(u_atlas, v_uv).r;
    float w = 0.25 / max(u_spread * v_scale, 1e-4);
    float a = smoothstep(0.5 - w, 0.5 + w, d);
    if (u_debug == 1) { frag = vec4(vec3(d), 1.0); return; }
    if (u_debug == 2) { frag = vec4(vec3(a), 1.0); return; }
    float alpha = v_color.a * a;
    frag = vec4(v_color.rgb * alpha, alpha);
}
"""

CANVAS_VS = """#version 430
in vec2 in_pos;
uniform vec2 u_res;
uniform vec4 u_rect;
out vec2 v_local;
flat out vec4 v_rect;
void main() {
    vec2 uv = in_pos * 0.5 + 0.5;
    vec2 px = u_rect.xy + uv * u_rect.zw;
    v_local = px - u_rect.xy;
    v_rect = u_rect;
    gl_Position = vec4(px.x / u_res.x * 2.0 - 1.0, 1.0 - px.y / u_res.y * 2.0, 0.0, 1.0);
}
"""

CANVAS_FS = """#version 430
in vec2 v_local;
flat in vec4 v_rect;
uniform vec4 u_c0;        // premultiplied top colour
uniform vec4 u_c1;        // premultiplied bottom colour
uniform vec4 u_grid;      // step, alpha, line_thickness, 0
uniform float u_vignette;
uniform float u_radius;
out vec4 frag;
void main() {
    vec2 size = max(v_rect.zw, vec2(1.0));
    vec2 uv = v_local / size;
    vec4 col = mix(u_c0, u_c1, clamp(uv.y, 0.0, 1.0));
    vec3 rgb = col.rgb;
    float a = col.a;
    if (u_grid.x > 0.0) {
        vec2 g = v_local / u_grid.x;
        vec2 dist = abs(fract(g + 0.5) - 0.5) / max(fwidth(g), vec2(1e-6));
        float line = 1.0 - clamp(min(dist.x, dist.y) - u_grid.z, 0.0, 1.0);
        rgb = mix(rgb, rgb + vec3(0.10, 0.12, 0.16) * a, line * u_grid.y);
    }
    if (u_vignette > 0.0) {
        vec2 d = uv - 0.5;
        float v = clamp(1.0 - dot(d, d) * u_vignette, 0.0, 1.0);
        rgb *= mix(1.0, v, 0.85);
    }
    // rounded corners of the canvas itself
    vec2 p = v_local - size * 0.5;
    vec2 q = abs(p) - size * 0.5 + u_radius;
    float sd = min(max(q.x, q.y), 0.0) + length(max(q, vec2(0.0))) - u_radius;
    float cov = clamp(0.5 - sd, 0.0, 1.0);
    frag = vec4(rgb * a * cov, a * cov);
}
"""

LINE_VS = """#version 430
in vec2 in_pos;
in vec4 in_seg;              // x0, y0, x1, y1 (physical px)
in vec4 in_style;            // width, 0, 0, 0
in vec4 in_color;            // straight rgba
uniform vec2 u_res;
out vec2 v_local;
flat out vec2 v_a;
flat out vec2 v_b;
flat out vec4 v_color;
flat out float v_width;
void main() {
    vec2 a = in_seg.xy;
    vec2 b = in_seg.zw;
    float r = in_style.x * 0.5 + 1.5;
    vec2 lo = min(a, b) - r;
    vec2 hi = max(a, b) + r;
    vec2 uv = in_pos * 0.5 + 0.5;
    vec2 px = mix(lo, hi, uv);
    v_local = px;
    v_a = a;
    v_b = b;
    v_color = in_color;
    v_width = in_style.x;
    gl_Position = vec4(px.x / u_res.x * 2.0 - 1.0, 1.0 - px.y / u_res.y * 2.0, 0.0, 1.0);
}
"""

LINE_FS = """#version 430
in vec2 v_local;
flat in vec2 v_a;
flat in vec2 v_b;
flat in vec4 v_color;
flat in float v_width;
uniform vec4 u_clip;
out vec4 frag;
float sd_segment(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a;
    vec2 ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * h);
}
void main() {
    if (v_local.x < u_clip.x || v_local.y < u_clip.y ||
        v_local.x > u_clip.x + u_clip.z || v_local.y > u_clip.y + u_clip.w) {
        discard;
    }
    float d = sd_segment(v_local, v_a, v_b) - v_width * 0.5;
    float cov = clamp(0.5 - d, 0.0, 1.0);
    float a = v_color.a * cov;
    frag = vec4(v_color.rgb * a, a);
}
"""

QUAD = array.array("f", [-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0])
SHAPE_STRIDE = 24
TEXT_STRIDE = 16
LINE_STRIDE = 12
MAX_INSTANCES = 16384

HSV_VS = """#version 430
in vec2 in_pos;
uniform vec2 u_res;
uniform vec4 u_rect;
out vec2 v_local;
void main() {
    vec2 uv = in_pos * 0.5 + 0.5;
    vec2 px = u_rect.xy + uv * u_rect.zw;
    v_local = px - u_rect.xy;
    gl_Position = vec4(px.x / u_res.x * 2.0 - 1.0, 1.0 - px.y / u_res.y * 2.0, 0.0, 1.0);
}
"""

HSV_FS = """#version 430
in vec2 v_local;
uniform vec4 u_rect;
uniform float u_hue;      // 0..1
uniform float u_alpha;
uniform float u_radius;
uniform int u_mode;       // 0 = SV square, 1 = hue strip, 2 = alpha strip
out vec4 frag;

vec3 hsv2rgb(vec3 c) {
    vec3 p = abs(fract(c.xxx + vec3(1.0, 2.0 / 3.0, 1.0 / 3.0)) * 6.0 - 3.0);
    return c.z * mix(vec3(1.0), clamp(p - 1.0, 0.0, 1.0), c.y);
}

void main() {
    vec2 size = max(u_rect.zw, vec2(1.0));
    vec2 uv = clamp(v_local / size, vec2(0.0), vec2(1.0));
    vec3 col;
    if (u_mode == 0) {
        col = hsv2rgb(vec3(u_hue, uv.x, 1.0 - uv.y));
    } else if (u_mode == 1) {
        col = hsv2rgb(vec3(uv.y, 1.0, 1.0));
    } else {
        col = hsv2rgb(vec3(u_hue, 1.0, 1.0)) * uv.x;
    }
    vec2 p = v_local - size * 0.5;
    vec2 q = abs(p) - size * 0.5 + u_radius;
    float sd = min(max(q.x, q.y), 0.0) + length(max(q, vec2(0.0))) - u_radius;
    float cov = clamp(0.5 - sd, 0.0, 1.0);
    float a = u_alpha * cov;
    frag = vec4(col * a, a);
}
"""


def premul(color):
    r, g, b, a = color
    return (r * a, g * a, b * a, a)


def mix_color(c1, c2, t):
    return tuple(c1[i] + (c2[i] - c1[i]) * t for i in range(4))


def with_alpha(color, alpha):
    return (color[0], color[1], color[2], alpha)


class _CachedBlock(object):
    """Context manager returned by :meth:`Painter.cached_block`."""

    __slots__ = ("painter", "key", "signature", "saved", "hit")

    def __init__(self, painter, key, signature):
        self.painter = painter
        self.key = key
        self.signature = signature
        self.saved = None
        self.hit = False

    def __enter__(self):
        cache = getattr(self.painter, "_block_cache", None) or {}
        entry = cache.get(self.key)
        if entry is not None and entry[0] == self.signature:
            self.hit = True
            self.painter._block_replay(entry)
        else:
            self.saved = self.painter._block_enter()
        return self

    def __exit__(self, exc_type, exc, tb):
        if not self.hit and exc_type is None:
            self.painter._block_exit(self.saved, self.key, self.signature)
        return False


class _NullBlock(object):
    """Context manager for blocks that are cheaper to draw than to cache."""

    __slots__ = ()
    hit = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class Painter(object):
    def __init__(self, ctx, atlas, scale=1.0):
        self.ctx = ctx
        self.atlas = atlas
        self.scale = float(scale)
        self.width = 1
        self.height = 1
        self.shape = ctx.program(vertex_shader=SHAPE_VS, fragment_shader=SHAPE_FS)
        self.text_prog = ctx.program(vertex_shader=TEXT_VS, fragment_shader=TEXT_FS)
        self.canvas_prog = ctx.program(vertex_shader=CANVAS_VS, fragment_shader=CANVAS_FS)
        self.hsv_prog = ctx.program(vertex_shader=HSV_VS, fragment_shader=HSV_FS)
        self.line_prog = ctx.program(vertex_shader=LINE_VS, fragment_shader=LINE_FS)
        self.quad = ctx.buffer(QUAD)
        self.shape_vbo = ctx.buffer(reserve=MAX_INSTANCES * SHAPE_STRIDE * 4, dynamic=True)
        self.text_vbo = ctx.buffer(reserve=MAX_INSTANCES * TEXT_STRIDE * 4, dynamic=True)
        self.line_vbo = ctx.buffer(reserve=MAX_INSTANCES * LINE_STRIDE * 4, dynamic=True)
        self.shape_vao = ctx.vertex_array(self.shape, [
            (self.quad, "2f", "in_pos"),
            (self.shape_vbo, "4f 4f 4f 4f 4f 4f/i",
             "in_rect", "in_radii", "in_fill", "in_fill2", "in_border", "in_params"),
        ])
        self.text_vao = ctx.vertex_array(self.text_prog, [
            (self.quad, "2f", "in_pos"),
            (self.text_vbo, "4f 4f 4f 4f/i", "in_rect", "in_uv", "in_color", "in_params"),
        ])
        self.line_vao = ctx.vertex_array(self.line_prog, [
            (self.quad, "2f", "in_pos"),
            (self.line_vbo, "4f 4f 4f/i", "in_seg", "in_style", "in_color"),
        ])
        self.canvas_vao = ctx.vertex_array(self.canvas_prog, [(self.quad, "2f", "in_pos")])
        self.hsv_vao = ctx.vertex_array(self.hsv_prog, [(self.quad, "2f", "in_pos")])
        tex = atlas.texture(ctx) if atlas is not None else None
        if tex is not None:
            tex.use(location=0)
            try:
                self.text_prog["u_atlas"].value = 0
                self.text_prog["u_spread"].value = float(atlas.spread)
            except Exception:
                pass
        self._shape_data = array.array("f")
        self._text_data = array.array("f")
        self._line_data = array.array("f")
        self._segs = []
        self.clip_stack = []
        self.clip = (0.0, 0.0, 1e9, 1e9)
        self.offset = (0.0, 0.0)   # window position in screen px (for popups: none)
        self.triangles = 0

    # ------------------------------------------------------------------
    #: caches so repeated text does not rebuild its glyph instances every frame
    _glyph_cache = {}
    _measure_cache = {}

    def begin(self, width, height):
        self.width = int(width)
        self.height = int(height)
        del self._shape_data[:]
        del self._text_data[:]
        del self._line_data[:]
        del self._segs[:]
        self.clip_stack = []
        self.clip = (0.0, 0.0, float(width), float(height))
        self.triangles = 0
        for prog in (self.shape, self.text_prog, self.canvas_prog, self.line_prog):
            try:
                prog["u_res"].value = (float(width), float(height))
            except Exception:
                pass

    def px(self, v):
        return float(v) * self.scale

    # -- clipping ------------------------------------------------------
    def push_clip(self, x, y, w, h):
        x0 = max(self.px(x), self.clip[0])
        y0 = max(self.px(y), self.clip[1])
        x1 = min(self.px(x) + self.px(w), self.clip[0] + self.clip[2])
        y1 = min(self.px(y) + self.px(h), self.clip[1] + self.clip[3])
        self.clip_stack.append(self.clip)
        self.clip = (x0, y0, max(0.0, x1 - x0), max(0.0, y1 - y0))

    def pop_clip(self):
        if self.clip_stack:
            self.clip = self.clip_stack.pop()

    # -- geometry ------------------------------------------------------
    def rect(self, x, y, w, h, radius=0.0, fill=None, fill2=None, border=None,
             border_w=0.0, kind=0, softness=0.0, gradient_axis=0):
        if w <= 0 or h <= 0:
            return
        if isinstance(radius, (tuple, list)):
            radii = tuple(float(v) for v in radius[:4])
        elif callable(radius):
            radii = (radius(0), radius(1), radius(2), radius(3))
        else:
            r = float(radius)
            radii = (r, r, r, r)
        fill_p = premul(fill) if fill else (0.0, 0.0, 0.0, 0.0)
        fill2_p = premul(fill2) if fill2 else fill_p
        border_p = premul(border) if border else (0.0, 0.0, 0.0, 0.0)
        data = self._shape_data
        base = len(data) // SHAPE_STRIDE
        data.extend((
            self.px(x), self.px(y), self.px(w), self.px(h),
            self.px(radii[0]), self.px(radii[1]), self.px(radii[2]), self.px(radii[3]),
            fill_p[0], fill_p[1], fill_p[2], fill_p[3],
            fill2_p[0], fill2_p[1], fill2_p[2], fill2_p[3],
            border_p[0], border_p[1], border_p[2], border_p[3],
            self.px(border_w), float(kind), self.px(softness), float(gradient_axis),
        ))
        self._add_seg(0, base, 1)

    def circle(self, cx, cy, r, fill=None, border=None, border_w=0.0):
        self.rect(cx - r, cy - r, r * 2.0, r * 2.0, radius=r, fill=fill,
                  border=border, border_w=border_w)

    def shadow(self, x, y, w, h, radius, color, softness=18.0, spread=4.0):
        self.rect(x - spread, y - spread, w + spread * 2, h + spread * 2,
                  radius=radius + spread, fill=color, kind=1, softness=softness)

    def hline(self, x, y, w, color, thickness=1.0):
        self.rect(x, y, w, thickness, fill=color)

    def vline(self, x, y, h, color, thickness=1.0):
        self.rect(x, y, thickness, h, fill=color)

    def line(self, x0, y0, x1, y1, width, color):
        """Antialiased capsule between two points (logical px)."""
        data = self._line_data
        base = len(data) // LINE_STRIDE
        r, g, b, a = color
        data.extend((self.px(x0), self.px(y0), self.px(x1), self.px(y1),
                     self.px(width), 0.0, 0.0, 0.0,
                     r, g, b, a))
        self._add_seg(2, base, 1)

    def polyline(self, points, width, color):
        for i in range(len(points) - 1):
            x0, y0 = points[i]
            x1, y1 = points[i + 1]
            self.line(x0, y0, x1, y1, width, color)

    # -- text ----------------------------------------------------------
    def text(self, text, x, y, size, color, weight="regular", align="left",
             max_width=None, shadow=None):
        """Draw *text* with (x, y) = top-left of the line box.  Returns width."""
        if not text or self.atlas is None or not self.atlas.ok:
            return 0.0
        size_px = self.px(size)
        factor = size_px / self.atlas.bake
        width = self.atlas.measure(text, size_px, weight)
        if max_width is not None and width > self.px(max_width):
            text = self._ellipsize(text, self.px(max_width), size_px, weight)
            width = self.atlas.measure(text, size_px, weight)
        if align == "center":
            x = x - width * 0.5 / self.scale
        elif align == "right":
            x = x - width / self.scale
        baseline = self.px(y) + self.atlas.ascent(weight) * factor
        if shadow:
            self._emit_glyphs(text, self.px(x) + self.px(shadow[0]),
                              baseline + self.px(shadow[1]), factor, shadow[2], weight)
        self._emit_glyphs(text, self.px(x), baseline, factor, color, weight)
        return width / self.scale

    def _ellipsize(self, text, max_px, size_px, weight):
        ell = "\u2026"
        if self.atlas.glyph(ell, weight) is None:
            ell = "..."
        out = text
        while out and self.atlas.measure(out, size_px, weight) > max_px:
            out = out[:-1]
        return out + ell

    def _emit_glyphs(self, text, x, baseline, factor, color, weight):
        atlas = self.atlas
        data = self._text_data
        r_, g_, b_, a_ = color
        key = (text, round(factor, 4), weight, round(x, 2), round(baseline, 2),
               r_, g_, b_, a_)
        cached = self._glyph_cache.get(key)
        if cached is not None:
            base = len(data) // TEXT_STRIDE
            data.extend(cached)
            self._add_seg(1, base, len(cached) // TEXT_STRIDE)
            return
        start_len = len(data)
        px_per_texel = factor
        pen = x
        base = None
        count = 0
        for ch in text:
            glyph = atlas.glyph(ch, weight)
            if glyph is None:
                continue
            gx = pen + glyph.ox * factor
            gy = baseline + glyph.oy * factor
            gw = glyph.w * factor
            gh = glyph.h * factor
            data.extend((gx, gy, gw, gh,
                         glyph.u0, glyph.v0, glyph.u1, glyph.v1,
                         r_, g_, b_, a_,
                         px_per_texel, 0.0, 0.0, 0.0))
            if base is None:
                base = len(data) // TEXT_STRIDE - 1
            count += 1
            pen += glyph.adv * factor
        if base is not None and count:
            self._add_seg(1, base, count)
            emitted = data[start_len:]
            if len(self._glyph_cache) > 6000:
                self._glyph_cache.clear()
            self._glyph_cache[key] = emitted if isinstance(emitted, array.array) else \
                array.array("f", emitted)

    def text_block(self, text, x, y, width, size, color, weight="regular", line_gap=1.25):
        """Simple wrapping (CJK friendly).  Returns the used height in logical px."""
        if not text:
            return 0.0
        max_px = self.px(width)
        size_px = self.px(size)
        lines = []
        for paragraph in text.split("\n"):
            if not paragraph:
                lines.append("")
                continue
            current = ""
            for ch in paragraph:
                candidate = current + ch
                if current and self.atlas.measure(candidate, size_px, weight) > max_px:
                    # try not to split latin words
                    if ch.isascii() and ch not in " ,.;:!?)]}" and ch != " ":
                        cut = current.rfind(" ")
                        if cut > 0.6 * len(current):
                            lines.append(current[:cut])
                            current = current[cut + 1:] + ch
                            continue
                    lines.append(current)
                    current = ch
                else:
                    current = candidate
            if current:
                lines.append(current)
        line_h = size * line_gap
        for index, line in enumerate(lines):
            self.text(line, x, y + index * line_h, size, color, weight)
        return len(lines) * line_h

    def measure(self, text, size, weight="regular"):
        if self.atlas is None or not self.atlas.ok:
            return 0.0
        return self.atlas.measure(text, self.px(size), weight) / self.scale

    def line_height(self, size, weight="regular", factor=1.0):
        if self.atlas is None or not self.atlas.ok:
            return size * 1.3 * factor
        return self.atlas.line_height(weight) / self.atlas.bake * size * factor

    # -- canvas --------------------------------------------------------
    def canvas(self, x, y, w, h, c0, c1, radius=12.0, grid_step=0.0, grid_alpha=0.0,
               vignette=0.6):
        self.flush()
        prog = self.canvas_prog
        try:
            prog["u_rect"].value = (self.px(x), self.px(y), self.px(w), self.px(h))
            prog["u_c0"].value = premul(c0)
            prog["u_c1"].value = premul(c1)
            prog["u_grid"].value = (self.px(grid_step) if grid_step else 0.0,
                                    float(grid_alpha), 0.6, 0.0)
            prog["u_vignette"].value = float(vignette)
            prog["u_radius"].value = self.px(radius)
            prog["u_res"].value = (float(self.width), float(self.height))
        except Exception:
            pass
        self.ctx.viewport = (0, 0, self.width, self.height)
        self.ctx.scissor = None
        self.canvas_vao.render(self.ctx.TRIANGLE_STRIP, vertices=4)
        self.triangles += 2
        self.clip_stack = []
        self.clip = (0.0, 0.0, float(self.width), float(self.height))

    def immediate(self):
        """Flush queued geometry so raw GL draws can happen in between."""
        self.flush()

    def hsv(self, x, y, w, h, hue, radius=6.0, mode=0, alpha=1.0):
        """HSV gradient quad (saturation/value square, hue or alpha strip)."""
        self.flush()
        prog = self.hsv_prog
        try:
            prog["u_rect"].value = (self.px(x), self.px(y), self.px(w), self.px(h))
            prog["u_hue"].value = float(hue) % 1.0
            prog["u_alpha"].value = float(alpha)
            prog["u_radius"].value = self.px(radius)
            prog["u_mode"].value = int(mode)
            prog["u_res"].value = (float(self.width), float(self.height))
        except Exception:
            pass
        self.ctx.viewport = (0, 0, self.width, self.height)
        self.ctx.scissor = None
        self.hsv_vao.render(self.ctx.TRIANGLE_STRIP, vertices=4)
        self.triangles += 2

    # -- batching ------------------------------------------------------
    def _add_seg(self, kind, start, count):
        clip = self.clip
        if self._segs and self._segs[-1][0] == kind and self._segs[-1][3] == clip:
            seg = self._segs[-1]
            seg[2] += count
        else:
            self._segs.append([kind, start, count, clip])
        if (len(self._shape_data) // SHAPE_STRIDE > MAX_INSTANCES or
                len(self._text_data) // TEXT_STRIDE > MAX_INSTANCES or
                len(self._line_data) // LINE_STRIDE > MAX_INSTANCES):
            self.flush()

    # ------------------------------------------------------------------
    # retained mode: cached blocks of already-built instance data
    # ------------------------------------------------------------------
    def cached_block(self, key, signature):
        """Return a context manager caching the drawing done inside it.
        
        Blocks that turn out to be too small to be worth caching are remembered
        and drawn directly from then on (no overhead at all).

        When the signature matches the previous frame the body is not executed at
        all: the recorded instance buffers are appended as-is (a memcpy).
        """
        if key in getattr(self, "_block_tiny", ()):
            return _NullBlock()
        return _CachedBlock(self, key, signature)

    def _block_enter(self):
        self._block_depth = getattr(self, "_block_depth", 0) + 1
        if self._block_depth > 1:
            return None                     # nested blocks record into the parent
        saved = (self._shape_data, self._text_data, self._line_data, self._segs)
        self._shape_data = array.array("f")
        self._text_data = array.array("f")
        self._line_data = array.array("f")
        self._segs = []
        return saved

    def _block_exit(self, saved, key, signature):
        self._block_depth -= 1
        if saved is None:
            return
        rec = (self._shape_data, self._text_data, self._line_data, self._segs)
        self._shape_data, self._text_data, self._line_data, self._segs = saved
        cache = getattr(self, "_block_cache", None)
        if cache is None:
            cache = self._block_cache = {}
        if len(cache) > 400:
            cache.clear()
        instances = (len(rec[0]) // SHAPE_STRIDE + len(rec[1]) // TEXT_STRIDE +
                     len(rec[2]) // LINE_STRIDE)
        # tiny blocks cost more to replay than to draw: keep them out of the cache
        if instances >= 14:
            cache[key] = (signature, rec[0], rec[1], rec[2],
                          [list(s) for s in rec[3]])
        else:
            tiny = getattr(self, "_block_tiny", None)
            if tiny is None:
                tiny = self._block_tiny = set()
            tiny.add(key)
        self._append_block(rec[0], rec[1], rec[2], rec[3])

    def _block_replay(self, entry):
        _sig, shape, text, line, segs = entry
        self._append_block(shape, text, line, segs)

    def _append_block(self, shape, text, line, segs):
        base = (len(self._shape_data) // SHAPE_STRIDE,
                len(self._text_data) // TEXT_STRIDE,
                len(self._line_data) // LINE_STRIDE)
        self._shape_data.extend(shape)
        self._text_data.extend(text)
        self._line_data.extend(line)
        arrays = (self._shape_data, self._text_data, self._line_data)
        for kind, start, count, clip in segs:
            if kind == 0:
                shifted = start + base[0]
            elif kind == 1:
                shifted = start + base[1]
            else:
                shifted = start + base[2]
            self._segs.append([kind, shifted, count, clip])
        if getattr(self, "_block_depth", 0) > 0:
            return
        if (len(self._shape_data) // SHAPE_STRIDE > MAX_INSTANCES or
                len(self._text_data) // TEXT_STRIDE > MAX_INSTANCES or
                len(self._line_data) // LINE_STRIDE > MAX_INSTANCES):
            self.flush()

    def flush(self):
        if not self._segs:
            return
        ctx = self.ctx
        ctx.viewport = (0, 0, self.width, self.height)
        ctx.scissor = None
        payloads = {
            0: (self._shape_data.tobytes(), SHAPE_STRIDE, self.shape_vbo, self.shape,
                self.shape_vao),
            1: (self._text_data.tobytes(), TEXT_STRIDE, self.text_vbo, self.text_prog,
                self.text_vao),
            2: (self._line_data.tobytes(), LINE_STRIDE, self.line_vbo, self.line_prog,
                self.line_vao),
        }
        for kind, start, count, clip in self._segs:
            try:
                data, stride, vbo, prog, vao = payloads[kind]
                chunk = data[start * stride * 4: (start + count) * stride * 4]
                vbo.write(chunk)
                prog["u_clip"].value = tuple(float(v) for v in clip)
                vao.render(self.ctx.TRIANGLE_STRIP, vertices=4, instances=count)
                self.triangles += count * 2
            except Exception:
                from ..log import log_exc
                log_exc("painter: flush")
        del self._segs[:]

    def release(self):
        for obj in (self.shape_vao, self.text_vao, self.canvas_vao, self.hsv_vao,
                    self.line_vao, self.shape, self.text_prog, self.canvas_prog,
                    self.hsv_prog, self.line_prog, self.shape_vbo, self.text_vbo,
                    self.line_vbo, self.quad):
            try:
                obj.release()
            except Exception:
                pass
