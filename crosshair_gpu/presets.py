"""Built-in native crosshair presets (not CS2 cvars)."""
from __future__ import annotations

from . import compat

#: id -> (zh label, en label, native fields)
NATIVE_PRESETS = (
    ("classic_cross", "经典十字", "Classic cross", {
        "style": "cross", "color": "#00FF00", "thickness": 2, "length": 20,
        "gap": 4, "transparency": 255, "outline": False,
        "center_dot": True, "center_dot_style": "circle", "center_dot_size": 2,
        "center_dot_color": "#00FF00", "center_dot_transparency": 255, "t_style": False,
    }),
    ("cs2_static", "CS2 静态十字", "CS2 static", {
        "style": "cross", "color": "#00FF00", "thickness": 2, "length": 8,
        "gap": 4, "transparency": 230, "outline": False,
        "center_dot": False, "t_style": False,
    }),
    ("dot_sniper", "狙击点", "Sniper dot", {
        "style": "cross", "color": "#00FFFF", "thickness": 1, "length": 1,
        "gap": 16, "transparency": 255, "outline": True, "outline_color": "#000000",
        "outline_thickness": 1, "center_dot": True, "center_dot_style": "circle",
        "center_dot_size": 2, "center_dot_color": "#00FFFF", "t_style": False,
    }),
    ("t_style", "T 型准星", "T-style", {
        "style": "cross", "color": "#FFFFFF", "thickness": 2, "length": 14,
        "gap": 2, "transparency": 235, "outline": True, "outline_color": "#000000",
        "outline_thickness": 1, "center_dot": False, "t_style": True,
    }),
    ("square_ge", "方块准星", "Square", {
        "style": "square", "color": "#FFFFFF", "thickness": 3, "length": 46,
        "gap": 0, "transparency": 190, "outline": False,
        "center_dot": True, "center_dot_style": "cross", "center_dot_size": 6,
        "center_dot_color": "#00FFFF", "center_dot_transparency": 220, "t_style": False,
    }),
    ("circle_soft", "圆形准星", "Circle", {
        "style": "circle", "color": "#FF3B30", "thickness": 2, "length": 34,
        "gap": 0, "transparency": 210, "outline": False,
        "center_dot": True, "center_dot_style": "circle", "center_dot_size": 2,
        "center_dot_color": "#FF3B30", "t_style": False,
    }),
    ("wide_cross", "大开十字", "Wide cross", {
        "style": "cross", "color": "#FFE100", "thickness": 2, "length": 48,
        "gap": 18, "transparency": 210, "outline": True, "outline_color": "#1A1A1A",
        "outline_thickness": 1, "center_dot": True, "center_dot_style": "circle",
        "center_dot_size": 2, "center_dot_color": "#FFE100", "t_style": False,
    }),
    ("minimal_dot", "极简中心点", "Minimal dot", {
        "style": "cross", "color": "#00FF91", "thickness": 1, "length": 1,
        "gap": 3, "transparency": 255, "outline": False,
        "center_dot": True, "center_dot_style": "circle", "center_dot_size": 1,
        "center_dot_color": "#00FF91", "t_style": False,
    }),
)


def preset_native(preset_id):
    for pid, _zh, _en, fields in NATIVE_PRESETS:
        if pid == preset_id:
            native = compat.NativeCrosshair()
            native.update({k: v for k, v in fields.items()
                           if k in compat.FIELD_TYPES or k in compat.EXTENDED_DEFAULTS})
            return native
    return None


def preset_list(lang="zh"):
    index = 1 if lang == "zh" else 2
    return [(item[0], item[index]) for item in NATIVE_PRESETS]
