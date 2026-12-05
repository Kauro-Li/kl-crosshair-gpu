#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build ``assets/spray_patterns.json`` from the DMarket CS2 spray-pattern article.

Build-time tool only (Pillow + numpy, never imported at runtime).

The article (https://dmarket.com/blog/csgo-spray-patterns/) embeds one animated GIF
per weapon.  Every GIF has the same editorial layout:

    +------------------+----------------------------+----------------------------+
    |                  |        SPRAY PATTERN       |     RECOIL COMPENSATION    |
    |   weapon render  |  (dark grey board, grid)   |  (dark grey board, grid)   |
    |                  |  bullet holes = red/orange |  orange compensation path  |
    +------------------+----------------------------+----------------------------+

Bullet holes appear one at a time, shot after shot, and stay put, so the fully
drawn board at the "peak" frame is the complete spray pattern.

Extraction pipeline (per GIF)
-----------------------------
1. Locate the two boards.  Everything that is not page background (near-black gutter,
   dark border or the green artwork diagonal) is foreground; the two large solid
   rectangles are the boards, trimmed to their flat-grey interior.  Several probe
   frames vote, because in a few GIFs an animated divider merges both boards.  The
   SPRAY PATTERN board is the left one.
2. Colour mask: bullet holes are strongly red/orange dominant, while the board, the
   grid, the watermark and the shot-counter text are neutral grey -> the simple test
   ``r - g >= 45 and r - b >= 60`` isolates holes from all chrome.
3. Per-pixel first-appearance time: for every hole pixel, the first frame in which it
   became red/orange.  Bullets are fired one at a time, so this timestamp *is* the shot
   number of that hole.
4. Holes on the completed board (the frame where the pattern is fullest) are split into
   single holes: a blob whose pixels appeared in several separate "appearance moments"
   holds several overlapping holes (Glock, G3SG1, SCAR-20, LMG clusters).  The number of
   holes is taken from how often the *whole* board grew, apportioned over the blobs by
   those moments, and each blob is split with 2-D k-means.
5. Shot order = median first-appearance time of each hole, with holes that share a
   timestamp chained nearest-neighbour so the path stays continuous.  Shot 1 is the hole
   already present in frame 0 (the GIF starts right after the first shot).
6. Normalisation: shot 1 -> (0, 0), image y is flipped (+y = up), the whole pattern is
   scaled so ``max(|x|, |y|) == 1000``.  Raw pixel coordinates are kept in the
   side-car report for debugging.

Weapons whose article text says there is no automatic spray pattern (AWP, SSG 08,
Nova, MAG-7, Sawed-Off) get an empty path plus a note.

Outputs
-------
* ``assets/spray_patterns.json``      - the dataset consumed by ``crosshair_gpu/spray.py``
* ``tools/spray_preview/<id>.png``    - numbered holes + ordered polyline, for eyeballing
* ``tools/spray_preview/_contact_sheet.png`` - all patterns at a glance
* ``tools/spray_preview/extraction_report.json`` - raw pixels + diagnostics per weapon
* ``tools/spray_src/``                - cached article HTML + source GIFs

Usage
-----
    python tools/extract_spray_patterns.py                 # full build
    python tools/extract_spray_patterns.py --only ak47 m4a4 --verbose
    python tools/extract_spray_patterns.py --no-download   # use the cached GIFs
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import deque
from datetime import datetime, timezone

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# --------------------------------------------------------------------------------------
# paths / constants
# --------------------------------------------------------------------------------------

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS_DIR)
SRC_DIR = os.path.join(TOOLS_DIR, "spray_src")
PREVIEW_DIR = os.path.join(TOOLS_DIR, "spray_preview")
ARTICLE_HTML = os.path.join(SRC_DIR, "_article.html")
ASSETS_DIR = os.path.join(ROOT, "assets")
OUT_JSON = os.path.join(ASSETS_DIR, "spray_patterns.json")
REPORT_JSON = os.path.join(PREVIEW_DIR, "extraction_report.json")

ARTICLE_URL = "https://dmarket.com/blog/csgo-spray-patterns/"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)

# id, name, magazine size (CS2), article heading, gif file (relative to ARTICLE_URL)
WEAPONS = [
    ("glock", "Glock-18", 20, "Glock-18", "csgo_glock_18.gif"),
    ("usp_s", "USP-S", 12, "USP-S", "csgo_usp_s.gif"),
    ("p2000", "P2000", 13, "P2000", "csgo_p2000.gif"),
    ("p250", "P250", 13, "P250", "csgo_p250.gif"),
    ("deagle", "Desert Eagle", 7, "Desert Eagle", "csgo_Desert_eagle.gif"),
    ("dual_berettas", "Dual Berettas", 30, "Dual Berettas", "csgo_dual_berretas.gif"),
    ("tec9", "Tec-9", 18, "Tec-9", "csgo_tec_9.gif"),
    ("cz75", "CZ75-Auto", 12, "CZ75-Auto", "csgo_Cz75_auto.gif"),
    ("five_seven", "Five-SeveN", 20, "Five-SeveN", "csgo_five_seven.gif"),
    ("mac10", "MAC-10", 30, "MAC-10", "csgo_mac_10.gif"),
    ("mp9", "MP9", 30, "MP9", "csgo_mp9.gif"),
    ("mp7", "MP7", 30, "MP7", "csgo_MP7.gif"),
    ("ump45", "UMP-45", 25, "UMP-45", "csgo_ump_45.gif"),
    ("bizon", "PP-Bizon", 64, "PP-Bizon", "csgo_pp_bizon.gif"),
    ("p90", "P90", 50, "P90", "csgo_p90.gif"),
    ("mp5sd", "MP5-SD", 30, "MP5-SD", "mp5-sd.gif"),
    ("m249", "M249", 100, "M249", "csgo_m249.gif"),
    ("negev", "Negev", 150, "Negev", "csgo_negev.gif"),
    ("ak47", "AK-47", 30, "AK-47", "csgo_ak_47.gif"),
    ("m4a4", "M4A4", 30, "M4A4", "csgo_m4a4.gif"),
    ("m4a1s", "M4A1-S", 20, "M4A1-S", "csgo_m4a1_s.gif"),
    ("aug", "AUG", 30, "AUG", "csgo_aug.gif"),
    ("galil", "Galil AR", 35, "Galil AR", "csgo_galil_AR.gif"),
    ("sg553", "SG 553", 30, "SG 553", "csgo_sg_553.gif"),
    ("famas", "FAMAS", 25, "FAMAS", "csgo_Famas.gif"),
    ("g3sg1", "G3SG1", 20, "G3SG1", "csgo_G3SG1.gif"),
    ("ssg08", "SSG 08", 10, "SSG 08", "csgo_ssg_08.gif"),
    ("awp", "AWP", 10, "AWP", "csgo_AWP.gif"),
    ("scar20", "SCAR-20", 20, "SCAR-20", "csgo__scar_20.gif"),
    ("xm1014", "XM1014", 7, "XM1014", "csgo_XM1014.gif"),
    ("mag7", "MAG-7", 5, "MAG-7", "csgo_mag_7.gif"),
    ("nova", "Nova", 8, "Nova", "csgo_nova.gif"),
    ("sawedoff", "Sawed-Off", 7, "Sawed-Off", "csgo_sawed_off.gif"),
]

