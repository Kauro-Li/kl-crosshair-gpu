# -*- coding: utf-8 -*-
"""CS2 crosshair console-variable / preset / share-code data for the Python port.

Purpose
-------
A single, import-safe, dependency-free data module that a *future*
``crosshair_gpu/cs2.py`` (CS2 panel, cvar import/export, preview mapping) can
build on.  It only contains data plus documented specifications -- no GL, no
ctypes, no third party imports, no side effects on import (Python 3.9+).

Data snapshot
-------------
Written 2026-11-26.  CS2 crosshair settings were destroyed and rebuilt by
Valve's **"Rush Hour" update of 2026-09-22** plus the hotfixes of
2026-09-23/24, 2026-09-30 and 2026-10-02.  That means there are *two* cvar
sets in the wild:

* ``status="current"``  -- the pixel-based cvars a live CS2 client uses since
  2026-09-22/23 (``cl_crosshair_length``, ``cl_crosshair_gap``,
  ``cl_crosshair_thickness``, ``cl_crosshairstyle`` 0..9, outline colour, ...).
* ``status="legacy"``    -- the CS:GO-era cvars that CS2 used until 2026-09-22
  (``cl_crosshairsize``, ``cl_crosshairgap``, ``cl_crosshairthickness``,
  ``cl_crosshairalpha``, ``cl_crosshaircolor``, ...).  Some are still listed by
  the engine as hidden convars, some were deleted outright; legacy share codes
  still need them for decoding, and the overlay's own native model is closer to
  this set.

Confidence
----------
Every record carries ``confidence``:

* ``"high"``   -- a Valve patch note or the csgo-sharecode byte-layout
  specification states it, or two independent references agree.
* ``"medium"`` -- one secondary reference states it, or several agree but no
  primary source was retrievable (the CS2 convar dump itself was not reachable
  from this machine; see docs/cs2_crosshair_research.md).
* ``"low"``    -- single community claim, inference, or a value that the engine
  autodetects (e.g. ``cl_crosshair_screen_height``).

Never silently trust a ``medium``/``low`` value at runtime: clamp it with
:data:`CVARS` limits and let the user override.

Native model target
-------------------
The overlay owns 18 C#-compatible JSON keys (``crosshair_gpu/compat.py``).
:data:`NATIVE_DEFAULTS` / :data:`NATIVE_RANGES` mirror that file and
:func:`cvar_set_to_native` documents the (deliberately unimplemented) mapping
from either cvar era onto those 18 fields.
"""
from __future__ import annotations

import typing

# ---------------------------------------------------------------------------
# Provenance
# ---------------------------------------------------------------------------

#: Short, stable reference keys -> URL.  Cited by :data:`CVARS` / presets as
#: ``source`` fields so the data stays auditable without repeating long URLs.
SOURCES = {
    # --- Valve, primary ---
    "valve_2026_09_22": "https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-22",
    "valve_2026_09_23": "https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-23",
    "valve_2026_09_24": "https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-24",
    "valve_2026_09_30": "https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-30",
    "valve_2026_10_02": "https://www.steamanalyst.com/updates/counter-strike-2-update-2026-10-02",
    # --- byte layout of the share codes (open source spec) ---
    "sharecode": "https://unpkg.com/csgo-sharecode@7.0.0/src/crosshair.ts",
    "sharecode_legacy": "https://unpkg.com/csgo-sharecode@7.0.0/src/legacy-crosshair.ts",
    "sharecode_container": "https://unpkg.com/csgo-sharecode@7.0.0/src/share-code.ts",
    "sharecode_readme": "https://unpkg.com/csgo-sharecode@7.0.0/README.md",
    # --- convar dumps / guides used for ranges + defaults ---
    "mythras": "https://gamertagmythras.com/blog/counter-strike-2/cs2-crosshair-settings-guide",
    "boostpirate": "https://boostpirate.com/guides/cs2-crosshair-guide",
    "crosshairpro": "https://crosshair-pro.com/zh/guides/cs2-crosshair-update/",
    "neuralboost": "https://neuralboost.gg/blog/cs2-crosshair-settings-every-command-and-the-pro-codes",
    "vora_spread": "https://vora.tools/convars/cl_crosshair_dynamic_spread_limit",
    "vora_length": "https://vora.tools/convars/cl_crosshair_length",
    "vora_screenheight": "https://vora.tools/convars/cl_crosshair_screen_height",
    "totalcsgo": "https://totalcsgo.com/commands/categories/crosshair",
    "cswiki": "https://counterstrikewiki.com/Crosshair",
    "slashplay_color": "https://slashplay.gg/commands/cs2/cl_crosshaircolor",
    "migrator": "https://horizzon1.github.io/cs2-crosshair-migrator/",
    "hub_generator": "https://cs2settingshub.com/generator",
    "hub_sources": "https://cs2settingshub.com/sources",
    # --- pro crosshair records (third party, share-code decoded) ---
    "niko": "https://cs2settingshub.com/crosshairs/niko",
    "s1mple": "https://cs2settingshub.com/crosshairs/s1mple",
    "zywoo": "https://cs2settingshub.com/crosshairs/zywoo",
    "ropz": "https://cs2settingshub.com/crosshairs/ropz",
    "device": "https://cs2settingshub.com/crosshairs/device",
    "donk": "https://cs2settingshub.com/crosshairs/donk",
    "monesy": "https://cs2settingshub.com/crosshairs/m0nesy",
}

#: cvar grouping used by the UI (:data:`CVARS`["group"]).
GROUPS = ("style", "shape", "color", "outline", "dot", "behaviour",
          "dynamic", "scope", "misc", "legacy")


# ---------------------------------------------------------------------------
# Style enums
# ---------------------------------------------------------------------------

#: ``cl_crosshairstyle`` values of the current (post 2026-09-22) system.
#: ``label_en`` = Settings > Crosshair/Scopes menu name, ``label_zh`` = Chinese
#: UI label, ``console_help`` = the engine's own help text where it differs.
#:
#: Sources: Valve 2026-09-22 added localisation strings (menu names), Valve
#: 2026-09-23 added "Static Square", Valve 2026-09-30 added "Static Quadrant";
#: the numeric order is documented by csgo-sharecode's ``CrosshairV1.style``
#: comments, by gamertagmythras' table (0..9 with menu + console names) and by
#: crosshair-pro (0..8, written before Static Quadrant shipped).
STYLE_OPTIONS = [
    {"value": 0, "label_en": "Dynamic Cross", "label_zh": "动态十字",
     "console_help": "Dynamic Cross", "since": "2026-09-22"},
    {"value": 1, "label_en": "Dynamic Circle", "label_zh": "动态圆",
     "console_help": "Dynamic Circle", "since": "2026-09-22"},
    {"value": 2, "label_en": "Dynamic Cross (Classic)", "label_zh": "动态十字（经典）",
     "console_help": "Dynamic Cross (Legacy)", "since": "2026-09-22",
     "note": "The only style that honours the cl_crosshair_dynamic_* split "
             "cvars; the only style that accepts a negative cl_crosshair_gap."},
    {"value": 3, "label_en": "Static Circle", "label_zh": "静态圆",
     "console_help": "Static Circle", "since": "2026-09-22"},
    {"value": 4, "label_en": "Static Cross", "label_zh": "静态十字",
     "console_help": "Static Cross", "since": "2026-09-22",
     "note": "The classic fixed crosshair; what most pros and the CS:GO-era "
             "'Classic Static' style 4 map to."},
    {"value": 5, "label_en": "Dynamic Cross (Legacy/Shot Feedback)",
     "label_zh": "动态十字（经典/射击反馈）",
     "console_help": "Static Cross (Shot Feedback)", "since": "2026-09-22",
     "note": "Menu name and console help disagree; it reacts to firing only."},
    {"value": 6, "label_en": "Dot Only", "label_zh": "仅圆点",
     "console_help": "Dot Only", "since": "2026-09-22"},
    {"value": 7, "label_en": "Dynamic Quad", "label_zh": "动态四方",
     "console_help": "Dynamic Quadrant", "since": "2026-09-22",
     "note": "Valve's default since 2026-09-22 ('better represents weapon "
             "accuracy')."},
    {"value": 8, "label_en": "Static Square", "label_zh": "静态方块",
     "console_help": "Static Square", "since": "2026-09-23"},
    {"value": 9, "label_en": "Static Quadrant", "label_zh": "静态四方角",
     "console_help": "Static Quadrant", "since": "2026-09-30"},
]

