"""CS2 crosshair support: console-variable model, import/export and mapping.

The data tables (cvars, ranges, defaults, style enums, pro presets, sources) live
in :mod:`crosshair_gpu.cs2_cvars`, which mirrors the current CS2 system (the
2026-09-22 "Rush Hour" crosshair overhaul) *and* the pre-overhaul legacy cvars.

Everything here is pure data transformation -- no GL, no platform calls.
"""
from __future__ import annotations

import math
import re

from . import compat
from . import cs2_cvars as spec

# --------------------------------------------------------------------------
# Chinese labels (the UI is Chinese first; English comes from the data tables)
# --------------------------------------------------------------------------
ZH_CVAR = {
    "cl_crosshairstyle": "准星样式",
    "cl_crosshair_length": "长度",
    "cl_crosshair_thickness": "粗细",
    "cl_crosshair_gap": "间隙",
    "cl_crosshair_gap_useweaponvalue": "按武器使用间隙",
    "cl_fixedcrosshairgap": "固定间隙",
    "cl_crosshaircolor": "颜色索引",
    "cl_crosshaircolor_r": "红",
    "cl_crosshaircolor_g": "绿",
    "cl_crosshaircolor_b": "蓝",
    "cl_crosshaircolor_a": "不透明度",
    "cl_crosshair_drawoutline": "描边模式",
    "cl_crosshair_outline": "描边",
    "cl_crosshair_outline_draw": "绘制描边",
    "cl_crosshairoutline_r": "描边红",
    "cl_crosshairoutline_g": "描边绿",
    "cl_crosshairoutline_b": "描边蓝",
    "cl_crosshairdot": "中心点",
    "cl_crosshair_t": "T 型准星",
    "cl_crosshair_screen_height": "基准像素高度",
    "cl_crosshair_dynamic_splitdist": "动态分裂距离",
    "cl_crosshair_dynamic_splitalpha_innermod": "内段透明度",
    "cl_crosshair_dynamic_splitalpha_outermod": "外段透明度",
    "cl_crosshair_dynamic_maxdist_splitratio": "最大分裂比例",
    "cl_crosshair_dynamic_spread_limit": "扩散限制",
    "cl_crosshair_recoil": "后坐力扩散",
    "cl_crosshairalpha": "不透明度",
    "cl_crosshairsize": "长度",
    "cl_crosshairthickness": "粗细",
    "cl_crosshairgap": "间隙",
    "cl_crosshairusealpha": "使用透明度",
    "cl_crosshair_drawoutline_legacy": "描边",
    "cl_crosshair_sniper_width": "狙击镜线宽",
    "cl_crosshairdot_legacy": "中心点",
}

ZH_STYLE = {
    0: "动态十字", 1: "动态圆形", 2: "动态十字（经典）", 3: "静态圆形",
    4: "静态十字", 5: "动态十字（射击反馈）", 6: "仅中心点", 7: "动态四方",
    8: "静态方形", 9: "静态四角",
}

ZH_PRESET = {
    "cs2_default_dynamic_quad": "CS2 默认（动态四方）",
    "valve_pixel_example": "Valve 像素示例（1/8/4）",
    "niko": "NiKo（Falcons）",
    "s1mple": "s1mple",
    "zywoo": "ZywOo",
    "ropz": "ropz",
    "device": "device",
    "donk": "donk",
    "monesy": "m0NESY",
    "csgo_classic_default": "CS:GO 经典默认",
    "cs2_2025_default": "CS2 2025 默认",
}

CURRENT_ORDER = (
    "cl_crosshairstyle", "cl_crosshair_length", "cl_crosshair_thickness",
    "cl_crosshair_gap", "cl_crosshaircolor_r", "cl_crosshaircolor_g",
    "cl_crosshaircolor_b", "cl_crosshaircolor_a", "cl_crosshair_drawoutline",
    "cl_crosshairoutline_r", "cl_crosshairoutline_g", "cl_crosshairoutline_b",
    "cl_crosshairdot", "cl_crosshair_t", "cl_crosshair_screen_height",
    "cl_crosshair_dynamic_splitdist", "cl_crosshair_dynamic_splitalpha_innermod",
    "cl_crosshair_dynamic_splitalpha_outermod", "cl_crosshair_dynamic_maxdist_splitratio",
    "cl_crosshair_dynamic_spread_limit", "cl_crosshair_recoil",
)

LEGACY_ORDER = (
    "cl_crosshairstyle", "cl_crosshairsize", "cl_crosshairthickness",
    "cl_crosshairgap", "cl_crosshaircolor", "cl_crosshaircolor_r",
    "cl_crosshaircolor_g", "cl_crosshaircolor_b", "cl_crosshairalpha",
    "cl_crosshairusealpha", "cl_crosshair_drawoutline", "cl_crosshairdot",
    "cl_crosshair_t",
)

