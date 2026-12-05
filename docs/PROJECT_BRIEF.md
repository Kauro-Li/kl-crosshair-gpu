# KL Crosshair GPU (Python) — Project Brief & Contracts

Port of `D:\my programs\KL外置准星_C#` (C#/WPF crosshair overlay) to Python 3, cross-platform
(Windows + Linux), GPU-rendered (OpenGL 4.3 core via `moderngl` + `glfw`), no CPU pixel work.

## Hard requirements from the user

1. Python rewrite, easy launch on **Windows and Linux**.
2. Settings file **fully interchangeable & identical** with the C# app (`crosshair_config.json`,
   18 keys, same names / types / JSON layout). New keys may be *appended* (C# ignores unknown
   properties when reading); when extended features stay at defaults, our output must be
   byte-identical in structure to the C# output.
3. Better looking + better organised UI (GPU rendered, dark glass theme).
4. More features: latest CS2 crosshair settings, **multiple crosshairs at the same time**,
   CS2 weapon **spray pattern / recoil** visualisation (data from dmarket spray-pattern article).
5. All rendering on the NVIDIA GPU (`GL_RENDERER` must be the NVIDIA device); no per-frame CPU
   compositing, no software rasterisation, no CPU framebuffer copies.
6. Fast startup (target < 300 ms to visible overlay; heavy work lazy/deferred).

## Layout

```
KL外置准星_GPU_py/
  run_windows.cmd, run_linux.sh, install_windows.cmd, install_linux.sh, start.pyw
  crosshair_gpu/
    __init__.py
    __main__.py            # python -m crosshair_gpu
    main.py                # bootstrap, arg parsing, event loop
    compat.py              # C#-compatible config read/write
    config.py              # extended config model (profiles, hotkeys, ui, spray)
    platform_win.py        # Win32 backend (ctypes): transparency, click-through, hotkeys
    platform_linux.py      # X11 backend (ctypes): ARGB visual, XShape click-through, keys
    platform.py            # backend selection + shared contract
    gl_windows.py          # GLFW windows, moderngl contexts
    overlay.py             # overlay window + crosshair rendering (SDF shaders)
    ui/
      __init__.py
      painter.py           # GPU immediate-mode painter (SDF rounded rects, gradients, text)
      font.py              # SDF atlas loader + text layout
      widgets.py           # UI widgets (slider, toggle, combo, color picker, tabs, scroll)
      settings_ui.py       # the settings window screens
      theme.py             # design tokens
    spray.py               # weapon spray patterns (GPU compute + trail rendering)
    cs2.py                 # CS2 crosshair <-> native crosshair mapping, cvar import/export
    presets.py             # built-in crosshair presets
  assets/
    font_atlas.png, font_atlas.json      # baked SDF glyph atlas
    spray_patterns.json                  # baked weapon spray patterns
  tools/
    bake_font_atlas.py     # build-time only (pillow + numpy)
    extract_spray_patterns.py
  docs/
    PROJECT_BRIEF.md, README.md, ...
```

## Coding conventions

* Python **3.9+** syntax (`from __future__ import annotations`, no `match`, no `|` unions at
  runtime). Stdlib + `moderngl` + `glfw` only at runtime. No numpy/PIL at runtime.
* All ctypes structures declared explicitly; no `ctypes.windll` load at import time (lazy).
* Windows backend uses only user32/gdi32/dwmapi/kernel32 via ctypes.
* Linux backend uses libX11/libXext via ctypes (`XOpenDisplay`, `glX*` not needed if GLFW
  provides the context; only XShape / EWMH tweaks).
* Every module must import cleanly with no side effects (no GL calls at import).
* Coordinate space: **physical pixels**, 1:1 with the framebuffer. GLFW must NOT scale by DPI
  for the overlay (no `SCALE_TO_MONITOR`).
* Errors: never crash the overlay; log via `crosshair_gpu/log.py` to
  `%LOCALAPPDATA%/KLCrosshairGPU/log.txt` (Windows) or `~/.local/state/kl-crosshair-gpu/`.

## Verified host facts (probe results)

* GLFW 2.11 (GLFW 3.4) + moderngl 5.13 on Python 3.14.6; `GL_VERSION 4.3.0 NVIDIA 621.24`,
  `GL_RENDERER NVIDIA GeForce RTX 3060 Laptop GPU/PCIe/SSE2`.
* Primary display is 2880x1620 physical. GLFW window coordinates == physical pixels when
  `SCALE_TO_MONITOR` is NOT set.
* **Windows per-pixel alpha for an OpenGL overlay:**
  `WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE` + `DwmExtendFrameIntoClientArea(-1)`
  on a GL window with an alpha channel, then clear with alpha 0. Verified: desktop shows
  through, translucent fragments blend correctly, no CPU copy involved.
* Screenshots for visual verification: `python tools/screenshot.py out.png` (PIL ImageGrab).

## Shared task board

Teammates write only inside their assigned scope; the lead integrates.
