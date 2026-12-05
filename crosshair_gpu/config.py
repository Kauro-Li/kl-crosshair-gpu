"""Application configuration.

Split in two layers:

* the **primary crosshair** lives in the 18 C#-compatible keys of
  ``crosshair_config.json`` (see :mod:`crosshair_gpu.compat`), so the C# app and
  this port share one file;
* everything this port adds (extra crosshair profiles, hotkeys, spray overlay,
  CS2 editor values, UI state) is written as *additional* top level keys in the
  very same file.  The C# app ignores unknown properties, and we only append the
  extra sections when they differ from their defaults -- so a configuration that
  uses nothing but the original features stays byte-identical to the C# output.
"""
from __future__ import annotations

import json
import os
import sys

from . import compat
from .log import log, log_exc

CONFIG_NAME = "crosshair_config.json"
BACKUP_NAME = "crosshair_config.gpu-backup.json"

PROFILE_KEYS = ("id", "name", "enabled", "offset_x", "offset_y", "scale")

DEFAULTS_HOTKEYS = {
    "open_settings": "Ctrl+F10",
    "quit": "Ctrl+F12",
    "toggle_crosshair": "F2",
    "toggle_spray": "F3",
    "next_profile": "F4",
    "spray_step": "F5",
    "reload": "F9",
}

DEFAULTS_OVERLAY = {
    "visible": True,
    "grid": False,
    "grid_step": 128,
    "grid_alpha": 34,
    "center_marker": False,
    "safe_zone": False,
}

DEFAULTS_SPRAY = {
    "weapon": "ak47",
    "show": False,
    "scale": 1.0,
    "offset_x": 0,
    "offset_y": 0,          # the pattern's lowest shot is the crosshair centre
    "opacity": 210,
    "bullets": 30,
    "trail": True,
    "numbers": False,
    "compensation": False,
    "animated": True,
    "aspect": "auto",       # in-game view: 16:9 / 4:3 拉伸 / 4:3 黑边 / 5:4 拉伸
    "height_pct": 0.06118,     # whole pattern height as a fraction of the screen
    "weapon_scale": {},
    "auto_weapon": True,
    "gsi_port": 31337,
    "size_history": [
        {"label": "上一次默认", "height_pct": 0.0644, "scale": 1.0, "weapon_scale": {}},
        {"label": "CZ75 默认", "height_pct": 0.06118, "scale": 1.0, "weapon_scale": {}},
    ],     # per-weapon size calibration
    "weapon_offset": {},    # per-weapon position nudge {id: [dx, dy]}
    "weapon_mirror": {},    # per-weapon horizontal flip {id: bool}
    "center_mode": "first",  # first | mean  (what sits on the crosshair)
    "show_anchor": False,    # draw a marker where the pattern is anchored
    "trail_color": "#FF9E3D",    # trail dots colour
    "shot_color": "#FFD08A",     # per-shot marker colour
    "trail_width": 1.2,          # trail dot radius (px)
    "shot_size": 3.2,            # shot marker radius (px)
    "line_style": "dotted",      # dotted | solid | dots | hidden
    "deg_per_unit": 0.012,  # legacy (kept so old files keep loading)
}

DEFAULTS_UI = {
    "accent": "#3D7BFF",
    "language": "zh",
    "scale": 1.0,
    "tab": "crosshair",
    "preview_zoom": 3.0,
    "window": [0, 0, 1180, 800],
    "preview_style": "dark",
}

DEFAULTS_CS2 = {
    "cvars": {},
    "preset": "",
}

SECTION_DEFAULTS = {
    "hotkeys": DEFAULTS_HOTKEYS,
    "overlay": DEFAULTS_OVERLAY,
    "spray": DEFAULTS_SPRAY,
    "ui": DEFAULTS_UI,
    "cs2": DEFAULTS_CS2,
}


def _app_dir():
    """Directory that holds the launchers / the frozen exe."""
    if getattr(sys, "frozen", False):  # PyInstaller
        return os.path.dirname(os.path.abspath(sys.executable))
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.dirname(here)