#: ``cl_crosshairstyle`` values before 2026-09-22.
#: CS:GO semantics from counterstrikewiki/Liquipedia; CS2 semantics (0..3 all
#: behave as "Classic", 4 static, 5 legacy) from csgo-sharecode's
#: ``CrosshairLegacyV1.style`` comments and the engine help text captured in a
#: May 2025 convar dump by neuralboost.  Values 0, 1 and 3 were flagged
#: "DISABLED" by the CS2 engine itself, i.e. they did not reproduce CS:GO
#: behaviour.
LEGACY_STYLE_OPTIONS = [
    {"value": 0, "label_en": "Default (CS:GO) / Classic (CS2)",
     "label_zh": "默认 / 经典", "csgo": "Default, dynamic",
     "cs2_engine": "DEFAULT (DISABLED)"},
    {"value": 1, "label_en": "Default Static (CS:GO only, removed in CS2)",
     "label_zh": "默认静态（CS2 已移除）", "csgo": "Default static",
     "cs2_engine": "DEFAULT STATIC (DISABLED)"},
    {"value": 2, "label_en": "Classic", "label_zh": "经典（动态）",
     "csgo": "Classic (dynamic, splits with inaccuracy)",
     "cs2_engine": "DEFAULT (accurate recoil/spread feedback with a fixed inner part)"},
    {"value": 3, "label_en": "Classic Dynamic", "label_zh": "经典动态",
     "csgo": "Classic dynamic", "cs2_engine": "ACCURATE DYNAMIC (DISABLED)"},
    {"value": 4, "label_en": "Classic Static", "label_zh": "经典静态",
     "csgo": "Classic static", "cs2_engine": "DEFAULT STATIC"},
    {"value": 5, "label_en": "Legacy", "label_zh": "旧版",
     "csgo": "n/a", "cs2_engine": "LEGACY (fake recoil - inaccurate feedback)"},
]


# ---------------------------------------------------------------------------
# Colour presets
# ---------------------------------------------------------------------------

#: ``cl_crosshaircolor`` preset index -> RGB.
#:
#: Index 5 means "custom", i.e. read ``cl_crosshaircolor_r/_g/_b``; the tuple
#: stored here is only CS2's factory custom colour (pure green), it is *not*
#: what a user with index 5 necessarily sees.
#:
#: Confidence: the *names* are documented (0 red, 1 green, 2 yellow, 3 blue,
#: 4 light blue/cyan, 5 custom -- counterstrikewiki, slashplay, vkplay); the
#: exact 8-bit values are the pure-primary mapping every community tool uses,
#: but no Valve source listing the palette was retrievable, so treat as
#: medium confidence and flag in the doc.
COLOR_INDEX = {  # type: typing.Dict[int, typing.Tuple[int, int, int]]
    0: (255, 0, 0),      # red
    1: (0, 255, 0),      # green
    2: (255, 255, 0),    # yellow
    3: (0, 0, 255),      # blue
    4: (0, 255, 255),    # light blue / cyan
    5: (0, 255, 0),      # custom -- factory default of cl_crosshaircolor_r/g/b
}  # type: ignore[assignment]

COLOR_INDEX_LABELS = {
    0: ("Red", "红"),
    1: ("Green", "绿"),
    2: ("Yellow", "黄"),
    3: ("Blue", "蓝"),
    4: ("Light Blue / Cyan", "浅蓝/青"),
    5: ("Custom (RGB)", "自定义 RGB"),
}


# ---------------------------------------------------------------------------
# Convars
# ---------------------------------------------------------------------------
#
# Required keys per entry (see task spec):
#   name, label_en, label_zh, min, max, default, kind, options, group
# kind is one of: "int", "float", "bool", "color", "enum"
# Additional keys used by this project:
#   status       "current" | "legacy" | "removed" | "related"
#   unit         human readable unit (px, "#RRGGBB", ...)
#   since        date the cvar appeared (ISO) when known
#   source       key into SOURCES (list when several)
#   confidence   "high" | "medium" | "low"
#   legacy_default  default before 2026-09-22 when it differs
#   notes        free text, always states uncertainty where relevant

