"""C#-compatible crosshair configuration.

The original app (``KL外置准星_C#``) stores its settings in ``crosshair_config.json``
with exactly the 18 properties of ``CrosshairConfig.cs`` (System.Text.Json,
2-space indent, CRLF on Windows, no trailing newline, property order as declared).

This module owns that contract:

* :func:`load_native` reads either the C# file or our extended file.  Anything
  unknown (the keys this port adds) is preserved in an ``extras`` dict.
* :func:`dump_native` writes a file that is **byte identical** to what the C#
  app would write when only the original 18 keys are in use.  Extra keys are
  appended only when they differ from their defaults, so a plain crosshair
  configuration stays perfectly interchangeable in both directions.

Field names, types, defaults, ranges and units are all kept identical to
``CrosshairConfig.cs`` / ``MainWindow.xaml.cs`` (see docs/PROJECT_BRIEF.md).
"""
from __future__ import annotations

import io
import json
import os
import re

# --------------------------------------------------------------------------
# the C# contract: (json key, python type, default)  -- declaration order matters
# --------------------------------------------------------------------------
FIELDS = (
    ("enabled", bool, True),
    ("style", str, "cross"),
    ("color", str, "#00FF00"),
    ("thickness", int, 2),
    ("length", int, 20),
    ("gap", int, 0),
    ("outline", bool, False),
    ("outline_color", str, "#000000"),
    ("outline_thickness", int, 1),
    ("transparency", int, 255),
    ("center_dot", bool, False),
    ("center_dot_style", str, "circle"),
    ("center_dot_size", int, 4),
    ("center_dot_color", str, "#FF0000"),
    ("center_dot_outline", bool, False),
    ("center_dot_outline_color", str, "#000000"),
    ("center_dot_outline_thickness", int, 1),
    ("center_dot_transparency", int, 255),
)

FIELD_NAMES = tuple(name for name, _t, _d in FIELDS)
FIELD_DEFAULTS = {name: default for name, _t, default in FIELDS}
FIELD_TYPES = {name: typ for name, typ, _d in FIELDS}

#: slider / validation ranges for the UI (C# limits, widened where useful)
RANGES = {
    "thickness": (1, 20),
    "length": (1, 300),
    "gap": (0, 120),
    "outline_thickness": (0, 12),
    "transparency": (0, 255),
    "center_dot_size": (1, 60),
    "center_dot_outline_thickness": (0, 12),
    "center_dot_transparency": (0, 255),
}

STYLES = ("cross", "cross_outline", "square", "circle")
STYLE_LABELS = {
    "cross": ("Cross", "十字"),
    "cross_outline": ("Cross + outline", "十字描边"),
    "square": ("Square", "方块"),
    "circle": ("Circle", "圆形"),
}
DOT_STYLES = ("circle", "cross", "square")
DOT_STYLE_LABELS = {
    "circle": ("Dot", "圆点"),
    "cross": ("Cross", "十字"),
    "square": ("Square", "方块"),
}

#: crosshair keys this port adds on top of the C# model; written only when != default
EXTENDED_FIELDS = (
    ("t_style", bool, False),        # CS2 "T" crosshair: top arm hidden
    ("dot_size_ratio", float, 1.0),  # reserved / future use
)
EXTENDED_DEFAULTS = {name: default for name, _t, default in EXTENDED_FIELDS}

_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def is_color(value):
    return isinstance(value, str) and bool(_COLOR_RE.match(value.strip()))


def norm_color(value, fallback="#FFFFFF"):
    """Normalise to '#RRGGBB' (upper case) or return *fallback*."""
    if not isinstance(value, str):
        return fallback
    v = value.strip()
    if not _COLOR_RE.match(v):
        return fallback
    v = v.upper()
    return v[:7]


def color_to_rgb(value, fallback=(0, 255, 0)):
    """'#RRGGBB' -> (r, g, b) floats 0..1."""
    if not is_color(value):
        return (fallback[0] / 255.0, fallback[1] / 255.0, fallback[2] / 255.0)
    v = value.strip()
    return (int(v[1:3], 16) / 255.0, int(v[3:5], 16) / 255.0, int(v[5:7], 16) / 255.0)


def rgb_to_hex(rgb):
    r, g, b = rgb
    return "#%02X%02X%02X" % (int(round(r * 255)), int(round(g * 255)), int(round(b * 255)))


def _coerce(name, value):
    """Coerce an arbitrary JSON value to the C# type of *name*; None = invalid."""
    typ = FIELD_TYPES[name]
    default = FIELD_DEFAULTS[name]
    if typ is bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on")
        return None
    if typ is int:
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            return int(round(value))
        if isinstance(value, str):
            try:
                return int(float(value.strip()))
            except (TypeError, ValueError):
                return None
        return None
    if typ is str:
        if isinstance(value, str):
            return value
        return None
    return default


def _clamp(name, value):
    lo_hi = RANGES.get(name)
    if lo_hi and isinstance(value, int):
        lo, hi = lo_hi
        return max(lo, min(hi, value))
    return value


