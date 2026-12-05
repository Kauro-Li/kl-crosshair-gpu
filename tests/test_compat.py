"""C# settings-file compatibility tests (no GPU, no window)."""
from __future__ import annotations

import io
import json
import os
import tempfile

from crosshair_gpu import compat

C_SHARP_SAMPLE = """{
  "enabled": true,
  "style": "square",
  "color": "#ffffff",
  "thickness": 5,
  "length": 88,
  "gap": 0,
  "outline": false,
  "outline_color": "#000000",
  "outline_thickness": 1,
  "transparency": 55,
  "center_dot": true,
  "center_dot_style": "cross",
  "center_dot_size": 10,
  "center_dot_color": "#00FFFF",
  "center_dot_outline": true,
  "center_dot_outline_color": "#FF0000",
  "center_dot_outline_thickness": 1,
  "center_dot_transparency": 200
}"""


def test_all_18_fields_parsed():
    native, _extras = compat.parse_native(C_SHARP_SAMPLE)
    assert native.style == "square"
    assert native.color == "#ffffff"          # value preserved verbatim
    assert native.thickness == 5 and native.length == 88
    assert native.center_dot is True and native.center_dot_size == 10
    assert native.center_dot_transparency == 200


def test_field_order_matches_csharp():
    native, _ = compat.parse_native(C_SHARP_SAMPLE)
    text = compat.dump_native(native)
    keys = [line.strip().split('"')[1] for line in text.splitlines()
            if line.strip().startswith('"')]
    assert keys == list(compat.FIELD_NAMES), keys


def test_defaults_match_csharp_constructor():
    native = compat.NativeCrosshair()
    assert native.enabled is True
    assert native.style == "cross"
    assert native.color == "#00FF00"
    assert native.thickness == 2 and native.length == 20 and native.gap == 0
    assert native.transparency == 255
    assert native.center_dot_style == "circle" and native.center_dot_size == 4
    assert native.center_dot_color == "#FF0000"


def test_unknown_keys_preserved():
    native, extras = compat.parse_native('{"enabled": false, "x_new": [1, 2, 3]}')
    out = compat.dump_native(native, extras)
    assert '"x_new"' in out and '"enabled": false' in out


def test_wrong_types_do_not_crash():
    native, _ = compat.parse_native(
        '{"enabled": "true", "thickness": "not a number", "style": 42, "color": "#12"}')
    assert native.enabled is True
    assert native.thickness == compat.FIELD_DEFAULTS["thickness"]
    assert native.style == compat.FIELD_DEFAULTS["style"]
    assert native.color == compat.FIELD_DEFAULTS["color"]


def test_invalid_json_falls_back_to_defaults():
    native, extras = compat.parse_native("{ this is not json")
    assert native.style == compat.FIELD_DEFAULTS["style"] and extras == {}


def test_truncated_file_does_not_raise():
    native, extras = compat.parse_native('{"style": "circle"')
    assert native.style == "circle" or native.style == compat.FIELD_DEFAULTS["style"]


def test_save_and_load_round_trip(tmp=None):
    folder = tempfile.mkdtemp(prefix="kl_compat_")
    path = os.path.join(folder, "crosshair_config.json")
    native = compat.NativeCrosshair(style="circle", color="#FF3B30", length=44,
                                     center_dot=True)
    compat.save_native(path, native)
    loaded, extras, ok = compat.load_native(path)
    assert ok and loaded.style == "circle" and loaded.color == "#FF3B30"
    assert loaded.length == 44 and loaded.center_dot is True


def test_colors_are_normalised_for_gui_use():
    assert compat.norm_color("#ff0000") == "#FF0000"
    assert compat.norm_color("nonsense") == "#FFFFFF"
    r, g, b = compat.color_to_rgb("#00FF00")
    assert abs(r) < 1e-6 and abs(g - 1.0) < 1e-6 and abs(b) < 1e-6
    assert compat.rgb_to_hex((1.0, 0.0, 0.5)) == "#FF0080"