LEGACY_NAMES = frozenset((
    "cl_crosshairsize", "cl_crosshairthickness", "cl_crosshairgap",
    "cl_crosshairalpha", "cl_crosshaircolor", "cl_crosshairusealpha",
    "cl_crosshair_outline_draw", "cl_crosshair_outline",
))

UI_GROUPS = (
    ("style", ("cl_crosshairstyle",)),
    ("shape", ("cl_crosshair_length", "cl_crosshair_thickness", "cl_crosshair_gap",
               "cl_crosshair_screen_height")),
    ("color", ("cl_crosshaircolor_r", "cl_crosshaircolor_g", "cl_crosshaircolor_b",
               "cl_crosshaircolor_a")),
    ("outline", ("cl_crosshair_drawoutline", "cl_crosshairoutline_r",
                 "cl_crosshairoutline_g", "cl_crosshairoutline_b")),
    ("dot", ("cl_crosshairdot", "cl_crosshair_t")),
    ("dynamic", ("cl_crosshair_dynamic_splitdist",
                 "cl_crosshair_dynamic_splitalpha_innermod",
                 "cl_crosshair_dynamic_splitalpha_outermod",
                 "cl_crosshair_dynamic_maxdist_splitratio",
                 "cl_crosshair_dynamic_spread_limit", "cl_crosshair_recoil")),
)

LEGACY_UI_GROUPS = (
    ("style", ("cl_crosshairstyle",)),
    ("shape", ("cl_crosshairsize", "cl_crosshairthickness", "cl_crosshairgap")),
    ("color", ("cl_crosshaircolor", "cl_crosshaircolor_r", "cl_crosshaircolor_g",
               "cl_crosshaircolor_b", "cl_crosshairalpha", "cl_crosshairusealpha")),
    ("outline", ("cl_crosshair_drawoutline",)),
    ("dot", ("cl_crosshairdot", "cl_crosshair_t")),
)


# --------------------------------------------------------------------------
def cvar_meta(name):
    return spec.CVARS.get(name) or {}


def cvar_label(name, lang="zh"):
    meta = cvar_meta(name)
    if lang == "zh":
        return ZH_CVAR.get(name) or meta.get("label_zh") or name
    return meta.get("label_en") or name


ENUM_OPTIONS = {
    "cl_crosshair_drawoutline": [(0, "关闭", "Off"), (1, "完整描边", "Full"),
                                  (2, "半轮廓", "Half")],
    "cl_crosshairusealpha": [(0, "关闭", "Off"), (1, "开启", "On")],
}


def enum_options(name, era="current"):
    """[(value, zh_label, en_label)] for enum-style cvars."""
    if name == "cl_crosshairstyle":
        return [(value, zh, en) for (value, zh, en, _note) in style_options(era)]
    return list(ENUM_OPTIONS.get(name) or [])


def style_options(era="current"):
    data = spec.LEGACY_STYLE_OPTIONS if era == "legacy" else spec.STYLE_OPTIONS
    out = []
    for item in data:
        value = item.get("value")
        label = ZH_STYLE.get(value) if True else None
        if not label:
            label = item.get("label_zh") or item.get("label_en") or str(value)
        out.append((value, label, item.get("label_en", ""), item.get("note", "")))
    return out


def defaults(era="current"):
    base = dict(spec.DEFAULT_CVARS)
    if era == "legacy":
        base = dict(spec.LEGACY_DEFAULT_CVARS)
    return base


def era_of(cvars):
    if not cvars:
        return "current"
    return "legacy" if any(k in LEGACY_NAMES for k in cvars) else "current"


def normalise(cvars):
    """Coerce values to numbers and drop unknown keys."""
    out = {}
    for key, value in (cvars or {}).items():
        if key not in spec.CVARS:
            continue
        meta = spec.CVARS[key]
        kind = meta.get("kind")
        if kind == "bool":
            try:
                out[key] = 1 if float(value) else 0
            except (TypeError, ValueError):
                out[key] = int(meta.get("default") or 0)
        elif kind in ("int", "enum"):
            try:
                out[key] = int(round(float(value)))
            except (TypeError, ValueError):
                out[key] = meta.get("default")
        elif kind == "float":
            try:
                out[key] = float(value)
            except (TypeError, ValueError):
                out[key] = meta.get("default")
        else:
            out[key] = value
        lo, hi = meta.get("min"), meta.get("max")
        if isinstance(out[key], (int, float)) and lo is not None and hi is not None:
            out[key] = max(lo, min(hi, out[key]))
    return out