# article sections that explicitly state the weapon has no automatic spray
NO_SPRAY_RE = re.compile(
    r"no spray pattern|just single shots|no automatic firing|no single firing",
    re.I,
)

# tuning knobs
PANEL_TOL = 9           # +/- per channel tolerance when matching the board colour
DIFF_THR = 16           # per-pixel L1 change that counts as "something changed"
MIN_BLOB_PIX = 6        # smallest new-pixel blob that can be a bullet hole
DEDUPE_DIST = 2.0       # shots closer than this are considered duplicates
MAX_HOLES_PER_BLOB = 40 # safety cap when splitting a merged blob of holes


# --------------------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------------------


def _moments(tvals, gap=1):
    """Number of separate "appearance moments" in a pixel-time series."""
    if len(tvals) == 0:
        return 0
    u = np.unique(tvals)
    if len(u) == 0:
        return 0
    n = 1
    for i in range(1, len(u)):
        if u[i] - u[i - 1] > gap:
            n += 1
    return n


def _apportion(total, weights):
    """Distribute ``total`` over ``weights`` (largest remainder), at least 1 each."""
    n = len(weights)
    if n == 0:
        return []
    total = max(int(total), n)
    wsum = float(sum(weights)) or float(n)
    raw = [max(1.0, total * (w / wsum)) for w in weights]
    out = [int(np.floor(v)) for v in raw]
    rest = total - sum(out)
    order = sorted(range(n), key=lambda i: -(raw[i] - out[i]))
    i = 0
    while rest > 0 and n:
        out[order[i % n]] += 1
        rest -= 1
        i += 1
    while rest < 0:
        # too many: shrink the biggest allocations first
        j = int(np.argmax(out))
        if out[j] <= 1:
            break
        out[j] -= 1
        rest += 1
    return [min(v, MAX_HOLES_PER_BLOB) for v in out]


def _chain_equal_frames(shots):
    """Order shots that share an appearance frame along a continuous path.

    A blob that holds several holes can only be split geometrically, so several holes end
    up with the same timestamp; chaining them nearest-neighbour from the previous shot
    keeps the drawn path continuous instead of zig-zagging.
    """
    if len(shots) < 3:
        return shots
    ordered = []
    i = 0
    n = len(shots)
    while i < n:
        j = i
        while j < n and shots[j]["frame"] == shots[i]["frame"]:
            j += 1
        group = list(shots[i:j])
        if len(group) == 1:
            ordered.extend(group)
        else:
            remaining = list(group)
            if ordered:
                cur = (ordered[-1]["cx"], ordered[-1]["cy"])
            else:
                first = max(remaining, key=lambda s: s["cy"])
                remaining.remove(first)
                ordered.append(first)
                cur = (first["cx"], first["cy"])
            while remaining:
                nxt = min(
                    remaining,
                    key=lambda s: (s["cx"] - cur[0]) ** 2 + (s["cy"] - cur[1]) ** 2,
                )
                remaining.remove(nxt)
                ordered.append(nxt)
                cur = (nxt["cx"], nxt["cy"])
        i = j
    return ordered


def _global_steps(counts, start, peak):
    """Count how many times the drawn pattern grew (robust lower bound of the shot count)."""
    if not counts:
        return 0
    steps = 0
    run = None
    for t in range(max(0, start), min(peak, len(counts) - 1) + 1):
        c = counts[t]
        if run is None:
            run = c
            if c >= MIN_BLOB_PIX:
                steps += 1
            continue
        if c > run + 4:
            steps += 1
            run = c
        elif c > run:
            run = c
    return steps


def log(msg):
    sys.stdout.write(msg + "\n")
    sys.stdout.flush()


def runs_of(mask_1d, min_len=1):
    """Contiguous ``True`` runs of a 1-D boolean array -> [(start, end_inclusive), ...]."""
    runs = []
    start = None
    for i, v in enumerate(mask_1d.tolist()):
        if v:
            if start is None:
                start = i
        elif start is not None:
            runs.append((start, i - 1))
            start = None
    if start is not None:
        runs.append((start, len(mask_1d) - 1))
    return [r for r in runs if r[1] - r[0] + 1 >= min_len]


