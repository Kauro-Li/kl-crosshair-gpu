"""Aspect handling tests: the game image rectangle on different monitors."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from crosshair_gpu.overlay import (_aspect_geometry, _aspect_stretch,  # noqa: E402
                                   normalize_aspect)


def test_auto_follows_the_monitor():
    assert normalize_aspect("auto", 1920, 1080) == "16:9"
    assert normalize_aspect("auto", 1920, 1200) == "16:10"
    assert normalize_aspect("auto", 2560, 1080) == "21:9"
    assert normalize_aspect("auto", 1280, 1024) == "5:4s"


def test_1610_screen_with_43_stretched():
    # the case the user reported: 16:10 laptop, game set to 4:3 stretched
    image_h, stretch = _aspect_geometry("4:3s", 1920, 1200)
    assert image_h == 1200            # stretched fills the panel height
    assert abs(stretch - 1.2) < 1e-6  # (16/10) / (4/3)


def test_1610_screen_with_43_black_bars():
    image_h, stretch = _aspect_geometry("4:3b", 1920, 1200)
    assert image_h == 1200            # pillarboxed: full height, bars left/right
    assert abs(stretch - 1.0) < 1e-6  # square pixels


def test_1610_screen_with_169_letterboxed():
    # a native 16:9 game on a 16:10 panel is letterboxed -> image is 1080 tall
    image_h, stretch = _aspect_geometry("16:9", 1920, 1200)
    assert abs(image_h - 1080) < 1
    assert abs(stretch - 1.0) < 1e-6


def test_16_9_screen_43_stretched():
    image_h, stretch = _aspect_geometry("4:3s", 1920, 1080)
    assert image_h == 1080
    assert abs(stretch - 4.0 / 3.0) < 1e-6


def test_native_modes_have_no_stretch():
    for aspect, w, h in (("auto", 1920, 1080), ("auto", 1920, 1200),
                         ("16:9", 2560, 1440), ("16:10", 1920, 1200),
                         ("21:9", 2560, 1080)):
        assert abs(_aspect_stretch(aspect, w, h) - 1.0) < 1e-6, (aspect, w, h)


def test_ultrawide_with_169_is_letterboxed_like_native():
    # 21:9 panel running 16:9: pillarboxed, square pixels
    image_h, stretch = _aspect_geometry("16:9", 2560, 1080)
    assert abs(image_h - 1080) < 1
    assert abs(stretch - 1.0) < 1e-6


def test_legacy_and_mojibake_values_still_normalise():
    assert normalize_aspect("4:3 拉伸", 1920, 1200) == "4:3s"
    assert normalize_aspect("4:3 黑边", 1920, 1200) == "4:3b"
    assert normalize_aspect("5:4 拉伸", 1920, 1200) == "5:4s"
    # previously saved keys keep working
    assert normalize_aspect("4:3s", 1920, 1200) == "4:3s"
    assert normalize_aspect("4:3b", 1920, 1200) == "4:3b"
    assert normalize_aspect("16:10", 1920, 1200) == "16:10"


def test_vertical_base_follows_image_height():
    # 14% of the *image* height, not of the panel
    pct = 0.14
    for aspect, w, h, expect in (("4:3s", 1920, 1200, 0.14 * 1200),
                                 ("16:9", 1920, 1200, 0.14 * 1080),
                                 ("auto", 1920, 1200, 0.14 * 1200),
                                 ("auto", 1920, 1080, 0.14 * 1080)):
        image_h, _sx = _aspect_geometry(aspect, w, h)
        assert abs(image_h * pct - expect) < 1.0, (aspect, w, h, image_h)


def test_winstate_module_is_importable():
    from crosshair_gpu import winstate
    assert hasattr(winstate, "find_game_window")
    assert hasattr(winstate, "fso_disabled")
    win = winstate.find_game_window()
    assert win is None or isinstance(win, dict)
