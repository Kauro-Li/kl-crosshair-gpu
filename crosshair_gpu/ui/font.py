"""SDF font atlas loader and text metrics.

The atlas is baked offline by ``tools/bake_font_atlas.py`` into
``assets/font_atlas.bin`` (raw 8-bit SDF) + ``assets/font_atlas.json`` (metrics).
At runtime we only read raw bytes and upload one single-channel texture -- no
Pillow, no FreeType, no CPU glyph rasterising.
"""
from __future__ import annotations

import json
import os
import struct

from ..log import log

DEFAULT_WEIGHT = "regular"


class Glyph(object):
    __slots__ = ("adv", "x", "y", "w", "h", "ox", "oy", "u0", "v0", "u1", "v1")

    def __init__(self, adv, x, y, w, h, ox, oy, uw, uh):
        self.adv = float(adv)
        self.x = int(x)
        self.y = int(y)
        self.w = int(w)
        self.h = int(h)
        self.ox = float(ox)
        self.oy = float(oy)
        self.u0 = float(x) / uw
        self.v0 = float(y) / uh
        self.u1 = float(x + w) / uw
        self.v1 = float(y + h) / uh


class FontAtlas(object):
    """Loads the baked atlas and answers text metrics in *atlas units*."""

    def __init__(self, assets_dir):
        self.ok = False
        self.bake_px = 48.0
        self.spread = 8.0
        self.width = 1
        self.height = 1
        self._data = b""
        self.fonts = {}
        self.bake = 48.0
        json_path = os.path.join(assets_dir, "font_atlas.json")
        bin_path = os.path.join(assets_dir, "font_atlas.bin")
        self.meta = {}
        try:
            with open(json_path, "r", encoding="utf-8") as fh:
                self.meta = json.load(fh)
        except (OSError, ValueError) as exc:
            log("font: cannot read %s (%s)", json_path, exc)
            return
        try:
            with open(bin_path, "rb") as fh:
                blob = fh.read()
        except OSError as exc:
            log("font: cannot read %s (%s)", bin_path, exc)
            return
        if len(blob) < 16 or blob[:4] != b"KLFA":
            log("font: bad atlas header in %s", bin_path)
            return
        version, width, height = struct.unpack("<III", blob[4:16])
        pixels = blob[16:]
        if len(pixels) < width * height:
            log("font: truncated atlas data (%d < %d)", len(pixels), width * height)
            return
        self.width = int(width)
        self.height = int(height)
        self._data = pixels[: width * height]
        self.bake = float(self.meta.get("bake_px", 48))
        self.spread = float(self.meta.get("spread", 8))
        self.bake_px = self.bake
        for weight, info in (self.meta.get("fonts") or {}).items():
            glyphs = {}
            for ch, g in (info.get("glyphs") or {}).items():
                try:
                    glyphs[ch] = Glyph(g["adv"], g["x"], g["y"], g["w"], g["h"],
                                       g.get("ox", 0), g.get("oy", 0), width, height)
                except (KeyError, TypeError, ValueError):
                    continue
            self.fonts[weight] = {
                "glyphs": glyphs,
                "ascent": float(info.get("ascent", self.bake * 0.8)),
                "descent": float(info.get("descent", self.bake * 0.2)),
                "line_height": float(info.get("line_height", self.bake * 1.2)),
            }
        if DEFAULT_WEIGHT not in self.fonts and self.fonts:
            self.fonts[DEFAULT_WEIGHT] = next(iter(self.fonts.values()))
        self.ok = bool(self.fonts)
        total = sum(len(f["glyphs"]) for f in self.fonts.values())
        log("font: atlas %dx%d, %d glyphs, bake %.0fpx, spread %.1f",
            self.width, self.height, total, self.bake, self.spread)

    # ------------------------------------------------------------------
    def texture(self, ctx):
        """Create (once) and return the moderngl texture for the SDF atlas."""
        if not self.ok:
            return None
        cached = getattr(self, "_tex", None)
        if cached is not None:
            return cached
        tex = ctx.texture((self.width, self.height), 1, self._data)
        # plain linear filtering: the SDF itself carries the antialiasing, and
        # mipmaps would only add blur on top of it
        linear = getattr(ctx, "LINEAR", 0x2601)
        tex.filter = (linear, linear)
        tex.repeat_x = False
        tex.repeat_y = False
        self._tex = tex
        return tex

    # ------------------------------------------------------------------
    def _weight(self, weight):
        return self.fonts.get(weight) or self.fonts.get(DEFAULT_WEIGHT) or {}

    def glyph(self, ch, weight=DEFAULT_WEIGHT):
        info = self._weight(weight)
        glyphs = info.get("glyphs") or {}
        g = glyphs.get(ch)
        if g is None:
            g = glyphs.get("?") or glyphs.get("\ufffd")
        return g

    def ascent(self, weight=DEFAULT_WEIGHT):
        return self._weight(weight).get("ascent", self.bake * 0.8)

    def descent(self, weight=DEFAULT_WEIGHT):
        return self._weight(weight).get("descent", self.bake * 0.2)

    def line_height(self, weight=DEFAULT_WEIGHT):
        return self._weight(weight).get("line_height", self.bake * 1.2)

    def advance(self, ch, weight=DEFAULT_WEIGHT):
        g = self.glyph(ch, weight)
        return g.adv if g is not None else self.bake * 0.5

    def measure(self, text, size_px, weight=DEFAULT_WEIGHT):
        """Width of *text* in the same units as *size_px* (cached)."""
        if not text:
            return 0.0
        key = (text, round(float(size_px), 3), weight)
        cache = getattr(self, "_measure_cache", None)
        if cache is None:
            cache = self._measure_cache = {}
        hit = cache.get(key)
        if hit is not None:
            return hit
        value = self._measure_uncached(text, size_px, weight)
        if len(cache) > 8000:
            cache.clear()
        cache[key] = value
        return value

    def _measure_uncached(self, text, size_px, weight=DEFAULT_WEIGHT):
        factor = float(size_px) / self.bake
        total = 0.0
        space = self.advance(" ", weight)
        for ch in text:
            if ch == "\t":
                total += space * 4.0
            else:
                total += self.advance(ch, weight)
        return total * factor

    def missing(self, text, weight=DEFAULT_WEIGHT):
        info = self._weight(weight)
        glyphs = info.get("glyphs") or {}
        return [ch for ch in set(text) if ch not in glyphs and ch not in " \n\t"]