CVARS = {
    # =====================================================================
    # CURRENT SYSTEM (CS2 >= 2026-09-22/23)
    # =====================================================================
    "cl_crosshairstyle": {
        "name": "cl_crosshairstyle",
        "label_en": "Style",
        "label_zh": "样式",
        "min": 0, "max": 9, "default": 7,
        "kind": "enum",
        "options": STYLE_OPTIONS,
        "group": "style",
        "status": "current",
        "unit": "index",
        "since": "2026-09-22",
        "source": ("valve_2026_09_22", "sharecode", "mythras", "boostpirate"),
        "confidence": "high",
        "notes": "0..9 since 2026-09-30 (Static Quadrant = 9); 0..8 between "
                 "2026-09-23 and 2026-09-30; 0..7 on 2026-09-22. Default 7 "
                 "(Dynamic Quad). CS:GO-era values 0..5 (see "
                 "LEGACY_STYLE_OPTIONS) mean something completely different.",
    },
    "cl_crosshair_length": {
        "name": "cl_crosshair_length",
        "label_en": "Length",
        "label_zh": "长度",
        "min": 0, "max": 255, "default": 8,
        "kind": "float",
        "options": None,
        "group": "shape",
        "status": "current",
        "unit": "px @ cl_crosshair_screen_height",
        "since": "2026-09-23",
        "source": ("valve_2026_09_23", "mythras", "boostpirate", "vora_length"),
        "confidence": "medium",
        "notes": "Bar length in whole pixels at the resolution stored in "
                 "cl_crosshair_screen_height; CS2 rescales it when the display "
                 "resolution changes. Mythras reports console range 0..255; "
                 "vora.tools types the convar as float ('decimals allowed') "
                 "so 0..255 with decimals is the safe assumption. Default 8.",
    },
    "cl_crosshair_thickness": {
        "name": "cl_crosshair_thickness",
        "label_en": "Thickness",
        "label_zh": "粗细",
        "min": 0, "max": 32, "default": 2,
        "kind": "int",
        "options": None,
        "group": "shape",
        "status": "current",
        "unit": "px @ cl_crosshair_screen_height",
        "since": "2026-09-23",
        "source": ("valve_2026_09_23", "mythras", "boostpirate"),
        "confidence": "medium",
        "notes": "Line width in pixels, 0..32 per Mythras. The share-code "
                 "byte and the legacy-v3 bit field allow 0..255 / 0..31, so "
                 "the engine limit may be wider than 32 -- 32 is the "
                 "documented UI/console range. Valve fixed a rendering bug at "
                 "thickness 3 for grenade crosshairs on 2026-10-02.",
    },
    "cl_crosshair_gap": {
        "name": "cl_crosshair_gap",
        "label_en": "Gap",
        "label_zh": "间隙",
        "min": -128, "max": 127, "default": 4,
        "kind": "int",
        "options": None,
        "group": "shape",
        "status": "current",
        "unit": "px @ cl_crosshair_screen_height",
        "since": "2026-09-23",
        "source": ("valve_2026_09_23", "valve_2026_09_30", "sharecode",
                   "mythras", "boostpirate"),
        "confidence": "medium",
        "notes": "Distance from the centre to where each bar starts. Negative "
                 "values pull the bars into/past the centre and are only "
                 "accepted by the Classic Dynamic style (2), which Valve "
                 "allowed on 2026-09-30. Stored as int8 (-128..127); the UI "
                 "slider ran 0..128 for static styles after 2026-09-23. "
                 "UNRESOLVED: whether Valve's documented 'gap = 4' counts "
                 "centre->bar-start or the total inner gap; see the research "
                 "doc.",
    },
    "cl_crosshairdot": {
        "name": "cl_crosshairdot",
        "label_en": "Center Dot",
        "label_zh": "中心点",
        "min": 0, "max": 1, "default": 0,
        "kind": "bool",
        "options": None,
        "group": "dot",
        "status": "current",
        "unit": "0/1",
        "source": ("mythras", "boostpirate", "neuralboost", "sharecode"),
        "confidence": "high",
        "notes": "Draws a dot in the exact centre in addition to the style. "
                 "No cvar controls the dot's size or colour: it follows the "
                 "crosshair colour and (assumption) the bar thickness.",
    },
    "cl_crosshair_t": {
        "name": "cl_crosshair_t",
        "label_en": "T Style",
        "label_zh": "T 形（去掉上臂）",
        "min": 0, "max": 1, "default": 0,
        "kind": "bool",
        "options": None,
        "group": "shape",
        "status": "current",
        "unit": "0/1",
        "source": ("mythras", "boostpirate", "neuralboost", "sharecode"),
        "confidence": "high",
        "notes": "Removes the top arm so nothing covers the space above the "
                 "enemy's head. Only visibly meaningful for cross-like styles.",
    },
    "cl_crosshair_drawoutline": {
        "name": "cl_crosshair_drawoutline",
        "label_en": "Outline",
        "label_zh": "描边",
        "min": 0, "max": 2, "default": 1,
        "kind": "enum",
        "options": [
            {"value": 0, "label_en": "None", "label_zh": "无"},
            {"value": 1, "label_en": "Full outline", "label_zh": "完整描边"},
            {"value": 2, "label_en": "Half outline (top-left only)",
             "label_zh": "半描边（仅左上）"},
        ],
        "group": "outline",
        "status": "current",
        "unit": "0/1/2",
        "since": "2026-09-23",
        "source": ("valve_2026_09_23", "mythras", "boostpirate", "crosshairpro"),
        "confidence": "high",
        "notes": "The value now doubles as an outline *mode*: 2 = half "
                 "outline, added 2026-09-23. Outline width is fixed at 1 px "
                 "since the overhaul; cl_crosshair_outlinethickness was "
                 "removed.",
    },
    "cl_crosshaircolor_r": {
        "name": "cl_crosshaircolor_r", "label_en": "Red", "label_zh": "红",
        "min": 0, "max": 255, "default": 0, "kind": "int", "options": None,
        "group": "color", "status": "current", "unit": "0..255",
        "source": ("valve_2026_09_22", "mythras", "boostpirate", "sharecode"),
        "confidence": "high",
        "notes": "Since 2026-09-22 the colour *presets* were removed: r/g/b "
                 "are always live. Legacy default was 50 in CS:GO.",
        "legacy_default": 50,
    },
    "cl_crosshaircolor_g": {
        "name": "cl_crosshaircolor_g", "label_en": "Green", "label_zh": "绿",
        "min": 0, "max": 255, "default": 255, "kind": "int", "options": None,
        "group": "color", "status": "current", "unit": "0..255",
        "source": ("valve_2026_09_22", "mythras", "boostpirate", "sharecode"),
        "confidence": "high",
        "notes": "Factory colour is pure green 0/255/0.",
        "legacy_default": 250,
    },
    "cl_crosshaircolor_b": {
        "name": "cl_crosshaircolor_b", "label_en": "Blue", "label_zh": "蓝",
        "min": 0, "max": 255, "default": 0, "kind": "int", "options": None,
        "group": "color", "status": "current", "unit": "0..255",
        "source": ("valve_2026_09_22", "mythras", "boostpirate", "sharecode"),
        "confidence": "high",
        "notes": "",
        "legacy_default": 50,
    },
    "cl_crosshaircolor_a": {
        "name": "cl_crosshaircolor_a", "label_en": "Crosshair Opacity",
        "label_zh": "十字不透明度", "min": 0, "max": 255, "default": 255,
        "kind": "int", "options": None, "group": "color", "status": "current",
        "unit": "0..255 (255 = opaque)",
        "since": "2026-09-22",
        "source": ("valve_2026_09_22", "mythras", "boostpirate", "sharecode"),
        "confidence": "high",
        "notes": "Replaced cl_crosshairalpha + cl_crosshairusealpha; alpha is "
                 "always applied now. Legacy default (cl_crosshairalpha) was "
                 "200.",
    },
    "cl_crosshairoutline_r": {
        "name": "cl_crosshairoutline_r", "label_en": "Outline Red",
        "label_zh": "描边红", "min": 0, "max": 255, "default": 0,
        "kind": "int", "options": None, "group": "outline", "status": "current",
        "unit": "0..255", "since": "2026-09-30",
        "source": ("valve_2026_09_30", "mythras", "sharecode"),
        "confidence": "high",
        "notes": "Outline colour option added 2026-09-30; factory outline is "
                 "opaque black.",
    },
    "cl_crosshairoutline_g": {
        "name": "cl_crosshairoutline_g", "label_en": "Outline Green",
        "label_zh": "描边绿", "min": 0, "max": 255, "default": 0,
        "kind": "int", "options": None, "group": "outline", "status": "current",
        "unit": "0..255", "since": "2026-09-30",
        "source": ("valve_2026_09_30", "mythras", "sharecode"),
        "confidence": "high", "notes": "",
    },
    "cl_crosshairoutline_b": {
        "name": "cl_crosshairoutline_b", "label_en": "Outline Blue",
        "label_zh": "描边蓝", "min": 0, "max": 255, "default": 0,
        "kind": "int", "options": None, "group": "outline", "status": "current",
        "unit": "0..255", "since": "2026-09-30",
        "source": ("valve_2026_09_30", "mythras", "sharecode"),
        "confidence": "high", "notes": "",
    },
    "cl_crosshairoutline_a": {
        "name": "cl_crosshairoutline_a", "label_en": "Outline Opacity",
        "label_zh": "描边不透明度", "min": 0, "max": 255, "default": 255,
        "kind": "int", "options": None, "group": "outline", "status": "current",
        "unit": "0..255 (255 = opaque)", "since": "2026-09-30",
        "source": ("valve_2026_09_30", "mythras", "sharecode"),
        "confidence": "high", "notes": "",
    },
    "cl_crosshair_recoil": {
        "name": "cl_crosshair_recoil", "label_en": "Follow Recoil",
        "label_zh": "跟随后坐力", "min": 0, "max": 1, "default": 1,
        "kind": "bool", "options": None, "group": "behaviour",
        "status": "current", "unit": "0/1",
        "source": ("mythras", "boostpirate", "neuralboost", "sharecode"),
        "confidence": "high",
        "notes": "CS2-only. Moves the reticle with the recoil pattern while "
                 "firing. Shipped on; a dedicated checkbox appeared in the "
                 "Crosshair/Scopes tab in 1.41.8.8 (early Oct 2026). Carried in "
                 "every share-code format as the followRecoil bit, but there is "
                 "no equivalent in the native overlay model.",
    },
    "cl_crosshair_screen_height": {
        "name": "cl_crosshair_screen_height", "label_en": "Reference Screen Height",
        "label_zh": "参照屏幕高度", "min": 240, "max": 65535, "default": 1080,
        "kind": "int", "options": None, "group": "misc", "status": "current",
        "unit": "px (vertical resolution)",
        "since": "2026-09-23",
        "source": ("valve_2026_09_23", "vora_screenheight", "sharecode",
                   "hub_generator"),
        "confidence": "low",
        "notes": "The screen height that cl_crosshair_length/_thickness/_gap "
                 "are pixel counts *for*. CS2 writes it whenever the crosshair "
                 "is edited and rescales from it on any other resolution. It is "
                 "autodetected in game, so 'default' here is a placeholder "
                 "(1080 is what third-party generators and the share-code "
                 "encoder assume); treat 0/absent as 'current display height'.",
    },
    "cl_crosshair_dynamic_spread_limit": {
        "name": "cl_crosshair_dynamic_spread_limit",
        "label_en": "Dynamic Spread Limit", "label_zh": "动态扩散上限",
        "min": 0, "max": 255, "default": 255,
        "kind": "int", "options": None, "group": "dynamic", "status": "current",
        "unit": "px beyond the 64 px baseline",
        "since": "2026-09-23",
        "source": ("valve_2026_09_23", "vora_spread", "sharecode"),
        "confidence": "medium",
        "notes": "New for the dynamic styles: how far past the baseline spread "
                 "the crosshair may open at full inaccuracy. Valve's 2026-09-23 "
                 "note says the baseline spread is 64 px and that the minimum "
                 "(post-hotfix) is 64 px, i.e. effective range 64..255 even "
                 "though the convar accepts 0..255. Default 255 is reported by "
                 "pawetta/vora; not confirmed against a convar dump.",
    },
    "cl_crosshair_dynamic_splitdist": {
        "name": "cl_crosshair_dynamic_splitdist",
        "label_en": "Split Distance", "label_zh": "分叉距离",
        "min": 0, "max": 127, "default": 7,
        "kind": "int", "options": None, "group": "dynamic", "status": "current",
        "unit": "px (stored in the share code as 7 bits)",
        "source": ("totalcsgo", "vora_spread", "sharecode_legacy"),
        "confidence": "medium",
        "notes": "Only used by the Classic Dynamic style (2): the distance at "
                 "which each bar splits in two. Default 7 is the CS:GO-era "
                 "default and still the value seen in current codecs; a "
                 "post-overhaul dump was not retrievable.",
    },
    "cl_crosshair_dynamic_splitalpha_innermod": {
        "name": "cl_crosshair_dynamic_splitalpha_innermod",
        "label_en": "Split Alpha (Inner)", "label_zh": "分叉透明度（内）",
        "min": 0.0, "max": 1.0, "default": 1.0,
        "kind": "float", "options": None, "group": "dynamic",
        "status": "current", "unit": "0..1 opacity multiplier",
        "source": ("totalcsgo", "vora_spread", "valve_2026_09_30", "sharecode"),
        "confidence": "medium",
        "notes": "Style 2 only. Steps were 0.05 in the share code until "
                 "2026-09-30 ('Changed the classic dynamic crosshair alpha "
                 "increments to 0.01'), now 0.01.",
    },
    "cl_crosshair_dynamic_splitalpha_outermod": {
        "name": "cl_crosshair_dynamic_splitalpha_outermod",
        "label_en": "Split Alpha (Outer)", "label_zh": "分叉透明度（外）",
        "min": 0.3, "max": 1.0, "default": 0.5,
        "kind": "float", "options": None, "group": "dynamic",
        "status": "current", "unit": "0.3..1 opacity multiplier",
        "source": ("totalcsgo", "vora_spread", "sharecode"),
        "confidence": "medium",
        "notes": "Style 2 only.",
    },
    "cl_crosshair_dynamic_maxdist_splitratio": {
        "name": "cl_crosshair_dynamic_maxdist_splitratio",
        "label_en": "Split Size Ratio", "label_zh": "分叉长度比例",
        "min": 0.0, "max": 1.0, "default": 0.35,
        "kind": "float", "options": None, "group": "dynamic",
        "status": "current", "unit": "0..1 ratio",
        "source": ("totalcsgo", "vora_spread", "sharecode"),
        "confidence": "medium",
        "notes": "Style 2 only. How the bar length is divided when split: "
                 "inner = length * (1 - ratio), outer = length * ratio "
                 "(vora.tools). CS:GO docs said the practical range is 0.1..1 "
                 "with default 0.35.",
    },
    "cl_crosshair_sniper_width": {
        "name": "cl_crosshair_sniper_width", "label_en": "Sniper Crosshair Thickness",
        "label_zh": "狙击镜准星粗细", "min": 1, "max": 6, "default": 1,
        "kind": "int", "options": None, "group": "scope", "status": "current",
        "unit": "px",
        "source": ("mythras", "neuralboost"),
        "confidence": "medium",
        "notes": "Thickness of the scope cross lines for AWP/SSG 08 (AUG and "
                 "SG 553 use the ironsight dot instead). Not part of the "
                 "crosshair share code, so it is not exported by codes.",
    },
    "cl_crosshair_friendly_warning": {
        "name": "cl_crosshair_friendly_warning", "label_en": "Friendly Warning",
        "label_zh": "队友警告", "min": 0, "max": 1, "default": 1,
        "kind": "bool", "options": None, "group": "behaviour",
        "status": "current", "unit": "0/1",
        "source": ("mythras", "boostpirate", "neuralboost"),
        "confidence": "medium",
        "notes": "Changes/annotates the crosshair when it is over a teammate. "
                 "Not part of the share code.",
    },
    "cl_ironsight_dot_scale": {
        "name": "cl_ironsight_dot_scale", "label_en": "Scope Dot Scale",
        "label_zh": "镜内红点大小", "min": 0.1, "max": 2.0, "default": 1.0,
        "kind": "float", "options": None, "group": "scope", "status": "current",
        "unit": "0.1..2 multiplier, 0.01 steps",
        "since": "2026-09-30",
        "source": ("valve_2026_09_30", "mythras", "sharecode"),
        "confidence": "high",
        "notes": "Scope dot size for AUG/SG 553 style ironsights. Added to the "
                 "share code on 2026-09-30 (stored as steps above 0.1, clamped "
                 "to 2 by the convar).",
    },
    "cl_ironsight_usecrosshaircolor": {
        "name": "cl_ironsight_usecrosshaircolor",
        "label_en": "Scope Dot Uses Crosshair Color",
        "label_zh": "镜内红点使用准星颜色", "min": 0, "max": 1, "default": 0,
        "kind": "bool", "options": None, "group": "scope", "status": "current",
        "unit": "0/1", "since": "2026-09-30",
        "source": ("valve_2026_09_30", "mythras", "sharecode"),
        "confidence": "high",
        "notes": "Stored in the cs2-v1 share code as one bit.",
    },
    "crosshair": {
        "name": "crosshair", "label_en": "Draw Crosshair", "label_zh": "显示准星",
        "min": 0, "max": 1, "default": 1,
        "kind": "bool", "options": None, "group": "misc", "status": "related",
        "unit": "0/1",
        "source": ("totalcsgo", "neuralboost"),
        "confidence": "low",
        "notes": "Not a cl_crosshair* cvar but the global on/off switch. "
                 "Listed by TotalCSGO and in the May 2025 dump; existence in "
                 "the post-overhaul build not re-verified. Do not export it "
                 "from the panel unless the user asks.",
    },

    # =====================================================================
    # LEGACY SYSTEM (CS:GO / CS2 before 2026-09-22)
    # =====================================================================
    "cl_crosshairsize": {
        "name": "cl_crosshairsize", "label_en": "Size (legacy)", "label_zh": "大小（旧）",
        "min": 0.0, "max": 100.0, "default": 5.0,
        "kind": "float", "options": None, "group": "legacy",
        "status": "removed", "unit": "1/480 of the screen height",
        "source": ("cswiki", "neuralboost", "migrator"),
        "confidence": "medium",
        "notes": "Replaced by cl_crosshair_length on 2026-09-23. CS:GO cvar "
                 "range 0..100; the game rendered size * screen_height / 480 "
                 "pixels (migrator). Factory defaults: 5 (CS:GO classic "
                 "preset, counterstrikewiki) / 3.9 (CS2 build 1.40.7.9, May "
                 "2025, neuralboost). Values are what legacy share codes carry "
                 "(stored as value * 10 in a byte, so max 25.5).",
    },
    "cl_crosshairthickness": {
        "name": "cl_crosshairthickness", "label_en": "Thickness (legacy)",
        "label_zh": "粗细（旧）", "min": 0.0, "max": 100.0, "default": 0.5,
        "kind": "float", "options": None, "group": "legacy",
        "status": "removed", "unit": "1/480 of the screen height",
        "source": ("cswiki", "neuralboost", "migrator"),
        "confidence": "medium",
        "notes": "Replaced by cl_crosshair_thickness (pixels). Rendered as "
                 "thickness * screen_height / 480 px. Defaults: 0.5 (CS:GO "
                 "classic) / 0.6 (CS2 May 2025). Note the underscore: the old "
                 "name is cl_crosshairthickness, the new one is "
                 "cl_crosshair_thickness.",
    },
    "cl_crosshairgap": {
        "name": "cl_crosshairgap", "label_en": "Gap (legacy)", "label_zh": "间隙（旧）",
        "min": -100.0, "max": 100.0, "default": 0.0,
        "kind": "float", "options": None, "group": "legacy",
        "status": "removed", "unit": "raw pixels, offset by +4",
        "source": ("cswiki", "neuralboost", "migrator", "mythras"),
        "confidence": "medium",
        "notes": "Replaced by cl_crosshair_gap. Rendered gap was 4 + value "
                 "raw pixels (migrator); the CS:GO advanced-settings slider ran "
                 "-5..5 while the convar accepted about -100..100. Defaults: 0 "
                 "(CS:GO classic) / -2.2 (CS2 May 2025). Removed from the "
                 "convar list entirely by the 2026-09-23 build.",
    },
    "cl_crosshairalpha": {
        "name": "cl_crosshairalpha", "label_en": "Alpha (legacy)", "label_zh": "透明度（旧）",
        "min": 0, "max": 255, "default": 200,
        "kind": "int", "options": None, "group": "legacy",
        "status": "removed", "unit": "0..255",
        "source": ("totalcsgo", "neuralboost", "mythras"),
        "confidence": "high",
        "notes": "Replaced by cl_crosshaircolor_a. Only applied when "
                 "cl_crosshairusealpha was 1. Still exists as a hidden convar "
                 "per Mythras (2026-10-28 build), but writing it does nothing.",
    },
    "cl_crosshairusealpha": {
        "name": "cl_crosshairusealpha", "label_en": "Use Alpha (legacy)",
        "label_zh": "启用透明度（旧）", "min": 0, "max": 1, "default": 1,
        "kind": "bool", "options": None, "group": "legacy",
        "status": "removed", "unit": "0/1",
        "source": ("neuralboost", "mythras", "cswiki"),
        "confidence": "high",
        "notes": "Deleted in the 2026-09-22 overhaul; alpha always applies now.",
    },
    "cl_crosshaircolor": {
        "name": "cl_crosshaircolor", "label_en": "Color Preset (legacy)",
        "label_zh": "颜色预设（旧）", "min": 0, "max": 5, "default": 5,
        "kind": "enum", "options": [
            {"value": i, "label_en": COLOR_INDEX_LABELS[i][0],
             "label_zh": COLOR_INDEX_LABELS[i][1]} for i in range(6)
        ],
        "group": "legacy", "status": "removed", "unit": "index",
        "source": ("slashplay_color", "cswiki", "neuralboost", "mythras"),
        "confidence": "high",
        "notes": "Removed on 2026-09-22: only cl_crosshaircolor_r/_g/_b "
                 "remain. 0 red, 1 green, 2 yellow, 3 blue, 4 light-blue/cyan, "
                 "5 custom (uses r/g/b). CS2 May 2025 default was 5 (custom "
                 "0/255/0); CS:GO classic preset also used 5 but with "
                 "50/250/50.",
    },
    "cl_crosshair_outlinethickness": {
        "name": "cl_crosshair_outlinethickness", "label_en": "Outline Thickness (legacy)",
        "label_zh": "描边粗细（旧）", "min": 0.0, "max": 3.0, "default": 1.0,
        "kind": "float", "options": None, "group": "legacy",
        "status": "removed", "unit": "px-ish, 0.1..3",
        "source": ("totalcsgo", "neuralboost", "mythras", "cswiki"),
        "confidence": "high",
        "notes": "Deleted 2026-09-22; the outline is fixed at 1 px now. In "
                 "CS:GO it only worked for cl_crosshairstyle 2/3/4 "
                 "(counterstrikewiki).",
    },
    "cl_crosshairgap_useweaponvalue": {
        "name": "cl_crosshairgap_useweaponvalue",
        "label_en": "Per-Weapon Gap (legacy)", "label_zh": "按武器间隙（旧）",
        "min": 0, "max": 1, "default": 1,
        "kind": "bool", "options": None, "group": "legacy",
        "status": "removed", "unit": "0/1",
        "source": ("neuralboost", "mythras", "totalcsgo", "sharecode_legacy"),
        "confidence": "high",
        "notes": "CS2 shipped it on (gap changed with the equipped weapon). "
                 "Removed 2026-09-22 with no replacement; CS:GO share codes "
                 "still carry a 'deployedWeaponGapEnabled' bit for it.",
    },
    "cl_fixedcrosshairgap": {
        "name": "cl_fixedcrosshairgap", "label_en": "Fixed Gap (legacy)",
        "label_zh": "固定间隙（旧）", "min": -100.0, "max": 100.0, "default": 0.0,
        "kind": "float", "options": None, "group": "legacy",
        "status": "removed", "unit": "same units as cl_crosshairgap",
        "source": ("cswiki", "sharecode_legacy"),
        "confidence": "medium",
        "notes": "Only applied to cl_crosshairstyle 1 (default static), a "
                 "style that CS2 already dropped before the 2026 overhaul; "
                 "legacy share codes still store it.",
    },
}