def label_components(mask):
    """4-connected component labelling (no scipy).  Returns list of dicts."""
    h, w = mask.shape
    seen = np.zeros((h, w), bool)
    comps = []
    ys, xs = np.nonzero(mask)
    todo = list(zip(ys.tolist(), xs.tolist()))
    for y0, x0 in todo:
        if seen[y0, x0]:
            continue
        q = deque([(y0, x0)])
        seen[y0, x0] = True
        pix = []
        while q:
            y, x = q.popleft()
            pix.append((y, x))
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                yy, xx = y + dy, x + dx
                if 0 <= yy < h and 0 <= xx < w and mask[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    q.append((yy, xx))
        pix_arr = np.array(pix, dtype=np.int32)
        ys_c = pix_arr[:, 0]
        xs_c = pix_arr[:, 1]
        bw = int(xs_c.max() - xs_c.min() + 1)
        bh = int(ys_c.max() - ys_c.min() + 1)
        comps.append(
            {
                "area": len(pix),
                "cx": float(xs_c.mean()),
                "cy": float(ys_c.mean()),
                "x0": int(xs_c.min()),
                "x1": int(xs_c.max()),
                "y0": int(ys_c.min()),
                "y1": int(ys_c.max()),
                "w": bw,
                "h": bh,
                "fill": len(pix) / float(bw * bh),
            }
        )
    return comps


def kmeans_centres(points, k, iters=22):
    """Cheap Lloyd k-means in 2-D (no scipy).  ``points`` is (N, 2) float."""
    pts = np.asarray(points, dtype=np.float64)
    n = len(pts)
    if k <= 1 or n <= k:
        return pts.mean(axis=0, keepdims=True)
    centred = pts - pts.mean(axis=0)
    try:
        _u, _s, vt = np.linalg.svd(centred, full_matrices=False)
        axis = vt[0]
    except np.linalg.LinAlgError:
        axis = np.array([1.0, 0.0])
    proj = centred @ axis
    order = np.argsort(proj)
    pick = np.linspace(0, n - 1, k).round().astype(int)
    centres = pts[order[pick]].copy()
    for _ in range(iters):
        d = ((pts[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)
        lab = d.argmin(axis=1)
        new = centres.copy()
        for j in range(k):
            sel = lab == j
            if np.any(sel):
                new[j] = pts[sel].mean(axis=0)
        if np.allclose(new, centres, atol=0.05):
            centres = new
            break
        centres = new
    return centres


# --------------------------------------------------------------------------------------
# fetching / downloading
# --------------------------------------------------------------------------------------


def http_get(url, timeout=90):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "identity",
            "Referer": ARTICLE_URL,
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def ensure_article(force=False):
    if force or not os.path.isfile(ARTICLE_HTML) or os.path.getsize(ARTICLE_HTML) < 20000:
        os.makedirs(SRC_DIR, exist_ok=True)
        log("fetching %s" % ARTICLE_URL)
        html = http_get(ARTICLE_URL).decode("utf-8", "replace")
        with open(ARTICLE_HTML, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(html)
    with open(ARTICLE_HTML, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def parse_article(html):
    """-> ({heading: {"gif", "alt", "note"}}, [heading, ...]) in document order."""
    h3 = list(re.finditer(r'<h3 id="[^"]*">\s*([^<]+?)\s*</h3>', html))
    out = {}
    order = []
    for i, m in enumerate(h3):
        heading = re.sub(r"\s+", " ", m.group(1)).strip()
        end = h3[i + 1].start() if i + 1 < len(h3) else len(html)
        chunk = html[m.end():end]
        img = re.search(r'<img\s+src="([^"]+?\.gif)"[^>]*?(?:alt="([^"]*)")?[^>]*>', chunk)
        note = ""
        if img:
            before = chunk[: img.start()]
            # the spray description sits between the "... Spray Pattern" heading and
            # the image; it can be a <p> or a <ul><li> list (FAMAS uses a list)
            tail = before
            spl = list(re.finditer(r"<h4[^>]*>[^<]*spray pattern[^<]*</h4>", before, re.I))
            if spl:
                tail = before[spl[-1].end():]
            text = re.sub(r"<[^>]+>", " ", tail)
            text = re.sub(r"&[a-z]+;", " ", text)
            note = re.sub(r"\s+", " ", text).strip()
        out[heading] = {
            "gif": img.group(1) if img else "",
            "alt": (img.group(2) or "") if img else "",
            "note": note,
        }
        order.append(heading)
    return out, order


def download_gifs(found, verbose=False):
    """Make sure every referenced GIF is cached in ``tools/spray_src``."""
    os.makedirs(SRC_DIR, exist_ok=True)
    ok = True
    for wid, name, mag, heading, gif in WEAPONS:
        local = os.path.join(SRC_DIR, gif)
        if os.path.isfile(local) and os.path.getsize(local) > 5000:
            if verbose:
                log("  cached %s (%d bytes)" % (gif, os.path.getsize(local)))
            continue
        url = ARTICLE_URL + gif
        try:
            data = http_get(url)
        except Exception as exc:  # noqa: BLE001 - build tool, keep going
            log("  !! download failed for %s: %s" % (gif, exc))
            ok = False
            continue
        if len(data) < 1000:
            log("  !! download too small for %s (%d bytes)" % (gif, len(data)))
            ok = False
            continue
        with open(local, "wb") as fh:
            fh.write(data)
        log("  downloaded %s (%d bytes)" % (gif, len(data)))
        time.sleep(0.15)
    return ok


# --------------------------------------------------------------------------------------
# GIF decoding
# --------------------------------------------------------------------------------------


def load_frames(path):
    """Decode a GIF into a list of composited RGB uint8 arrays."""
    im = Image.open(path)
    frames = []
    try:
        n = int(getattr(im, "n_frames", 1))
    except Exception:  # noqa: BLE001
        n = 1
    for i in range(n):
        im.seek(i)
        frames.append(np.asarray(im.convert("RGB"), dtype=np.uint8).copy())
    im.close()
    if not frames:
        im = Image.open(path)
        frames = [np.asarray(im.convert("RGB"), dtype=np.uint8).copy()]
    return frames


# --------------------------------------------------------------------------------------
# board (panel) detection
# --------------------------------------------------------------------------------------


def modal_board_colour(frame):
    """Most common flat mid-grey colour in the right-hand part of the frame."""
    h, w = frame.shape[:2]
    region = frame[:, int(w * 0.34):, :]
    flat = np.ascontiguousarray(region.reshape(-1, 3))
    colours, counts = np.unique(flat, axis=0, return_counts=True)
    order = np.argsort(-counts)
    for idx in order[:60]:
        c = colours[idx].astype(np.int16)
        n = int(counts[idx])
        if n < 1000:
            break
        if int(c.max()) - int(c.min()) > 10:
            continue
        mean = float(c.mean())
        if not (52.0 <= mean <= 152.0):
            continue
        return c, n
    return None, 0


def refine_board_rect(frame, box, colour):
    """Trim a foreground component down to the flat-grey board interior."""
    if colour is None:
        return box
    x0, y0, x1, y1 = [int(v) for v in box]
    sub = frame[y0:y1 + 1, x0:x1 + 1]
    m = (np.abs(sub.astype(np.int16) - colour) <= PANEL_TOL).all(axis=2)
    hh, ww = m.shape
    if hh < 40 or ww < 40:
        return box
    colfrac = m.sum(axis=0) / float(hh)
    rowfrac = m.sum(axis=1) / float(ww)
    kern = np.ones(5) / 5.0
    cs = np.convolve(colfrac, kern, mode="same")
    rs = np.convolve(rowfrac, kern, mode="same")
    cols = np.nonzero(cs >= 0.55 * cs.max())[0]
    rows = np.nonzero(rs >= 0.55 * rs.max())[0]
    if not len(cols) or not len(rows):
        return box
    nx0, nx1 = x0 + int(cols.min()), x0 + int(cols.max())
    ny0, ny1 = y0 + int(rows.min()), y0 + int(rows.max())
    if nx1 - nx0 < 70 or ny1 - ny0 < 70:
        return box
    return (nx0, ny0, nx1, ny1)


def board_mask(frame):
    """Foreground of the editorial board area: everything that is not page background.

    The page background behind the boards is either near-black (a dark frame/gutter),
    a very dark grey border, or the saturated green diagonal of the left artwork.
    Everything else (board interior, grid, watermark, bullet holes) is foreground.
    """
    a = frame.astype(np.int16)
    mx = a.max(axis=2)
    r = a[:, :, 0]
    g = a[:, :, 1]
    b = a[:, :, 2]
    dark = mx <= 55
    greenish = ((g - r) >= 18) & (g >= 55) & ((g - b) >= 15)
    return ~(dark | greenish)


def detect_panels(frame):
    """Locate the two grey boards -> ([(x0, y0, x1, y1), ...], meta) left to right."""
    h, w = frame.shape[:2]
    colour, _ = modal_board_colour(frame)
    fg = board_mask(frame)
    fg[:, : int(w * 0.30)] = False        # boards never start in the weapon artwork
    fg[:, int(w * 0.995):] = False
    comps = label_components(fg)
    cands = []
    for c in comps:
        if c["area"] < 6000 or c["w"] < 70 or c["h"] < 70:
            continue
        if c["fill"] < 0.55:             # boards are solid rectangles
            continue
        cands.append(c)
    meta = {
        "board_colour": colour.tolist() if colour is not None else None,
        "candidates": [
            [c["x0"], c["y0"], c["x1"], c["y1"], c["area"]] for c in sorted(cands, key=lambda c: c["x0"])
        ],
    }
    cands.sort(key=lambda c: c["x0"])
    # prefer a side-by-side pair of equally sized boards
    best = None
    best_score = -1.0
    for i in range(len(cands)):
        for j in range(i + 1, len(cands)):
            a1, a2 = cands[i], cands[j]
            gap = a2["x0"] - a1["x1"]
            if gap < -6 or gap > 140:
                continue
            if abs(a1["w"] - a2["w"]) > 0.30 * max(a1["w"], a2["w"]):
                continue
            if abs(a1["h"] - a2["h"]) > 0.40 * max(a1["h"], a2["h"]):
                continue
            score = float(a1["area"] + a2["area"])
            if score > best_score:
                best_score = score
                best = (a1, a2)
    if best is None:
        if cands:
            c = max(cands, key=lambda c: c["area"])
            meta["pair"] = False
            box = (c["x0"], c["y0"], c["x1"], c["y1"])
            return [refine_board_rect(frame, box, colour)], meta
        meta["pair"] = False
        return [], meta
    meta["pair"] = True
    meta["gap"] = int(best[1]["x0"] - best[0]["x1"])
    boxes = []
    for c in best:
        boxes.append(refine_board_rect(frame, (c["x0"], c["y0"], c["x1"], c["y1"]), colour))
    return boxes, meta


def _box_key(box, quantum=8):
    return tuple(int(v // quantum) for v in box)


def locate_spray_board(frames):
    """Pick the SPRAY PATTERN board (left board) using several probe frames.

    Board detection is run on a handful of frames because in some GIFs the two boards
    are joined into a single foreground component on a few frames (an animated divider
    or glow bridges them).  Results with two separate boards win.
    """
    n = len(frames)
    probes = sorted({0, n // 4, n // 2, (3 * n) // 4, max(0, n - 1)})
    pair_votes = {}
    single_votes = {}
    merged = None
    metas = []
    for i in probes:
        panels, meta = detect_panels(frames[i])
        metas.append({"probe": i, "panels": panels, "pair": meta.get("pair")})
        if len(panels) >= 2:
            key = _box_key(panels[0])
            pair_votes.setdefault(key, [0, panels[0]])[0] += 1
        elif len(panels) == 1:
            box = panels[0]
            w = box[2] - box[0] + 1
            h = box[3] - box[1] + 1
            if w / float(max(h, 1)) <= 1.10:
                key = _box_key(box)
                single_votes.setdefault(key, [0, box])[0] += 1
            else:
                if merged is None or (box[2] - box[0]) > (merged[2] - merged[0]):
                    merged = box
    if pair_votes:
        box = max(pair_votes.values(), key=lambda v: v[0])[1]
        return box, {"mode": "pair", "votes": len(pair_votes), "metas": metas}
    if single_votes:
        box = max(single_votes.values(), key=lambda v: v[0])[1]
        return box, {"mode": "single", "votes": len(single_votes), "metas": metas}
    if merged is not None:
        # both boards fused into one rectangle: split it in half at the divider
        x0, y0, x1, y1 = [int(v) for v in merged]
        width = x1 - x0 + 1
        cut = x0 + width // 2
        return (x0, y0, cut - 2, y1), {"mode": "split", "merged": merged, "metas": metas}
    return None, {"mode": "none", "metas": metas}


def panel_fallback(frame):
    """Sensible guess when board detection fails (layout is very consistent)."""
    h, w = frame.shape[:2]
    x0 = int(w * 0.37)
    x1 = int(w * 0.63)
    y0 = int(h * 0.18)
    y1 = int(h * 0.93)
    return (x0, y0, x1, y1)


# --------------------------------------------------------------------------------------
# hole detection
# --------------------------------------------------------------------------------------


def hole_mask(frame):
    """True where the pixel is a red/orange bullet hole (strongly red dominant)."""
    a = frame.astype(np.int16)
    r = a[:, :, 0]
    g = a[:, :, 1]
    b = a[:, :, 2]
    return (r >= 70) & ((r - g) >= 45) & ((r - b) >= 60)


def saturated_mask(frame):
    """Fallback hole mask: strongly saturated, non-green, non-blue pixel."""
    a = frame.astype(np.int16)
    mx = a.max(axis=2)
    mn = a.min(axis=2)
    r = a[:, :, 0]
    g = a[:, :, 1]
    return ((mx - mn) >= 70) & (r >= 70) & (r >= g)


def blob_shots(mask):
    """Components of a boolean mask that look like bullet holes."""
    out = []
    for c in label_components(mask):
        if c["area"] < MIN_BLOB_PIX:
            continue
        if c["w"] > 26 or c["h"] > 26:      # too big: not a single hole
            continue
        if c["fill"] < 0.38:                # thin strokes (counter digits) are not holes
            continue
        out.append(c)
    return out


# --------------------------------------------------------------------------------------
# per-GIF analysis
# --------------------------------------------------------------------------------------


def analyse_gif(path, verbose=False):
    """Extract ordered bullet holes from one spray-pattern GIF.

    Returns a dict with raw pixel bullets, diagnostics and a confidence score.
    """
    info = {
        "frames": 0,
        "size": None,
        "panel": None,
        "panel_meta": {},
        "fallback_panel": False,
        "peak_frame": 0,
        "peak_pixels": 0,
        "mask_kind": "red",
        "events": 0,
        "warnings": [],
    }
    frames = load_frames(path)
    n = len(frames)
    info["frames"] = n
    info["size"] = [int(frames[0].shape[1]), int(frames[0].shape[0])]

    # ---- 1. boards ---------------------------------------------------------------
    box, board_meta = locate_spray_board(frames)
    info["panel_meta"] = board_meta
    if box is None:
        box = panel_fallback(frames[0])
        info["fallback_panel"] = True
        info["boards_found"] = 0
        info["warnings"].append("board auto-detection failed, used fallback box")
    else:
        info["boards_found"] = 2 if board_meta.get("mode") == "pair" else 1
        if board_meta.get("mode") in ("single", "split"):
            info["warnings"].append("only one board found (%s)" % board_meta.get("mode"))

    x0, y0, x1, y1 = [int(v) for v in box]
    # inset by two pixels to stay clear of the board border
    x0, y0, x1, y1 = x0 + 2, y0 + 2, x1 - 2, y1 - 2
    if x1 - x0 < 40 or y1 - y0 < 40:
        box = panel_fallback(frames[0])
        x0, y0, x1, y1 = [int(v) for v in box]
        info["fallback_panel"] = True
        info["warnings"].append("degenerate board box, used fallback box")
    info["panel"] = [int(x0), int(y0), int(x1), int(y1)]

    crops = [f[y0:y1 + 1, x0:x1 + 1, :] for f in frames]

    # ---- 2. hole masks -----------------------------------------------------------
    masks = [hole_mask(c) for c in crops]
    counts = [int(m.sum()) for m in masks]
    if max(counts) < 40:
        masks = [saturated_mask(c) for c in crops]
        counts = [int(m.sum()) for m in masks]
        info["mask_kind"] = "saturation"
        info["warnings"].append("red-dominant mask empty, used saturation fallback")
    info["peak_pixels"] = int(max(counts))

    # ---- 3. completion frame -----------------------------------------------------
    peak = int(np.argmax(counts))
    # walk forward while the pattern is (nearly) complete, so a trailing hold is fine
    top = max(counts)
    if top > 0:
        for i in range(peak, n):
            if counts[i] >= 0.97 * top:
                peak = i
    info["peak_frame"] = peak
    info["count_trace"] = counts

    # some GIFs open with a "poster" frame that already shows the finished pattern
    # (MP5-SD does); the real drawing then starts from an empty board.  Detect that so
    # the poster frame is not mistaken for shot number one.
    start = 0
    early = min(n, max(4, n // 10))
    for i in range(early):
        if counts[i] <= MIN_BLOB_PIX:
            start = i
    info["start_frame"] = start

    # ---- 4. event timeline (cross-check + fallback) ------------------------------
    events = []
    prev = masks[start]
    prev_crops = crops[start].astype(np.int16)
    for t in range(start + 1, max(peak, start + 1) + 1):
        cur = masks[t]
        diff = np.abs(crops[t].astype(np.int16) - prev_crops).sum(axis=2) > DIFF_THR
        new = cur & diff & ~prev
        if new.sum() >= MIN_BLOB_PIX:
            for b in blob_shots(new):
                events.append({"cx": b["cx"], "cy": b["cy"], "frame": t, "area": b["area"]})
        prev, prev_crops = cur, crops[t].astype(np.int16)
    info["events"] = len(events)

    # ---- 5. holes on the completed board ----------------------------------------
    # Positions come from the fully drawn board (clean, well centred even when holes
    # touch); the shooting order comes from the first frame each hole pixel appears.
    peak_mask = masks[peak]
    first_t = np.full(peak_mask.shape, -1, np.int16)
    for t in range(peak, start - 1, -1):
        first_t[masks[t]] = t
    have_time = first_t >= 0

    comps = []
    for c in label_components(peak_mask & have_time):
        if c["area"] < MIN_BLOB_PIX:
            continue
        if c["fill"] < 0.30:
            continue
        comps.append(c)
    info["components"] = len(comps)
    if not comps:
        info["raw_bullets"] = []
        info["shot_frames"] = []
        info["shot_areas"] = []
        info["panel_crop_shape"] = [int(crops[0].shape[1]), int(crops[0].shape[0])]
        info["peak_crop"] = crops[peak].copy()
        info["warnings"].append("no bullet holes on the completed board")
        return info

    # label map for quick per-component pixel lookups
    label_map = np.zeros(peak_mask.shape, np.int32)
    for idx, c in enumerate(comps):
        label_map[c["y0"]:c["y1"] + 1, c["x0"]:c["x1"] + 1][
            peak_mask[c["y0"]:c["y1"] + 1, c["x0"]:c["x1"] + 1]
        ] = idx + 1
    ys_all, xs_all = np.nonzero(peak_mask & have_time)
    labels_all = label_map[ys_all, xs_all]
    times_all = first_t[ys_all, xs_all]

    # How many holes does each blob stand for?  Holes are drawn one shot at a time, so a
    # blob's pixels come into existence in a series of "appearance moments".  Falling back
    # on that time structure (instead of pure area) keeps heavily overlapping patterns
    # (Glock, G3SG1, SCAR-20 ...) from collapsing into a single point.
    weights = []
    comp_times = []
    for idx in range(len(comps)):
        sel = labels_all == (idx + 1)
        comp_times.append(times_all[sel])
        weights.append(_moments(comp_times[-1], 1))
    # total shot count = number of times the whole board grew (robust, area based ...)
    total = _global_steps(counts, start, peak)
    total = max(total, len(comps))
    counts_per_comp = _apportion(total, weights)
    info["holes_per_blob_max"] = max(weights) if weights else 1

    shots = []
    for idx, c in enumerate(comps):
        sel = labels_all == (idx + 1)
        pts = np.stack([xs_all[sel], ys_all[sel]], axis=1).astype(np.float64)
        tvals = times_all[sel]
        k = int(counts_per_comp[idx])
        if k <= 1 or len(pts) < k * 3:
            groups = [np.ones(len(pts), bool)]
        else:
            centres = kmeans_centres(pts, k)
            d = ((pts[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)
            lab = d.argmin(axis=1)
            groups = [lab == j for j in range(len(centres))]
        for g in groups:
            if not np.any(g):
                continue
            cx, cy = pts[g].mean(axis=0)
            frame = int(np.median(tvals[g]))
            shots.append(
                {
                    "cx": float(cx),
                    "cy": float(cy),
                    "frame": frame,
                    "area": int(np.sum(g)),
                    "split_of": int(k),
                }
            )

    info["split_components"] = sum(1 for s in shots if s["split_of"] > 1)
    info["total_target"] = int(total)
    info["global_steps"] = int(total)

    # cross-check the hole count against the frame-difference event count
    if events:
        info["event_ratio"] = round(len(shots) / float(len(events)), 2)

    # ---- 6. order, dedupe -------------------------------------------------------
    shots.sort(key=lambda s: (s["frame"], s["cy"], s["cx"]))
    shots = _chain_equal_frames(shots)
    deduped = []
    dupes = 0
    for s in shots:
        if any(
            ((s["cx"] - k["cx"]) ** 2 + (s["cy"] - k["cy"]) ** 2) ** 0.5 < DEDUPE_DIST
            for k in deduped
        ):
            dupes += 1
            continue
        deduped.append(s)
    info["duplicates_removed"] = dupes
    if dupes:
        info["warnings"].append("%d duplicate shot(s) removed" % dupes)

    # how much of the pattern appeared in a single frame? (a lot == ambiguous order)
    frames = [s["frame"] for s in deduped]
    if frames:
        vals, cnts = np.unique(np.array(frames), return_counts=True)
        biggest = int(cnts.max())
        info["max_simultaneous"] = biggest
        if biggest >= max(3, int(0.25 * len(frames))):
            info["warnings"].append("%d holes appear in one frame (order ambiguous)" % biggest)

    info["raw_bullets"] = [[round(s["cx"], 2), round(s["cy"], 2)] for s in deduped]
    info["shot_frames"] = [s["frame"] for s in deduped]
    info["shot_areas"] = [s["area"] for s in deduped]
    info["panel_crop_shape"] = [int(crops[0].shape[1]), int(crops[0].shape[0])]
    info["peak_crop"] = crops[peak].copy()
    return info


# --------------------------------------------------------------------------------------
# normalisation + sanity checks
# --------------------------------------------------------------------------------------


def normalise(raw):
    """shot1 -> (0,0), +y up, max |coordinate| == 1000."""
    if not raw:
        return []
    x1, y1 = raw[0]
    pts = [[float(x - x1), float(y1 - y)] for (x, y) in raw]
    ext = max(max(abs(p[0]), abs(p[1])) for p in pts)
    if ext <= 0:
        return [[0.0, 0.0] for _ in pts]
    k = 1000.0 / ext
    return [[round(p[0] * k, 2), round(p[1] * k, 2)] for p in pts]


def sanity(raw, mag):
    """Numeric health checks -> (score, checks dict)."""
    checks = {}
    n = len(raw)
    checks["count"] = n
    if n == 0:
        return 0, checks, "no bullet hole detected in the spray-pattern board"

    ys = [p[1] for p in raw]
    checks["y_start"] = round(ys[0], 1)
    checks["y_end"] = round(ys[-1], 1)

    # 1. does the crosshair climb (image y decreases) during the first shots?
    k = min(8, n - 1)
    if k >= 3:
        climb = sum(ys[i + 1] - ys[i] for i in range(k)) / float(k)
        checks["first_shots_dy"] = round(climb, 2)
        checks["climbs_up"] = climb < 0
    else:
        checks["first_shots_dy"] = None
        checks["climbs_up"] = None

    # 2. does the pattern end above where it started?
    checks["ends_higher"] = ys[-1] < ys[0]

    # 3. spread + duplicate detection
    xs = [p[0] for p in raw]
    checks["bbox"] = [round(min(xs), 1), round(min(ys), 1), round(max(xs), 1), round(max(ys), 1)]
    checks["max_extent_px"] = round(max(max(xs) - min(xs), max(ys) - min(ys)), 1)

    # 4. shot count vs magazine
    ratio = n / float(mag)
    checks["count_vs_mag"] = round(ratio, 2)

    score = 0
    if n >= 8:
        score += 1
    elif n >= 4:
        score += 0.5
    if 0.4 <= ratio <= 1.35:
        score += 1
    if checks["climbs_up"] is True:
        score += 1
    if checks["max_extent_px"] >= 40:
        score += 1
    if checks["ends_higher"]:
        score += 0.5
    return score, checks, None


def confidence_from(score, n, mag, warnings):
    if n == 0:
        return "low"
    if score >= 3.5 and n >= 10 and not warnings:
        return "high"
    if score >= 2.0:
        return "medium"
    return "low"


# --------------------------------------------------------------------------------------
# previews
# --------------------------------------------------------------------------------------


def get_font(size):
    try:
        return ImageFont.load_default(size=size)
    except Exception:  # noqa: BLE001 - older Pillow
        return ImageFont.load_default()


def draw_preview(info, wid, name, bullets, norm, checks, confidence, out_path):
    crop = info["peak_crop"]
    h, w = crop.shape[:2]
    scale = 2
    canvas = Image.fromarray(crop).resize((w * scale, h * scale), Image.NEAREST).convert("RGB")
    dr = ImageDraw.Draw(canvas)
    font = get_font(13)
    small = get_font(11)

    pts = [(p[0] * scale, p[1] * scale) for p in bullets]
    if len(pts) > 1:
        dr.line(pts, fill=(60, 230, 120), width=2)
    for i, (px, py) in enumerate(pts):
        colour = (255, 255, 255) if i else (80, 255, 255)
        dr.ellipse([px - 5, py - 5, px + 5, py + 5], outline=colour, width=1)
        if i == 0:
            dr.ellipse([px - 9, py - 9, px + 9, py + 9], outline=(80, 255, 255), width=2)
        if i % 2 == 0 or len(pts) <= 20:
            dr.text((px + 6, py - 12), str(i + 1), fill=(255, 240, 140), font=small)

    head = "%s  (%s)  shots=%d" % (name, wid, len(pts))
    foot = "conf=%s  climb=%s  mag-ratio=%s" % (
        confidence,
        checks.get("climbs_up"),
        checks.get("count_vs_mag"),
    )
    dr.rectangle([0, 0, w * scale, 16], fill=(0, 0, 0))
    dr.text((3, 2), head, fill=(255, 255, 255), font=font)
    dr.rectangle([0, h * scale - 16, w * scale, h * scale], fill=(0, 0, 0))
    dr.text((3, h * scale - 15), foot, fill=(180, 220, 255), font=small)
    canvas.save(out_path)


def contact_sheet(entries, out_path, cell_w=260, cell_h=180):
    cols = 7
    rows = (len(entries) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), (18, 18, 20))
    dr = ImageDraw.Draw(sheet)
    font = get_font(12)
    for i, e in enumerate(entries):
        cx = (i % cols) * cell_w
        cy = (i // cols) * cell_h
        sub_w, sub_h = cell_w - 8, cell_h - 26
        pts = e["norm"]
        dr.rectangle([cx + 2, cy + 2, cx + cell_w - 3, cy + cell_h - 3], outline=(60, 60, 66))
        dr.text((cx + 6, cy + 4), "%s (%d) %s" % (e["name"], len(pts), e["confidence"][:1].upper()), fill=(230, 230, 235), font=font)
        if len(pts) < 2:
            dr.text((cx + 6, cy + sub_h // 2), "no pattern", fill=(120, 120, 130), font=font)
            continue
        # fit the pattern into the cell: x in [-1000,1000], y in [-1000,1000]
        ox = cx + cell_w / 2.0
        oy = cy + 22 + sub_h / 2.0
        sx = sub_w / 2000.0
        sy = sub_h / 2000.0
        s = min(sx, sy)
        mapped = [(ox + p[0] * s, oy - p[1] * s) for p in pts]
        if len(mapped) > 1:
            dr.line(mapped, fill=(70, 220, 120), width=1)
        for j, (mx, my) in enumerate(mapped):
            colour = (60, 255, 255) if j == 0 else (255, 170, 60)
            dr.ellipse([mx - 1.5, my - 1.5, mx + 1.5, my + 1.5], fill=colour)
    sheet.save(out_path)


# --------------------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------------------


def validate_dataset(payload, path):
    """Self-check of the written dataset.  Returns a list of problem strings."""
    problems = []
    weapons = payload.get("weapons", {})
    meta = payload.get("meta", {})
    for key in ("source", "generated", "method", "units"):
        if key not in meta:
            problems.append("meta is missing %r" % key)
    expected = [w[0] for w in WEAPONS]
    for wid in expected:
        if wid not in weapons:
            problems.append("missing weapon %r" % wid)
    for wid, w in weapons.items():
        for key in ("name", "mag", "bullets", "confidence", "source"):
            if key not in w:
                problems.append("%s: missing key %r" % (wid, key))
        if w.get("confidence") not in ("high", "medium", "low"):
            problems.append("%s: bad confidence %r" % (wid, w.get("confidence")))
        bl = w.get("bullets") or []
        if not bl:
            if "note" not in w:
                problems.append("%s: empty bullets without a note" % wid)
            continue
        if len(bl) < 5:
            problems.append("%s: only %d bullets" % (wid, len(bl)))
        if abs(bl[0][0]) > 1e-6 or abs(bl[0][1]) > 1e-6:
            problems.append("%s: shot 1 is not at the origin (%r)" % (wid, bl[0]))
        ext = max(max(abs(p[0]), abs(p[1])) for p in bl)
        if abs(ext - 1000.0) > 1.0:
            problems.append("%s: max extent %.1f != 1000" % (wid, ext))
        seen = set()
        for p in bl:
            key = (round(p[0], 1), round(p[1], 1))
            if key in seen:
                problems.append("%s: duplicate point %r" % (wid, key))
                break
            seen.add(key)
        if w["mag"] < 1:
            problems.append("%s: bad mag" % wid)
    # reload from disk to prove the file is valid JSON
    try:
        with open(path, "r", encoding="utf-8") as fh:
            reloaded = json.load(fh)
    except Exception as exc:  # noqa: BLE001
        problems.append("reload failed: %s" % exc)
        return problems
    non_empty = sum(1 for w in reloaded.get("weapons", {}).values() if w.get("bullets"))
    if non_empty <= 20:
        problems.append("only %d weapons with bullets (need > 20)" % non_empty)
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build assets/spray_patterns.json from the DMarket article.")
    ap.add_argument("--only", nargs="*", default=None, help="restrict to these weapon ids")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--no-download", action="store_true", help="use cached GIFs only")
    ap.add_argument("--refetch", action="store_true", help="re-download the article HTML")
    ap.add_argument("--allow-empty", action="store_true", help="debug: keep weapons with no holes")
    args = ap.parse_args(argv)

    os.makedirs(SRC_DIR, exist_ok=True)
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    os.makedirs(ASSETS_DIR, exist_ok=True)

    html = ensure_article(force=args.refetch)
    found, order = parse_article(html)
    log("article: %d weapon sections parsed from %s" % (len(order), ARTICLE_URL))

    if not args.no_download:
        log("downloading source GIFs ...")
        download_gifs(found, verbose=args.verbose)

    wanted = set(args.only) if args.only else None
    weapons = {}
    report = {"generated": None, "source": ARTICLE_URL, "weapons": {}}
    contact = []
    summary = []

    for wid, name, mag, heading, gif in WEAPONS:
        if wanted is not None and wid not in wanted:
            continue
        path = os.path.join(SRC_DIR, gif)
        art = found.get(heading, {"gif": gif, "note": "", "alt": ""})
        note = art.get("note", "")
        no_spray = bool(NO_SPRAY_RE.search(note))
        entry = {
            "name": name,
            "mag": int(mag),
            "bullets": [],
            "confidence": "low",
            "source": ARTICLE_URL,
        }
        rec = {"name": name, "gif": gif, "heading_found": heading in found, "note": note}
        if not os.path.isfile(path):
            entry["note"] = "source GIF missing (%s)" % gif
            rec["error"] = "gif missing"
            weapons[wid] = entry
            summary.append((wid, name, 0, "low", "gif missing"))
            continue
        try:
            info = analyse_gif(path, verbose=args.verbose)
        except Exception as exc:  # noqa: BLE001 - never lose the whole run
            entry["note"] = "extraction failed: %s" % exc
            rec["error"] = repr(exc)
            weapons[wid] = entry
            summary.append((wid, name, 0, "low", "error %s" % exc))
            log("  !! %-13s CRASH %s" % (wid, exc))
            continue

        raw = info["raw_bullets"]
        score, checks, hard_note = sanity(raw, mag)
        conf = confidence_from(score, len(raw), mag, info["warnings"])
        norm = normalise(raw)

        rec.update(
            {
                "frames": info["frames"],
                "size": info["size"],
                "panel": info["panel"],
                "panel_crop_shape": info["panel_crop_shape"],
                "panel_meta": info["panel_meta"],
                "fallback_panel": info["fallback_panel"],
                "peak_frame": info["peak_frame"],
                "start_frame": info.get("start_frame", 0),
                "peak_pixels": info["peak_pixels"],
                "mask_kind": info["mask_kind"],
                "events": info["events"],
                "components": info.get("components", 0),
                "global_steps": info.get("global_steps", 0),
                "holes_per_blob_max": info.get("holes_per_blob_max", 1),
                "warnings": info["warnings"],
                "checks": checks,
                "score": score,
                "confidence": conf,
                "raw_pixels": raw,
                "normalized": norm,
                "shot_frames": info["shot_frames"],
                "shot_areas": info["shot_areas"],
                "count_trace_peak": max(info.get("count_trace") or [0]),
                "no_spray_per_article": no_spray,
            }
        )

        if no_spray and not args.allow_empty:
            # The article explicitly says this weapon has no automatic spray pattern.
            entry["bullets"] = []
            entry["confidence"] = "high" if len(raw) <= 2 else "medium"
            entry["note"] = (
                "Article states no spray pattern (\"%s\"); %s"
                % (note, "the GIF shows %d single shot(s)" % len(raw) if raw else "GIF shows a single shot")
            )
            rec["emitted_empty"] = True
        else:
            entry["bullets"] = norm
            entry["confidence"] = conf
            if hard_note:
                entry["note"] = hard_note
            elif no_spray:
                entry["note"] = "Article states no spray pattern (\"%s\")" % note

        weapons[wid] = entry
        report["weapons"][wid] = rec

        # preview
        try:
            draw_preview(
                info,
                wid,
                name,
                raw,
                norm,
                checks,
                conf,
                os.path.join(PREVIEW_DIR, "%s.png" % wid),
            )
        except Exception as exc:  # noqa: BLE001
            log("  !! preview failed for %s: %s" % (wid, exc))
        contact.append({"name": name, "norm": norm, "confidence": conf})

        flag = "" if not info["warnings"] else " " + ";".join(info["warnings"])
        log(
            "  %-13s shots=%-3d conf=%-6s score=%.1f mag=%-3d %.2fx climb=%s frames=%d%s"
            % (
                wid,
                len(raw),
                conf,
                score,
                mag,
                len(raw) / float(mag),
                checks.get("climbs_up"),
                info["frames"],
                flag,
            )
        )
        summary.append((wid, name, len(raw), conf, ",".join(info["warnings"])))

    # ---------------- output --------------------------------------------------------
    meta = {
        "source": ARTICLE_URL,
        "generated": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "method": (
            "Decoded every weapon GIF of the DMarket CS2 spray-pattern article, located the "
            "'SPRAY PATTERN' board inside each frame, isolated the red/orange bullet holes by "
            "colour, timed each hole by the first frame in which its pixels appear (frame "
            "differencing plus per-pixel first-appearance times), split overlapping hole blobs "
            "geometrically and ordered the shots by those timestamps; then normalised: shot 1 "
            "at the origin, +y up, max |coordinate| = 1000.  Weapons whose article text states "
            "there is no automatic spray pattern (AWP, SSG 08, Nova, MAG-7, Sawed-Off) have an "
            "empty path and a note."
        ),
        "units": "normalized, shot1 at origin, +y up, max extent 1000",
    }
    payload = {"meta": meta, "weapons": weapons}
    if wanted is not None:
        log("")
        log("--only was used: dataset not written (build is partial)")
        return 0
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=1, ensure_ascii=False)
        fh.write("\n")

    report["generated"] = meta["generated"]
    with open(REPORT_JSON, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(report, fh, indent=1, ensure_ascii=False)
        fh.write("\n")

    if contact:
        try:
            contact_sheet(contact, os.path.join(PREVIEW_DIR, "_contact_sheet.png"))
        except Exception as exc:  # noqa: BLE001
            log("  !! contact sheet failed: %s" % exc)

    problems = validate_dataset(payload, OUT_JSON)
    non_empty = sum(1 for w in weapons.values() if w["bullets"])
    highs = sum(1 for w in weapons.values() if w["confidence"] == "high" and w["bullets"])
    log("")
    log("wrote %s" % OUT_JSON)
    log("  weapons=%d  with bullets=%d  high confidence=%d" % (len(weapons), non_empty, highs))
    log("  previews in %s" % PREVIEW_DIR)
    if problems:
        log("  VALIDATION PROBLEMS (%d):" % len(problems))
        for p in problems[:30]:
            log("    - %s" % p)
        return 1
    log("  validation: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