def merged(cvars=None):
    """Fill in defaults for the era of *cvars* and return a complete dict."""
    cvars = normalise(cvars)
    era = era_of(cvars)
    out = defaults(era)
    out.update(cvars)
    return out


def _num(value, fallback=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def scale_for(cvars, target_height):
    """CS2 pixel values are authored at cl_crosshair_screen_height."""
    reference = 480.0
    if era_of(cvars) == "current":
        reference = _num(cvars.get("cl_crosshair_screen_height"), target_height or 1080.0) or 1080.0
    target = float(target_height or reference)
    if reference <= 0:
        reference = 480.0
    return target / reference


def to_native(cvars, target_height=None):
    """Map CS2 cvars onto a :class:`compat.NativeCrosshair` (best effort)."""
    cvars = merged(cvars)
    era = era_of(cvars)
    native = compat.NativeCrosshair()
    scale = scale_for(cvars, target_height)

    if era == "legacy":
        size = _num(cvars.get("cl_crosshairsize"), 5.0)
        thick = _num(cvars.get("cl_crosshairthickness"), 0.5)
        gap_raw = _num(cvars.get("cl_crosshairgap"), 0.0)
        length_px = size * scale
        thick_px = thick * scale
        gap_px = 4.0 + gap_raw
    else:
        length_px = _num(cvars.get("cl_crosshair_length"), 8.0) * scale
        thick_px = _num(cvars.get("cl_crosshair_thickness"), 2.0) * scale
        gap_px = max(0.0, _num(cvars.get("cl_crosshair_gap"), 4.0) * scale)

    native.length = int(max(1, min(300, round(length_px))))
    native.thickness = int(max(1, min(20, round(thick_px))))
    native.gap = int(max(0, min(120, round(gap_px))))

    style = int(_num(cvars.get("cl_crosshairstyle"), 4))
    if era == "legacy":
        native.style = "cross"
    else:
        native.style = {8: "square", 9: "square", 3: "circle"}.get(style, "cross")

    # colour
    if era == "legacy" and int(_num(cvars.get("cl_crosshaircolor"), 1)) < 5:
        rgb = spec.COLOR_INDEX.get(int(_num(cvars.get("cl_crosshaircolor"), 1)), (0, 255, 0))
        native.color = "#%02X%02X%02X" % rgb
    else:
        rgb = (int(_num(cvars.get("cl_crosshaircolor_r"), 0)),
               int(_num(cvars.get("cl_crosshaircolor_g"), 255)),
               int(_num(cvars.get("cl_crosshaircolor_b"), 0)))
        native.color = "#%02X%02X%02X" % rgb

    if era == "legacy":
        use_alpha = int(_num(cvars.get("cl_crosshairusealpha"), 1))
        native.transparency = int(min(255, max(0, _num(cvars.get("cl_crosshairalpha"), 255)))) if use_alpha else 255
    else:
        native.transparency = int(min(255, max(0, _num(cvars.get("cl_crosshaircolor_a"), 255))))

    mode = int(_num(cvars.get("cl_crosshair_drawoutline"), 1))
    native.outline = mode >= 1
    native.outline_thickness = 1
    if era != "legacy" and any(k in cvars for k in ("cl_crosshairoutline_r",
                                                    "cl_crosshairoutline_g",
                                                    "cl_crosshairoutline_b")):
        native.outline_color = "#%02X%02X%02X" % (
            int(_num(cvars.get("cl_crosshairoutline_r"), 0)),
            int(_num(cvars.get("cl_crosshairoutline_g"), 0)),
            int(_num(cvars.get("cl_crosshairoutline_b"), 0)))

    native.center_dot = bool(int(_num(cvars.get("cl_crosshairdot"), 0))) or style == 6
    native.t_style = bool(int(_num(cvars.get("cl_crosshair_t"), 0)))
    native.style = "cross" if native.style == "cross_outline" else native.style
    if native.center_dot:
        native.center_dot_style = "circle"
        native.center_dot_size = max(1, min(20, native.thickness + 1))
        native.center_dot_color = native.color
        native.center_dot_transparency = native.transparency
        native.center_dot_outline = False
    native.enabled = True
    return native


def from_native(native, target_height=None, base=None):
    """Update CS2 cvars from a native crosshair (used by "apply" buttons)."""
    cvars = dict(base or defaults("current"))
    era = era_of(cvars)
    scale = scale_for(cvars, target_height)
    scale = scale if scale > 0.01 else 1.0
    if era == "legacy":
        cvars["cl_crosshairsize"] = round(native.length / scale, 4)
        cvars["cl_crosshairthickness"] = round(native.thickness / scale, 4)
        cvars["cl_crosshairgap"] = int(round(native.gap - 4))
    else:
        cvars["cl_crosshair_length"] = round(native.length / scale, 2)
        cvars["cl_crosshair_thickness"] = round(native.thickness / scale, 2)
        cvars["cl_crosshair_gap"] = int(round(native.gap / scale))
    r, g, b = compat.color_to_rgb(native.color)
    cvars["cl_crosshaircolor_r"] = int(round(r * 255))
    cvars["cl_crosshaircolor_g"] = int(round(g * 255))
    cvars["cl_crosshaircolor_b"] = int(round(b * 255))
    if era == "legacy":
        cvars["cl_crosshairalpha"] = int(native.transparency)
        cvars["cl_crosshairusealpha"] = 1
    else:
        cvars["cl_crosshaircolor_a"] = int(native.transparency)
    if era == "legacy":
        cvars["cl_crosshair_drawoutline"] = 1 if native.outline else 0
        cvars["cl_crosshairsize"] = cvars.get("cl_crosshairsize", native.length)
        cvars["cl_crosshairstyle"] = 4 if native.style == "cross" else 2
    else:
        cvars["cl_crosshair_drawoutline"] = 1 if native.outline else 0
        cvars["cl_crosshairstyle"] = {"square": 8, "circle": 3}.get(
            native.style, 6 if (native.center_dot and native.length <= 1) else 4)
        or_, og, ob = compat.color_to_rgb(native.outline_color)
        cvars["cl_crosshairoutline_r"] = int(round(or_ * 255))
        cvars["cl_crosshairoutline_g"] = int(round(og * 255))
        cvars["cl_crosshairoutline_b"] = int(round(ob * 255))
    cvars["cl_crosshairdot"] = 1 if native.center_dot else 0
    cvars["cl_crosshair_t"] = 1 if getattr(native, "t_style", False) else 0
    return cvars


# --------------------------------------------------------------------------
# console text import / export
# --------------------------------------------------------------------------
_CVAR_LINE = re.compile(r"(cl_[a-z0-9_]+)\s*[\"']?\s*(-?[0-9]+(?:\.[0-9]+)?)", re.IGNORECASE)


def console_text(cvars, era=None):
    cvars = merged(cvars)
    era = era or era_of(cvars)
    order = LEGACY_ORDER if era == "legacy" else CURRENT_ORDER
    lines = []
    for name in order:
        if name not in cvars:
            continue
        value = cvars[name]
        if isinstance(value, float) and abs(value - round(value)) < 1e-6:
            value = int(round(value))
        lines.append('%s "%s"' % (name, value))
    return "\n".join(lines)


def parse_console(text):
    """Extract cl_crosshair* cvars from pasted console / autoexec text."""
    out = {}
    if not text:
        return out
    for match in _CVAR_LINE.finditer(text):
        name = match.group(1).lower()
        if name not in spec.CVARS:
            continue
        raw = match.group(2)
        try:
            out[name] = float(raw) if "." in raw else int(raw)
        except ValueError:
            continue
    return normalise(out)


def share_code_of(preset_id):
    for preset in spec.STYLE_PRESETS:
        if preset.get("id") == preset_id:
            return preset.get("share_code") or ""
    return ""


# --------------------------------------------------------------------------
# presets
# --------------------------------------------------------------------------
def preset_list():
    out = []
    for preset in spec.STYLE_PRESETS:
        pid = preset.get("id")
        out.append({
            "id": pid,
            "name_en": preset.get("name_en") or pid,
            "name_zh": ZH_PRESET.get(pid) or preset.get("name_zh") or preset.get("name_en") or pid,
            "format": preset.get("format", "current"),
            "cvars": normalise(preset.get("cvars") or {}),
            "share_code": preset.get("share_code") or "",
            "confidence": preset.get("confidence", ""),
            "notes": preset.get("notes", ""),
        })
    return out


def preset_cvars(preset_id):
    for preset in spec.STYLE_PRESETS:
        if preset.get("id") == preset_id:
            return merged(normalise(preset.get("cvars") or {}))
    return defaults("current")


def screen_height_note(target_height, cvars):
    """Human readable note about pixel scaling (used by the CS2 panel)."""
    scale = scale_for(cvars, target_height)
    return scale


def estimate_native_mismatch(native, cs2_native):
    """How far the mapped crosshair is from the edited native one (0..1)."""
    if cs2_native is None:
        return 1.0
    diffs = []
    for attr, limit in (("length", 200.0), ("thickness", 20.0), ("gap", 120.0)):
        a = float(getattr(native, attr))
        b = float(getattr(cs2_native, attr))
        diffs.append(min(1.0, abs(a - b) / limit))
    colour_same = native.color.upper() == cs2_native.color.upper()
    return max(diffs + [0.0 if colour_same else 0.25])
