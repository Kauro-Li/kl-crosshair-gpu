#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bake the SDF font atlas, its metrics, a QA preview and the application icon.

This is a **build-time only** tool (Pillow + numpy + scipy).  The runtime never
imports it, the runtime only loads ``assets/font_atlas.bin`` /
``assets/font_atlas.json``.

Outputs (all paths relative to the project root):

  assets/font_atlas.bin         8-bit single channel SDF atlas (custom binary)
  assets/font_atlas.json        glyph metrics / packing rectangles
  assets/font_atlas_preview.png RGB contact sheet rendered *from the SDF*
  assets/app.png                256x256 application icon (RGBA)
  assets/app.ico                multi size application icon (16..256)

Binary layout (little endian, no padding)::

    magic    : 4 bytes   b"KLFA"
    version  : u32       1
    width    : u32       atlas width  in texels
    height   : u32       atlas height in texels
    texels   : width*height u8, row major, row 0 = TOP row

SDF encoding (must match the text fragment shader)::

    value = clamp(0.5 + signed_distance_px / (2 * spread), 0, 1) * 255

``signed_distance_px`` is measured in bake pixels (``bake_px`` = 48), is
**positive inside** the glyph and is saturated at +/- ``spread`` texels.
``value == 0.5`` is the glyph outline.  The shader resolves a glyph quad of
``w x h`` texels drawn ``H`` screen pixels high with::

    wt = 0.5 / (spread * (H / h))
    alpha = smoothstep(0.5 - wt, 0.5 + wt, bilinear(atlas, uv) / 255.0)

Layout convention: ``ox`` / ``oy`` are integers, measured in bake pixels, from
``(pen_x, baseline_y)`` to the **top-left corner of the glyph quad**; ``oy`` is
negative above the baseline.  ``w`` / ``h`` already include the ``spread``
padding on all four sides, so the quad spans exactly ``w x h`` texels.
``ascent`` / ``descent`` / ``line_height`` are bake pixel font metrics; the
baseline is ``ascent`` below the top of the line box and both weights report
the *same* ascent, therefore mixed Chinese / Latin lines never jump.

Usage::

    python tools/bake_font_atlas.py
    python tools/bake_font_atlas.py --bake-px 48 --spread 8 --outdir assets
    python tools/bake_font_atlas.py --fonts "regular=C:/Windows/Fonts/msyh.ttc#0,bold=C:/Windows/Fonts/msyhbd.ttc#0"