def candidate_paths(explicit=None):
    out = []
    if explicit:
        out.append(os.path.abspath(explicit))
    env = os.environ.get("KL_CROSSHAIR_CONFIG")
    if env:
        out.append(os.path.abspath(env))
    out.append(os.path.join(_app_dir(), CONFIG_NAME))
    out.append(os.path.join(os.getcwd(), CONFIG_NAME))
    # the original C# build folder, if it exists on this machine
    out.append(os.path.join(os.path.dirname(_app_dir()), "KL外置准星_C#", "bin",
                            "Release", "net8.0-windows", "win-x64", CONFIG_NAME))
    return out


def own_config_path(explicit=None):
    """Our own file: next to the launcher (never inside another app's folder)."""
    if explicit:
        return os.path.abspath(explicit)
    env = os.environ.get("KL_CROSSHAIR_CONFIG")
    if env:
        return os.path.abspath(env)
    return os.path.join(_app_dir(), CONFIG_NAME)


def resolve_config_path(explicit=None):
    """Prefer our own config file, then an existing one (cwd / C# app)."""
    own = own_config_path(explicit)
    if os.path.isfile(own):
        return own
    for path in candidate_paths(explicit):
        try:
            if path and os.path.isfile(path) and os.path.abspath(path) != os.path.abspath(own):
                return path
        except OSError:
            continue
    return own


class Profile(object):
    """One crosshair: the native 18 properties + placement/meta for extra ones."""

    __slots__ = ("uid", "name", "enabled", "offset_x", "offset_y", "scale", "native")

    def __init__(self, native=None, name="", uid=None, enabled=True,
                 offset_x=0, offset_y=0, scale=1.0):
        self.native = native if native is not None else compat.NativeCrosshair()
        if uid is None:
            import uuid
            uid = uuid.uuid4().hex[:8]
        self.uid = uid
        self.name = name
        self.enabled = enabled
        self.offset_x = int(offset_x)
        self.offset_y = int(offset_y)
        self.scale = float(scale) or 1.0

    @property
    def is_primary(self):
        return False

    def as_dict(self):
        out = {"id": self.uid, "name": self.name, "enabled": bool(self.enabled),
               "offset_x": int(self.offset_x), "offset_y": int(self.offset_y),
               "scale": round(float(self.scale), 3)}
        out.update(self.native.as_dict())
        out.update(self.native.extended_dict())
        return out

    def copy(self):
        clone = Profile(self.native.copy(), self.name, None, self.enabled,
                        self.offset_x, self.offset_y, self.scale)
        return clone


