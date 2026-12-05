"""CS2 cvar mapping / console import-export tests."""
from __future__ import annotations

from crosshair_gpu import cs2, compat


def test_two_eras_detected():
    assert cs2.era_of({"cl_crosshair_length": 8}) == "current"
    assert cs2.era_of({"cl_crosshairsize": 5}) == "legacy"
    assert cs2.era_of({}) == "current"


def test_current_defaults_map_to_native():
    native = cs2.to_native(cs2.defaults("current"), target_height=1080)
    assert native.enabled is True
    assert native.style in compat.STYLES
    assert 1 <= native.length <= 300
    assert 1 <= native.thickness <= 20
    assert native.color.startswith("#") and len(native.color) == 7


def test_pixel_scaling_follows_screen_height():
    cvars = dict(cs2.defaults("current"))
    cvars["cl_crosshair_length"] = 10
    cvars["cl_crosshair_screen_height"] = 1080
    at_1080 = cs2.to_native(cvars, target_height=1080)
    at_1440 = cs2.to_native(cvars, target_height=1440)
    assert at_1080.length == 10
    assert at_1440.length == round(10 * 1440 / 1080)


def test_style_mapping():
    cvars = dict(cs2.defaults("current"))
    cases = {4: "cross", 3: "circle", 8: "square", 9: "square", 7: "cross"}
    for value, expected in cases.items():
        cvars["cl_crosshairstyle"] = value
        assert cs2.to_native(cvars, 1080).style == expected


def test_dot_only_style_sets_center_dot():
    cvars = dict(cs2.defaults("current"))
    cvars["cl_crosshairstyle"] = 6
    native = cs2.to_native(cvars, 1080)
    assert native.center_dot is True


def test_colour_and_alpha_mapping():
    cvars = dict(cs2.defaults("current"))
    cvars.update({"cl_crosshaircolor_r": 255, "cl_crosshaircolor_g": 0,
                  "cl_crosshaircolor_b": 145, "cl_crosshaircolor_a": 200})
    native = cs2.to_native(cvars, 960)
    assert native.color == "#FF0091"
    assert native.transparency == 200


def test_t_style_and_outline():
    cvars = dict(cs2.defaults("current"))
    cvars.update({"cl_crosshair_t": 1, "cl_crosshair_drawoutline": 2})
    native = cs2.to_native(cvars, 1080)
    assert native.t_style is True
    assert native.outline is True


def test_console_export_and_reimport():
    cvars = dict(cs2.defaults("current"))
    cvars.update({"cl_crosshair_length": 12, "cl_crosshair_thickness": 3,
                  "cl_crosshair_gap": 2})
    text = cs2.console_text(cvars)
    assert 'cl_crosshair_length "12"' in text
    parsed = cs2.parse_console(text)
    assert parsed["cl_crosshair_length"] == 12
    assert parsed["cl_crosshair_thickness"] == 3
    assert parsed["cl_crosshair_gap"] == 2


def test_parse_autoexec_style_text():
    text = """
    // my autoexec
    cl_crosshairstyle "4"
    cl_crosshaircolor_r 0
    cl_crosshaircolor_g 255
    cl_crosshaircolor_b 0
    cl_crosshairdot 1
    cl_crosshair_drawoutline "1"
    sensitivity 2.5
    """
    parsed = cs2.parse_console(text)
    assert parsed["cl_crosshairstyle"] == 4
    assert parsed["cl_crosshaircolor_g"] == 255
    assert parsed["cl_crosshairdot"] == 1
    assert "sensitivity" not in parsed


def test_native_round_trip_through_cs2():
    cfg = compat.NativeCrosshair(style="cross", thickness=2, length=14, gap=4,
                                 color="#00FF91", transparency=230)
    cvars = cs2.from_native(cfg, 1080)
    back = cs2.to_native(cvars, 1080)
    assert abs(back.length - cfg.length) <= 2
    assert abs(back.thickness - cfg.thickness) <= 1
    assert back.color.upper() == cfg.color.upper()
    assert abs(back.transparency - cfg.transparency) <= 2


def test_presets_are_complete():
    presets = cs2.preset_list()
    assert len(presets) >= 8
    ids = {p["id"] for p in presets}
    for required in ("niko", "s1mple", "zywoo"):
        assert required in ids
    for preset in presets:
        full = cs2.preset_cvars(preset["id"])
        native = cs2.to_native(full, 1080)
        assert native.length >= 1 and native.thickness >= 1


def test_enum_options_present():
    styles = cs2.enum_options("cl_crosshairstyle", "current")
    assert len(styles) >= 10
    outline = cs2.enum_options("cl_crosshair_drawoutline", "current")
    assert [o[0] for o in outline] == [0, 1, 2]


def test_legacy_mapping():
    legacy = dict(cs2.defaults("legacy"))
    legacy.update({"cl_crosshairsize": 5, "cl_crosshairthickness": 1,
                   "cl_crosshairgap": -1, "cl_crosshaircolor": 1})
    native = cs2.to_native(legacy, 1080)
    assert native.style == "cross"
    assert native.color == "#00FF00"
    assert native.length > 0


def test_values_are_clamped_to_convar_ranges():
    parsed = cs2.normalise({"cl_crosshair_length": 99999, "cl_crosshair_gap": -999})
    meta_len = cs2.cvar_meta("cl_crosshair_length")
    assert parsed["cl_crosshair_length"] <= meta_len["max"]
    assert parsed["cl_crosshair_gap"] >= cs2.cvar_meta("cl_crosshair_gap")["min"]
