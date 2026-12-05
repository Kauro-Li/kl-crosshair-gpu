"""Spray-pattern data tests."""
from __future__ import annotations

import os

from crosshair_gpu.spray import SprayPatterns, CATEGORY, shared

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")


def test_dataset_loads():
    data = SprayPatterns(ASSETS)
    assert data.available(), "assets/spray_patterns.json missing or empty"
    ids = data.ids()
    # rifles + SMGs + machine guns + CZ75 only (other pistols, snipers and
    # shotguns were removed from the dataset on request)
    assert len(ids) == 17, ids
    for wid in ("ak47", "m4a4", "m4a1s", "cz75", "m249", "negev"):
        assert wid in data.ids()
    for gone in ("glock", "usp_s", "awp", "ssg08", "xm1014", "nova", "mag7"):
        assert gone not in ids, gone


def test_weapons_have_names_and_categories():
    data = SprayPatterns(ASSETS)
    for wid in data.ids():
        assert data.name(wid, "zh")
        assert data.name_en(wid)
        assert data.category(wid) in CATEGORY


def test_rifle_patterns_are_sane():
    data = SprayPatterns(ASSETS)
    for wid in ("ak47", "m4a4", "m4a1s"):
        pts = data.pattern(wid)
        assert len(pts) >= 8, (wid, len(pts))
        # first shot is the origin
        assert abs(pts[0][0]) < 1e-6 and abs(pts[0][1]) < 1e-6
        # recoil climbs: the first few shots move upwards in game space (+y)
        assert pts[3][1] > pts[0][1]
        # no duplicate consecutive points
        for a, b in zip(pts, pts[1:]):
            assert abs(a[0] - b[0]) + abs(a[1] - b[1]) > 1e-6


def test_normalised_extent():
    data = SprayPatterns(ASSETS)
    pts = data.pattern("ak47")
    peak = max(max(abs(x), abs(y)) for x, y in pts)
    assert 900 <= peak <= 1100, peak


def test_scaling_and_compensation():
    data = SprayPatterns(ASSETS)
    pts = data.scaled("ak47", 400)
    peak = max(max(abs(x), abs(y)) for x, y in pts)
    assert abs(peak - 400) < 1e-6
    comp = data.compensation("ak47", 400)
    assert abs(comp[3][0] + pts[3][0]) < 1e-9
    assert abs(comp[3][1] + pts[3][1]) < 1e-9


def test_weapons_without_pattern_are_empty():
    data = SprayPatterns(ASSETS)
    for wid in ("awp", "nova", "mag7", "ssg08", "sawedoff"):
        assert data.pattern(wid) == [] or len(data.pattern(wid)) < 2


def test_shared_instance_is_cached():
    assert shared(ASSETS) is shared(ASSETS)


def test_shots_limit():
    data = SprayPatterns(ASSETS)
    assert len(data.pattern("ak47", 5)) == 5
    assert len(data.pattern("ak47", 1)) == 1


def test_short_names_and_categories_complete():
    data = SprayPatterns(ASSETS)
    for wid in data.ids():
        assert data.short_name(wid)
    cats = data.categories()
    assert cats and all(ids for _cat, ids in cats)
