# CS2 crosshair system — research reference

**Status:** research deliverable, written 2026-11-26.
**Scope:** every console variable that shapes the CS2 crosshair (current build and
the pre-2026-09-22 build), how CS2 draws it, the colour palette, style enums,
T-style / dot / dynamic split / outline behaviour, the 2024→2026 update history,
the crosshair share-code formats, substantiated presets, and the mapping onto this
project's 18-field native crosshair model.
**Companion data module:** [`research/cs2_crosshair_spec.py`](../research/cs2_crosshair_spec.py)
(`CVARS`, `COLOR_INDEX`, `STYLE_PRESETS`, `DEFAULT_CVARS`, `cvar_set_to_native` spec).
**Machine:** Windows, `D:\my programs\KL外置准星_GPU_py`, Python 3.14.6 in `.venv`
(module targets 3.9+).

---

## 0. Read this first — the headline finding

The task brief assumed the "latest CS2 crosshair settings" are the CS:GO-style
numeric cvars (`cl_crosshairsize`, `cl_crosshairgap`, `cl_crosshairthickness`,
`cl_crosshairalpha`, `cl_crosshaircolor`). **That is no longer what a live CS2
client uses.**

On **2026-09-22** Valve shipped the *Rush Hour* update, which rebuilt crosshairs
"to be resolution independent", added a **Crosshair/Scopes** settings tab and new
styles, and changed the default crosshair to **Dynamic Quad**
([Valve notes, 2026-09-22](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-22)).
Follow-up builds on **2026-09-23**, **2026-09-30** and **2026-10-02** converted
length/thickness/gap to **pixels**, added half outlines, an outline colour, two
more styles, negative gaps for one style, and a **new share-code format**
([23 Sep](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-23),
[30 Sep](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-30),
[2 Oct](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-10-02)).

So there are **two cvar sets**, and the CS2 panel must know which one it is editing:

| Era | Anchor cvars | Units | Status today |
|---|---|---|---|
| **Legacy** (CS:GO, and CS2 until 2026-09-22) | `cl_crosshairsize`, `cl_crosshairthickness`, `cl_crosshairgap`, `cl_crosshairalpha`, `cl_crosshairusealpha`, `cl_crosshaircolor` | arbitrary, converted to px by screen height | deleted or hidden; still needed to read old configs and old share codes |
| **Current** (CS2 ≥ 2026-09-22/23) | `cl_crosshairstyle`, `cl_crosshair_length`, `cl_crosshair_thickness`, `cl_crosshair_gap`, `cl_crosshaircolor_r/g/b/a`, `cl_crosshairoutline_r/g/b/a` | **pixels at `cl_crosshair_screen_height`** | live |

