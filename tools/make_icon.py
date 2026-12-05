"""Render the application icon (PNG + multi-size ICO) for the window / taskbar.

Design: dark rounded square with a soft blue glow, a crisp white crosshair and a
short "spray trail" accent rising from the centre (the product's signature).
Small sizes get a simplified, thicker variant so they stay legible at 16 px.
"""
from __future__ import annotations

import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(os.path.dirname(HERE), "assets")

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)

ACCENT = (61, 123, 255)          # #3D7BFF (UI accent)
ACCENT_2 = (53, 200, 255)        # #35C8FF (cyan)
INK = (238, 246, 240, 255)
DARK_TOP = (26.0, 38.0, 52.0)
DARK_BOTTOM = (8.0, 11.0, 15.0)


def _rounded_mask(n: int, margin: float, radius: float) -> np.ndarray:
    """Antialiased rounded-rect mask (float 0..1)."""
    img = Image.new("L", (n, n), 0)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([margin, margin, n - 1 - margin, n - 1 - margin],
                           radius=radius, fill=255)
    return np.asarray(img, dtype=np.float32) / 255.0


def render(size: int, supersample: int = 8) -> Image.Image:
    n = int(size) * int(supersample)
    s = float(n)
    margin = s * 0.035
    radius = s * 0.225

    backdrop = _rounded_mask(n, margin, radius)
    inner_mask = _rounded_mask(n, margin + max(1.2 * supersample, s * 0.012),
                               max(radius - s * 0.012, 0.0))

    # --- background: vertical slate gradient + soft blue glow at the centre -----
    t = np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]
    column = (np.asarray(DARK_TOP, np.float32)[None, :] * (1.0 - t)
              + np.asarray(DARK_BOTTOM, np.float32)[None, :] * t)
    rgb = np.repeat(column[:, None, :], n, axis=1).astype(np.float32)

    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    cx = cy = s * 0.5
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / (s * 0.5)
    glow = np.clip(1.0 - dist, 0.0, 1.0) ** 2.2
    accent = np.asarray(ACCENT, np.float32)
    and_glow = (0.30 * glow)[:, :, None]
    rgb = rgb * (1.0 - and_glow) + accent[None, None, :] * and_glow

    # --- rim: blue -> cyan diagonal gradient ------------------------------------
    mix = np.clip((xx / s) * 0.55 + (1.0 - yy / s) * 0.45, 0.0, 1.0)[:, :, None]
    rim_rgb = (np.asarray(ACCENT, np.float32)[None, None, :] * (1.0 - mix)
               + np.asarray(ACCENT_2, np.float32)[None, None, :] * mix)
    ring = np.clip(backdrop - inner_mask, 0.0, 1.0)

    rgba = np.zeros((n, n, 4), np.float32)
    rgba[:, :, :3] = rgb
    rgba[:, :, 3] = backdrop * 255.0
    ring_a = (ring * 255.0)[:, :, None]
    rgba[:, :, :3] = rim_rgb * (ring_a / 255.0) + rgba[:, :, :3] * (1.0 - ring_a / 255.0)
    rgba[:, :, 3] = np.maximum(rgba[:, :, 3], ring_a[:, :, 0])

    image = Image.fromarray(np.clip(np.rint(rgba), 0, 255).astype(np.uint8), "RGBA")
    draw = ImageDraw.Draw(image)

    small = size <= 32
    if small:
        arm_w = max(1.4 * supersample, s * 0.062)
        gap = s * 0.135
        arm_end = s * 0.370
        dot_r = max(1.1 * supersample, s * 0.085)
        trail = False
    else:
        arm_w = max(1.3 * supersample, s * 0.045)
        gap = s * 0.115
        arm_end = s * 0.320
        dot_r = max(0.9 * supersample, s * 0.055)
        trail = True

    def capsule(x0, y0, x1, y1, width, colour=INK):
        draw.line([(x0, y0), (x1, y1)], fill=colour, width=int(round(width)))
        r = width * 0.5
        for px, py in ((x0, y0), (x1, y1)):
            draw.ellipse([px - r, py - r, px + r, py + r], fill=colour)

    # four white arms of the crosshair
    capsule(cx - gap, cy, cx - arm_end, cy, arm_w)
    capsule(cx + gap, cy, cx + arm_end, cy, arm_w)
    capsule(cx, cy - gap, cx, cy - arm_end, arm_w)
    capsule(cx, cy + gap, cx, cy + arm_end, arm_w)

    # centre dot in the accent colour
    draw.ellipse([cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r],
                 fill=ACCENT_2 + (255,))

    if trail:
        # a short spray trail: dots rising up-right, fading out
        count = 5
        for i in range(count):
            f = (i + 1) / float(count + 1)
            px = cx + s * (0.055 + 0.16 * f)
            py = cy - s * (0.145 + 0.20 * f)
            r = s * (0.028 - 0.004 * i)
            alpha = int(230 * (1.0 - 0.55 * f))
            col = tuple(int(ACCENT_2[k] * (1 - f) + ACCENT[k] * f) for k in range(3))
            draw.ellipse([px - r, py - r, px + r, py + r], fill=col + (alpha,))

    # tiny highlight at the top-left edge for depth
    if not small:
        glow_layer = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow_layer)
        gd.ellipse([s * 0.16, s * 0.14, s * 0.44, s * 0.30], fill=(255, 255, 255, 26))
        glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(s * 0.03))
        image = Image.alpha_composite(image, glow_layer)

    return image.resize((size, size), Image.LANCZOS)


def main() -> int:
    os.makedirs(ASSETS, exist_ok=True)
    images = [(sz, render(sz)) for sz in SIZES]
    png = os.path.join(ASSETS, "app.png")
    images[-1][1].save(png, format="PNG", optimize=True)
    ico = os.path.join(ASSETS, "app.ico")
    images[-1][1].save(ico, format="ICO", sizes=[(sz, sz) for sz in SIZES])
    print("icon: %s %dx%d" % (png, SIZES[-1], SIZES[-1]))
    print("icon: %s  sizes=%s" % (ico, ",".join(str(x) for x in SIZES)))
    # a 4x preview strip so the design can be eyeballed
    strip = Image.new("RGBA", (sum(SIZES) + 8 * len(SIZES), SIZES[-1]), (12, 14, 18, 255))
    x = 0
    for sz, img in images:
        strip.alpha_composite(img, (x, SIZES[-1] - sz))
        x += sz + 8
    strip.save(os.path.join(ASSETS, "app_preview.png"))
    print("icon: %s (preview strip)" % os.path.join(ASSETS, "app_preview.png"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
