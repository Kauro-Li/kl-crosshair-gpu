"""Overlay effects rendered on the GPU: alignment grid, centre marker, spray trail.

Everything here is analytic SDF geometry evaluated in the fragment shader, so it
scales to any resolution and stays crisp; nothing is rasterised on the CPU.
"""
from __future__ import annotations

import array

from .log import log_exc

QUAD = array.array("f", [-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0])

FULLSCREEN_VS = """#version 430
in vec2 in_pos;
uniform vec2 u_res;
out vec2 v_uv;
void main() {
    v_uv = in_pos * 0.5 + 0.5;
    gl_Position = vec4(in_pos, 0.0, 1.0);
}
"""

GRID_FS = """#version 430
in vec2 v_uv;
out vec4 frag;

uniform vec2  u_res;         // framebuffer size
uniform vec2  u_origin;      // virtual-desktop origin in screen px
uniform float u_step;        // grid spacing in px
uniform vec4  u_color;       // straight rgba
uniform vec2  u_center;      // screen centre in overlay-local px
uniform vec4  u_center_col;  // rgba of the centre marker
uniform float u_marker;      // >0 = draw centre crosshair marker
uniform vec4  u_safe;        // safe zone rect (x, y, w, h) in overlay-local px
uniform vec4  u_safe_col;    // rgba
uniform float u_safe_on;

float line_mask(float coord, float step_px, float width_px) {
    float g = coord / step_px;
    float fw = fwidth(g);
    float d = abs(fract(g + 0.5) - 0.5) / max(fw, 1e-6);
    return 1.0 - clamp(d - width_px, 0.0, 1.0);
}

void main() {
    vec2 px = v_uv * u_res;
    vec2 world = px + u_origin;
    float major = line_mask(world.x, u_step * 4.0, 0.5);
    float minor = line_mask(world.x, u_step, 0.0) * 0.55;
    float gy = line_mask(world.y, u_step * 4.0, 0.5);
    float gy2 = line_mask(world.y, u_step, 0.0) * 0.55;
    float gx = max(major, minor);
    float gyy = max(gy, gy2);
    float grid = max(gx, gyy);

    vec4 acc = vec4(0.0);
    acc = vec4(u_color.rgb * u_color.a * grid, u_color.a * grid) + acc;

    // centre marker: thin long cross through the centre of the primary screen
    if (u_marker > 0.0) {
        vec2 d = abs(px - u_center);
        float arm = 1.0 - clamp(min(d.x, d.y) - 0.5, 0.0, 1.0);
        float longx = (1.0 - clamp(d.y - 0.5, 0.0, 1.0)) * step(d.x, 46.0) * step(6.0, d.x);
        float longy = (1.0 - clamp(d.x - 0.5, 0.0, 1.0)) * step(d.y, 46.0) * step(6.0, d.y);
        float m = max(max(longx, longy), arm * 0.0);
        acc = vec4(u_center_col.rgb * u_center_col.a * m, u_center_col.a * m) + acc * (1.0 - u_center_col.a * m);
    }

    if (u_safe_on > 0.0) {
        vec2 p = px - u_safe.xy;
        vec2 half_size = u_safe.zw * 0.5;
        vec2 c = half_size;
        vec2 q = abs(p - c) - half_size;
        float d = length(max(q, vec2(0.0))) + min(max(q.x, q.y), 0.0);
        float border = 1.0 - clamp(abs(d) - 0.5, 0.0, 1.0);
        acc = vec4(u_safe_col.rgb * u_safe_col.a * border, u_safe_col.a * border) + acc * (1.0 - u_safe_col.a * border);
    }
    frag = acc;
}
"""

SPRAY_VS = """#version 430
in vec2 in_pos;               // unit quad corner (-1..1)
in vec4 in_seg;               // x0, y0, x1, y1  (pixels, overlay-local)
in vec4 in_style;             // radius, alpha, kind, 0
in vec4 in_color;             // straight rgb + unused
uniform vec2 u_res;
out vec2 v_local;
out vec2 v_seg0;
out vec2 v_seg1;
out float v_radius;
out float v_alpha;
out vec3 v_color;
flat out int v_kind;

void main() {
    vec2 a = in_seg.xy;
    vec2 b = in_seg.zw;
    float r = in_style.x + 1.5;
    vec2 lo = min(a, b) - r;
    vec2 hi = max(a, b) + r;
    vec2 px = mix(lo, hi, in_pos * 0.5 + 0.5);
    v_local = px;
    v_seg0 = a;
    v_seg1 = b;
    v_radius = in_style.x;
    v_alpha = in_style.y;
    v_color = in_color.rgb;
    v_kind = int(in_style.z + 0.5);
    gl_Position = vec4(px.x / u_res.x * 2.0 - 1.0, 1.0 - px.y / u_res.y * 2.0, 0.0, 1.0);
}
"""