#: Current-system defaults, keyed exactly like :data:`CVARS`.
DEFAULT_CVARS = {
    "cl_crosshairstyle": 7,
    "cl_crosshair_length": 8,
    "cl_crosshair_thickness": 2,
    "cl_crosshair_gap": 4,
    "cl_crosshairdot": 0,
    "cl_crosshair_t": 0,
    "cl_crosshair_drawoutline": 1,
    "cl_crosshaircolor_r": 0,
    "cl_crosshaircolor_g": 255,
    "cl_crosshaircolor_b": 0,
    "cl_crosshaircolor_a": 255,
    "cl_crosshairoutline_r": 0,
    "cl_crosshairoutline_g": 0,
    "cl_crosshairoutline_b": 0,
    "cl_crosshairoutline_a": 255,
    "cl_crosshair_recoil": 1,
    "cl_crosshair_screen_height": 1080,
    "cl_crosshair_dynamic_spread_limit": 255,
    "cl_crosshair_dynamic_splitdist": 7,
    "cl_crosshair_dynamic_splitalpha_innermod": 1.0,
    "cl_crosshair_dynamic_splitalpha_outermod": 0.5,
    "cl_crosshair_dynamic_maxdist_splitratio": 0.35,
    "cl_crosshair_sniper_width": 1,
    "cl_crosshair_friendly_warning": 1,
    "cl_ironsight_dot_scale": 1.0,
    "cl_ironsight_usecrosshaircolor": 0,
}