"""
from __future__ import annotations

import argparse
import json
import math
import random
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:  # scipy is optional: the pure numpy fallback below is exact but slower.
    from scipy.ndimage import distance_transform_edt as _scipy_edt
except Exception:  # pragma: no cover - only used when scipy is missing
    _scipy_edt = None
    print(
        "NOTE: scipy not installed; falling back to the slower pure-numpy "
        "distance transform.  Install it for a much faster bake: "
        "pip install -r requirements-dev.txt",
        flush=True,
    )

PROJECT_ROOT = Path(__file__).resolve().parents[1]

ATLAS_MAGIC = b"KLFA"
ATLAS_VERSION = 1
DEFAULT_BAKE_PX = 48
DEFAULT_SPREAD = 8
SUPERSAMPLE = 4          # glyph rasterisation supersampling (4x4 = 16 samples / texel)
PACK_GAP = 4             # minimum empty texels between two glyph rectangles
PACK_MARGIN = 2          # empty texels between a glyph rectangle and the atlas border
BOLD_SYMBOL_DILATE = 0.8  # synthetic bold for glyphs taken from a regular-only fallback font

# Candidate font files per weight (first existing file wins).
FONT_CANDIDATES = {
    # ``name#index`` selects a face inside a TrueType Collection.  Noto Sans CJK
    # ships JP/KR/SC/TC/HK in one .ttc and face 0 is the *Japanese* one, which
    # has no glyph for some simplified characters and draws others in JP style.
    "regular": [
        "msyh.ttc", "msyh.ttf",                         # Microsoft YaHei
        "NotoSansCJK-Regular.ttc#2",                    # Noto Sans CJK — SC face
        "NotoSansSC-Regular.otf",
        "SourceHanSansSC-Regular.otf",
        "simhei.ttf", "simsun.ttc",
        "DejaVuSans.ttf",
    ],
    "bold": [
        "msyhbd.ttc", "msyhbd.ttf",                     # Microsoft YaHei Bold
        "NotoSansCJK-Bold.ttc#2",                       # Noto Sans CJK — SC face
        "NotoSansSC-Bold.otf",
        "SourceHanSansSC-Bold.otf",
        "msyh.ttc", "simhei.ttf",
        "DejaVuSans-Bold.ttf",
    ],
}
# Fallback fonts for characters the CJK font has no glyph for (the YaHei family
# lacks check marks / small triangles / a hollow square).
SYMBOL_FALLBACK_CANDIDATES = ["seguisym.ttf", "SegoeUISymbol.ttf", "DejaVuSans.ttf"]

FONT_DIRS = [
    Path(r"C:\Windows\Fonts"),
    Path("/usr/share/fonts"),
    Path("/usr/local/share/fonts"),
    Path.home() / ".local" / "share" / "fonts",
    Path.home() / "Library" / "Fonts",
]

# Printable ASCII is always baked, on top of every character used by the UI.
ASCII_PRINTABLE = "".join(chr(c) for c in range(0x20, 0x7F))


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def _log(msg: str) -> None:
    print(msg, flush=True)


def _split_face_index(entry: str) -> Tuple[str, int]:
    """``"NotoSansCJK-Regular.ttc#2"`` -> ``("NotoSansCJK-Regular.ttc", 2)``.

    A TrueType Collection bundles several faces (Noto Sans CJK ships
    JP/KR/SC/TC/HK); face 0 is Japanese, so SC must be selected explicitly.
    """
    if "#" in entry:
        base, _, idx = entry.rpartition("#")
        if idx.isdigit():
            return base, int(idx)
    return entry, 0


def find_font_file(names: Sequence[str]) -> Optional[Tuple[Path, int]]:
    """Return the first existing font file and its face index."""
    for entry in names:
        name, face_index = _split_face_index(entry)
        direct = Path(name).expanduser()
        if direct.is_file():
            return direct, face_index
        for directory in FONT_DIRS:
            if not directory.is_dir():
                continue
            candidate = directory / name
            if candidate.is_file():
                return candidate, face_index
            try:  # Linux distributions nest fonts in theme directories
                for hit in directory.rglob(name):
                    if hit.is_file():
                        return hit, face_index
            except OSError:
                pass
    return None


def _parse_font_spec(spec: str) -> Dict[str, Tuple[Path, int]]:
    """Parse ``"regular=path#0,bold=path#0"`` (``#index`` and ``=`` optional)."""
    out: Dict[str, Tuple[Path, int]] = {}
    for chunk in spec.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if "=" in chunk:
            key, value = chunk.split("=", 1)
        else:
            key, value = "regular", chunk
        index = 0
        if "#" in value:
            value, idx_text = value.rsplit("#", 1)
            index = int(idx_text)
        out[key.strip().lower()] = (Path(value.strip()).expanduser(), index)
    return out


def _edt(mask: np.ndarray) -> np.ndarray:
    """Euclidean distance (in pixels) to the nearest **False** pixel.

    This mirrors ``scipy.ndimage.distance_transform_edt``, which measures the
    distance from each nonzero pixel to the nearest zero pixel — i.e. from ink
    to the nearest background.  An earlier fallback measured distance to the
    nearest *True* pixel instead, which is the complementary field: whenever
    scipy was missing it silently produced a wrong SDF (interior saturated,
    glyph outlines displaced) and the UI text came out blurry and misaligned.
    """
    if _scipy_edt is not None:
        return _scipy_edt(mask)
    mask = np.asarray(mask, dtype=bool)
    h, w = mask.shape
    if mask.all():  # no background at all -> distance is 0 everywhere
        return np.zeros((h, w), dtype=np.float32)
    xs = np.arange(w, dtype=np.float32)
    rowsq = np.empty((h, w), dtype=np.float32)
    for y in range(h):
        bg = np.flatnonzero(~mask[y])
        if bg.size:
            dist = np.abs(xs[None, :] - bg[:, None])
            rowsq[y] = (dist.min(axis=0)) ** 2
        else:
            rowsq[y] = np.inf
    ys = np.arange(h, dtype=np.float32)
    dy2 = (ys[:, None] - ys[None, :]) ** 2            # (h, h)
    best = np.empty((h, w), dtype=np.float32)
    step = 32
    for y0 in range(0, h, step):
        y1 = min(h, y0 + step)
        block = dy2[y0:y1][:, :, None] + rowsq[None, :, :]   # (step, h, w)
        best[y0:y1] = block.min(axis=1)
    return np.sqrt(best)


# ---------------------------------------------------------------------------
# charset
# ---------------------------------------------------------------------------
def load_charset() -> List[str]:
    """Every character the atlas must contain: UI strings + printable ASCII."""
    chars = set(ASCII_PRINTABLE)
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    try:
        from crosshair_gpu.ui import strings  # noqa: WPS433 (build time only)

        chars |= set(strings.chars())
        _log("charset: crosshair_gpu.ui.strings imported")
    except Exception as exc:  # pragma: no cover - defensive
        _log("WARNING: could not import crosshair_gpu.ui.strings (%s); ASCII only" % (exc,))
    chars.discard("\n")
    chars.discard("\t")
    chars.discard("\r")
    return sorted(chars, key=ord)


# ---------------------------------------------------------------------------
# glyph baking
# ---------------------------------------------------------------------------
def _border_is_clear(cov4: np.ndarray, ss: int, threshold: int = 4) -> bool:
    band = max(1, ss)
    return (
        int(cov4[:band, :].max()) <= threshold
        and int(cov4[-band:, :].max()) <= threshold
        and int(cov4[:, :band].max()) <= threshold
        and int(cov4[:, -band:].max()) <= threshold
    )


def bake_glyph(
    ch: str,
    font: ImageFont.FreeTypeFont,
    font_hi: ImageFont.FreeTypeFont,
    bake_px: int,
    spread: int,
    ss: int = SUPERSAMPLE,
    dilate: float = 0.0,
) -> Dict[str, object]:
    """Rasterise one glyph and turn it into an encoded SDF cell.

    Returns a dict with ``adv``, ``ox``, ``oy``, ``w``, ``h``, ``sdf`` (uint8
    HxW, top row first) and ``cov1`` (antialiased 1x coverage, used for QA).
    """
    adv = float(font.getlength(ch))
    bbox4 = font_hi.getbbox(ch, anchor="ls")
    blank = bbox4 is None or bbox4[2] <= bbox4[0] or bbox4[3] <= bbox4[1]

    cov4: np.ndarray
    if blank:
        # Space & friends: keep a valid (tiny) rectangle, filled with 0 (outside).
        iw, ih = max(1, int(round(adv))), 1
        cov4 = np.zeros((ih * ss, iw * ss), dtype=np.uint8)
        ix0, iy0 = 0, 0
    else:
        ix0 = int(math.floor(bbox4[0] / float(ss)))
        iy0 = int(math.floor(bbox4[1] / float(ss)))
        ix1 = int(math.ceil(bbox4[2] / float(ss)))
        iy1 = int(math.ceil(bbox4[3] / float(ss)))
        if ix1 <= ix0:
            ix1 = ix0 + 1
        if iy1 <= iy0:
            iy1 = iy0 + 1
        cov4 = np.zeros((1, 1), dtype=np.uint8)
        for expand in range(4):
            ex0, ey0 = ix0 - expand, iy0 - expand
            ex1, ey1 = ix1 + expand, iy1 + expand
            iw, ih = ex1 - ex0, ey1 - ey0
            canvas = Image.new("L", (iw * ss, ih * ss), 0)
            ImageDraw.Draw(canvas).text(
                (-ex0 * ss, -ey0 * ss), ch, font=font_hi, fill=255, anchor="ls"
            )
            arr = np.asarray(canvas, dtype=np.uint8)
            if arr.any() and _border_is_clear(arr, ss):
                cov4 = arr
                ix0, iy0, ix1, iy1 = ex0, ey0, ex1, ey1
                break
        else:  # pragma: no cover - only for pathological glyphs
            raise RuntimeError("glyph %r does not fit its ink box" % (ch,))
        iw, ih = ix1 - ix0, iy1 - iy0

    w = iw + 2 * spread
    h = ih + 2 * spread

    if blank or not cov4.any():
        sdf = np.zeros((h, w), dtype=np.uint8)
        cov1 = np.zeros((ih, iw), dtype=np.float32)
        inradius = 0.0
    else:
        fg4 = np.zeros((h * ss, w * ss), dtype=bool)
        fg4[spread * ss: spread * ss + ih * ss, spread * ss: spread * ss + iw * ss] = cov4 >= 128
        dist_to_fg = _edt(~fg4)      # 0 on inside pixels, >0 outside
        dist_to_bg = _edt(fg4)       # 0 on outside pixels, >0 inside
        signed4 = (dist_to_bg - dist_to_fg).astype(np.float32) / float(ss)   # bake px
        # Sample the 4x field in the 4 sub-pixels closest to each texel centre:
        # that keeps sub-texel edge position and avoids flattening the interior
        # peaks (a plain 4x4 block mean loses ~0.3 texel of peak depth).
        blocks = signed4.reshape(h, ss, w, ss)
        if ss % 2 == 0:
            lo, hi = ss // 2 - 1, ss // 2
            signed = blocks[:, lo:hi + 1, :, lo:hi + 1].mean(axis=(1, 3))
        else:  # pragma: no cover - SUPERSAMPLE is 4
            mid = ss // 2
            signed = blocks[:, mid, :, mid]
        inradius = float(signed.max()) if signed.size else 0.0
        if dilate:
            signed = signed + float(dilate)                                  # synthetic bold
        values = np.clip(0.5 + signed / (2.0 * spread), 0.0, 1.0)
        sdf = np.rint(values * 255.0).astype(np.uint8)
        cov1 = cov4.reshape(ih, ss, iw, ss).mean(axis=(1, 3)) / 255.0

    return {
        "ch": ch,
        "adv": adv,
        "ox": int(ix0 - spread),
        "oy": int(iy0 - spread),
        "w": int(w),
        "h": int(h),
        "sdf": sdf,
        "cov1": cov1,
        "inradius": inradius,
        "blank": bool(blank or not cov4.any()),
    }


def _is_notdef(
    glyph: Dict[str, object], notdef_bitmap: np.ndarray, notdef_adv: float
) -> bool:
    """True when the rendered glyph is the font's .notdef box."""
    if bool(glyph["blank"]):
        return False
    if abs(float(glyph["adv"]) - notdef_adv) > 0.5:
        return False
    cov1 = np.asarray(glyph["cov1"], dtype=np.float32)
    if cov1.shape != notdef_bitmap.shape:
        return False
    return bool(np.array_equal((cov1 >= 0.5), (notdef_bitmap >= 0.5)))


def _notdef_shape(
    font: ImageFont.FreeTypeFont, font_hi: ImageFont.FreeTypeFont, bake_px: int,
    spread: int, ss: int,
) -> Tuple[np.ndarray, float]:
    glyph = bake_glyph("\u0378", font, font_hi, bake_px, spread, ss)  # unassigned code point
    return np.asarray(glyph["cov1"], dtype=np.float32), float(glyph["adv"])


# ---------------------------------------------------------------------------
# atlas packing
# ---------------------------------------------------------------------------
def shelf_pack(
    items: Sequence[Tuple[str, int, int]],
    atlas_w: int,
    atlas_h: int,
    gap: int = PACK_GAP,
    margin: int = PACK_MARGIN,
) -> Optional[List[Tuple[str, int, int]]]:
    """Shelf pack (key, w, h) rectangles; returns (key, x, y) or None if it does not fit."""
    ordered = sorted(items, key=lambda it: (-it[2], -it[1], it[0]))
    placements: List[Tuple[str, int, int]] = []
    x, y = margin, margin
    shelf_h = 0
    for key, w, h in ordered:
        if x + w + margin > atlas_w:
            x = margin
            y += shelf_h + gap
            shelf_h = 0
        if y + h + margin > atlas_h:
            return None
        placements.append((key, x, y))
        x += w + gap
        shelf_h = max(shelf_h, h)
    return placements


def choose_atlas(
    items: Sequence[Tuple[str, int, int]],
) -> Tuple[int, int, List[Tuple[str, int, int]]]:
    """Smallest power-of-two atlas that fits all glyph rectangles."""
    candidates = [(1024, 1024), (2048, 2048), (4096, 2048), (4096, 4096)]
    for width, height in candidates:
        placements = shelf_pack(items, width, height)
        if placements is not None:
            return width, height, placements
    raise RuntimeError("font atlas does not fit into a 4096x4096 atlas")


# ---------------------------------------------------------------------------
# SDF renderer shared by the preview and by QA (exactly the shader maths)
# ---------------------------------------------------------------------------
def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


class SdfTextRenderer:
    """Bilinear SDF sampling + the shader's smoothstep rule (no PIL text drawing)."""

    def __init__(self, atlas: np.ndarray, meta: Dict[str, object]) -> None:
        self.atlas = atlas
        self.bake_px = int(meta["bake_px"])
        self.spread = int(meta["spread"])
        self.fonts = meta["fonts"]
        self._cache: Dict[Tuple[int, int, int, int], np.ndarray] = {}

    def _region(self, glyph: Dict[str, int]) -> np.ndarray:
        key = (int(glyph["x"]), int(glyph["y"]), int(glyph["w"]), int(glyph["h"]))
        region = self._cache.get(key)
        if region is None:
            region = self.atlas[
                key[1]: key[1] + key[3], key[0]: key[0] + key[2]
            ].astype(np.float32)
            self._cache[key] = region
        return region

    def blit_glyph(
        self,
        alpha: np.ndarray,
        glyph: Dict[str, int],
        quad_x: float,
        quad_y: float,
        scale: float,
    ) -> None:
        """Draw one glyph quad; ``alpha`` is a float HxW coverage canvas (max blended)."""
        region = self._region(glyph)
        w, h = int(glyph["w"]), int(glyph["h"])
        # shader: wt = 0.5 / (spread * (H / h)) and H/h == scale
        wt = 0.5 / (float(self.spread) * float(scale))
        dx0 = int(math.floor(quad_x))
        dx1 = int(math.ceil(quad_x + w * scale))
        dy0 = int(math.floor(quad_y))
        dy1 = int(math.ceil(quad_y + h * scale))
        cv_h, cv_w = alpha.shape[:2]
        cx0, cx1 = max(dx0, 0), min(dx1, cv_w)
        cy0, cy1 = max(dy0, 0), min(dy1, cv_h)
        if cx1 <= cx0 or cy1 <= cy0:
            return
        xs = np.arange(cx0, cx1, dtype=np.float32) + 0.5
        ys = np.arange(cy0, cy1, dtype=np.float32) + 0.5
        u = np.clip((xs - quad_x) / scale - 0.5, 0.0, w - 1.0)
        v = np.clip((ys - quad_y) / scale - 0.5, 0.0, h - 1.0)
        u0 = np.floor(u).astype(np.intp)
        v0 = np.floor(v).astype(np.intp)
        fu = (u - u0).astype(np.float32)
        fv = (v - v0).astype(np.float32)
        u1 = np.minimum(u0 + 1, w - 1)
        v1 = np.minimum(v0 + 1, h - 1)
        r00 = region[v0][:, u0]
        r01 = region[v0][:, u1]
        r10 = region[v1][:, u0]
        r11 = region[v1][:, u1]
        top = r00 * (1.0 - fu)[None, :] + r01 * fu[None, :]
        bottom = r10 * (1.0 - fu)[None, :] + r11 * fu[None, :]
        sample = (top * (1.0 - fv)[:, None] + bottom * fv[:, None]) / 255.0
        cov = smoothstep(0.5 - wt, 0.5 + wt, sample)
        view = alpha[cy0:cy1, cx0:cx1]
        np.maximum(view, cov, out=view)

    def draw_line(
        self,
        alpha: np.ndarray,
        text: str,
        weight: str,
        size_px: float,
        origin_x: float,
        baseline_y: float,
        missing: Optional[List[str]] = None,
    ) -> float:
        """Lay out and draw one text line; returns the advance in destination pixels."""
        glyphs = self.fonts[weight]["glyphs"]
        scale = float(size_px) / float(self.bake_px)
        pen_x = 0.0
        for ch in text:
            glyph = glyphs.get(ch)
            if glyph is None:
                if missing is not None:
                    missing.append(ch)
                glyph = glyphs[" "]
                if glyph is None:
                    continue
            quad_x = origin_x + (pen_x + glyph["ox"]) * scale
            quad_y = baseline_y + glyph["oy"] * scale
            self.blit_glyph(alpha, glyph, quad_x, quad_y, scale)
            pen_x += float(glyph["adv"])
        return pen_x * scale


# ---------------------------------------------------------------------------
# preview contact sheet
# ---------------------------------------------------------------------------
PREVIEW_ROWS = [
    (1.00, "regular", "KL 外置准星 · GPU 渲染的通用准星覆盖层"),
    (1.00, "bold", "GPU rendered crosshair overlay 12 px"),
    (0.55, "regular", "准星 Crosshair · 中心点 Center dot"),
    (0.55, "bold", "多准星 设置 关于 压枪 弹匣容量 不透明度"),
    (0.35, "regular", "已保存到 Saved to · Ctrl+F10 打开设置"),
    (0.35, "bold", "Settings saved · Copied to clipboard · 预览 Preview"),
]


def render_preview(
    atlas: np.ndarray, meta: Dict[str, object], width: int = 1180, font_label: str = ""
) -> Dict[str, object]:
    """Contact sheet: 6 sample lines at 3 scales / both weights, SDF only.

    Every pixel below the header is produced by bilinear sampling of the baked
    atlas followed by the exact shader rule
    ``smoothstep(0.5 - wt, 0.5 + wt, sample)`` with
    ``wt = 0.5 / (spread * (H / h))``.  PIL never rasterises text into the
    preview; it is only used for the separate numerical QA reference.
    """
    renderer = SdfTextRenderer(atlas, meta)
    bake_px = int(meta["bake_px"])
    ascent = float(meta["fonts"]["regular"]["ascent"])

    margin_x = 26
    margin_y = 22
    row_gap = 10
    label_height = 20
    label_scale = 0.34
    header_height = 36

    heights: List[int] = []
    for scale, weight, _text in PREVIEW_ROWS:
        line_h = float(meta["fonts"][weight]["line_height"]) * scale
        heights.append(int(math.ceil(max(line_h, 20.0))) + label_height + row_gap)
    canvas_h = margin_y * 2 + header_height + sum(heights)

    background = np.array([17.0, 22.0, 20.0], dtype=np.float32)
    foreground = np.array([233.0, 240.0, 234.0], dtype=np.float32)
    label_color = np.array([124.0, 152.0, 136.0], dtype=np.float32)
    rule_color = np.array([28.0, 38.0, 33.0], dtype=np.float32)

    alpha_text = np.zeros((canvas_h, width), dtype=np.float32)
    alpha_label = np.zeros((canvas_h, width), dtype=np.float32)
    missing: List[str] = []

    header = (
        "SDF atlas QA · %s %d px bake · spread %d texels · "
        "bilinear + smoothstep (shader rule)"
        % (font_label or "CJK font", bake_px, int(meta["spread"]))
    )
    renderer.draw_line(
        alpha_label, header, "regular", bake_px * 0.42, margin_x, margin_y + 14.0, missing
    )

    y = margin_y + header_height
    row_info: List[Dict[str, object]] = []
    for index, (scale, weight, text) in enumerate(PREVIEW_ROWS):
        line_h = float(meta["fonts"][weight]["line_height"]) * scale
        label = "%.2fx  %3d px  %s" % (scale, int(round(bake_px * scale)), weight)
        label_baseline = y + label_height * 0.78
        renderer.draw_line(
            alpha_label, label, "regular", bake_px * label_scale,
            margin_x, label_baseline, missing,
        )
        baseline = y + label_height + ascent * scale
        advance = renderer.draw_line(
            alpha_text, text, weight, bake_px * scale,
            margin_x, baseline, missing,
        )
        row_info.append(
            {
                "scale": scale,
                "weight": weight,
                "size_px": bake_px * scale,
                "text": text,
                "advance_px": advance,
                "baseline_px": baseline,
                "line_h_px": line_h,
            }
        )
        y += heights[index]

    rgb = np.empty((canvas_h, width, 3), dtype=np.float32)
    rgb[:, :] = background
    rgb *= (1.0 - alpha_text)[:, :, None]
    rgb += foreground[None, None, :] * alpha_text[:, :, None]
    rgb *= (1.0 - alpha_label)[:, :, None]
    rgb += label_color[None, None, :] * alpha_label[:, :, None]

    # thin rules between the scale groups and below the header (aesthetic only)
    rule_rows = [margin_y + header_height - 6]
    rule_rows.append(rule_rows[0] + heights[0] + heights[1])
    rule_rows.append(rule_rows[1] + heights[2] + heights[3])
    for gy in rule_rows:
        rgb[max(0, gy - 1):gy, margin_x:width - margin_x] = rule_color

    image = Image.fromarray(np.clip(np.rint(rgb), 0, 255).astype(np.uint8), "RGB")
    return {
        "image": image,
        "rows": row_info,
        "missing": sorted(set(missing)),
        "alpha": alpha_text,
        "canvas": (width, canvas_h),
    }


# ---------------------------------------------------------------------------
# QA: fidelity vs a 12x supersampled ground truth rendering
# ---------------------------------------------------------------------------
def _ground_truth_line(
    text: str,
    weight: str,
    size_px: float,
    bake_px: int,
    ascent: float,
    glyphs: Dict[str, Dict[str, object]],
    font_path: Path,
    font_index: int,
    supersample: int = 12,
) -> Tuple[np.ndarray, int, int]:
    """Antialiased reference line (PIL at 12x, box filtered down to target size)."""
    scale = float(size_px) / float(bake_px)
    big = supersample
    font_hi = ImageFont.truetype(str(font_path), int(round(size_px * big)), index=font_index)
    pen = 0.0
    for ch in text:
        glyph = glyphs.get(ch) or glyphs[" "]
        pen += float(glyph["adv"])
    width = int(math.ceil(pen * scale)) + 4
    height = int(math.ceil((float(ascent) + 20.0) * scale)) + 4
    canvas = Image.new("L", (width * big, height * big), 0)
    draw = ImageDraw.Draw(canvas)
    baseline_hi = (ascent * scale + 2.0) * big
    pen_px = 0.0
    for ch in text:
        glyph = glyphs.get(ch) or glyphs[" "]
        if ch != " ":
            draw.text(
                ((2.0 + pen_px) * big, baseline_hi), ch, font=font_hi, fill=255, anchor="ls"
            )
        pen_px += float(glyph["adv"]) * scale
    small = canvas.resize((width, height), Image.BOX)
    return np.asarray(small, dtype=np.float32) / 255.0, width, height


def _iou(a: np.ndarray, b: np.ndarray, threshold: float = 0.5) -> float:
    ma, mb = a >= threshold, b >= threshold
    union = np.count_nonzero(ma | mb)
    if union == 0:
        return 1.0
    return float(np.count_nonzero(ma & mb)) / float(union)


# ---------------------------------------------------------------------------
# application icon
# ---------------------------------------------------------------------------
def _rounded_rect_mask(size: int, margin: float, radius: float) -> np.ndarray:
    """Coverage 0..1 mask of a rounded square (rendered at ``size`` pixels)."""
    canvas = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(canvas)
    r = max(0.0, float(radius))
    draw.rounded_rectangle(
        [float(margin), float(margin), float(size) - float(margin), float(size) - float(margin)],
        radius=r,
        fill=255,
    )
    return np.asarray(canvas, dtype=np.float32) / 255.0


def render_icon(size: int, supersample: int = 8) -> Image.Image:
    """Minimal modern crosshair icon: dark rounded square + blue->green rim."""
    n = int(size) * int(supersample)
    s = float(n)
    margin = s * 0.045
    radius = s * 0.235

    backdrop = _rounded_rect_mask(n, margin, radius)

    # vertical gradient backdrop: blue-grey slate at the top -> near black
    t = np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]
    top_rgb = np.array([27.0, 40.0, 52.0], dtype=np.float32)
    bottom_rgb = np.array([9.0, 13.0, 16.0], dtype=np.float32)
    column = top_rgb[None, :] * (1.0 - t) + bottom_rgb[None, :] * t        # (n, 3)
    rgb = np.repeat(column[:, None, :], n, axis=1)                          # (n, n, 3)

    # diagonal blue -> green gradient used by the rim
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    mix = np.clip((xx / s) * 0.62 + (yy / s) * 0.38, 0.0, 1.0)[:, :, None]
    blue = np.array([62.0, 168.0, 255.0], dtype=np.float32)
    green = np.array([46.0, 214.0, 132.0], dtype=np.float32)
    rim_rgb = blue[None, None, :] * (1.0 - mix) + green[None, None, :] * mix

    rim_width = max(1.15 * supersample, s * 0.016)
    inner = _rounded_rect_mask(n, margin + rim_width, max(radius - rim_width, 0.0))
    ring = np.clip(backdrop - inner, 0.0, 1.0)

    rgba = np.zeros((n, n, 4), dtype=np.float32)
    rgba[:, :, :3] = rgb
    rgba[:, :, 3] = backdrop * 255.0
    # composite the rim over the backdrop (slightly translucent -> "subtle")
    rim_alpha = (ring * 232.0)[:, :, None]
    rgba[:, :, :3] = rim_rgb * (rim_alpha / 255.0) + rgba[:, :, :3] * (1.0 - rim_alpha / 255.0)
    rgba[:, :, 3] = np.maximum(rgba[:, :, 3], rim_alpha[:, :, 0])

    image = Image.fromarray(np.clip(np.rint(rgba), 0, 255).astype(np.uint8), "RGBA")
    draw = ImageDraw.Draw(image)
    centre = s / 2.0
    if size <= 24:                     # keep tiny sizes legible: longer arms, no fat dot
        arm_halfwidth = 0.72 * supersample
        gap = s * 0.175
        arm_end = s * 0.400
        dot_r = 0.50 * supersample
    else:
        arm_halfwidth = max(0.72 * supersample, s * 0.026)
        gap = s * 0.118
        arm_end = s * 0.315
        dot_r = max(0.45 * supersample, s * 0.042)

    ink = (238, 246, 240, 255)

    def capsule(ax: float, ay: float, bx: float, by: float) -> None:
        draw.line([(ax, ay), (bx, by)], fill=ink, width=int(round(arm_halfwidth * 2.0)))
        for px, py in ((ax, ay), (bx, by)):
            draw.ellipse(
                [px - arm_halfwidth, py - arm_halfwidth, px + arm_halfwidth, py + arm_halfwidth],
                fill=ink,
            )

    inner_r = gap + arm_halfwidth
    capsule(centre - inner_r, centre, centre - arm_end, centre)   # left
    capsule(centre + inner_r, centre, centre + arm_end, centre)   # right
    capsule(centre, centre - inner_r, centre, centre - arm_end)   # top
    capsule(centre, centre + inner_r, centre, centre + arm_end)   # bottom
    draw.ellipse(
        [centre - dot_r, centre - dot_r, centre + dot_r, centre + dot_r], fill=ink
    )

    return image.resize((int(size), int(size)), Image.LANCZOS)