SPRAY_FS = """#version 430
in vec2 v_local;
in vec2 v_seg0;
in vec2 v_seg1;
in float v_radius;
in float v_alpha;
in vec3 v_color;
flat in int v_kind;
out vec4 frag;

float sd_segment(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a;
    vec2 ba = b - a;
    float h = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
    return length(pa - ba * h);
}

void main() {
    if (v_kind == 2) {
        // waypoint ring (hollow)
        float d = abs(length(v_local - v_seg0) - v_radius * 1.9) - 1.0;
        float cov = clamp(0.5 - d, 0.0, 1.0);
        frag = vec4(v_color * v_alpha * cov, v_alpha * cov);
        return;
    }
    float d = sd_segment(v_local, v_seg0, v_seg1) - v_radius;
    float cov = clamp(0.5 - d, 0.0, 1.0);
    frag = vec4(v_color * v_alpha * cov, v_alpha * cov);
}
"""


def _set(prog, name, value):
    try:
        if name in prog:
            prog[name].value = value
    except Exception:
        pass


class GridRenderer(object):
    """Alignment grid + centre marker + safe-zone rectangle."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.prog = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=GRID_FS)
        self.quad = ctx.buffer(QUAD)
        self.vao = ctx.vertex_array(self.prog, [(self.quad, "2f", "in_pos")])
        self._res = None

    def set_resolution(self, width, height):
        size = (float(width), float(height))
        if self._res != size:
            self._res = size
            _set(self.prog, "u_res", size)

    def draw(self, origin, center, step, alpha, color=(1.0, 1.0, 1.0),
             marker=False, marker_color=(1.0, 0.35, 0.2),
             safe_zone=None, safe_color=(1.0, 0.85, 0.2, 0.5)):
        _set(self.prog, "u_origin", (float(origin[0]), float(origin[1])))
        _set(self.prog, "u_center", (float(center[0]), float(center[1])))
        _set(self.prog, "u_step", float(step))
        _set(self.prog, "u_color", (color[0], color[1], color[2], alpha))
        _set(self.prog, "u_center_col", marker_color)
        _set(self.prog, "u_marker", 1.0 if marker else 0.0)
        if safe_zone is None:
            _set(self.prog, "u_safe_on", 0.0)
        else:
            _set(self.prog, "u_safe", tuple(float(v) for v in safe_zone))
            _set(self.prog, "u_safe_col", safe_color)
            _set(self.prog, "u_safe_on", 1.0)
        self.vao.render(self.ctx.TRIANGLE_STRIP, vertices=4)


class SprayRenderer(object):
    """Instanced SDF capsules: spray trail, impact dots and waypoint rings."""

    MAX_INSTANCES = 4096

    def __init__(self, ctx):
        self.ctx = ctx
        self.prog = ctx.program(vertex_shader=SPRAY_VS, fragment_shader=SPRAY_FS)
        self.quad = ctx.buffer(QUAD)
        self.inst = ctx.buffer(reserve=self.MAX_INSTANCES * 12 * 4, dynamic=True)
        self.vao = ctx.vertex_array(self.prog, [
            (self.quad, "2f", "in_pos"),
            (self.inst, "4f 4f 4f/i", "in_seg", "in_style", "in_color"),
        ])
        self._res = None
        self.count = 0

    def set_resolution(self, width, height):
        size = (float(width), float(height))
        if self._res != size:
            self._res = size
            _set(self.prog, "u_res", size)

    def draw(self, vertices):
        """vertices: flat list of 12 floats per instance."""
        if not vertices:
            return
        count = min(len(vertices) // 12, self.MAX_INSTANCES)
        data = array.array("f", vertices[:count * 12])
        self.inst.write(data.tobytes())
        self.vao.render(self.ctx.TRIANGLE_STRIP, vertices=4, instances=count)

    # -- builders ------------------------------------------------------
    @staticmethod
    def path_instances(points, radius, alpha, color, width=1.0, kind=0):
        """Capsules between consecutive points."""
        verts = []
        r, g, b = color
        for i in range(len(points) - 1):
            x0, y0 = points[i]
            x1, y1 = points[i + 1]
            verts.extend([x0, y0, x1, y1, radius * width, alpha, kind, 0.0, r, g, b, 1.0])
        return verts

    @staticmethod
    def dot_instances(points, radius, alpha, color, kind=1):
        verts = []
        r, g, b = color
        for (x, y) in points:
            verts.extend([x, y, x, y, radius, alpha, kind, 0.0, r, g, b, 1.0])
        return verts

    def release(self):
        for obj in (self.vao, self.prog, self.quad, self.inst):
            try:
                obj.release()
            except Exception:
                pass