#: CS2's defaults right before the 2026-09-22 overhaul (build 1.40.7.9,
#: May 2025 convar dump as reported by neuralboost).  Useful when importing
#: old configs / legacy share codes.
LEGACY_DEFAULT_CVARS = {
    "cl_crosshairstyle": 2,
    "cl_crosshairsize": 3.9,
    "cl_crosshairthickness": 0.6,
    "cl_crosshairgap": -2.2,
    "cl_crosshairdot": 0,
    "cl_crosshair_t": 0,
    "cl_crosshairalpha": 200,
    "cl_crosshairusealpha": 1,
    "cl_crosshaircolor": 5,
    "cl_crosshaircolor_r": 0,
    "cl_crosshaircolor_g": 255,
    "cl_crosshaircolor_b": 0,
    "cl_crosshair_drawoutline": 1,
    "cl_crosshair_outlinethickness": 1.0,
    "cl_crosshairgap_useweaponvalue": 1,
    "cl_crosshair_dynamic_splitdist": 7,
    "cl_crosshair_dynamic_splitalpha_innermod": 1.0,
    "cl_crosshair_dynamic_splitalpha_outermod": 0.5,
    "cl_crosshair_dynamic_maxdist_splitratio": 0.35,
    "cl_crosshair_recoil": 1,
    "cl_crosshair_sniper_width": 1,
    "cl_crosshair_friendly_warning": 1,
}

#: CS:GO's own factory / menu "Classic" preset (counterstrikewiki, citing
#: Liquipedia).  Differs from the CS2 defaults above in the custom colour.
CSGO_CLASSIC_CVARS = {
    "cl_crosshairstyle": 2,
    "cl_crosshairsize": 5.0,
    "cl_crosshairthickness": 0.5,
    "cl_crosshairgap": 0.0,
    "cl_crosshairdot": 0,
    "cl_crosshairalpha": 200,
    "cl_crosshairusealpha": 1,
    "cl_crosshaircolor": 5,
    "cl_crosshaircolor_r": 50,
    "cl_crosshaircolor_g": 250,
    "cl_crosshaircolor_b": 50,
    "cl_fixedcrosshairgap": 0.0,
    "cl_crosshair_drawoutline": 1,
    "cl_crosshair_outlinethickness": 1.0,
}


# ---------------------------------------------------------------------------
# Presets
# ---------------------------------------------------------------------------
#
# Each preset stores the *current* (pixel) cvar set unless "format" says
# otherwise, because that is what a CS2 panel edits and exports today.
# Missing keys mean "leave at the user's current value / the CS2 default".
# "checked" is the date the underlying source record was last verified.