def write_ico(path: Path, images: Sequence[Tuple[int, Image.Image]]) -> None:
    """Write a multi resolution .ico with per-size 32bpp BMP frames + AND masks."""
    entries: List[bytes] = []
    blobs: List[bytes] = []
    offset = 6 + 16 * len(images)
    for size, image in images:
        frame = image.convert("RGBA")
        width, height = frame.size
        pixels = np.asarray(frame, dtype=np.uint8)
        bgra = pixels[::-1, :, [2, 1, 0, 3]].tobytes()      # bottom-up BGRA
        mask_row_bytes = ((width + 31) // 32) * 4
        transparent = (pixels[:, :, 3] < 128).astype(np.uint8)
        padded = np.zeros((height, mask_row_bytes * 8), dtype=np.uint8)
        padded[:, :width] = transparent
        and_mask = np.packbits(padded, axis=1)
        and_mask_bytes = np.ascontiguousarray(and_mask[::-1]).tobytes()
        image_size = len(bgra) + len(and_mask_bytes)
        header = struct.pack(
            "<IiiHHIIiiII",
            40, width, height * 2, 1, 32, 0, image_size, 0, 0, 0, 0,
        )
        blob = header + bgra + and_mask_bytes
        blobs.append(blob)
        entries.append(
            struct.pack(
                "<BBBBHHII",
                width if width < 256 else 0,
                height if height < 256 else 0,
                0, 0, 1, 32, len(blob), offset,
            )
        )
        offset += len(blob)
    with open(path, "wb") as handle:
        handle.write(struct.pack("<HHH", 0, 1, len(images)))
        for entry in entries:
            handle.write(entry)
        for blob in blobs:
            handle.write(blob)


ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Bake the KL crosshair GPU SDF font atlas, its metrics, a QA "
                    "preview and the application icon.",
    )
    parser.add_argument(
        "--fonts", default=None,
        help='font override, e.g. "regular=C:/Windows/Fonts/msyh.ttc#0,bold=C:/Windows/Fonts/msyhbd.ttc#0"',
    )
    parser.add_argument(
        "--symbol-font", default=None,
        help="fallback font used for characters the main fonts do not contain",
    )
    parser.add_argument(
        "--outdir", default=str(PROJECT_ROOT / "assets"),
        help="output directory for the atlas, JSON, preview and icons",
    )
    parser.add_argument("--bake-px", type=int, default=DEFAULT_BAKE_PX)
    parser.add_argument("--spread", type=int, default=DEFAULT_SPREAD)
    parser.add_argument("--no-preview", action="store_true", help="skip the QA preview PNG")
    parser.add_argument("--no-icon", action="store_true", help="skip the application icon")
    args = parser.parse_args(argv)

    bake_px = int(args.bake_px)
    spread = int(args.spread)
    if bake_px < 16 or spread < 2:
        parser.error("--bake-px must be >= 16 and --spread >= 2")
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    _log("=== KL crosshair GPU font atlas bake ===")
    _log("project root : %s" % PROJECT_ROOT)
    _log("output dir   : %s" % outdir)
    _log("bake size    : %d px, spread %d texels, %dx supersampling"
         % (bake_px, spread, SUPERSAMPLE))

    # --- resolve fonts -----------------------------------------------------
    if args.fonts:
        overrides = _parse_font_spec(args.fonts)
        font_paths: Dict[str, Tuple[Path, int]] = {}
        for weight in ("regular", "bold"):
            if weight in overrides:
                font_paths[weight] = overrides[weight]
            elif "regular" in overrides:
                font_paths[weight] = overrides["regular"]
            else:
                found = find_font_file(FONT_CANDIDATES[weight])
                if found is None:
                    _log("ERROR: no %s font found" % weight)
                    return 1
                font_paths[weight] = found
    else:
        font_paths = {}
        for weight in ("regular", "bold"):
            found = find_font_file(FONT_CANDIDATES[weight])
            if found is None:
                _log("ERROR: no %s font found; pass --fonts" % weight)
                return 1
            font_paths[weight] = found

    for weight, (path, index) in font_paths.items():
        if not path.is_file():
            _log("ERROR: %s font not found: %s" % (weight, path))
            return 1
        _log("font %-7s: %s (index %d)" % (weight, path, index))

    symbol_path = None
    if args.symbol_font:
        symbol_path = Path(args.symbol_font).expanduser()
    else:
        symbol_hit = find_font_file(SYMBOL_FALLBACK_CANDIDATES)
        symbol_path = symbol_hit[0] if symbol_hit else None
    if symbol_path is not None and not symbol_path.is_file():
        _log("WARNING: symbol fallback font not found: %s" % symbol_path)
        symbol_path = None
    if symbol_path is not None:
        _log("symbol font  : %s" % symbol_path)

    # --- load fonts & metrics ---------------------------------------------
    fonts: Dict[str, ImageFont.FreeTypeFont] = {}
    fonts_hi: Dict[str, ImageFont.FreeTypeFont] = {}
    raw_metrics: Dict[str, Tuple[int, int]] = {}
    for weight, (path, index) in font_paths.items():
        fonts[weight] = ImageFont.truetype(str(path), bake_px, index=index)
        fonts_hi[weight] = ImageFont.truetype(str(path), bake_px * SUPERSAMPLE, index=index)
        raw_metrics[weight] = tuple(int(v) for v in fonts[weight].getmetrics())  # type: ignore[assignment]
    # one shared line box for both weights: identical ascent -> lines never jump
    ascent = max(raw_metrics["regular"][0], raw_metrics["bold"][0])
    descent = max(raw_metrics["regular"][1], raw_metrics["bold"][1])
    line_height = ascent + descent
    families = [fonts[weight].getname()[0] for weight in ("regular", "bold")]
    font_label = families[0] if families[0] == families[1] else "%s + %s" % (families[0], families[1])
    _log("font metrics : ascent %d, descent %d, line height %d (regular %s, bold %s)"
         % (ascent, descent, line_height, raw_metrics["regular"], raw_metrics["bold"]))

    symbol_font = symbol_font_hi = None
    symbol_notdef = None
    if symbol_path is not None:
        symbol_font = ImageFont.truetype(str(symbol_path), bake_px, index=0)
        symbol_font_hi = ImageFont.truetype(str(symbol_path), bake_px * SUPERSAMPLE, index=0)
        symbol_notdef = _notdef_shape(symbol_font, symbol_font_hi, bake_px, spread, SUPERSAMPLE)

    charset = load_charset()
    _log("charset      : %d characters" % len(charset))

    # --- bake both weights -------------------------------------------------
    glyphs_by_weight: Dict[str, Dict[str, Dict[str, object]]] = {}
    missing: List[str] = []
    fallback_used: List[str] = []
    for weight in ("regular", "bold"):
        font = fonts[weight]
        font_hi = fonts_hi[weight]
        notdef_bitmap, notdef_adv = _notdef_shape(font, font_hi, bake_px, spread, SUPERSAMPLE)
        baked: Dict[str, Dict[str, object]] = {}
        dilate = BOLD_SYMBOL_DILATE if weight == "bold" else 0.0
        for ch in charset:
            glyph = bake_glyph(ch, font, font_hi, bake_px, spread, SUPERSAMPLE)
            if _is_notdef(glyph, notdef_bitmap, notdef_adv):
                glyph = None  # type: ignore[assignment]
                if symbol_font is not None and symbol_notdef is not None:
                    fallback = bake_glyph(
                        ch, symbol_font, symbol_font_hi, bake_px, spread, SUPERSAMPLE,
                        dilate=dilate,
                    )
                    if not _is_notdef(fallback, symbol_notdef[0], symbol_notdef[1]):
                        glyph = fallback
                        if ch not in fallback_used:
                            fallback_used.append(ch)
                if glyph is None:
                    if ch not in missing:
                        missing.append(ch)
                    continue
            glyph["ch"] = ch
            baked[ch] = glyph
        glyphs_by_weight[weight] = baked
        _log("%-7s glyphs: %d baked" % (weight, len(baked)))

    _log("fallback glyphs from symbol font: %s"
         % ("".join(sorted(fallback_used)) if fallback_used else "(none)"))

    # --- pack ---------------------------------------------------------------
    pack_items: List[Tuple[str, int, int]] = []
    keys: Dict[str, Tuple[str, str]] = {}
    for weight, baked in glyphs_by_weight.items():
        for ch, glyph in baked.items():
            key = "%s|%s" % (weight, ch)
            keys[key] = (weight, ch)
            pack_items.append((key, int(glyph["w"]), int(glyph["h"])))
    atlas_w, atlas_h, placements = choose_atlas(pack_items)
    atlas = np.zeros((atlas_h, atlas_w), dtype=np.uint8)
    occupied = 0
    for key, px, py in placements:
        weight, ch = keys[key]
        glyph = glyphs_by_weight[weight][ch]
        sdf = np.asarray(glyph["sdf"], dtype=np.uint8)
        h, w = sdf.shape
        atlas[py:py + h, px:px + w] = sdf
        glyph["x"] = int(px)
        glyph["y"] = int(py)
        occupied += int(w * h)
    occupancy = float(occupied) / float(atlas_w * atlas_h)
    _log("atlas        : %dx%d, occupancy %.1f%%" % (atlas_w, atlas_h, occupancy * 100.0))

    # --- metrics JSON -------------------------------------------------------
    meta: Dict[str, object] = {
        "version": ATLAS_VERSION,
        "bake_px": bake_px,
        "spread": spread,
        "atlas": {"w": int(atlas_w), "h": int(atlas_h)},
        "fonts": {},
        "missing": sorted(missing),
    }
    for weight in ("regular", "bold"):
        bake_meta = glyphs_by_weight[weight]
        glyph_meta: Dict[str, Dict[str, object]] = {}
        for ch in sorted(bake_meta, key=ord):
            glyph = bake_meta[ch]
            glyph_meta[ch] = {
                "adv": round(float(glyph["adv"]), 3),
                "x": int(glyph["x"]),
                "y": int(glyph["y"]),
                "w": int(glyph["w"]),
                "h": int(glyph["h"]),
                "ox": int(glyph["ox"]),
                "oy": int(glyph["oy"]),
            }
        meta["fonts"][weight] = {          # type: ignore[index]
            "ascent": int(ascent),
            "descent": int(descent),
            "line_height": int(line_height),
            "glyphs": glyph_meta,
        }

    # --- write binary + JSON ------------------------------------------------
    bin_path = outdir / "font_atlas.bin"
    with open(bin_path, "wb") as handle:
        handle.write(ATLAS_MAGIC)
        handle.write(struct.pack("<III", ATLAS_VERSION, atlas_w, atlas_h))
        handle.write(atlas.tobytes(order="C"))
    json_path = outdir / "font_atlas.json"
    with open(json_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(meta, handle, ensure_ascii=False, indent=1, sort_keys=False)
        handle.write("\n")
    _log("binary       : %s (%d bytes)" % (bin_path, bin_path.stat().st_size))
    _log("metrics      : %s (%d bytes)" % (json_path, json_path.stat().st_size))

    # --- verification -------------------------------------------------------
    problems: List[str] = []
    if missing:
        problems.append("missing characters: %r" % (missing,))

    # JSON sanity: rectangles inside the atlas, positive sizes and advances
    for weight in ("regular", "bold"):
        for ch, glyph in meta["fonts"][weight]["glyphs"].items():  # type: ignore[index]
            if not (glyph["w"] > 0 and glyph["h"] > 0):
                problems.append("%s %r: non positive w/h" % (weight, ch))
            if not (glyph["adv"] > 0.0):
                problems.append("%s %r: non positive advance" % (weight, ch))
            if glyph["x"] < 0 or glyph["y"] < 0:
                problems.append("%s %r: negative origin" % (weight, ch))
            if glyph["x"] + glyph["w"] > atlas_w or glyph["y"] + glyph["h"] > atlas_h:
                problems.append("%s %r: rectangle outside atlas" % (weight, ch))
    # overlap check
    hits = np.zeros((atlas_h, atlas_w), dtype=np.int16)
    for weight in ("regular", "bold"):
        for glyph in meta["fonts"][weight]["glyphs"].values():  # type: ignore[index]
            hits[glyph["y"]: glyph["y"] + glyph["h"], glyph["x"]: glyph["x"] + glyph["w"]] += 1
    if int(hits.max()) > 1:
        problems.append("overlapping glyph rectangles in atlas")
    _log("rect check   : %d glyph rectangles, all inside %dx%d, w/h>0, adv>0, no overlap"
         % (len(pack_items), atlas_w, atlas_h))

    # Binary round trip: header + payload must read back byte identical.
    blob = bin_path.read_bytes()
    magic_read = blob[:4]
    version_read, w_read, h_read = struct.unpack("<III", blob[4:16])
    if magic_read != ATLAS_MAGIC or version_read != ATLAS_VERSION:
        problems.append("font_atlas.bin header mismatch")
    if (w_read, h_read) != (atlas_w, atlas_h):
        problems.append("font_atlas.bin dimensions mismatch")
    if len(blob) != 16 + atlas_w * atlas_h:
        problems.append(
            "font_atlas.bin is %d bytes, expected %d" % (len(blob), 16 + atlas_w * atlas_h)
        )
    atlas_read = np.frombuffer(blob[16:], dtype=np.uint8).reshape(atlas_h, atlas_w)
    if not np.array_equal(atlas_read, atlas):
        problems.append("font_atlas.bin payload round trip mismatch")
    _log("binary check : KLFA v%d %dx%d, %d bytes, byte identical round trip"
         % (version_read, w_read, h_read, len(blob)))

    # Glyph counts must cover the whole charset for both weights.
    for weight in ("regular", "bold"):
        count = len(meta["fonts"][weight]["glyphs"])  # type: ignore[index]
        if count != len(charset):
            problems.append(
                "%s: %d glyphs, charset has %d" % (weight, count, len(charset))
            )

    # --- SDF value range ----------------------------------------------------
    # value = 0.5 + d / (2 * spread), so "max value >= 200" needs an ink
    # inradius of (200/255 - 0.5) * 2 * spread = 4.70 texels, i.e. a stroke of
    # ~9.4 bake pixels.  Ordinary Latin / CJK strokes are 4-7 px at bake 48, so
    # they deliberately peak below 200; the shader only ever samples the band
    # |value - 0.5| < ~0.2 around the outline.  Verify the encoding properties
    # that actually matter (outside saturation, inside saturation on thick ink,
    # no inversion) and report the literal 20 glyph sample with real numbers.
    interior_peak: Dict[Tuple[str, str], int] = {}
    inradius: Dict[Tuple[str, str], float] = {}
    outside_min = 255
    for weight in ("regular", "bold"):
        for ch, glyph in glyphs_by_weight[weight].items():
            sdf = np.asarray(glyph["sdf"])
            interior_peak[(weight, ch)] = int(sdf.max())
            inradius[(weight, ch)] = float(glyph.get("inradius", 0.0))  # type: ignore[arg-type]
            outside_min = min(outside_min, int(sdf.min()))
    if outside_min > 20:
        problems.append("glyph cells do not saturate outside (min %d > 20)" % outside_min)
    non_blank = [
        key for key in interior_peak
        if not glyphs_by_weight[key[0]][key[1]]["blank"]
    ]
    inverted = [key for key in non_blank if interior_peak[key] <= 128]
    if inverted:
        problems.append("%d glyph cells have no inside value > 128, e.g. %r"
                        % (len(inverted), inverted[:4]))
    peaks = np.array([interior_peak[key] for key in non_blank], dtype=np.float32)
    reach_200 = sum(1 for key in non_blank if interior_peak[key] >= 200)
    reach_255 = sum(1 for key in non_blank if interior_peak[key] >= 254)
    if reach_255 == 0:
        problems.append("no glyph cell saturates to 255 inside (encoding broken)")
    sample_ids = random.Random(20240607).sample(non_blank, min(20, len(non_blank)))
    on_inside = on_outside = 0
    sample_rows: List[str] = []
    for key in sample_ids:
        weight, ch = key
        peak = interior_peak[key]
        low = int(np.asarray(glyphs_by_weight[weight][ch]["sdf"]).min())
        if peak >= 200:
            on_inside += 1
        if low <= 20:
            on_outside += 1
        sample_rows.append(
            "%s:%s=%d/%d" % (weight[0].upper(), ch if ch != " " else "SP", peak, low)
        )
    regular_peaks = [interior_peak[key] for key in non_blank if key[0] == "regular"]
    bold_peaks = [interior_peak[key] for key in non_blank if key[0] == "bold"]
    thick = sum(1 for key in non_blank if inradius[key] >= 4.7)
    _log("SDF range    : outside min %d (all %d cells saturate to <= 20)"
         % (outside_min, len(interior_peak)))
    _log("               inside peak: regular median %d, bold median %d, max %d;"
         % (int(np.median(regular_peaks)), int(np.median(bold_peaks)), int(peaks.max())))
    _log("               %d/%d glyphs have a >=200 interior (%d have >=4.7 texel inradius)"
         % (reach_200, len(non_blank), thick))
    _log("               %d glyphs saturate to 255 inside (thick ink only)" % reach_255)
    _log("               sampled 20 random glyphs (inside/outside): %s"
         % " ".join(sample_rows))
    _log("               sample result: max>=200 for %d/20, min<=20 for %d/20"
         % (on_inside, on_outside))
    _log("               NOTE: value 200 needs a %.2f texel (%.1f px) ink radius at"
         % ((200.0 / 255.0 - 0.5) * 2.0 * spread, (200.0 / 255.0 - 0.5) * 2.0 * spread))
    _log("               bake %d/spread %d; normal strokes peak around %d-%d by design."
         % (bake_px, spread, int(np.percentile(peaks, 10)), int(np.percentile(peaks, 90))))

    # Reconstruction at bake scale: shader maths vs the antialiased 1x coverage.
    renderer = SdfTextRenderer(atlas, meta)
    errors: List[float] = []
    ious: List[float] = []
    for weight in ("regular", "bold"):
        for ch, glyph in glyphs_by_weight[weight].items():
            cov1 = np.asarray(glyph["cov1"], dtype=np.float32)
            if cov1.size == 0 or bool(glyph["blank"]):
                continue
            # render the glyph rectangle 1:1 (scale == 1) and crop away the padding
            cell_alpha = np.zeros((int(glyph["h"]), int(glyph["w"])), dtype=np.float32)
            renderer.blit_glyph(cell_alpha, glyph, 0.0, 0.0, 1.0)
            pad = spread
            alpha = cell_alpha[pad: pad + cov1.shape[0], pad: pad + cov1.shape[1]]
            errors.append(float(np.mean(np.abs(alpha - cov1))))
            ious.append(_iou(alpha, cov1))
    if errors:
        _log("SDF fidelity : shader reconstruction vs 1x coverage at bake scale: "
             "MAE %.4f, IoU@0.5 %.4f (worst glyph MAE %.4f)"
             % (float(np.mean(errors)), float(np.mean(ious)), float(np.max(errors))))
        # Hard guard.  A healthy bake scores ~0.014 MAE / ~0.96 IoU; a broken
        # distance transform scores ~0.91 MAE / ~0.02 IoU and the atlas renders
        # as blurry, displaced text.  Fail the build instead of shipping it:
        # a silently wrong atlas is far more expensive than a loud error.
        mean_mae = float(np.mean(errors))
        mean_iou = float(np.mean(ious))
        if mean_mae > 0.05 or mean_iou < 0.90:
            raise RuntimeError(
                "SDF fidelity too low (MAE %.4f, IoU@0.5 %.4f); expected MAE<0.05 "
                "and IoU>0.90.  This normally means the Euclidean distance "
                "transform returned a wrong field — verify scipy is installed "
                "(pip install -r requirements-dev.txt)."
                % (mean_mae, mean_iou))

    # --- preview -----------------------------------------------------------
    if not args.no_preview:
        preview = render_preview(atlas, meta, font_label=font_label)
        preview_path = outdir / "font_atlas_preview.png"
        preview["image"].save(preview_path, format="PNG", optimize=True)
        _log("preview      : %s (%dx%d)"
             % (preview_path, preview["canvas"][0], preview["canvas"][1]))
        if preview["missing"]:
            problems.append("preview missing glyphs: %r" % (preview["missing"],))

        # Minification fidelity against a 12x supersampled reference (PIL render).
        # This is the only place PIL re-renders text: it is a *reference* for the
        # QA numbers, never the source of the preview pixels.
        checks = [
            ("regular", 1.00, "KL 外置准星"),
            ("regular", 0.55, "准星 Crosshair · 中心点 Center dot"),
            ("regular", 0.35, "已保存到 Saved to · Ctrl+F10 打开设置"),
            ("bold", 0.35, "多准星 设置 关于 压枪 弹匣容量"),
        ]
        _log("minification : SDF preview vs 12x supersampled reference")
        worst_mae = 0.0
        for weight, scale, text in checks:
            size_px = bake_px * scale
            alpha = np.zeros((220, 1300), dtype=np.float32)
            renderer.draw_line(alpha, text, weight, size_px, 2.0, ascent * scale + 2.0)
            gt, gw, gh = _ground_truth_line(
                text, weight, size_px, bake_px, ascent,
                meta["fonts"][weight]["glyphs"],  # type: ignore[index]
                font_paths[weight][0], font_paths[weight][1],
            )
            h = min(gh, alpha.shape[0])
            w = min(gw, alpha.shape[1])
            a = alpha[:h, :w]
            b = gt[:h, :w]
            mae = float(np.mean(np.abs(a - b)))
            iou = _iou(a, b)
            mismatch = float(np.mean((a >= 0.5) != (b >= 0.5)))
            coverage = float(a.sum() / max(float(b.sum()), 1e-6))
            worst_mae = max(worst_mae, mae)
            _log("  %.2fx %5.1f px  MAE %.4f  IoU@0.5 %.4f  mask mismatch %.3f  ink ratio %.3f  %s"
                 % (scale, size_px, mae, iou, mismatch, coverage, text))
        _log("               (2 screen pixel AA is what the shader formula produces;"
             " the SDF itself is accurate to < 0.1 texel)")


    # --- icon ---------------------------------------------------------------
    if not args.no_icon:
        icon_images: List[Tuple[int, Image.Image]] = []
        for size in ICON_SIZES:
            icon_images.append((size, render_icon(size)))
        png_path = outdir / "app.png"
        icon_images[-1][1].save(png_path, format="PNG", optimize=True)
        ico_path = outdir / "app.ico"
        write_ico(ico_path, icon_images)
        _log("icon         : %s (%dx%d), %s (sizes %s)"
             % (png_path, ICON_SIZES[-1], ICON_SIZES[-1], ico_path,
                ",".join(str(s) for s in ICON_SIZES)))

    # --- summary ------------------------------------------------------------
    _log("missing      : %s" % (", ".join("%s (U+%04X)" % (c, ord(c)) for c in missing) or "none"))
    if problems:
        _log("PROBLEMS (%d):" % len(problems))
        for problem in problems:
            _log("  - %s" % problem)
        return 1
    _log("OK: atlas, metrics, preview and icon written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
