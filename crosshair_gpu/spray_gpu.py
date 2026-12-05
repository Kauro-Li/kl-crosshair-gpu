"""GPU spray-path pipeline.

The spray pattern is a handful of points on the CPU.  Everything that follows
happens on the GPU:

1. a **compute shader** evaluates a Catmull-Rom spline through the shots,
   producing a dense, smooth path (and a mirrored path for the "compensation"
   overlay) -- no CPU interpolation, no per-frame vertex uploads;
2. an **instanced draw** reads that storage buffer directly as vertex data and
   renders antialiased dots (thin for the trail, fat for each shot).

The result is one storage buffer + two draw calls, updated only when the weapon,
shot count or screen geometry changes.
"""
from __future__ import annotations

import array

from .log import log_exc

MAX_SHOTS = 120

QUAD = array.array("f", [-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0])

COMPUTE = """#version 430
layout(local_size_x = 64) in;

layout(std430, binding = 0) buffer InPts  { vec2 pts[]; };
layout(std430, binding = 1) buffer MidPts { vec4 mid[]; };
layout(std430, binding = 2) buffer Shots  { vec4 shots[]; };

uniform int   u_count;
uniform int   u_sub;
uniform vec2  u_origin;
uniform float u_scale;
uniform float u_alpha;
uniform float u_shot_alpha;
uniform vec2  u_mirror;

vec2 to_screen(vec2 p) {
    vec2 m = p * u_mirror;
    return u_origin + vec2(m.x, -m.y) * u_scale;
}

void main() {
    int idx = int(gl_GlobalInvocationID.x);
    int total = u_count * u_sub;
    if (idx >= total) return;
    int seg = idx / u_sub;
    float t = float(idx - seg * u_sub) / float(u_sub);
    int i0 = max(seg - 1, 0);
    int i1 = seg;
    int i2 = min(seg + 1, u_count - 1);
    int i3 = min(seg + 2, u_count - 1);
    vec2 p0 = pts[i0];
    vec2 p1 = pts[i1];
    vec2 p2 = pts[i2];
    vec2 p3 = pts[i3];
    float t2 = t * t;
    float t3 = t2 * t;
    vec2 p = 0.5 * ((2.0 * p1) + (-p0 + p2) * t +
                    (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2 +
                    (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3);
    mid[idx] = vec4(to_screen(p), float(seg) + t, u_alpha);
    if (idx < u_count) {
        shots[idx] = vec4(to_screen(pts[idx]), 0.0, u_shot_alpha);
    }
}
"""

DRAW_VS = """#version 430
in vec2 in_pos;
in vec4 in_pt;               // x, y, progress, alpha
uniform vec2 u_res;
uniform float u_trail_r;
uniform float u_shot_r;
uniform float u_shot_pass;   // 0 = trail layer, 1 = shot-dot layer
out vec2 v_local;
out float v_radius;
out float v_alpha;
out vec3 v_color;
uniform vec3 u_color;
void main() {
    // explicit pass flag: the trail can never accidentally take the shot colour
    float is_shot = u_shot_pass;
    float radius = mix(u_trail_r, u_shot_r, is_shot);
    v_color = u_color;
    vec2 px = in_pt.xy + in_pos * (radius + 1.5);
    v_local = in_pos * (radius + 1.5);
    v_radius = radius;
    v_alpha = in_pt.w;
    gl_Position = vec4(px.x / u_res.x * 2.0 - 1.0, 1.0 - px.y / u_res.y * 2.0, 0.0, 1.0);
}
"""

DRAW_FS = """#version 430
in vec2 v_local;
in float v_radius;
in float v_alpha;
in vec3 v_color;
out vec4 frag;
void main() {
    float d = length(v_local) - v_radius;
    float cov = clamp(0.5 - d, 0.0, 1.0);
    float a = v_alpha * cov;
    frag = vec4(v_color * a, a);
}
"""


