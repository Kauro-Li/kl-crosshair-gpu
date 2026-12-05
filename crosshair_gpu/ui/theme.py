"""Design tokens for the GPU UI.

Everything is expressed in *logical* pixels; the painter multiplies by the
display scale (Windows DPI / X11 scale) so the UI looks identical everywhere.
"""
from __future__ import annotations


def rgba(hex_color, alpha=1.0):
    """'#RRGGBB' -> (r, g, b, a) floats."""
    h = hex_color.lstrip("#")
    if len(h) == 8:
        h = h[:6]
    try:
        r = int(h[0:2], 16) / 255.0
        g = int(h[2:4], 16) / 255.0
        b = int(h[4:6], 16) / 255.0
    except (ValueError, IndexError):
        r = g = b = 1.0
    return (r, g, b, float(alpha))


class Theme(object):
    """One theme; the accent colour follows the user setting."""

    def __init__(self, accent="#3D7BFF"):
        self.accent = accent
        # ---- surfaces (dark glass) ----
        self.window = rgba("#11141B", 0.985)
        self.window_2 = rgba("#0C0F15", 0.985)
        self.sidebar = rgba("#0E1117", 0.60)
        self.card = rgba("#FFFFFF", 0.045)
        self.card_hover = rgba("#FFFFFF", 0.075)
        self.card_solid = rgba("#1A1F29", 0.92)
        self.inset = rgba("#000000", 0.30)
        self.hair = rgba("#FFFFFF", 0.075)
        self.hair_strong = rgba("#FFFFFF", 0.13)
        self.shadow = rgba("#000000", 0.55)
        # ---- text ----
        self.text = rgba("#E9EDF6")
        self.text_dim = rgba("#9AA4B8")
        self.text_faint = rgba("#6C7688")
        self.text_on_accent = rgba("#FFFFFF")
        # ---- accents ----
        self.accent_rgb = rgba(accent)[:3]
        self.accent_v = rgba(accent)
        self.accent_soft = rgba(accent, 0.16)
        self.accent_hover = rgba(accent, 0.85)
        self.success = rgba("#37D399")
        self.warning = rgba("#F5A524")
        self.danger = rgba("#F0553F")
        self.blue = rgba("#54A8FF")
        self.orange = rgba("#FF9E45")
        # ---- geometry ----
        self.r_window = 16.0
        self.r_card = 14.0
        self.r_ctrl = 9.0
        self.r_pill = 999.0
        self.pad = 18.0
        self.gap = 12.0
        # ---- typography (logical px) ----
        self.fs_title = 21.0
        self.fs_h1 = 17.0
        self.fs_h2 = 14.5
        self.fs_body = 13.0
        self.fs_small = 11.5
        self.fs_value = 12.5
        # ---- layout ----
        self.sidebar_w = 214.0
        self.titlebar_h = 56.0
        self.row_h = 34.0
        self.ctrl_h = 30.0

    def accent_rgb(self):
        return self.accent_v[:3]

    def with_accent(self, accent):
        self.accent = accent
        self.accent_rgb = rgba(accent)[:3]
        self.accent_rgb = rgba(accent)[:3]
        self.accent_v = rgba(accent)
        self.accent_soft = rgba(accent, 0.16)
        self.accent_hover = rgba(accent, 0.85)
        return self


ACCENT_CHOICES = (
    ("#3D7BFF", "Blue"),
    ("#37D399", "Green"),
    ("#FF9E45", "Orange"),
    ("#C86BFF", "Violet"),
    ("#FF5C8A", "Pink"),
    ("#54D2E0", "Cyan"),
)

PREVIEW_BG = {
    "dark": (rgba("#1B2029"), rgba("#0E1116")),
    "light": (rgba("#C8CFDA"), rgba("#9AA4B4")),
    "dust": (rgba("#B49A76"), rgba("#8A7457")),
    "grid": (rgba("#10141B"), rgba("#171C25")),
}
