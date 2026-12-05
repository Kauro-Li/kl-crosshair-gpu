"""Configuration document tests (profiles, sections, backup recovery)."""
from __future__ import annotations

import io
import json
import os
import tempfile

from crosshair_gpu import compat
from crosshair_gpu import config as cfgmod


def _new_cfg(tmpdir=None):
    folder = tmpdir or tempfile.mkdtemp(prefix="kl_cfg_")
    return cfgmod.AppConfig(os.path.join(folder, "crosshair_config.json"))


def test_changed_hotkey_is_persisted():
    cfg = _new_cfg()
    cfg.hotkeys["toggle_crosshair"] = "F7"
    doc = json.loads(cfg.to_json_text())
    assert doc["hotkeys"]["toggle_crosshair"] == "F7"
    cfg.save()
    loaded = cfgmod.AppConfig(cfg.path)
    loaded.load()
    assert loaded.hotkeys["toggle_crosshair"] == "F7"


def test_profiles_round_trip():
    cfg = _new_cfg()
    prof = cfg.add_profile(compat.NativeCrosshair(style="circle", color="#54D2E0"),
                           "副准星")
    prof.offset_x, prof.offset_y, prof.scale = 220, -40, 1.5
    cfg.save()
    loaded = cfgmod.AppConfig(cfg.path)
    loaded.load()
    assert len(loaded.profiles) == 1
    extra = loaded.profiles[0]
    assert extra.name == "副准星"
    assert extra.native.style == "circle"
    assert extra.offset_x == 220 and extra.offset_y == -40
    assert abs(extra.scale - 1.5) < 1e-6


def test_primary_profile_mirrors_top_level_keys():
    cfg = _new_cfg()
    cfg.primary.style = "square"
    cfg.primary.length = 64
    doc = json.loads(cfg.to_json_text())
    assert doc["style"] == "square" and doc["length"] == 64


def test_backup_restores_extras_after_csharp_overwrite():
    folder = tempfile.mkdtemp(prefix="kl_bak_")
    path = os.path.join(folder, "crosshair_config.json")
    cfg = cfgmod.AppConfig(path)
    cfg.primary.style = "circle"
    cfg.hotkeys["quit"] = "F11"
    cfg.save()
    # simulate the C# app rewriting the file with only the 18 keys
    native, _extras, _ok = compat.load_native(path)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(compat.dump_native(native))
    reloaded = cfgmod.AppConfig(path)
    reloaded.load()
    assert reloaded.hotkeys["quit"] == "F11", "extended settings were not recovered"
    assert reloaded.primary.style == "circle"


def test_backup_not_restored_when_shared_keys_changed():
    folder = tempfile.mkdtemp(prefix="kl_bak2_")
    path = os.path.join(folder, "crosshair_config.json")
    cfg = cfgmod.AppConfig(path)
    cfg.hotkeys["quit"] = "F11"
    cfg.save()
    # the C# app changes the crosshair AND drops the extras
    native, _extras, _ok = compat.load_native(path)
    native.style = "circle"
    native.length = 77
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(compat.dump_native(native))
    reloaded = cfgmod.AppConfig(path)
    reloaded.load()
    assert reloaded.hotkeys["quit"] == cfgmod.DEFAULTS_HOTKEYS["quit"]
    assert reloaded.primary.style == "circle" and reloaded.primary.length == 77


def test_defaults_sane():
    cfg = _new_cfg()
    assert cfg.hotkeys["open_settings"] == "Ctrl+F10"
    assert cfg.hotkeys["quit"] == "Ctrl+F12"
    assert cfg.overlay["visible"] is True
    assert cfg.spray["weapon"] == "ak47"
    assert cfg.ui["language"] in ("zh", "en")


def test_save_is_atomic_and_creates_backup():
    cfg = _new_cfg()
    cfg.save()
    folder = os.path.dirname(cfg.path)
    assert os.path.isfile(cfg.path)
    assert os.path.isfile(os.path.join(folder, cfgmod.BACKUP_NAME))
    assert not os.path.isfile(cfg.path + ".tmp")


def test_active_profile_clamped():
    cfg = _new_cfg()
    cfg.active_profile = 42
    cfg.save()
    loaded = cfgmod.AppConfig(cfg.path)
    loaded.load()
    assert loaded.active_profile == 0