STYLE_PRESETS = [
    {
        "id": "cs2_default_dynamic_quad",
        "name_en": "CS2 Default (Dynamic Quad)",
        "name_zh": "CS2 默认（动态四方）",
        "format": "current",
        "cvars": {
            "cl_crosshairstyle": 7,
            "cl_crosshair_length": 8,
            "cl_crosshair_thickness": 2,
            "cl_crosshair_gap": 4,
            "cl_crosshaircolor_r": 0,
            "cl_crosshaircolor_g": 255,
            "cl_crosshaircolor_b": 0,
            "cl_crosshaircolor_a": 255,
            "cl_crosshair_drawoutline": 1,
            "cl_crosshairdot": 0,
            "cl_crosshair_t": 0,
            "cl_crosshair_recoil": 1,
        },
        "source": ("valve_2026_09_22", "boostpirate", "mythras"),
        "checked": "2026-11-02",
        "confidence": "medium",
        "notes": "Valve names Dynamic Quad as the new default but publishes no "
                 "numbers; these are the convar-list defaults reported by two "
                 "independent guides. screen_height left out on purpose "
                 "(autodetected per display).",
    },
    {
        "id": "valve_pixel_example",
        "name_en": "Valve Pixel Example (thin cross)",
        "name_zh": "Valve 像素示例（细十字）",
        "format": "current",
        "cvars": {
            "cl_crosshairstyle": 4,
            "cl_crosshair_length": 8,
            "cl_crosshair_thickness": 1,
            "cl_crosshair_gap": 4,
            "cl_crosshaircolor_r": 0,
            "cl_crosshaircolor_g": 255,
            "cl_crosshaircolor_b": 0,
            "cl_crosshair_drawoutline": 1,
        },
        "source": ("valve_2026_09_23",),
        "checked": "2026-09-23",
        "confidence": "high",
        "notes": "Valve's own example: 'thickness = 1, length = 8, gap = 4' "
                 "draws a 1 px line, 8 px bars, 4 px gap. Style 4 was chosen by "
                 "us, not by Valve.",
    },
    {
        "id": "niko",
        "name_en": "NiKo (Falcons)",
        "name_zh": "NiKo（Falcons）",
        "format": "current",
        "cvars": {
            "cl_crosshairstyle": 4,
            "cl_crosshair_length": 2,
            "cl_crosshair_thickness": 2,
            "cl_crosshair_gap": 2,
            "cl_crosshaircolor_r": 0,
            "cl_crosshaircolor_g": 255,
            "cl_crosshaircolor_b": 145,
            "cl_crosshaircolor_a": 255,
            "cl_crosshair_drawoutline": 0,
            "cl_crosshairdot": 0,
            "cl_crosshair_t": 0,
            "cl_crosshair_screen_height": 960,
        },
        "share_code": "CSjjQVLnqmjh7O3G3VADW9tw3o3DTNavZfDsNDd7byXdxJ",
        "source": ("niko", "hub_sources"),
        "checked": "2026-10-18",
        "confidence": "medium",
        "notes": "Static green compact crosshair (#00FF91), 2/2/2 px, no "
                 "outline, no dot, authored at 960p. Third-party record "
                 "decoded from the player's share code; not confirmed by the "
                 "player.",
    },
    {
        "id": "s1mple",
        "name_en": "s1mple (BC.Game)",
        "name_zh": "s1mple（BC.Game）",
        "format": "current",
        "cvars": {
            "cl_crosshairstyle": 4,
            "cl_crosshair_length": 2,
            "cl_crosshair_thickness": 2,
            "cl_crosshair_gap": 1,
            "cl_crosshaircolor_r": 0,
            "cl_crosshaircolor_g": 255,
            "cl_crosshaircolor_b": 255,
            "cl_crosshaircolor_a": 255,
            "cl_crosshair_drawoutline": 0,
            "cl_crosshairdot": 0,
            "cl_crosshair_t": 0,
            "cl_crosshair_screen_height": 960,
        },
        "share_code": "CSb7uHXB989YebCcoiuafDiUKZntFPoXCVySN5sMcwOAYF",
        "source": ("s1mple", "hub_sources"),
        "checked": "2026-10-22",
        "confidence": "medium",
        "notes": "Static cyan compact crosshair (#00FFFF), 2/2/1 px, no "
                 "outline, no dot, 960p.",
    },
    {
        "id": "zywoo",
        "name_en": "ZywOo (Vitality)",
        "name_zh": "ZywOo（Vitality）",
        "format": "current",
        "cvars": {
            "cl_crosshairstyle": 4,
            "cl_crosshair_length": 2,
            "cl_crosshair_thickness": 2,
            "cl_crosshair_gap": 2,
            "cl_crosshaircolor_r": 0,
            "cl_crosshaircolor_g": 233,
            "cl_crosshaircolor_b": 255,
            "cl_crosshaircolor_a": 255,
            "cl_crosshair_drawoutline": 0,
            "cl_crosshairdot": 0,
            "cl_crosshair_t": 0,
            "cl_crosshair_screen_height": 768,
        },
        "share_code": "CS6bn6bJeOmmd35ur7m83TdDtmCPucSTUjz3hSNuwJMiyE",
        "source": ("zywoo", "hub_sources"),
        "checked": "2026-10-28",
        "confidence": "medium",
        "notes": "Static cyan compact crosshair (#00E9FF), 2/2/2 px, no "
                 "outline, no dot, 768p.",
    },
    {
        "id": "ropz",
        "name_en": "ropz (Vitality)",
        "name_zh": "ropz（Vitality）",
        "format": "current",
        "cvars": {
            "cl_crosshairstyle": 4,
            "cl_crosshair_length": 4,
            "cl_crosshair_thickness": 1,
            "cl_crosshair_gap": 2,
            "cl_crosshaircolor_r": 0,
            "cl_crosshaircolor_g": 255,
            "cl_crosshaircolor_b": 0,
            "cl_crosshaircolor_a": 255,
            "cl_crosshair_drawoutline": 0,
            "cl_crosshairdot": 0,
            "cl_crosshair_t": 0,
            "cl_crosshair_screen_height": 1080,
        },
        "share_code": "CSUxjvBKxbaTKG5sfdufqzDvzeAiaTuveQmT6XFOvWmvAc",
        "source": ("ropz", "hub_sources"),
        "checked": "2026-10-28",
        "confidence": "medium",
        "notes": "Static green compact crosshair (#00FF00), length 4, "
                 "thickness 1, gap 2 px, no outline, no dot, 1080p.",
    },
    {
        "id": "device",
        "name_en": "device (100 Thieves)",
        "name_zh": "device（100 Thieves）",
        "format": "current",
        "cvars": {
            "cl_crosshairstyle": 4,
            "cl_crosshair_length": 2,
            "cl_crosshair_thickness": 2,
            "cl_crosshair_gap": 1,
            "cl_crosshaircolor_r": 255,
            "cl_crosshaircolor_g": 255,
            "cl_crosshaircolor_b": 255,
            "cl_crosshaircolor_a": 255,
            "cl_crosshair_drawoutline": 0,
            "cl_crosshairdot": 0,
            "cl_crosshair_t": 0,
            "cl_crosshair_screen_height": 960,
            "cl_crosshair_dynamic_splitdist": 6,
            "cl_crosshair_dynamic_maxdist_splitratio": 0.3,
            "cl_crosshair_dynamic_splitalpha_innermod": 1.0,
            "cl_crosshair_dynamic_splitalpha_outermod": 0.45,
        },
        "share_code": "CS9vCCotr3ktMTbVmeRyauDuWcWbbnbBQtwFSUiboJMTsc",
        "source": ("device", "hub_sources"),
        "checked": "2026-10-17",
        "confidence": "medium",
        "notes": "Static white compact crosshair (#FFFFFF), 2/2/1 px, no "
                 "outline, no dot, 960p. The four cl_crosshair_dynamic_* "
                 "values come from the record's generator link and are inert "
                 "for a static style.",
    },
    {
        "id": "donk",
        "name_en": "donk (Spirit)",
        "name_zh": "donk（Spirit）",
        "format": "current",
        "cvars": {
            "cl_crosshairstyle": 4,
            "cl_crosshair_length": 2,
            "cl_crosshair_thickness": 2,
            "cl_crosshair_gap": 1,
            "cl_crosshaircolor_r": 37,
            "cl_crosshaircolor_g": 255,
            "cl_crosshaircolor_b": 0,
            "cl_crosshaircolor_a": 255,
            "cl_crosshair_drawoutline": 0,
            "cl_crosshairdot": 0,
            "cl_crosshair_t": 0,
            "cl_crosshair_screen_height": 960,
        },
        "share_code": "CSmruJvT2oNMbuQTnT7AxpUbmoAippt23rntOEkDXkT7wL",
        "source": ("donk", "hub_sources"),
        "checked": "2026-10-28",
        "confidence": "medium",
        "notes": "Static green compact crosshair (#25FF00), 2/2/1 px, no "
                 "outline, no dot, 960p.",
    },
    {
        "id": "monesy",
        "name_en": "m0NESY (Falcons)",
        "name_zh": "m0NESY（Falcons）",
        "format": "current",
        "cvars": {
            "cl_crosshairstyle": 4,
            "cl_crosshair_length": 4,
            "cl_crosshair_thickness": 2,
            "cl_crosshair_gap": 0,
            "cl_crosshaircolor_r": 0,
            "cl_crosshaircolor_g": 255,
            "cl_crosshaircolor_b": 246,
            "cl_crosshaircolor_a": 255,
            "cl_crosshair_drawoutline": 0,
            "cl_crosshairdot": 1,
            "cl_crosshair_t": 0,
            "cl_crosshair_screen_height": 960,
        },
        "share_code": "CS9U6sKn87U9SVzObspu2WV7OXVxUa2ATQ4MLLyZ9WnO6O",
        "source": ("monesy", "hub_sources"),
        "checked": "2026-10-25",
        "confidence": "low",
        "notes": "Cyan classic crosshair with a centre dot (#00FFF6), 4/2/0 "
                 "px, 960p. The record labels the shape 'Classic, static' but "
                 "its generator link encodes style=8 (Static Square); the "
                 "human-readable record is treated as authoritative here, so "
                 "cl_crosshairstyle is 4 and the style is the least certain "
                 "field of this preset.",
    },
    {
        "id": "csgo_classic_default",
        "name_en": "CS:GO Classic (legacy preset)",
        "name_zh": "CS:GO 经典（旧版预设）",
        "format": "legacy",
        "cvars": dict(CSGO_CLASSIC_CVARS),
        "source": ("cswiki",),
        "checked": "2026-10-09",
        "confidence": "medium",
        "notes": "The CS:GO 'Classic' preset as listed by counterstrikewiki "
                 "(Liquipedia-derived): style 2, size 5, thickness 0.5, gap 0, "
                 "alpha 200 with usealpha, custom 50/250/50 colour. Useful for "
                 "legacy code import tests and for the app's older presets.",
    },
    {
        "id": "cs2_2025_default",
        "name_en": "CS2 2025 Default (pre-Rush-Hour)",
        "name_zh": "CS2 2025 默认（大改版前）",
        "format": "legacy",
        "cvars": dict(LEGACY_DEFAULT_CVARS),
        "source": ("neuralboost",),
        "checked": "2026-11-01",
        "confidence": "medium",
        "notes": "Build 1.40.7.9 (May 2025) convar-list defaults: style 2, "
                 "size 3.9, gap -2.2, thickness 0.6, alpha 200, outline on, "
                 "custom 0/255/0, follow-recoil and per-weapon gap on.",
    },
]