class AppConfig(object):
    """Whole configuration document."""

    def __init__(self, path=None):
        self.path = path or resolve_config_path()
        self.primary = compat.NativeCrosshair()
        self.primary_extras = {}
        self.profiles = []          # extra crosshairs (excluding the primary)
        self.active_profile = 0     # index into all_profiles()
        self.hotkeys = dict(DEFAULTS_HOTKEYS)
        self.overlay = dict(DEFAULTS_OVERLAY)
        self.spray = dict(DEFAULTS_SPRAY)
        self.ui = dict(DEFAULTS_UI)
        self.cs2 = {"cvars": {}, "preset": ""}
        self.unknown = {}           # keys we do not understand, preserved verbatim
        self.dirty = False
        self._recovered_extras = False
        self.newline = None      # detected from the loaded file (CRLF / LF)

    # ------------------------------------------------------------------
    # profile helpers
    # ------------------------------------------------------------------
    def all_profiles(self):
        """Primary first, then the extras."""
        return [self.primary_profile] + list(self.profiles)

    @property
    def primary_profile(self):
        prof = Profile(self.primary, name="", uid="main", enabled=self.primary.enabled,
                       offset_x=0, offset_y=0, scale=1.0)
        return prof

    def profile_at(self, index):
        profiles = self.all_profiles()
        if 0 <= index < len(profiles):
            return profiles[index]
        return profiles[0]

    def sync_primary(self, native=None, enabled=None):
        """Write profile 0 back into the C#-visible top level object."""
        if native is not None:
            self.primary = native
        if enabled is not None:
            self.primary.enabled = bool(enabled)

    def add_profile(self, native=None, name=None):
        prof = Profile(native.copy() if native is not None else self.primary.copy())
        prof.name = name or ("Crosshair %d" % (len(self.profiles) + 2))
        self.profiles.append(prof)
        self.dirty = True
        return prof

    def remove_profile(self, index_in_all):
        idx = index_in_all - 1
        if 0 <= idx < len(self.profiles):
            del self.profiles[idx]
            self.dirty = True
            if self.active_profile >= len(self.all_profiles()):
                self.active_profile = 0

    # ------------------------------------------------------------------
    # load / save
    # ------------------------------------------------------------------
    def load(self):
        path = self.path
        text = None
        try:
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8-sig") as fh:
                    text = fh.read()
        except OSError:
            text = None
        if text is None:
            log("config: no file at %s, starting with defaults", path)
            self._load_defaults()
            return self

        try:
            data = json.loads(text)
        except Exception:
            log_exc("config: invalid JSON, falling back to defaults")
            data = None
        if not isinstance(data, dict):
            data = {}

        native, extras = compat.parse_native(text)
        self.primary = native
        self.newline = compat.detect_newline(text)

        # extra crosshair profiles
        self.profiles = []
        raw_profiles = data.get("profiles")
        if isinstance(raw_profiles, list):
            for item in raw_profiles:
                if not isinstance(item, dict):
                    continue
                prof_native = compat.NativeCrosshair()
                prof_native.update({k: v for k, v in item.items()
                                    if k in compat.FIELD_NAMES or k in compat.EXTENDED_DEFAULTS})
                prof = Profile(prof_native,
                               name=str(item.get("name") or ""),
                               uid=str(item.get("id") or "") or None,
                               enabled=bool(item.get("enabled", True)),
                               offset_x=_as_int(item.get("offset_x"), 0),
                               offset_y=_as_int(item.get("offset_y"), 0),
                               scale=_as_float(item.get("scale"), 1.0))
                self.profiles.append(prof)

        for section, defaults in SECTION_DEFAULTS.items():
            raw = data.get(section)
            target = getattr(self, section)
            for key, default in defaults.items():
                if isinstance(raw, dict) and key in raw:
                    target[key] = _coerce_like(default, raw[key])
                else:
                    target[key] = default
        # cs2 cvars dict
        raw_cs2 = data.get("cs2")
        if isinstance(raw_cs2, dict):
            cvars = raw_cs2.get("cvars")
            if isinstance(cvars, dict):
                self.cs2["cvars"] = {str(k): v for k, v in cvars.items()}
            self.cs2["preset"] = str(raw_cs2.get("preset") or "")

        self.active_profile = max(0, min(len(self.all_profiles()) - 1,
                                        _as_int(data.get("active_profile"), 0)))

        consumed = set(compat.FIELD_NAMES) | set(compat.EXTENDED_DEFAULTS) | set(SECTION_DEFAULTS) | {
            "profiles", "active_profile"}
        self.unknown = {k: v for k, v in data.items() if k not in consumed}

        if not self._has_extended_sections(data):
            self._try_recover_extras(native)
        self._load_ok = True
        return self

    def _load_defaults(self):
        self.primary = compat.NativeCrosshair()
        self.primary_extras = {}
        self.profiles = []
        self.active_profile = 0
        for section, defaults in SECTION_DEFAULTS.items():
            getattr(self, section).update(defaults)

    @staticmethod
    def _has_extended_sections(data):
        return any(key in data for key in ("profiles", "hotkeys", "overlay", "spray", "ui", "cs2"))

    def _try_recover_extras(self, native):
        """The C# app rewrites the file with only its 18 keys.

        If that happened, restore our extra sections from the backup copy --
        but only when the 18 shared keys still match, so we never resurrect
        settings the user deliberately changed elsewhere.
        """
        backup = os.path.join(os.path.dirname(os.path.abspath(self.path)), BACKUP_NAME)
        try:
            if not os.path.isfile(backup):
                return
            with open(backup, "r", encoding="utf-8-sig") as fh:
                data = json.loads(fh.read())
        except Exception:
            return
        if not isinstance(data, dict) or not self._has_extended_sections(data):
            return
        same = all(data.get(k) == getattr(native, k) for k in compat.FIELD_NAMES)
        if not same:
            log("config: backup exists but crosshair keys differ -> not restoring")
            return
        # Merge instead of replacing: never overwrite a section that already has
        # non-default values in memory (a stale backup must not undo newer settings).
        recovered = []
        for section, defaults in SECTION_DEFAULTS.items():
            if section not in data:
                continue
            current = getattr(self, section)
            if _section_differs(current, defaults):
                continue                      # we already have newer values
            payload = data.get(section)
            if isinstance(payload, dict):
                current.update(payload)
                recovered.append(section)
        if "profiles" in data and not self.profiles and isinstance(data["profiles"], list):
            recovered.append("profiles")
        self._recovered_extras = bool(recovered)
        if recovered:
            log("config: restored %s from %s", ",".join(recovered), backup)

    def to_json_text(self, newline=None):
        extras = {}
        for section, defaults in SECTION_DEFAULTS.items():
            # C# byte compatibility is no longer required: write every section so the
            # saved file is complete and self-describing
            extras[section] = dict(getattr(self, section))
        if self.profiles:
            extras["profiles"] = [p.as_dict() for p in self.profiles]
        if self.active_profile:
            extras["active_profile"] = int(self.active_profile)
        for key, value in self.unknown.items():
            extras[key] = value
        return compat.dump_native(self.primary, extras, newline or self.newline)

    def save(self, path=None):
        target = path or self.path
        if not getattr(self, "_load_ok", True) and os.path.isfile(target):
            # the previous file could not be parsed: keep it for inspection instead
            # of silently replacing the user's settings with defaults
            try:
                broken = target + ".broken"
                os.replace(target, broken)
                log("config: unreadable file moved to %s", broken)
            except OSError:
                pass
        try:
            text = self.to_json_text()
            folder = os.path.dirname(os.path.abspath(target))
            os.makedirs(folder, exist_ok=True)
            tmp = target + ".tmp"
            with open(tmp, "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
            os.replace(tmp, target)
            self.path = target
            self.dirty = False
            # full fidelity backup (survives a C# overwrite)
            try:
                with open(os.path.join(folder, BACKUP_NAME), "w", encoding="utf-8", newline="") as fh:
                    fh.write(text)
            except OSError:
                pass
            return True
        except OSError:
            log_exc("config: save failed for %s" % target)
            return False


def _section_differs(current, defaults):
    for key, default in defaults.items():
        value = current.get(key, default)
        if isinstance(default, float):
            try:
                if abs(float(value) - default) > 1e-9:
                    return True
            except (TypeError, ValueError):
                return True
        elif value != default:
            return True
    return False


def _as_int(value, default=0):
    try:
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, (int, float)):
            return int(round(value))
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return default


def _as_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _coerce_like(default, value):
    if isinstance(default, bool):
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on")
        return default
    if isinstance(default, int):
        return _as_int(value, default)
    if isinstance(default, float):
        return _as_float(value, default)
    if isinstance(default, list):
        if isinstance(value, list) and len(value) == len(default):
            out = []
            for d, v in zip(default, value):
                out.append(_coerce_like(d, v))
            return out
        return list(default)
    if isinstance(default, str):
        return value if isinstance(value, str) else default
    if isinstance(default, dict):
        return dict(value) if isinstance(value, dict) else dict(default)
    return value


def load_app_config(explicit_path=None):
    cfg = AppConfig(resolve_config_path(explicit_path))
    cfg.load()
    return cfg
