"""Clean the spray-pattern data: drop implausible isolated jumps.

The patterns were decoded from animated charts; occasionally a stray blob (crosshair
icon, muzzle flash, HUD element) was detected as a shot.  Such a point makes the whole
trail look misplaced, so remove points whose neighbouring steps are far above the
weapon's typical spacing.  The raw file is kept next to the cleaned one.
"""
import io
import json
import math
import os
import shutil

ROOT = r"D:\my programs\KL外置准星_GPU_py"
SRC = os.path.join(ROOT, "assets", "spray_patterns.json")
RAW = os.path.join(ROOT, "assets", "spray_patterns.raw.json")


def dist(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


data = json.load(io.open(SRC, encoding="utf-8"))
if not os.path.isfile(RAW):
    shutil.copyfile(SRC, RAW)
    print("raw backup ->", os.path.basename(RAW))

changed = []
for key, weapon in data["weapons"].items():
    pts = weapon.get("bullets") or []
    if len(pts) < 5:
        continue
    steps = [dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    ordered = sorted(steps)
    median = ordered[len(ordered) // 2] or 1.0
    limit = max(median * 3.0, median + 120.0)
    keep = [pts[0]]
    dropped = 0
    for i in range(1, len(pts)):
        prev = keep[-1]
        step = dist(prev, pts[i])
        # look ahead: if dropping this point keeps the trail plausible, drop it
        nxt = pts[i + 1] if i + 1 < len(pts) else None
        if step > limit and nxt is not None:
            jump = dist(prev, nxt)
            if jump <= limit:
                dropped += 1
                continue
        if step > limit and nxt is None and dropped == 0:
            dropped += 1
            continue
        keep.append(pts[i])
    if dropped:
        weapon["bullets"] = keep
        changed.append((key, dropped, len(pts), len(keep), round(median, 1)))

with io.open(SRC, "w", encoding="utf-8", newline="") as fh:
    json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))

print("cleaned weapons:")
for key, dropped, before, after, median in changed:
    print("  %-14s dropped %d  (%d -> %d shots, median step %.0f)" %
          (key, dropped, before, after, median))

# verify no huge jumps remain
data = json.load(io.open(SRC, encoding="utf-8"))
worst = []
for key, weapon in data["weapons"].items():
    pts = weapon.get("bullets") or []
    if len(pts) < 3:
        continue
    steps = [dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    ordered = sorted(steps)
    median = ordered[len(ordered) // 2] or 1.0
    worst.append((max(steps) / median, key, round(max(steps)), round(median)))
worst.sort(reverse=True)
print("\nlargest remaining step / median:")
for ratio, key, mx, med in worst[:6]:
    print("  %-14s max=%4d median=%3d ratio=%.1f" % (key, mx, med, ratio))