# ---------------------------------------------------------------------------
# Native model (overlay) - mirrors crosshair_gpu/compat.py
# ---------------------------------------------------------------------------

#: The 18 C#-compatible JSON keys, in declaration order (compat.FIELDS).
NATIVE_FIELDS = (
    "enabled", "style", "color", "thickness", "length", "gap",
    "outline", "outline_color", "outline_thickness", "transparency",
    "center_dot", "center_dot_style", "center_dot_size",
    "center_dot_color", "center_dot_outline", "center_dot_outline_color",
    "center_dot_outline_thickness", "center_dot_transparency",
)

#: Defaults exactly as crosshair_gpu/compat.py declares them.
NATIVE_DEFAULTS = {
    "enabled": True,
    "style": "cross",
    "color": "#00FF00",
    "thickness": 2,
    "length": 20,
    "gap": 0,
    "outline": False,
    "outline_color": "#000000",
    "outline_thickness": 1,
    "transparency": 255,
    "center_dot": False,
    "center_dot_style": "circle",
    "center_dot_size": 4,
    "center_dot_color": "#FF0000",
    "center_dot_outline": False,
    "center_dot_outline_color": "#000000",
    "center_dot_outline_thickness": 1,
    "center_dot_transparency": 255,
}

#: Slider ranges from crosshair_gpu/compat.py::RANGES (device pixels).
NATIVE_RANGES = {
    "thickness": (1, 20),
    "length": (1, 300),
    "gap": (0, 120),
    "outline_thickness": (0, 12),
    "transparency": (0, 255),
    "center_dot_size": (1, 60),
    "center_dot_outline_thickness": (0, 12),
    "center_dot_transparency": (0, 255),
}

#: Allowed native enums (compat.STYLES / compat.DOT_STYLES).
NATIVE_STYLES = ("cross", "cross_outline", "square", "circle")
NATIVE_DOT_STYLES = ("circle", "cross", "square")

#: Native units: the SDF renderer (crosshair_gpu/crosshair_gl.py) treats
#: ``gap`` as the centre->bar-start distance, ``length`` as the bar length and
#: ``thickness`` as the full bar width, all in device pixels at scale 1.0.
NATIVE_UNIT_NOTE = (
    "length/thickness/gap are device pixels, 1:1 with the framebuffer; "
    "gap is measured from the centre to the start of each arm (same convention "
    "as CS2's cl_crosshair_gap if Valve's gap is centre->bar-start)."
)


# ---------------------------------------------------------------------------
# Documented, NOT implemented: cvar set -> native crosshair
# ---------------------------------------------------------------------------