class SprayGPU(object):
    """GPU spray path renderer (compute spline + instanced SDF dots)."""

    def __init__(self, ctx, mgl=None):
        self.ctx = ctx
        self.mgl = mgl
        self.compute = ctx.compute_shader(COMPUTE)
        self.program = ctx.program(vertex_shader=DRAW_VS, fragment_shader=DRAW_FS)
        self.quad = ctx.buffer(QUAD)
        self.in_buf = ctx.buffer(reserve=MAX_SHOTS * 2 * 4, dynamic=True)
        self.sub = 12
        self.mid_size = MAX_SHOTS * self.sub
        self.mid_buf = ctx.buffer(reserve=self.mid_size * 4 * 4, dynamic=True)
        self.shots_buf = ctx.buffer(reserve=MAX_SHOTS * 4 * 4, dynamic=True)
        self.trail_vao = ctx.vertex_array(self.program, [
            (self.quad, "2f", "in_pos"), (self.mid_buf, "4f/i", "in_pt")])
        self.shots_vao = ctx.vertex_array(self.program, [
            (self.quad, "2f", "in_pos"), (self.shots_buf, "4f/i", "in_pt")])
        self._res = None
        self.count = 0
        self._uploaded_key = None

    def set_resolution(self, width, height):
        size = (float(width), float(height))
        if self._res != size:
            self._res = size
            self._set("u_res", size)

    def _set(self, name, value):
        try:
            if name in self.program:
                self.program[name].value = value
        except Exception:
            pass

    def _setc(self, name, value):
        try:
            if name in self.compute:
                self.compute[name].value = value
        except Exception:
            pass

    # ------------------------------------------------------------------
    def update(self, points, origin, scale, alpha=1.0, mirrored=False,
               shot_alpha=None):
        """Upload the pattern and run the compute pass (only when it changes)."""
        if not points:
            self.count = 0
            return
        pts = points[:MAX_SHOTS]
        key = (tuple((round(p[0], 3), round(p[1], 3)) for p in pts),
               round(origin[0], 2), round(origin[1], 2), round(scale, 4),
               round(alpha, 3), bool(mirrored),
               None if shot_alpha is None else round(float(shot_alpha), 3))
        if key == self._uploaded_key:
            return
        self._uploaded_key = key
        self.count = len(pts)
        flat = array.array("f")
        for (x, y) in pts:
            flat.extend((float(x), float(y)))
        self.in_buf.write(flat.tobytes())
        self.in_buf.bind_to_storage_buffer(0)
        self.mid_buf.bind_to_storage_buffer(1)
        self.shots_buf.bind_to_storage_buffer(2)
        self._setc("u_count", self.count)
        self._setc("u_sub", self.sub)
        self._setc("u_origin", (float(origin[0]), float(origin[1])))
        self._setc("u_scale", float(scale))
        self._setc("u_alpha", float(alpha))
        self._setc("u_shot_alpha",
                   float(alpha if shot_alpha is None else max(0.0, min(1.0, shot_alpha))))
        self._setc("u_mirror", (-1.0, -1.0) if mirrored else (1.0, 1.0))
        total = self.count * self.sub
        groups = max(1, (total + 63) // 64)
        try:
            self.compute.run(groups)
        except Exception:
            log_exc("spray: compute")

    def draw(self, trail_radius=1.4, shot_radius=3.2, color=(1.0, 0.62, 0.24),
             shot_color=None):
        if self.count < 2:
            return
        self._set("u_trail_r", float(trail_radius))
        self._set("u_shot_r", float(shot_radius))
        trail_c = tuple(float(c) for c in color)
        shot_c = trail_c if shot_color is None else tuple(float(c) for c in shot_color)
        # pass 1: the polyline (trail colour only)
        self._set("u_color", trail_c)
        self._set("u_shot_pass", 0.0)
        self.trail_vao.render(self.ctx.TRIANGLE_STRIP, vertices=4,
                              instances=self.count * self.sub)
        # pass 2: the shot dots (shot colour only, on top -- no colour blending)
        self._set("u_color", shot_c)
        self._set("u_shot_pass", 1.0)
        self.shots_vao.render(self.ctx.TRIANGLE_STRIP, vertices=4, instances=self.count)
        self._set("u_shot_pass", 0.0)

    def release(self):
        for obj in (self.trail_vao, self.shots_vao, self.program, self.compute,
                    self.quad, self.in_buf, self.mid_buf, self.shots_buf):
            try:
                obj.release()
            except Exception:
                pass
