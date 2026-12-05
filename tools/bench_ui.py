"""Measure per-frame CPU cost of each settings page (interaction frames)."""
import os
import sys
import time

ROOT = r"D:\my programs\KL外置准星_GPU_py"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "dev"))

import moderngl  # noqa: E402

import render_pages as rp  # noqa: E402
from crosshair_gpu import config as cfgmod  # noqa: E402
from crosshair_gpu.spray import shared as spray_shared  # noqa: E402
from crosshair_gpu.ui import painter as pmod  # noqa: E402
from crosshair_gpu.ui import theme as tmod  # noqa: E402
from crosshair_gpu.ui.app_ui import MARGIN, PANEL_H, PANEL_W, SettingsUI  # noqa: E402
from crosshair_gpu.ui.font import FontAtlas  # noqa: E402
from crosshair_gpu.ui.preview import Previewers  # noqa: E402

ASSETS = os.path.join(ROOT, "assets")
CFG = os.path.join(ROOT, "dev", "bench_page_cfg.json")
for extra in (CFG + ".gpu-backup.json",):
    if os.path.isfile(extra):
        os.remove(extra)

w = int(PANEL_W + MARGIN * 2)
h = int(PANEL_H + MARGIN * 2)
ctx = moderngl.create_context(require=430, standalone=True)
ctx.enable(moderngl.BLEND)
ctx.blend_func = moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA
fbo = ctx.framebuffer(color_attachments=[ctx.texture((w, h), 4)])
atlas = FontAtlas(ASSETS)
painter = pmod.Painter(ctx, atlas, 1.0)
previewers = Previewers(ctx, moderngl, spray_shared(ASSETS))
cfg = cfgmod.AppConfig(CFG)
cfg.load()
app = rp.FakeApp()
app.cfg = cfg
inp = rp.FakeInput()
ui = SettingsUI(painter, inp, tmod.Theme("#3D7BFF"), cfg, app, previewers, "zh")
fbo.use()


def frame():
    ctx.clear(0, 0, 0, 0)
    painter.begin(w, h)
    ui.ui.time += 0.016
    inp.new_frame()
    ui.draw(0.016)


total = 0.0
for page in ("spray", "crosshair", "cs2", "multi", "settings"):
    ui.page = page
    for _ in range(12):
        frame()
    n = 80
    t0 = time.perf_counter()
    for _ in range(n):
        frame()
    ms = (time.perf_counter() - t0) / n * 1000
    total += ms
    print("%-11s %.3f ms/frame" % (page, ms))
print("average     %.3f ms/frame" % (total / 5))
print("cached blocks: %d, tiny blocks: %d"
      % (len(painter._block_cache), len(getattr(painter, "_block_tiny", ()))))
try:
    previewers.release()
    painter.release()
except Exception:
    pass
for extra in (CFG, CFG + ".gpu-backup.json"):
    if os.path.isfile(extra):
        os.remove(extra)