CVAR_TO_NATIVE_SPEC = {
    # cvar / derived value -> native field, with the rule applied.
    "detect_era": (
        "Legacy if any of cl_crosshairsize / cl_crosshairthickness / "
        "cl_crosshairgap / cl_crosshairalpha / cl_crosshaircolor / "
        "cl_crosshairusealpha is present; current otherwise. Mixed sets: treat "
        "legacy-only names as legacy values and still apply any current names "
        "that are present afterwards (they win)."
    ),
    "scale": (
        "scale = target_height / reference_height, where reference_height = "
        "cl_crosshair_screen_height (current) or 480 (legacy base) and "
        "target_height = the height the overlay is drawing at (default: the "
        "current primary display height, and equal to reference_height when "
        "unknown -> scale 1.0). CS2 auto-rescales its pixel values on "
        "resolution changes, so the overlay must do the same to match."
    ),
    "length": (
        "current: length_px = cl_crosshair_length * scale ; legacy: "
        "length_px = cl_crosshairsize * target_height / 480. "
        "native.length = clamp(round(length_px), 1, 300)."
    ),
    "thickness": (
        "current: thickness_px = cl_crosshair_thickness * scale ; legacy: "
        "thickness_px = cl_crosshairthickness * target_height / 480. "
        "native.thickness = clamp(round(thickness_px), 1, 20) "
        "(CS2 0 becomes native 1: an invisible 0 px bar is not useful)."
    ),
    "gap": (
        "current: gap_px = cl_crosshair_gap * scale (negative values clamp to "
        "0 -- the native model has no negative gap) ; legacy: gap_px = 4 + "
        "cl_crosshairgap (raw pixels, no 480-scaling). "
        "native.gap = clamp(round(gap_px), 0, 120)."
    ),
    "style": (
        "Map onto the native shape enum (no dynamic behaviour exists in the "
        "overlay): current 4 -> 'cross', 8 -> 'square', 3 -> 'circle', "
        "9 -> 'square' (closest; quadrants not supported), 6 -> 'cross' with "
        "center_dot = True and length forced to 1, 0/2/5/7 -> 'cross' "
        "(7 Dynamic Quad loses its four-element look). legacy 2/3/4/5 -> "
        "'cross' (all classic variants), 0/1 -> 'cross'. 'cross_outline' is "
        "never produced: outline is a separate native flag."
    ),
    "color": (
        "current: native.color = '#RRGGBB' from cl_crosshaircolor_r/_g/_b ; "
        "legacy: same when cl_crosshaircolor == 5, else COLOR_INDEX[index]."
    ),
    "transparency": (
        "current: native.transparency = cl_crosshaircolor_a ; legacy: "
        "cl_crosshairalpha when cl_crosshairusealpha else 255. Both are "
        "'255 = opaque', so no inversion is needed."
    ),
    "outline": (
        "mode = cl_crosshair_drawoutline (current 0/1/2, legacy 0/1). "
        "native.outline = mode >= 1 ; native.outline_color = '#RRGGBB' from "
        "cl_crosshairoutline_r/_g/_b (current only, else '#000000') ; "
        "native.outline_thickness = 1 (CS2 outline is fixed 1 px). Half "
        "outline (mode 2) cannot be represented: best effort is a full "
        "outline, so surface a warning in the UI."
    ),
    "center_dot": (
        "native.center_dot = bool(cl_crosshairdot) or style == 6 ; "
        "native.center_dot_color = crosshair colour (CS2 has no separate dot "
        "colour) ; native.center_dot_transparency = transparency ; "
        "native.center_dot_size = clamp(max(1, round(thickness_px)), 1, 60) "
        "(CS2 exposes no dot size) ; native.center_dot_style = 'square' "
        "(CS2's dot is a pixel block; uncertain, 'circle' is the native "
        "default if the renderer looks wrong) ; dot outline mirrors the "
        "crosshair outline: center_dot_outline = native.outline, "
        "center_dot_outline_color = outline colour, "
        "center_dot_outline_thickness = 1 when outlined else 0."
    ),
    "t_style": (
        "native.t_style (compat.EXTENDED_FIELDS) = bool(cl_crosshair_t)."
    ),
    "enabled": "native.enabled = True (importing a crosshair implies showing it).",
    "ignored": (
        "cl_crosshair_recoil, cl_crosshair_friendly_warning, "
        "cl_crosshair_sniper_width, cl_ironsight_*, all "
        "cl_crosshair_dynamic_* (style 2 only), and cl_crosshair_screen_height "
        "itself have no native field. Keep them in the CS2 section "
        "(config 'cs2' cvars dict) and mention them in the UI instead of "
        "silently dropping them."
    ),
    "inverse": (
        "native -> current cvars: length/thickness/gap are written unscaled "
        "together with cl_crosshair_screen_height = target_height (so the "
        "pair stays consistent); style 'cross' -> 4, 'circle' -> 3, "
        "'square' -> 8 ; outline -> 1 (0 when off; 2 only if the UI exposes "
        "half) ; color/alpha and outline colour map 1:1 ; center_dot -> "
        "cl_crosshairdot ; t_style -> cl_crosshair_t ; everything else stays "
        "at the panel's current value."
    ),
}


def cvar_set_to_native(cvars, target_height=None, report=None):
    """SPEC ONLY -- intentionally not implemented.

    Map a CS2 cvar set (current or legacy era) onto the app's native
    crosshair dict.

    Parameters
    ----------
    cvars : dict
        ``{cvar_name: value}`` as read from the CS2 panel, an autoexec.cfg or
        a decoded share code.  Values may be ``int``, ``float``, ``bool`` or
        numeric ``str`` (the panel keeps console strings).  Keys outside
        :data:`CVARS` are ignored (and should be reported).
    target_height : int, optional
        Height in pixels the overlay draws at. ``None`` means "use
        ``cl_crosshair_screen_height`` if present, else 1080".
    report : list, optional
        If a list is passed it is extended with human-readable notes about
        every approximation made (half outline, dynamic style, negative gap,
        ignored cvars, low-confidence fields).

    Returns
    -------
    dict
        Exactly the 18 keys of :data:`NATIVE_FIELDS` (plus ``t_style`` when it
        is not the default), ready for ``crosshair_gpu.compat.NativeCrosshair``.

    Implementation contract
    -----------------------
    Follow :data:`CVAR_TO_NATIVE_SPEC` step by step; clamp with
    :data:`NATIVE_RANGES`; never raise on unknown input -- collect a note in
    *report* and continue.  This function exists as a documented stub on
    purpose (research deliverable); ``crosshair_gpu/cs2.py`` implements it.
    """
    raise NotImplementedError(
        "documented specification only -- see CVAR_TO_NATIVE_SPEC and "
        "docs/cs2_crosshair_research.md; the implementation belongs to "
        "crosshair_gpu/cs2.py"
    )


# ---------------------------------------------------------------------------
# Convenience accessors (pure, import-safe)
# ---------------------------------------------------------------------------

def current_cvars():
    """Return ``[(name, spec), ...]`` for the post-2026-09-22 cvar set."""
    return [(n, s) for n, s in CVARS.items() if s["status"] == "current"]


def legacy_cvars():
    """Return ``[(name, spec), ...]`` for the pre-2026-09-22 cvar set."""
    return [(n, s) for n, s in CVARS.items()
            if s["status"] in ("legacy", "removed")]


def cvar_names():
    """All cvar names known to this module, in dict order."""
    return tuple(CVARS)


def preset_by_id(preset_id):
    """Return the preset with *preset_id* or ``None``."""
    for preset in STYLE_PRESETS:
        if preset["id"] == preset_id:
            return preset
    return None


# ---------------------------------------------------------------------------
# Self-check (only when run as a script; never on import)
# ---------------------------------------------------------------------------

def _self_check():
    problems = []

    required = ("name", "label_en", "label_zh", "min", "max", "default",
                "kind", "options", "group")
    kinds = ("int", "float", "bool", "color", "enum")
    for name, spec in CVARS.items():
        for key in required:
            if key not in spec:
                problems.append("%s: missing %r" % (name, key))
        if spec.get("name") != name:
            problems.append("%s: name mismatch" % name)
        if spec.get("kind") not in kinds:
            problems.append("%s: bad kind %r" % (name, spec.get("kind")))
        if spec.get("group") not in GROUPS:
            problems.append("%s: bad group %r" % (name, spec.get("group")))
        if spec.get("kind") == "enum" and not spec.get("options"):
            problems.append("%s: enum without options" % name)
        lo, hi = spec["min"], spec["max"]
        if spec["default"] is not None and not (lo <= spec["default"] <= hi):
            problems.append("%s: default %r outside %r..%r"
                            % (name, spec["default"], lo, hi))
        if spec["status"] == "current" and name not in DEFAULT_CVARS:
            problems.append("%s: current cvar missing from DEFAULT_CVARS" % name)

    for preset in STYLE_PRESETS:
        for key, value in preset["cvars"].items():
            if key not in CVARS:
                problems.append("preset %s: unknown cvar %r"
                                % (preset["id"], key))
                continue
            spec = CVARS[key]
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if not (spec["min"] <= value <= spec["max"]):
                    problems.append("preset %s: %s=%r outside %r..%r"
                                    % (preset["id"], key, value,
                                       spec["min"], spec["max"]))
        if not preset.get("source"):
            problems.append("preset %s: no source" % preset["id"])
        if preset.get("format") not in ("current", "legacy"):
            problems.append("preset %s: bad format" % preset["id"])

    for key in DEFAULT_CVARS:
        if key not in CVARS:
            problems.append("DEFAULT_CVARS: unknown %r" % key)
    for key in LEGACY_DEFAULT_CVARS:
        if key not in CVARS:
            problems.append("LEGACY_DEFAULT_CVARS: unknown %r" % key)

    if sorted(NATIVE_DEFAULTS) != sorted(NATIVE_FIELDS):
        problems.append("NATIVE_DEFAULTS / NATIVE_FIELDS disagree")
    if set(COLOR_INDEX) != set(range(6)):
        problems.append("COLOR_INDEX must cover 0..5")

    return problems


if __name__ == "__main__":  # pragma: no cover - manual diagnostics
    import sys as _sys
    issues = _self_check()
    if issues:
        print("SPEC PROBLEMS (%d):" % len(issues))
        for issue in issues:
            print(" -", issue)
        _sys.exit(1)
    print("OK: %d cvars (%d current, %d legacy/removed), %d presets, %d sources"
          % (len(CVARS), len(current_cvars()), len(legacy_cvars()),
             len(STYLE_PRESETS), len(SOURCES)))