`cl_crosshaircolor` (the 0–5 preset index) was **removed**; colour is now always
`cl_crosshaircolor_r/_g/_b`. Guides that still hand out
`cl_crosshairsize 2; cl_crosshairgap -2` are describing the old system and those
numbers no longer mean the same thing
([Mythras, updated 2026-10-26](https://gamertagmythras.com/blog/counter-strike-2/cs2-crosshair-settings-guide)).
`crosshair_gpu/cs2.py` therefore needs **both** import paths plus an era
detector; the overlay's native model is static and legacy-shaped, so it can
preview either era only approximately (§10).

**What about "2024–2025 updates" the brief asked for?** I found **no documented
crosshair changes in 2024 or 2025**. The strongest evidence is a May 2025 dump of
CS2's own convar list (build 1.40.7.9) quoted by NeuralBoost: it still lists
`cl_crosshairstyle` default 2, `cl_crosshairsize` 3.9, `cl_crosshairgap` -2.2,
`cl_crosshairthickness` 0.6, `cl_crosshairalpha` 200 — i.e. the legacy system was
untouched until September 2026
([NeuralBoost, updated 2026-11-01](https://neuralboost.gg/blog/cs2-crosshair-settings-every-command-and-the-pro-codes)).
Absence of patch notes is weak evidence, so treat "2024–2025 = no crosshair
changes" as *unverified absence*, not proof.

### Confidence legend

* ✅ **high** — Valve patch notes or the open-source byte-layout spec state it, or
  two independent references agree.
* ⚠️ **medium** — one solid secondary reference, or several agree but no primary
  convar dump could be read from this machine.
* ❓ **low / unknown** — single community claim, inference, or engine-autodetected.

**Research limitation.** `raw.githubusercontent.com`, `github.com`, `npmjs.com`,
`liquipedia.net`, `steamcommunity.com`, `store.steampowered.com` and
`counter-strike.net` (JS shell / Anubis / Cloudflare) were unreachable from this
session, so the CS2 convar dump `DumpSource2/convars.txt` itself could not be
read. Values marked ⚠️ are the ones that would be settled by that dump. Valve's
patch notes are quoted through SteamAnalyst's archived copies, which link each
entry to Valve's original announcement.

---

## 1. Current cvar reference (CS2 ≥ 2026-09-22/23)

Groups: `style`, `shape`, `color`, `outline`, `dot`, `behaviour`, `dynamic`,
`scope`, `misc`. `default` values are the convar defaults as reported by two
independent guides that rechecked Valve's variable list (2026-11-02 and
2026-10-26/28 respectively) — see the per-row notes.

### 1.1 Shape and style

| cvar | type | range | default | meaning |
|---|---|---|---|---|
| `cl_crosshairstyle` | int enum | 0–9 | **7** ✅ | Style selector, see §4. 0–7 on 2026-09-22, 0–8 after 2026-09-23, 0–9 after 2026-09-30. |
| `cl_crosshair_length` | int/float px ⚠️ | 0–255 ⚠️ | **8** ✅ | Length of each bar, in **pixels at the resolution stored in `cl_crosshair_screen_height`**. Valve's example: length 8 = 8-pixel bars ([23 Sep notes](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-23)). Mythras reports console range 0–255; vora.tools types the convar as float ("decimals allowed") ([vora](https://vora.tools/convars/cl_crosshair_length)). |
| `cl_crosshair_thickness` | int px | 0–32 ⚠️ | **2** ✅ | Bar width in pixels. The share-code field and the 2026-09-23 code format allow more (0–255 / 0–31), so 32 is the *documented* range, not necessarily the engine clamp. Valve fixed a grenade-crosshair bug "when crosshair thickness is set to 3 pixels" on 2026-10-02. |
| `cl_crosshair_gap` | int px (signed) | **−128…127** (stored) ⚠️; UI slider 0–128 for static styles | **4** ✅ | Distance from the centre to where each arm starts. Negative values (allowed only for style 2, since 2026-09-30) pull the arms in/past the centre. |
| `cl_crosshair_t` | bool | 0/1 | **0** ✅ | T-style: hides the top arm. |
| `cl_crosshairdot` | bool | 0/1 | **0** ✅ | Centre dot (no size/colour cvar; follows the crosshair colour). |

Notes
* ✅ Range of `cl_crosshairstyle` and the 0–9 enum are confirmed by Valve's
  localisation additions (nine style strings on 2026-09-22, "Static Square" and
  "Static Quadrant" later) and by the csgo-sharecode V1 `style` field, which
  clamps 0–9 ([crosshair.ts](https://unpkg.com/csgo-sharecode@7.0.0/src/crosshair.ts)).
* ⚠️ `cl_crosshair_gap` signed range comes from the share code (stored as int8),
  and the GUI slider size from Mythras. **Open question:** whether Valve's
  documented "gap = 4" measures centre→arm-start (like the overlay's native
  `gap`) or the total inner gap. The migrator's reverse-engineered old formula
  (old `cl_crosshairgap` + 4 = "raw pixels" gap) suggests centre→start, because
  old gap 0 and new gap 4 are widely reported to look identical. Both readings
  are one line of code apart in the renderer, so **verify visually at 1080p**
  before shipping the preview mapping.

### 1.2 Colour

| cvar | type | range | default | meaning |
|---|---|---|---|---|
| `cl_crosshaircolor_r` | int | 0–255 | **0** ✅ | Crosshair red. Since 2026-09-22 the old preset index is gone, so r/g/b always apply. |
| `cl_crosshaircolor_g` | int | 0–255 | **255** ✅ | Green. Factory colour is pure green `#00FF00`. |
| `cl_crosshaircolor_b` | int | 0–255 | **0** ✅ | Blue. |
| `cl_crosshaircolor_a` | int | 0–255 | **255** ✅ | Opacity, 255 = opaque. Replaced `cl_crosshairalpha` + `cl_crosshairusealpha`; alpha always applies now. |
| `cl_crosshairoutline_r/_g/_b` | int | 0–255 | **0** ✅ | Outline colour, added 2026-09-30. Factory outline is opaque black. |
| `cl_crosshairoutline_a` | int | 0–255 | **255** ✅ | Outline opacity. |

### 1.3 Outline

| cvar | type | range | default | meaning |
|---|---|---|---|---|
| `cl_crosshair_drawoutline` | enum | **0 = none, 1 = full, 2 = half (top-left only)** | **1** ✅ | The value is now an outline *mode*, not a boolean. Half outline draws only the top-left portions (2026-09-23). Width is fixed at 1 px; `cl_crosshair_outlinethickness` was deleted. |

### 1.4 Behaviour

| cvar | type | range | default | meaning |
|---|---|---|---|---|
| `cl_crosshair_recoil` | bool | 0/1 | **1** ✅ | "Follow Recoil": the reticle follows the recoil pattern while firing. CS2-only; shipped on; a dedicated checkbox appeared in the Crosshair/Scopes tab in build 1.41.8.8 (early Oct 2026). Carried in every share-code format as the `followRecoil` bit, but it has no equivalent in the overlay's static native model. |
| `cl_crosshair_friendly_warning` | bool | 0/1 | **1** ✅ | Alters/warns when the crosshair is over a teammate. Not part of the share code. |
| `cl_crosshair_sniper_width` | int | **1–6** | **1** ✅ | Scope cross thickness for AWP/SSG 08 (AUG/SG 553 use the ironsight dot instead). Not part of the share code. |

### 1.5 Dynamic styles

| cvar | type | range | default | meaning |
|---|---|---|---|---|
| `cl_crosshair_dynamic_spread_limit` | int | 0–255 convar; effective 64–255 ⚠️ | **255** ⚠️ | New on 2026-09-23: how far past the 64-px baseline a dynamic style may open at full inaccuracy. Valve: "Reduced the minimum dynamic spread distance to 64 pixels… There is a baseline spread distance of 64 pixels which covers the weapons with the largest spread" ([23 Sep](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-23)). |
| `cl_crosshair_dynamic_splitdist` | int | 0–127 | **7** ⚠️ | Style 2 only: distance at which each arm splits into inner/outer halves. |
| `cl_crosshair_dynamic_splitalpha_innermod` | float | 0–1 | **1.0** ⚠️ | Style 2 only: opacity multiplier of the inner half after splitting. Steps were 0.05, changed to 0.01 on 2026-09-30. |
| `cl_crosshair_dynamic_splitalpha_outermod` | float | 0.3–1 | **0.5** ⚠️ | Style 2 only: opacity multiplier of the outer half. |
| `cl_crosshair_dynamic_maxdist_splitratio` | float | 0–1 (practical 0.1–1) | **0.35** ⚠️ | Style 2 only: how the bar length is divided when split — inner = length × (1 − ratio), outer = length × ratio ([vora.tools](https://vora.tools/convars/cl_crosshair_dynamic_spread_limit)). |

The five `dynamic_*` cvars kept their CS:GO names. Only style 2 (Classic Dynamic)
uses the split ones; the newer dynamic styles (0, 1, 5, 7) show real spread and
are bounded by `dynamic_spread_limit` and the fixed 64-px baseline. Their
post-overhaul defaults are **not** confirmed by a convar dump — the values above
are the CS:GO-era documented defaults ([TotalCSGO](https://totalcsgo.com/commands/categories/crosshair))
and should be treated as ⚠️.

### 1.6 Resolution bookkeeping

| cvar | type | range | default | meaning |
|---|---|---|---|---|
| `cl_crosshair_screen_height` | int | 240–65535 (encoded 16-bit) ❓ | autodetected (third-party tools write **1080**) ⚠️ | The screen height that length/thickness/gap are pixel counts *for*. CS2 writes it when you edit a crosshair and rescales from it on any other resolution ([vora](https://vora.tools/convars/cl_crosshair_screen_height), [Mythras](https://gamertagmythras.com/blog/counter-strike-2/cs2-crosshair-settings-guide)). |

Scaling rule (✅ Valve): a crosshair authored at 1280×720 with thickness 2 becomes
thickness 4 at 2560×1440 — pixel values scale with **screen height**, so

```
rendered_px = round(value * current_height / cl_crosshair_screen_height)
```

This is exactly what the overlay must do to reproduce a CS2 crosshair on a
different display ([Valve, 23 Sep 2026](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-23)).

### 1.7 Scope dot (AUG / SG 553 ironsights)

| cvar | type | range | default | meaning |
|---|---|---|---|---|
| `cl_ironsight_dot_scale` | float | 0.1–2.0 (0.01 steps) | **1.0** ✅ | Scope dot size multiplier. Added to the share code on 2026-09-30. |
| `cl_ironsight_usecrosshaircolor` | bool | 0/1 | **0** ✅ | Use the crosshair colour for the scope dot. Stored as one bit in the code. |

---

## 2. How CS2 renders the crosshair

### 2.1 Current system (≥ 2026-09-23) ✅

* **Units are pixels at `cl_crosshair_screen_height`.** Valve's worked example:
  "if you want a 1-pixel wide crosshair with a bar length of 8 pixels and a gap
  of 4 pixels, then you would set: thickness = 1, length = 8, and gap = 4"
  ([23 Sep notes](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-23)).
* **Resolution independence.** CS2 rescales automatically when the resolution
  changes, proportionally to screen height; rounding can be visible for 1–2 px
  elements, and switching aspect ratio still changes how the reticle *feels*
  ([swap.gg](https://swap.gg/he/blog/cs2-crosshair-settings), [Valve](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-23)).
* **Outline** is a fixed 1-px black (or user-coloured) border: mode 1 = all four
  sides, mode 2 = top-left halves only.
* **Dynamic styles** show real weapon spread/inaccuracy; a 64-px baseline covers
  the widest weapons so the reticle never understates inaccuracy; the "Dynamic
  Spread Limit" slider caps the maximum opening.
* **Gap 0 is legal** since 2026-09-23 (before that a bug ignored it), and
  **negative gap is legal for style 2 only** since 2026-09-30.
* **Grenade crosshairs** (separate cvars, `cl_grenadecrosshair_*`) can show in
  freeze time since 2026-09-30; a 3-px-thickness rendering bug was fixed on
  2026-10-02.

### 2.2 Legacy system (CS:GO and CS2 < 2026-09-22) ⚠️

Reverse-engineered and matches CS2 screenshots ([Crosshair Migrator](https://horizzon1.github.io/cs2-crosshair-migrator/)):

* `cl_crosshairsize` and `cl_crosshairthickness` were in **1/480ths of the screen
  height**: `px = value * screen_height / 480`. At 1080p one unit ≈ 2.25 px, so
  size 2 ≈ 4.5 px.
* `cl_crosshairgap` was a **raw pixel offset**: `gap_px = 4 + cl_crosshairgap`
  (no 480-scaling). The migrator adds 1 to the new gap when the thickness is odd,
  because the game then draws the gap about 1 px smaller.
* `cl_crosshairalpha` only applied when `cl_crosshairusealpha 1`.
* `cl_crosshaircolor` 0–4 selected built-in colours, 5 used
  `cl_crosshaircolor_r/_g/_b`; the colour cvars were ignored otherwise.
* Outline thickness (`cl_crosshair_outlinethickness`, 0.1–3, default 1) only
  worked for styles 2/3/4 ([counterstrikewiki](https://counterstrikewiki.com/Crosshair)).
* Per-weapon gap (`cl_crosshairgap_useweaponvalue`, shipped **on**) changed the
  gap with the equipped weapon — a frequent "why does my crosshair change with
  the AWP" question ([NeuralBoost](https://neuralboost.gg/blog/cs2-crosshair-settings-every-command-and-the-pro-codes)).

### 2.3 What the overlay cannot reproduce

The native model (18 JSON fields) is a **static, four-shape** crosshair: no
dynamic spread, no follow-recoil, no quadrants, no half outline, no negative gap,
no scope dot. §10 defines the approximation rules; the UI must label the preview
"approximate" whenever a lossy feature is present.

---

## 3. Colour palette

### 3.1 Current (≥ 2026-09-22) ✅

Only `cl_crosshaircolor_r/_g/_b` (+ `_a`) exist. Default `0 / 255 / 0` (pure
green). Menu colour picker writes them directly
([Mythras](https://gamertagmythras.com/blog/counter-strike-2/cs2-crosshair-settings-guide),
[BoostPirate](https://boostpirate.com/guides/cs2-crosshair-guide),
[csgo-sharecode](https://unpkg.com/csgo-sharecode@7.0.0/src/crosshair.ts)).

### 3.2 Legacy `cl_crosshaircolor` index ✅ names / ⚠️ RGB

| index | name | assumed RGB |
|---|---|---|
| 0 | Red | `(255, 0, 0)` ⚠️ |
| 1 | Green | `(0, 255, 0)` ⚠️ |
| 2 | Yellow | `(255, 255, 0)` ⚠️ |
| 3 | Blue | `(0, 0, 255)` ⚠️ |
| 4 | Light Blue / Cyan | `(0, 255, 255)` ⚠️ |
| 5 | Custom — uses `cl_crosshaircolor_r/_g/_b` | factory custom colour `(0, 255, 0)` ✅ |

* Names documented as "0 red, 1 green, 2 yellow, 3 blue, 4 cyan, 5 custom"
  ([SLASHPLAY](https://slashplay.gg/commands/cs2/cl_crosshaircolor)) and as
  "Red, Green, Yellow, Blue, Lt Blue" with 5 = custom
  ([counterstrikewiki / Liquipedia](https://counterstrikewiki.com/Crosshair)).
* The 8-bit values are the **pure-primary mapping every community tool uses**;
  no Valve source listing the palette was reachable, so they are ⚠️. A Russian
  guide also calls 4 "голубой" (light blue), i.e. `00FFFF`
  ([vkplay](https://vkplay.ru/media/articles/secret/nastroika_pritsela_v_csgo/)).
* Custom-RGB defaults: CS2 (May 2025) `0/255/0`; CS:GO's classic preset
  `50/250/50` ([NeuralBoost](https://neuralboost.gg/blog/cs2-crosshair-settings-every-command-and-the-pro-codes),
  [counterstrikewiki](https://counterstrikewiki.com/Crosshair)).
* Keep the table only for **importing legacy configs/codes**; the panel's
  current-mode colour control is an RGB(A) picker.

---

## 4. Style enums

### 4.1 Current: `cl_crosshairstyle` 0–9 ✅

Valve's localisation strings added with the 2026-09-22 build identify the styles
(SteamAnalyst's "new text in the game files" for that patch lists *Dynamic Cross,
Dynamic Circle, Dynamic Cross (Classic), Static Circle, Static Cross, Dynamic
Cross (Legacy/Shot Feedback), Dot Only, Dynamic Quad, Dynamic Cross (Legacy)* —
i.e. the menu name of styles 0–7 plus the console alias of style 2), and
"Static Square"/"Static Quadrant" were added on 09-23 and 09-30. The numeric
mapping is documented by csgo-sharecode's `CrosshairV1.style` comments (0–9), by
Mythras' table (menu name + console help text) and by crosshair-pro's list (0–8,
written before style 9 shipped).

| value | menu name | console help text | dynamic? | notes |
|---|---|---|---|---|
| 0 | Dynamic Cross | Dynamic Cross | dynamic | |
| 1 | Dynamic Circle | Dynamic Circle | dynamic | |
| 2 | Dynamic Cross (Classic) | Dynamic Cross (Legacy) | dynamic | the only style that uses `cl_crosshair_dynamic_*` and the only one that accepts a negative gap |
| 3 | Static Circle | Static Circle | static | |
| 4 | Static Cross | Static Cross | static | the classic fixed crosshair; what most pros use and what legacy "Classic Static" style 4 maps to |
| 5 | Dynamic Cross (Legacy/Shot Feedback) | Static Cross (Shot Feedback) | dynamic (fires only) | menu and console disagree |
| 6 | Dot Only | Dot Only | static | |
| 7 | Dynamic Quad | Dynamic Quadrant | dynamic | **Valve default since 2026-09-22** |
| 8 | Static Square | Static Square | static | added 2026-09-23 |
| 9 | Static Quadrant | Static Quadrant | static | added 2026-09-30 |

Sources: [Mythras](https://gamertagmythras.com/blog/counter-strike-2/cs2-crosshair-settings-guide),
[crosshair-pro](https://crosshair-pro.com/zh/guides/cs2-crosshair-update/),
[csgo-sharecode](https://unpkg.com/csgo-sharecode@7.0.0/src/crosshair.ts),
[Valve 2026-09-22](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-22).
Disagreement to be aware of: crosshair-pro (updated 2026-09-30) lists only
0–8 (nine styles) and omits Static Quadrant, because its table predates the
2026-09-30 build; treat 0–9 as current.

### 4.2 Legacy: `cl_crosshairstyle` 0–5 ⚠️

CS:GO's five/six in-game styles ([counterstrikewiki](https://counterstrikewiki.com/Crosshair)):

| value | CS:GO behaviour | CS2 engine help text (May 2025 dump) |
|---|---|---|
| 0 | Default (dynamic) | `DEFAULT (DISABLED)` |
| 1 | Default static | `DEFAULT STATIC (DISABLED)` — style removed in CS2 ([TotalCSGO](https://totalcsgo.com/commands/categories/crosshair)) |
| 2 | Classic (dynamic, splits with inaccuracy) | `DEFAULT (accurate recoil/spread feedback with a fixed inner part)` — the CS2 default until 2026-09-22 |
| 3 | Classic dynamic | `ACCURATE DYNAMIC (DISABLED)` |
| 4 | Classic static | `DEFAULT STATIC` — what pros and virtually every CS2 guide used |
| 5 | Legacy (1.6-style scaling) | `LEGACY (fake recoil - inaccurate feedback)` |

csgo-sharecode's `CrosshairLegacyV1.style` comment agrees: in CS2 the values
0–3 all behave as "Classic", 4 is "Classic static" and 5 is "Legacy"
([legacy-crosshair.ts](https://unpkg.com/csgo-sharecode@7.0.0/src/legacy-crosshair.ts)).

**Never reuse the numbers across eras.** `cl_crosshairstyle 4` is "Classic Static"
in both, but `7` means nothing legacy and `2` switches meaning (classic dynamic →
"Dynamic Cross (Classic)").

---

## 5. T-style, dot, dynamic split, outline — behaviour details

* **T-style** (`cl_crosshair_t 1`) deletes the top arm. It exists in both eras and
  is carried in every share-code format (one bit). Only meaningful for
  cross-shaped styles; CS2 does not document what it does for circle/square/
  quadrant styles (❓ untested here).
* **Centre dot** (`cl_crosshairdot 1`) adds a dot at the exact centre in addition
  to the style, or is the whole crosshair in style 6 (Dot Only). There is **no**
  cvar for dot size, colour or outline: it follows the crosshair colour and
  (assumption ⚠️) the bar thickness. Guides build dot-crosshairs by setting
  length to 0 or choosing Dot Only ([clip.dor.gg](https://clip.dor.gg/en/blog/cs2-crosshair-codes)).
* **Dynamic split** (style 2 only): at a certain inaccuracy the arms split into
  an inner and an outer half. `cl_crosshair_dynamic_splitdist` = the distance at
  which the split happens, `..._splitalpha_innermod` / `..._outermod` = opacity of
  the two halves after splitting, `..._maxdist_splitratio` = how the remaining
  length is divided (inner = length × (1 − ratio)). Before 2026-09-30 the alphas
  stepped in 0.05; now 0.01.
* **Dynamic spread** (styles 0, 1, 5, 7): the whole reticle opens with real
  inaccuracy; `cl_crosshair_dynamic_spread_limit` caps it beyond a 64-px baseline.
  Valve "fixed visualization of weapon inaccuracy + spread" on 2026-09-30 — i.e.
  before that build the spread display was wrong.
* **Follow recoil** (`cl_crosshair_recoil`, default 1): the reticle translates
  with the recoil pattern; independent of dynamic style. Pro presets almost
  always set it to 0 ([NeuralBoost](https://neuralboost.gg/blog/cs2-crosshair-settings-every-command-and-the-pro-codes)).
* **Outline**: current mode 0/1/2, fixed 1-px width, colour from
  `cl_crosshairoutline_*` (default opaque black); half outline = top-left only.
  Legacy: on/off + `cl_crosshair_outlinethickness` 0.1–3, and only for styles
  2/3/4.

---

## 6. Update history

| date | change | source |
|---|---|---|
| 2020-02-25 | CS:GO gains crosshair share/import codes (`apply_crosshair_code` and the menu share box) | [NeuralBoost quoting Valve](https://neuralboost.gg/blog/cs2-crosshair-settings-every-command-and-the-pro-codes) |
| 2023-09 | CS2 ships with the legacy cvar set; crosshair UI lives in Settings → Game → Crosshair; style 1 no longer exists | [TotalCSGO](https://totalcsgo.com/commands/categories/crosshair), [NeuralBoost](https://neuralboost.gg/blog/cs2-crosshair-settings-every-command-and-the-pro-codes) |
| 2024–2025 | no crosshair changes found; May 2025 convar dump still shows the legacy defaults (ⓘ unverified absence) | [NeuralBoost](https://neuralboost.gg/blog/cs2-crosshair-settings-every-command-and-the-pro-codes) |
| **2026-09-22** | **Rush Hour**: resolution-independent crosshairs, new Crosshair/Scopes tab, new styles, default = Dynamic Quad; new cvars `cl_crosshair_length/_thickness/_gap`, `cl_crosshaircolor_a`, `cl_crosshair_screen_height`, `cl_crosshair_dynamic_spread_limit` | [Valve notes](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-22), [Rush Hour announcement](https://www.steamanalyst.com/updates/rush-hour) |
| 2026-09-23 | pixel units explained + auto-rescale, half outlines, Static Square style, gap-0 bug fixed, dynamic baseline = 64 px | [Valve notes](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-23) |
| 2026-09-24 | no crosshair lines in the notes, but the share-code format changed again (legacy-v4: outline mode + Static Square) | [Valve notes](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-24), [csgo-sharecode](https://unpkg.com/csgo-sharecode@7.0.0/README.md) |
| **2026-09-30** | outline colour, Static Quadrant style, grenade crosshairs in freeze time, negative gap for style 2, 0.01 alpha steps, scope dot in the code, **new share-code format** | [Valve notes](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-30) |
| 2026-10-02 | grenade-crosshair 3-px thickness fix; workshop convar whitelist updated with the new crosshair cvars | [Valve notes](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-10-02) |
| 2026-10-03 | build 1.41.8.8 adds the Follow Recoil checkbox in the Crosshair/Scopes tab (ⓘ one Russian guide's build number; the 30 Sep notes already mention scope/code changes) | [cs2day.ru](https://cs2day.ru/guides/follow-recoil-v-cs-2-kak-vklyuchit-nastroit/) ⚠️ |

Date discrepancy ⚠️: the pixel-unit explanation is filed under **2026-09-23** in
SteamAnalyst's archive, while the Crosshair Migrator calls it "Valve's 24 Sep
notes". The 23-vs-24 label does not change any value in this document.

---

## 7. Crosshair share codes

### 7.1 Two containers ✅

| container | shape | size | accepted by CS2 today? |
|---|---|---|---|
| legacy | `CSGO-xxxxx-xxxxx-xxxxx-xxxxx-xxxxx` (25 chars, dashes optional) | 18 bytes | **no** — the client rejects it on import |
| cs2 | `CS` + 44 chars, no dashes, e.g. `CSvbPubOq37zTGqtsPTP5QTrp5CB4xFXiKRLfzJsm49ZRe` | 32 bytes | yes |

Community reverse-engineering (publicly documented by the `csgo-sharecode`
project, **not** by Valve): the alphabet is 57 characters
`ABCDEFGHJKLMNOPQRSTUVWXYZabcdefhijkmnopqrstuvwxyz23456789` (no `I`, `g`, `l`,
`0`, `1`), the payload is a big-endian **byte array interpreted as a base-57
number with the least-significant character first**, and **byte 0 is a checksum
= sum(bytes[1:]) & 0xFF**. A side effect: lowercase `l`, `0` or `1` in a pasted
code always means a copy/paste error ([share-code.ts](https://unpkg.com/csgo-sharecode@7.0.0/src/share-code.ts),
[README](https://unpkg.com/csgo-sharecode@7.0.0/README.md)).

Format table from the library README ✅:

| format | release | CS2 build | notes |
|---|---|---|---|
| `legacy-v1` | CS:GO era | < 1.41.8.2 | old units (size/thickness stored ×10) |
| `legacy-v3` | 2026-09-23 | 1.41.8.2 | pixel units + `screenHeight`; styles 0–7 |
| `legacy-v4` | 2026-09-24 | 1.41.8.3 | + outline mode (none/full/half), Static Square (style 8) |
| `cs2-v1` | 2026-09-30 | 1.41.8.8 | + outline colour, scope dot scale/colour, negative gap, 0.01 alpha steps, Static Quadrant (style 9) |

### 7.2 legacy-v1 layout (CS:GO era) — 18 bytes ✅

`[0]` checksum, `[1]` version = 1, then:

| byte | field |
|---|---|
| 2 | `gap` = int8 / 10 |
| 3 | `outline` = value / 2 (`cl_crosshair_outlinethickness`) |
| 4–7 | red, green, blue, alpha |
| 8 | `splitDistance` (low 3 bits) \| `followRecoil` (bit 7) |
| 9 | `fixedCrosshairGap` = int8 / 10 |
| 10 | `color` index (low 3 bits) \| `outlineEnabled` (bit 3) \| inner split alpha (high nibble / 10) |
| 11 | outer split alpha (low nibble / 10) \| split size ratio (high nibble / 10) |
| 12 | `thickness` = value × 10 |
| 13 | `style` (low nibble >> 1, i.e. encoded as value << 1) \| centre dot (bit 4) \| per-weapon gap (bit 5) \| `useAlpha` (bit 6) \| T-style (bit 7) |
| 14 | `length` = value × 10 |
| 15–17 | unused |

Store-then-multiply-by-10 means legacy codes can only carry `size`/`thickness` in
0.1 steps up to 25.5.

### 7.3 legacy-v3 / legacy-v4 (pixel era, still `CSGO-`) — 18 bytes ✅

`[2]` = style (low 4 bits) \| followRecoil (bit 4) \| outlineEnabled (bit 5,
v3 only) \| centre dot (bit 6) \| T-style (bit 7);
`[3..6]` = r/g/b/a; `[7]` = gap (0–255); `[8]` = length (0–255);
`[9]` = dynamicSpreadLimit; `[10..13]` = 32-bit bit field: splitDistance (7 bits),
inner split alpha (5 bits, 0.05 steps), outer split alpha (4 bits, offset 0.3),
split size ratio (7 bits, 0.01 steps), thickness (5 bits, 0–31) at bit 23;
v4 adds outline mode in bits 28–29; `[14..15]` = `screenHeight` (little-endian).

### 7.4 cs2-v1 layout (current) — 32 bytes ✅

`cs2` = `"CS"` + 44 base-57 chars = 32 bytes.

| byte | field |
|---|---|
| 0 | checksum (sum of 1..31, mod 256) |
| 1 | version = 1 |
| 2–3 | `screenHeight` (uint16 LE) |
| 4 | style (low 4 bits) \| followRecoil (bit 4) \| bit 5 unused \| centre dot (bit 6) \| T-style (bit 7) |
| 5–8 | red, green, blue, alpha |
| 9–12 | outline red, green, blue, alpha |
| 13 | thickness |
| 14 | outline mode (0/1/2) |
| 15 | gap (int8) |
| 16 | length |
| 17 | dynamicSpreadLimit |
| 18–21 | 32-bit LE bit field: splitDistance (7) \| inner split alpha steps (7, ×0.01) \| outer split alpha steps (7, +30 → 0.30–1.00) \| split size ratio steps (7, ×0.01) \| scopeDotUseCrosshairColor (bit 28) |
| 22 | scopeDotScale = (byte + 10) / 100, clamped to 2 |
| 23–31 | unused (zero) |

Decoded example from the library README ✅:
`CSvbPubOq37zTGqtsPTP5QTrp5CB4xFXiKRLfzJsm49ZRe` →
`style 2, followRecoil false, centerDot true, tStyle false, outlineMode 0,
red 255, green 0, blue 0, alpha 255, outline 0/0/0/255, gap 0, length 5,
thickness 1, dynamicSpreadLimit 181, splitDistance 3, innerSplitAlpha 1,
outerSplitAlpha 0.35, splitSizeRatio 0, screenHeight 768, scopeDotScale 1,
scopeDotUseCrosshairColor false`.

### 7.5 Import/export rules for the panel ✅/⚠️

* **Export is menu-only.** CS2 has no console command that produces a code
  (`apply_crosshair_code` exists for importing; nothing reverses it)
  ([NeuralBoost](https://neuralboost.gg/blog/cs2-crosshair-settings-every-command-and-the-pro-codes)).
* **Import:** menu Crosshair/Scopes → Share/Import, or (pre-overhaul)
  `apply_crosshair_code <code>` in the console. Whether `apply_crosshair_code`
  still exists after the overhaul is ❓ — the safe path is the menu.
* Codes carry `screenHeight`, so an importer must rescale — a code authored at
  960p changes every length/thickness/gap by `target_h / 960`.
* Codes **do** carry `cl_crosshair_recoil` (the `followRecoil` bit), the
  `cl_crosshair_dynamic_*` split values, `cl_crosshair_screen_height`, and the
  scope-dot pair since `cs2-v1`. Codes **do not** carry
  `cl_crosshair_friendly_warning`, `cl_crosshair_sniper_width`, the colour
  presets (deleted) or the per-weapon gap (deleted).
* Expect "Invalid or old crosshair code" for anything in the `CSGO-` container.
* Old checksum-valid codes will still decode (see the layout above) even though
  the game refuses them — useful for "import my old code" importers, which is
  how the pro presets in §9 were published.

---

## 8. Legacy cvar reference (CS:GO / CS2 < 2026-09-22)

Defaults column = CS:GO classic preset / CS2 build 1.40.7.9 (May 2025) where they
differ ([counterstrikewiki](https://counterstrikewiki.com/Crosshair),
[NeuralBoost](https://neuralboost.gg/blog/cs2-crosshair-settings-every-command-and-the-pro-codes),
[TotalCSGO](https://totalcsgo.com/commands/categories/crosshair)).

| cvar | range | default | status now |
|---|---|---|---|
| `cl_crosshairsize` | 0–100 (cvar) | 5 / 3.9 | replaced by `cl_crosshair_length`; hidden |
| `cl_crosshairthickness` | 0–100 (cvar) | 0.5 / 0.6 | replaced by `cl_crosshair_thickness`; hidden |
| `cl_crosshairgap` | −100…100 (cvar), slider −5…5 | 0 / −2.2 | **deleted** from the convar list on 2026-09-23 |
| `cl_crosshairalpha` | 0–255 | 200 | replaced by `cl_crosshaircolor_a`; hidden, inert |
| `cl_crosshairusealpha` | 0/1 | 1 | deleted 2026-09-22 |
| `cl_crosshaircolor` | 0–5 | 5 | deleted 2026-09-22 |
| `cl_crosshaircolor_r` | 0–255 | 50 / 0 | still live (same name) |
| `cl_crosshaircolor_g` | 0–255 | 250 / 255 | still live |
| `cl_crosshaircolor_b` | 0–255 | 50 / 0 | still live |
| `cl_crosshair_outlinethickness` | 0.1–3 (cvar 0–3) | 1 | deleted 2026-09-22; outline fixed 1 px |
| `cl_crosshair_drawoutline` | 0/1 → now 0/1/2 | 1 | still live, now a mode |
| `cl_crosshairgap_useweaponvalue` | 0/1 | 1 | deleted 2026-09-22, no replacement |
| `cl_fixedcrosshairgap` | −100…100 | 0 | only worked with style 1; removed with it |
| `cl_crosshairdot` | 0/1 | 0 | still live |
| `cl_crosshair_t` | 0/1 | 0 | still live |
| `cl_crosshair_dynamic_splitdist` | int | 7 | still live |
| `cl_crosshair_dynamic_splitalpha_innermod` | 0–1 | 1 | still live (0.01 steps now) |
| `cl_crosshair_dynamic_splitalpha_outermod` | 0.3–1 | 0.5 | still live |
| `cl_crosshair_dynamic_maxdist_splitratio` | 0.1–1 | 0.35 | still live |
| `cl_crosshair_recoil` | 0/1 | 1 | still live (CS2-only; not in CS:GO) |
| `cl_crosshair_sniper_width` | int | 1 | still live |
| `cl_crosshair_friendly_warning` | 0/1 | 1 | still live |
| `hud_showtargetid` | 0/1 | 1 | ⚠️ related: made the default crosshair react to enemies (CS:GO doc) |

`cl_crosshairthickness` (legacy) and `cl_crosshair_thickness` (current) are
different cvars; same for `cl_crosshairgap`/`cl_crosshair_gap`. Any parser must be
underscore-exact.

---

## 9. Presets (all substantiated)

Pixel presets are current-format, from cs2settingshub's share-code-decoded player
records (their policy: player streams/team posts → Liquipedia → HLTV →
ProSettings → TotalCS, and every published code must pass the base-57 checksum;
[source policy](https://cs2settingshub.com/sources)). They are **third-party
records** — good enough to ship as presets, but label them "pro (community
record)" and never as exact.

| preset | style | length | thickness | gap | colour | outline | dot | height | source / checked |
|---|---|---|---|---|---|---|---|---|---|
| CS2 default (Dynamic Quad) | 7 | 8 | 2 | 4 | `#00FF00` | full | off | auto | [BoostPirate](https://boostpirate.com/guides/cs2-crosshair-guide) / [Mythras](https://gamertagmythras.com/blog/counter-strike-2/cs2-crosshair-settings-guide), 2026-11-02 |
| Valve pixel example | 4 | 8 | 1 | 4 | `#00FF00` | full | off | auto | [Valve 2026-09-23](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-23) |
| NiKo (Falcons) | 4 | 2 | 2 | 2 | `#00FF91` | off | off | 960 | [record](https://cs2settingshub.com/crosshairs/niko), 2026-10-18 |
| s1mple (BC.Game) | 4 | 2 | 2 | 1 | `#00FFFF` | off | off | 960 | [record](https://cs2settingshub.com/crosshairs/s1mple), 2026-10-22 |
| ZywOo (Vitality) | 4 | 2 | 2 | 2 | `#00E9FF` | off | off | 768 | [record](https://cs2settingshub.com/crosshairs/zywoo), 2026-10-28 |
| ropz (Vitality) | 4 | 4 | 1 | 2 | `#00FF00` | off | off | 1080 | [record](https://cs2settingshub.com/crosshairs/ropz), 2026-10-28 |
| device (100 Thieves) | 4 | 2 | 2 | 1 | `#FFFFFF` | off | off | 960 | [record](https://cs2settingshub.com/crosshairs/device), 2026-10-17 |
| donk (Spirit) | 4 | 2 | 2 | 1 | `#25FF00` | off | off | 960 | [record](https://cs2settingshub.com/crosshairs/donk), 2026-10-28 |
| m0NESY (Falcons) | 4 ⚠️ | 4 | 2 | 0 | `#00FFF6` | off | **on** | 960 | [record](https://cs2settingshub.com/crosshairs/m0nesy), 2026-10-25 |
| CS:GO Classic (legacy) | 2 | size 5 | 0.5 | 0 | `50/250/50` custom | on, 1 px | off | n/a | [counterstrikewiki](https://counterstrikewiki.com/Crosshair) |
| CS2 2025 default (legacy) | 2 | size 3.9 | 0.6 | −2.2 | `0/255/0` custom | on, 1 px | off | n/a | [NeuralBoost](https://neuralboost.gg/blog/cs2-crosshair-settings-every-command-and-the-pro-codes) |

Caveats:
* Every pro preset is a **static crosshair** — that is the norm. The records'
  share codes also carry `followRecoil`, and every one of the seven generator
  links shows `recoil=0`, consistent with the guides' advice to turn Follow
  Recoil off; it is unclear whether the site decodes that field from the code or
  writes its own default, so the presets in the data module leave
  `cl_crosshair_recoil` unset rather than guessing.
* m0NESY's record says "Classic, static" but its generator link encodes
  `style=8` (Static Square); the human-readable record is treated as
  authoritative, so the style is the least certain field there (⚠️).
* device's record also exposes non-default `cl_crosshair_dynamic_*` values
  (splitdist 6, ratio 0.3, inner 1, outer 0.45) — inert for a static style.

---

## 10. Mapping CS2 cvars onto the app's native crosshair model

Native model = the 18 C#-compatible JSON keys in
[`crosshair_gpu/compat.py`](../crosshair_gpu/compat.py) (`enabled`, `style`,
`color`, `thickness`, `length`, `gap`, `outline`, `outline_color`,
`outline_thickness`, `transparency`, `center_dot`, `center_dot_style`,
`center_dot_size`, `center_dot_color`, `center_dot_outline`,
`center_dot_outline_color`, `center_dot_outline_thickness`,
`center_dot_transparency`) plus the optional `t_style` extra. The SDF renderer
([`crosshair_gpu/crosshair_gl.py`](../crosshair_gpu/crosshair_gl.py)) measures
`gap` from the centre to the start of each arm, `length` as the bar length and
`thickness` as the full bar width, all in device pixels — i.e. the *same*
conventions as CS2's current gap/length/thickness **if** CS2's gap is
centre→start.

`cvar_set_to_native(cvars, target_height=None, report=None) -> dict` is specified
in the data module (`CVAR_TO_NATIVE_SPEC`) and deliberately **not implemented**
there (the implementation belongs to `crosshair_gpu/cs2.py`). Summary:

1. **Detect era** by name (`cl_crosshairsize`/`cl_crosshairthickness`/
   `cl_crosshairgap`/`cl_crosshairalpha`/`cl_crosshaircolor`/
   `cl_crosshairusealpha` ⇒ legacy).
2. **Scale pixels**: `scale = target_height / reference_height`, where
   reference = `cl_crosshair_screen_height` (current) or 480 (legacy base), and
   `target_height` defaults to the overlay's current height. Current:
   `length/thickness/gap × scale`; legacy: `length = size × H/480`,
   `thickness = thickness × H/480`, `gap = 4 + cl_crosshairgap` (raw px).
3. **Clamp to native ranges**: `length 1..300`, `thickness 1..20`, `gap 0..120`,
   `transparency 0..255`, `center_dot_size 1..60`, `outline_thickness 0..12`.
4. **Style** (lossy, no dynamic rendering): current 4→`cross`, 8→`square`,
   3→`circle`, 9→`square` (closest), 6→`cross` + dot + length 1,
   0/2/5/7→`cross`; legacy 0/1/2/3/4/5→`cross`. Never `cross_outline`
   (outline is a separate boolean).
5. **Colour/alpha**: `color` = `#RRGGBB` from r/g/b (legacy: `cl_crosshaircolor`
   5 → r/g/b, else `COLOR_INDEX`); `transparency` = `cl_crosshaircolor_a`
   (legacy: `cl_crosshairalpha` when `usealpha`).
6. **Outline**: `outline = cl_crosshair_drawoutline >= 1`;
   `outline_color` from `cl_crosshairoutline_*` (default `#000000`);
   `outline_thickness = 1` (CS2 outline is fixed 1 px). Mode 2 (half outline)
   cannot be drawn — warn in the UI.
7. **Dot**: `center_dot = cl_crosshairdot or style==6`;
   `center_dot_color` = crosshair colour; `center_dot_transparency` = alpha;
   `center_dot_size = round(thickness_px)` (CS2 has no dot size);
   `center_dot_style = "square"` (CS2's dot is a pixel block — ⚠️ inference;
   `circle` is the native default if it looks wrong); dot outline mirrors the
   crosshair outline.
8. **T-style** → `t_style`.
9. **Record, don't drop**: `cl_crosshair_recoil`,
   `cl_crosshair_friendly_warning`, `cl_crosshair_sniper_width`,
   `cl_ironsight_*`, all `cl_crosshair_dynamic_*` and
   `cl_crosshair_screen_height` have no native field; keep them in the config's
   existing `cs2.cvars` dict
   ([`crosshair_gpu/config.py`](../crosshair_gpu/config.py) already reserves
   `{"cvars": {}, "preset": ""}`) and surface them as "applies in game only".

### 10.1 Panel / import / export recommendations

* **Default to current-era cvars.** Show a small "legacy (pre-2026-09-22)"
  switch, auto-enabled when a pasted config only contains legacy names.
* **Import** plain `name value` and `name "value"` lines, `;`-separated
  console paste, `//` comments and `alias` lines (ignore aliases). Validate every
  value against `CVARS[...]["min"/"max"]`; keep unknown `cl_*` lines verbatim.
* **Export** as one `cl_x "value"` line per cvar (quoted form — the console
  accepts bare values too in practice, ⚠️ undocumented), optionally as a single
  `;`-joined line; write it to
  `game/csgo/cfg/autoexec.cfg` only if the user asks — the app should never
  touch CS2 install files by default.
* Always export `cl_crosshair_screen_height` together with pixel values when
  the panel is used at a non-standard height, otherwise the geometry changes on
  the user's machine.
* Round-trip test plan: encode the 11 presets in `STYLE_PRESETS` through
  `crosshairToConVars`-equivalent logic and compare against the
  [csgo-sharecode README example](https://unpkg.com/csgo-sharecode@7.0.0/README.md)
  values; then compare screenshots against in-game at 960p.

---

## 11. Open questions / uncertainty register

1. **Gap semantics** — is Valve's "gap 4" the centre→arm-start distance (native
   convention) or the total inner gap? ⚠️ Needs one in-game screenshot measurement
   at 1080p (e.g. a 1-px crosshair with gap 4: expect a 8-px hole for
   centre→start, 4-px for total).
2. **Exact RGB of the legacy preset colours 0–4.** ⚠️ Names are documented;
   the pure-primary values are community convention.
3. **Length/thickness convar types and maxima.** `cl_crosshair_length` is typed
   float by vora.tools but "0–255 int" by Mythras; `cl_crosshair_thickness` 0–32
   vs 0–255 in the code layout. ⚠️ Resolve with the CS2 convar dump
   (`DumpSource2/convars.txt`) which was not reachable here.
4. **Post-overhaul defaults for the five `cl_crosshair_dynamic_*` cvars and
   `cl_crosshair_dynamic_spread_limit`** — CS:GO-era defaults reused here. ⚠️
5. **`cl_crosshair_screen_height` default** — autodetected; 1080 is a
   third-party placeholder. ❓
6. **Legacy cvars' survival** — `cl_crosshairalpha`/`cl_crosshairsize`/
   `cl_crosshairthickness` still exist as hidden convars per one guide; `cl_crosshairgap`
   is gone. Writing hidden ones may be a no-op. ⚠️
7. **Does the dot follow the bar thickness?** No size cvar exists; the
   thickness-derived size is an inference. ⚠️
8. **Dot shape** (square vs round) and whether half outline applies to the dot. ❓
9. **T-style with non-cross styles** (circle/square/quadrant). ❓
10. **`apply_crosshair_code` after the overhaul** — import command status. ⚠️
11. **Whether Valve documented the share-code layout at all** — no. The byte
    layouts in §7 are community reverse engineering, albeit checksum-verified
    against a live decoder and widely used. ⚠️
12. **The 2026-10-01 grenade-crosshair-in-freeze-time claim** in one Steam guide
    vs the 2026-09-30 note that already says it was enabled. ⚠️ Minor.
13. **Pro preset accuracy** — decoded from publicly shared codes, not confirmed
    by the players; records can lag. ⚠️
14. **Native `length` units** — this project's `length` default 20 vs CS2's
    pixel 8: the native model is not calibrated 1:1 to CS2 pixels yet; the first
    implementation of `cvar_set_to_native` must be tuned until an overlay
    screenshot matches an in-game screenshot at the same height.

---

## 12. Sources

Valve patch notes (quoted via SteamAnalyst archives, each linking Valve's
original announcement):

* [CS2 Update 2026-09-22 (Rush Hour / crosshair overhaul)](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-22)
* [Rush Hour announcement 2026-09-22](https://www.steamanalyst.com/updates/rush-hour)
* [CS2 Update 2026-09-23 (pixel units, half outline, Static Square, 64-px baseline)](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-23)
* [CS2 Update 2026-09-24](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-24)
* [CS2 Update 2026-09-30 (outline colour, Static Quadrant, negative gap, new code format)](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-09-30)
* [CS2 Update 2026-10-02 (grenade crosshair thickness 3 fix, workshop whitelist)](https://www.steamanalyst.com/updates/counter-strike-2-update-2026-10-02)
* Valve's own announcement pages (JS shell, used for URLs only):
  [newsentry 674006995886407685](https://www.counter-strike.net/newsentry/674006995886407685?l=english)

Share-code format (open-source reverse engineering, `csgo-sharecode` v7.0.0):

* [README — format table, containers, worked example](https://unpkg.com/csgo-sharecode@7.0.0/README.md)
* [src/crosshair.ts — cs2-v1 layout + `CrosshairV1` field ranges](https://unpkg.com/csgo-sharecode@7.0.0/src/crosshair.ts)
* [src/legacy-crosshair.ts — legacy-v1/v3/v4 layouts](https://unpkg.com/csgo-sharecode@7.0.0/src/legacy-crosshair.ts)
* [src/share-code.ts — base-57 alphabet, checksum, containers](https://unpkg.com/csgo-sharecode@7.0.0/src/share-code.ts)
* [src/crosshair-format.ts — format naming](https://unpkg.com/csgo-sharecode@7.0.0/src/crosshair-format.ts)

Convar ranges / defaults / semantics:

* [Mythras — CS2 crosshair settings, updated 2026-10-26 (checked against the 2026-10-28 build)](https://gamertagmythras.com/blog/counter-strike-2/cs2-crosshair-settings-guide)
* [BoostPirate — every setting, defaults rechecked 2026-11-02](https://boostpirate.com/guides/cs2-crosshair-guide)
* [NeuralBoost — May 2025 convar-dump defaults + engine help text + legacy commands](https://neuralboost.gg/blog/cs2-crosshair-settings-every-command-and-the-pro-codes)
* [crosshair-pro — 9 styles, old→new command table, old unit formula](https://crosshair-pro.com/zh/guides/cs2-crosshair-update/)
* [vora.tools — `cl_crosshair_dynamic_spread_limit`](https://vora.tools/convars/cl_crosshair_dynamic_spread_limit),
  [`cl_crosshair_length`](https://vora.tools/convars/cl_crosshair_length),
  [`cl_crosshair_screen_height`](https://vora.tools/convars/cl_crosshair_screen_height)
* [TotalCSGO — crosshair command category with legacy defaults](https://totalcsgo.com/commands/categories/crosshair)
* [counterstrikewiki (Liquipedia-derived) — legacy cvar ranges, Classic preset, colour names](https://counterstrikewiki.com/Crosshair)
* [SLASHPLAY — `cl_crosshaircolor` 0–5 + RGB range](https://slashplay.gg/commands/cs2/cl_crosshaircolor)
* [vkplay — Russian CS:GO crosshair guide (colour names)](https://vkplay.ru/media/articles/secret/nastroika_pritsela_v_csgo/)

Units / migration / timelines:

* [Crosshair Migrator — old 1/480 units, `4 + gap`, odd-thickness gap note](https://horizzon1.github.io/cs2-crosshair-migrator/)
* [swap.gg — September 2026 timeline and rescaling explanation](https://swap.gg/he/blog/cs2-crosshair-settings)
* [clip.dor.gg — new `CS` code shape, dot crosshair recipes](https://clip.dor.gg/en/blog/cs2-crosshair-codes)

Presets (third-party records, share-code decoded, checksum-verified):

* [CS2 Settings Hub — source policy](https://cs2settingshub.com/sources) ·
  [generator / command reference](https://cs2settingshub.com/generator)
* NiKo <https://cs2settingshub.com/crosshairs/niko> · s1mple
  <https://cs2settingshub.com/crosshairs/s1mple> · ZywOo
  <https://cs2settingshub.com/crosshairs/zywoo> · ropz
  <https://cs2settingshub.com/crosshairs/ropz> · device
  <https://cs2settingshub.com/crosshairs/device> · donk
  <https://cs2settingshub.com/crosshairs/donk> · m0NESY
  <https://cs2settingshub.com/crosshairs/m0nesy>

This project:

* [`docs/PROJECT_BRIEF.md`](PROJECT_BRIEF.md) — C# JSON compatibility contract.
* [`crosshair_gpu/compat.py`](../crosshair_gpu/compat.py) — the 18 native fields,
  defaults and ranges mirrored in the data module.
* [`crosshair_gpu/crosshair_gl.py`](../crosshair_gpu/crosshair_gl.py) — SDF
  geometry (gap = centre→arm start, device pixels).
* [`research/cs2_crosshair_spec.py`](../research/cs2_crosshair_spec.py) — the
  machine-readable version of everything above.