class NativeCrosshair(object):
    """The 18 C# crosshair properties plus the optional port extras."""

    __slots__ = FIELD_NAMES + tuple(EXTENDED_DEFAULTS) + ("extra_raw",)

    def __init__(self, **kwargs):
        for name in FIELD_NAMES:
            setattr(self, name, FIELD_DEFAULTS[name])
        for name, default in EXTENDED_DEFAULTS.items():
            setattr(self, name, default)
        self.extra_raw = {}
        self.update(kwargs)

    # -- dict protocol -------------------------------------------------
    def update(self, mapping):
        for key, value in mapping.items():
            if key in FIELD_TYPES:
                coerced = _coerce(key, value)
                if coerced is not None:
                    if (key == "color" or key.endswith("_color")) and not is_color(coerced):
                        continue        # invalid colour -> keep the default
                    setattr(self, key, _clamp(key, coerced))
            elif key in EXTENDED_DEFAULTS:
                default = EXTENDED_DEFAULTS[key]
                try:
                    if isinstance(default, bool):
                        setattr(self, key, bool(value))
                    elif isinstance(default, float):
                        setattr(self, key, float(value))
                except (TypeError, ValueError):
                    pass

    def as_dict(self):
        return {name: getattr(self, name) for name in FIELD_NAMES}

    def extended_dict(self):
        out = {}
        for name, default in EXTENDED_DEFAULTS.items():
            value = getattr(self, name)
            if value != default:
                out[name] = value
        return out

    def copy(self):
        clone = NativeCrosshair()
        for name in FIELD_NAMES:
            setattr(clone, name, getattr(self, name))
        for name in EXTENDED_DEFAULTS:
            setattr(clone, name, getattr(self, name))
        clone.extra_raw = dict(self.extra_raw)
        return clone

    # -- helpers -------------------------------------------------------
    def style_label(self, lang="zh"):
        pair = STYLE_LABELS.get(self.style, STYLE_LABELS["cross"])
        return pair[0] if lang == "en" else pair[1]

    def dot_style_label(self, lang="zh"):
        pair = DOT_STYLE_LABELS.get(self.center_dot_style, DOT_STYLE_LABELS["circle"])
        return pair[0] if lang == "en" else pair[1]

    def __repr__(self):  # pragma: no cover - debug helper
        return "NativeCrosshair(style=%r, color=%r, len=%r, thick=%r, gap=%r)" % (
            self.style, self.color, self.length, self.thickness, self.gap)


# --------------------------------------------------------------------------
# serialisation
# --------------------------------------------------------------------------
def detect_newline(text):
    """CRLF if the text contains it, LF otherwise."""
    return "\r\n" if "\r\n" in (text or "") else "\n"


def _default_newline():
    return "\r\n" if os.name == "nt" else "\n"


def _dumps_ordered(pairs, newline=None):
    """Serialise an ordered list of (key, value) pairs exactly like
    System.Text.Json ``WriteIndented = true`` on Windows (2 spaces, CRLF)."""
    lines = []
    total = len(pairs)
    for index, (key, value) in enumerate(pairs):
        text = json.dumps(value, ensure_ascii=False)
        comma = "," if index < total - 1 else ""
        lines.append('  "%s": %s%s' % (key, text, comma))
    body = "{\n" + "\n".join(lines) + "\n}"
    nl = newline or _default_newline()
    if nl != "\n":
        body = body.replace("\n", nl)
    return body


def _pairs_for(native, extras):
    pairs = [(name, getattr(native, name)) for name in FIELD_NAMES]
    for name, value in native.extended_dict().items():
        pairs.append((name, value))
    for key, value in (extras or {}).items():
        if key in FIELD_NAMES or key in EXTENDED_DEFAULTS:
            continue
        pairs.append((key, value))
    return pairs


def dump_native(native, extras=None, newline=None):
    """Return the exact JSON text for *native* (+ optional extra keys).

    *newline* keeps the file byte-identical to what the writer of the original
    file used (CRLF for the C# app on Windows, LF on Linux).
    """
    return _dumps_ordered(_pairs_for(native, extras), newline)


def parse_native(text):
    """Parse JSON text -> (NativeCrosshair, extras dict).  Never raises."""
    native = NativeCrosshair()
    extras = {}
    try:
        data = json.loads(text)
    except Exception:
        return native, extras
    if not isinstance(data, dict):
        return native, extras
    known = set(FIELD_NAMES) | set(EXTENDED_DEFAULTS)
    for key, value in data.items():
        if key in known:
            continue
        # unknown key: keep it so a C#-written file survives our round trip
        extras[key] = value
    native.update({k: v for k, v in data.items() if k in known})
    return native, extras


def load_native(path):
    """Load a config file.  Returns (NativeCrosshair, extras, ok)."""
    try:
        with io.open(path, "r", encoding="utf-8-sig") as fh:
            text = fh.read()
    except OSError:
        return NativeCrosshair(), {}, False
    native, extras = parse_native(text)
    return native, extras, True


def save_native(path, native, extras=None, newline=None):
    if newline is None:
        try:
            with io.open(path, "r", encoding="utf-8-sig", newline="") as fh:
                newline = detect_newline(fh.read())
        except OSError:
            newline = None
    text = dump_native(native, extras, newline)
    folder = os.path.dirname(os.path.abspath(path))
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        pass
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    os.replace(tmp, path)
    return text


# --------------------------------------------------------------------------
# default documents written on first run (mirrors the C# defaults exactly)
# --------------------------------------------------------------------------
def default_native():
    return NativeCrosshair()
