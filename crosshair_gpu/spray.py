"""Weapon spray-pattern data (extracted from the DMarket CS2 spray charts)."""
from __future__ import annotations

import json
import os

from .log import log

# only the weapons the chart data still ships with:
# rifles + SMGs + machine guns + CZ75 (no other pistols, no snipers, no shotguns)
CATEGORY = {
    "rifle": ("ak47", "m4a4", "m4a1s", "aug", "galil", "sg553", "famas"),
    "smg": ("mac10", "mp9", "mp7", "ump45", "bizon", "p90", "mp5sd"),
    "pistol": ("cz75",),
    "lmg": ("m249", "negev"),
}

ZH_CATEGORY = {
    "pistol": "手枪", "smg": "冲锋枪", "lmg": "机枪", "rifle": "步枪",
    "sniper": "狙击枪", "shotgun": "霰弹枪",
}

ZH_WEAPON = {
    "glock": "格洛克 18", "usp_s": "USP 消音版", "p2000": "P2000", "p250": "P250",
    "deagle": "沙漠之鹰", "dual_berettas": "双持贝瑞塔", "tec9": "Tec-9",
    "cz75": "CZ75 自动", "five_seven": "FN57", "mac10": "MAC-10", "mp9": "MP9",
    "mp7": "MP7", "ump45": "UMP-45", "bizon": "PP-野牛", "p90": "P90",
    "mp5sd": "MP5-SD", "m249": "M249", "negev": "内格夫", "ak47": "AK-47",
    "m4a4": "M4A4", "m4a1s": "M4A1 消音版", "aug": "AUG", "galil": "加利尔 AR",
    "sg553": "SG 553", "famas": "FAMAS", "g3sg1": "G3SG1", "ssg08": "SSG 08",
    "awp": "AWP", "scar20": "SCAR-20", "xm1014": "XM1014", "mag7": "MAG-7",
    "nova": "新星", "sawedoff": "截短霰弹枪",
}

SHORT_NAME = {
    "glock": "GLOCK", "usp_s": "USP", "p2000": "P2000", "p250": "P250",
    "deagle": "DEAGLE", "dual_berettas": "DUAL", "tec9": "TEC-9",
    "cz75": "CZ75", "five_seven": "FN57", "mac10": "MAC-10", "mp9": "MP9",
    "mp7": "MP7", "ump45": "UMP", "bizon": "BIZON", "p90": "P90",
    "mp5sd": "MP5", "m249": "M249", "negev": "NEGEV", "ak47": "AK-47",
    "m4a4": "M4A4", "m4a1s": "M4A1-S", "aug": "AUG", "galil": "GALIL",
    "sg553": "SG553", "famas": "FAMAS", "g3sg1": "G3SG1", "ssg08": "SSG08",
    "awp": "AWP", "scar20": "SCAR20", "xm1014": "XM1014", "mag7": "MAG-7",
    "nova": "NOVA", "sawedoff": "SAWED",
}


DEFAULT_WEAPON = "ak47"


class SprayPatterns(object):
    """Lazy loader for ``assets/spray_patterns.json``."""

    def __init__(self, assets_dir=None):
        if assets_dir is None:
            assets_dir = os.path.join(os.path.dirname(os.path.dirname(
                os.path.abspath(__file__))), "assets")
        self.path = os.path.join(assets_dir, "spray_patterns.json")
        self._data = None
        self._order = []

    def _load(self):
        if self._data is not None:
            return self._data
        data = {"meta": {}, "weapons": {}}
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict) and isinstance(raw.get("weapons"), dict):
                data = raw
        except (OSError, ValueError) as exc:
            log("spray: cannot load %s (%s)", self.path, exc)
        self._data = data
        # stable order: by category, then by magazine size / name
        order = []
        weapons = data.get("weapons") or {}
        for category in ("rifle", "smg", "pistol", "lmg"):
            for wid in CATEGORY.get(category, ()):
                if wid in weapons:
                    order.append(wid)
        for wid in weapons:
            if wid not in order:
                order.append(wid)
        self._order = order
        return data

    # ------------------------------------------------------------------
    def available(self):
        return bool((self._load().get("weapons") or {}))

    def ids(self):
        self._load()
        return list(self._order)

    def weapon(self, weapon_id):
        return (self._load().get("weapons") or {}).get(weapon_id) or {}

    def name(self, weapon_id, lang="zh"):
        info = self.weapon(weapon_id)
        if lang == "zh":
            return ZH_WEAPON.get(weapon_id) or info.get("name") or weapon_id
        return info.get("name") or weapon_id

    def short_name(self, weapon_id):
        return SHORT_NAME.get(weapon_id) or (self.weapon(weapon_id).get("name") or weapon_id)

    def name_en(self, weapon_id):
        return self.weapon(weapon_id).get("name") or weapon_id

    def category(self, weapon_id):
        for cat, ids in CATEGORY.items():
            if weapon_id in ids:
                return cat
        return "rifle"

    def categories(self):
        self._load()
        out = []
        for cat in ("rifle", "smg", "pistol", "lmg"):
            ids = [w for w in CATEGORY.get(cat, ()) if w in (self._load().get("weapons") or {})]
            if ids:
                out.append((cat, ids))
        return out

    # ------------------------------------------------------------------
    def pattern(self, weapon_id, shots=None):
        """Normalised pattern: shot 1 at the origin, +y up, max extent 1000."""
        bullets = self.weapon(weapon_id).get("bullets") or []
        pts = [(float(b[0]), float(b[1])) for b in bullets if len(b) >= 2]
        if shots:
            pts = pts[:max(1, int(shots))]
        return pts

    def has_pattern(self, weapon_id):
        return len(self.pattern(weapon_id)) >= 2

    def scaled(self, weapon_id, extent_px, shots=None, y_up=True):
        """Pattern scaled so that the largest |coordinate| equals *extent_px*."""
        pts = self.pattern(weapon_id, shots)
        if not pts:
            return []
        peak = max(max(abs(x), abs(y)) for (x, y) in pts) or 1.0
        k = float(extent_px) / peak
        if y_up:
            return [(x * k, y * k) for (x, y) in pts]
        return [(x * k, -y * k) for (x, y) in pts]

    def compensation(self, weapon_id, extent_px, shots=None):
        pts = self.scaled(weapon_id, extent_px, shots)
        return [(-x, -y) for (x, y) in pts]

    def meta(self):
        return self._load().get("meta") or {}


_SHARED = {"instance": None}


def shared(assets_dir=None):
    if _SHARED["instance"] is None:
        _SHARED["instance"] = SprayPatterns(assets_dir)
    return _SHARED["instance"]
