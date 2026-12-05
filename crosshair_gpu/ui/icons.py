"""Vector icons drawn with GPU primitives (no icon font, no textures)."""
from __future__ import annotations


def _circle(p, cx, cy, r, color):
    p.circle(cx, cy, r, fill=color)


def _ring(p, cx, cy, r, color, w=1.5):
    p.circle(cx, cy, r, border=color, border_w=w)


def _line(p, x0, y0, x1, y1, color, w=1.5):
    p.line(x0, y0, x1, y1, w, color)


def draw(p, name, x, y, size, color, thickness=1.6):
    """Draw *name* inside the logical box (x, y, size, size)."""
    s = float(size)
    cx = x + s * 0.5
    cy = y + s * 0.5
    u = s / 24.0          # design grid unit
    t = max(1.0, u * thickness / 1.6)

    if name == "crosshair":
        inner = 2.2 * u
        outer = 8.6 * u
        for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            _line(p, cx + sx * inner, cy + sy * inner, cx + sx * outer, cy + sy * outer, color, t)
        _circle(p, cx, cy, 1.35 * u, color)
    elif name == "dot":
        _ring(p, cx, cy, 6.5 * u, color, t * 0.8)
        _circle(p, cx, cy, 2.6 * u, color)
    elif name == "cs2":
        # stylised "C" + "2"
        _ring(p, cx - 3.2 * u, cy - 1.0 * u, 5.6 * u, color, t)
        p.rect(cx + 2.0 * u, cy - 5.4 * u, 7.4 * u, t, t * 0.5, fill=color)
        p.rect(cx + 7.0 * u, cy - 5.4 * u, t, 4.6 * u, t * 0.5, fill=color)
        p.rect(cx + 2.0 * u, cy - 1.6 * u, 6.0 * u, t, t * 0.5, fill=color)
        p.rect(cx + 2.0 * u, cy - 1.6 * u, t, 3.2 * u, t * 0.5, fill=color)
        p.rect(cx + 2.0 * u, cy + 3.6 * u, 7.4 * u, t, t * 0.5, fill=color)
    elif name == "spray":
        pts = [(cx - 6.5 * u, cy + 6.0 * u), (cx - 3.0 * u, cy + 1.0 * u),
               (cx + 0.5 * u, cy - 1.6 * u), (cx + 4.0 * u, cy - 5.0 * u),
               (cx + 6.8 * u, cy - 7.4 * u)]
        p.polyline(pts, t * 0.9, color)
        for (px_, py_) in pts:
            _circle(p, px_, py_, max(1.1 * u, t * 0.75), color)
    elif name == "multi":
        p.rect(cx - 8.4 * u, cy - 8.4 * u, 10.6 * u, 10.6 * u, 2.2 * u, border=color, border_w=t)
        p.rect(cx - 1.4 * u, cy - 1.4 * u, 10.6 * u, 10.6 * u, 2.2 * u, border=color, border_w=t)
    elif name == "gear":
        _ring(p, cx, cy, 5.4 * u, color, t)
        for i in range(8):
            import math
            ang = i * math.pi / 4.0
            ca, sa = math.cos(ang), math.sin(ang)
            _line(p, cx + ca * 7.0 * u, cy + sa * 7.0 * u,
                  cx + ca * 9.6 * u, cy + sa * 9.6 * u, color, t * 1.1)
        _circle(p, cx, cy, 1.6 * u, color)
    elif name == "close":
        _line(p, cx - 5.6 * u, cy - 5.6 * u, cx + 5.6 * u, cy + 5.6 * u, color, t)
        _line(p, cx + 5.6 * u, cy - 5.6 * u, cx - 5.6 * u, cy + 5.6 * u, color, t)
    elif name == "minimize":
        p.rect(cx - 6.0 * u, cy - 0.8 * u, 12.0 * u, 1.7 * u, 0.8 * u, fill=color)
    elif name == "chevron_down":
        _line(p, cx - 4.6 * u, cy - 2.0 * u, cx, cy + 3.2 * u, color, t)
        _line(p, cx + 4.6 * u, cy - 2.0 * u, cx, cy + 3.2 * u, color, t)
    elif name == "chevron_right":
        _line(p, cx - 2.0 * u, cy - 4.6 * u, cx + 3.2 * u, cy, color, t)
        _line(p, cx - 2.0 * u, cy + 4.6 * u, cx + 3.2 * u, cy, color, t)
    elif name == "check":
        _line(p, cx - 5.4 * u, cy + 0.4 * u, cx - 1.4 * u, cy + 4.6 * u, color, t)
        _line(p, cx - 1.4 * u, cy + 4.6 * u, cx + 5.8 * u, cy - 4.6 * u, color, t)
    elif name == "plus":
        p.rect(cx - 6.0 * u, cy - 0.9 * u, 12.0 * u, 1.8 * u, 0.9 * u, fill=color)
        p.rect(cx - 0.9 * u, cy - 6.0 * u, 1.8 * u, 12.0 * u, 0.9 * u, fill=color)
    elif name == "trash":
        p.rect(cx - 6.6 * u, cy - 6.0 * u, 13.2 * u, 1.7 * u, 0.8 * u, fill=color)
        p.rect(cx - 2.4 * u, cy - 8.0 * u, 4.8 * u, 1.7 * u, 0.8 * u, fill=color)
        p.rect(cx - 5.2 * u, cy - 4.0 * u, 10.4 * u, 11.0 * u, 2.0 * u, border=color, border_w=t * 0.9)
        _line(p, cx - 1.6 * u, cy - 1.2 * u, cx - 1.6 * u, cy + 5.0 * u, color, t * 0.8)
        _line(p, cx + 1.6 * u, cy - 1.2 * u, cx + 1.6 * u, cy + 5.0 * u, color, t * 0.8)
    elif name == "copy":
        p.rect(cx - 6.4 * u, cy - 6.4 * u, 9.0 * u, 9.0 * u, 2.0 * u, border=color, border_w=t)
        p.rect(cx - 1.0 * u, cy - 1.0 * u, 9.0 * u, 9.0 * u, 2.0 * u, border=color, border_w=t)
    elif name == "folder":
        p.rect(cx - 8.0 * u, cy - 5.4 * u, 6.0 * u, 2.4 * u, 1.0 * u, fill=color)
        p.rect(cx - 8.0 * u, cy - 4.4 * u, 16.0 * u, 10.0 * u, 2.2 * u, border=color, border_w=t)
    elif name == "refresh":
        import math
        for i in range(18):
            a0 = -0.4 + i * 0.30
            a1 = a0 + 0.22
            r = 6.6 * u
            _line(p, cx + math.cos(a0) * r, cy + math.sin(a0) * r,
                  cx + math.cos(a1) * r, cy + math.sin(a1) * r, color, t)
        _line(p, cx + 4.0 * u, cy - 8.4 * u, cx + 7.6 * u, cy - 8.0 * u, color, t)
        _line(p, cx + 7.6 * u, cy - 8.0 * u, cx + 6.6 * u, cy - 4.6 * u, color, t)
    elif name == "warning":
        _line(p, cx, cy - 7.6 * u, cx - 8.0 * u, cy + 6.4 * u, color, t)
        _line(p, cx, cy - 7.6 * u, cx + 8.0 * u, cy + 6.4 * u, color, t)
        _line(p, cx - 8.0 * u, cy + 6.4 * u, cx + 8.0 * u, cy + 6.4 * u, color, t)
        p.rect(cx - 0.9 * u, cy - 2.6 * u, 1.8 * u, 5.2 * u, 0.9 * u, fill=color)
        _circle(p, cx, cy + 4.2 * u, 1.0 * u, color)
    elif name == "gpu":
        p.rect(cx - 8.0 * u, cy - 6.4 * u, 16.0 * u, 12.8 * u, 2.4 * u, border=color, border_w=t)
        _circle(p, cx, cy, 3.4 * u, color)
        for i in range(4):
            off = -4.8 * u + i * 3.2 * u
            p.rect(cx + off, cy + 6.4 * u, 1.5 * u, 2.6 * u, 0.7 * u, fill=color)
    elif name == "edit":
        _line(p, cx - 6.4 * u, cy + 6.0 * u, cx + 5.4 * u, cy - 5.8 * u, color, t)
        _line(p, cx + 5.4 * u, cy - 5.8 * u, cx + 8.0 * u, cy - 3.2 * u, color, t)
        _line(p, cx + 8.0 * u, cy - 3.2 * u, cx - 3.8 * u, cy + 8.6 * u, color, t)
        p.rect(cx - 7.2 * u, cy + 7.0 * u, 14.4 * u, 1.6 * u, 0.8 * u, fill=color)
    elif name == "palette":
        _ring(p, cx, cy, 7.4 * u, color, t)
        _circle(p, cx - 2.8 * u, cy - 2.4 * u, 1.5 * u, color)
        _circle(p, cx + 2.8 * u, cy - 2.8 * u, 1.5 * u, color)
        _circle(p, cx + 0.4 * u, cy + 3.0 * u, 1.5 * u, color)
    elif name == "keyboard":
        p.rect(cx - 8.4 * u, cy - 5.6 * u, 16.8 * u, 11.2 * u, 2.2 * u, border=color, border_w=t)
        for i in range(3):
            p.rect(cx - 5.8 * u + i * 3.4 * u, cy - 2.6 * u, 2.2 * u, 1.6 * u, 0.6 * u, fill=color)
        p.rect(cx - 3.2 * u, cy + 1.2 * u, 6.4 * u, 1.6 * u, 0.6 * u, fill=color)
    elif name == "monitor":
        p.rect(cx - 8.4 * u, cy - 6.8 * u, 16.8 * u, 11.0 * u, 2.2 * u, border=color, border_w=t)
        p.rect(cx - 2.6 * u, cy + 5.4 * u, 5.2 * u, 1.8 * u, 0.7 * u, fill=color)
    elif name == "grid":
        for i in range(3):
            off = -6.0 * u + i * 6.0 * u
            p.rect(cx + off, cy - 7.0 * u, 1.4 * u, 14.0 * u, 0.7 * u, fill=color)
            p.rect(cx - 7.0 * u, cy + off, 14.0 * u, 1.4 * u, 0.7 * u, fill=color)
    elif name == "target":
        _ring(p, cx, cy, 7.6 * u, color, t)
        _ring(p, cx, cy, 3.6 * u, color, t * 0.85)
        _circle(p, cx, cy, 1.2 * u, color)
    elif name == "save":
        p.rect(cx - 7.6 * u, cy - 7.6 * u, 15.2 * u, 15.2 * u, 2.4 * u, border=color, border_w=t)
        p.rect(cx - 4.0 * u, cy - 7.6 * u, 8.0 * u, 5.0 * u, 1.0 * u, fill=color)
        p.rect(cx - 4.6 * u, cy + 1.0 * u, 9.2 * u, 6.6 * u, 1.4 * u, border=color, border_w=t * 0.85)
    elif name == "language":
        _ring(p, cx, cy, 7.6 * u, color, t)
        _line(p, cx - 7.6 * u, cy, cx + 7.6 * u, cy, color, t * 0.85)
        _line(p, cx, cy - 7.6 * u, cx, cy + 7.6 * u, color, t * 0.85)
        _line(p, cx - 5.4 * u, cy - 3.4 * u, cx + 5.4 * u, cy - 3.4 * u, color, t * 0.7)
    elif name == "eye":
        _line(p, cx - 8.0 * u, cy, cx - 4.0 * u, cy - 3.6 * u, color, t * 0.9)
        _line(p, cx - 4.0 * u, cy - 3.6 * u, cx + 4.0 * u, cy - 3.6 * u, color, t * 0.9)
        _line(p, cx + 4.0 * u, cy - 3.6 * u, cx + 8.0 * u, cy, color, t * 0.9)
        _line(p, cx + 8.0 * u, cy, cx + 4.0 * u, cy + 3.6 * u, color, t * 0.9)
        _line(p, cx + 4.0 * u, cy + 3.6 * u, cx - 4.0 * u, cy + 3.6 * u, color, t * 0.9)
        _line(p, cx - 4.0 * u, cy + 3.6 * u, cx - 8.0 * u, cy, color, t * 0.9)
        _circle(p, cx, cy, 2.2 * u, color)
    elif name == "info":
        _ring(p, cx, cy, 7.6 * u, color, t)
        _circle(p, cx, cy - 3.6 * u, 1.2 * u, color)
        p.rect(cx - 0.9 * u, cy - 0.8 * u, 1.8 * u, 5.6 * u, 0.9 * u, fill=color)
