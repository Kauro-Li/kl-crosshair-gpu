"""GLFW window / moderngl context management.

Two kinds of windows exist:

* the **overlay**: a borderless, transparent, click-through window covering the
  whole virtual desktop that draws the crosshairs;
* the **UI**: a borderless, transparent, rounded settings window.

Both use an OpenGL 4.3 core context (compute shaders are used by the spray
simulation) and render with *premultiplied alpha* blending, which is what DWM
composites on Windows and what a compositing window manager expects on X11.
"""
from __future__ import annotations

import ctypes
import os
import sys

from .log import log, log_exc

_glfw = None
_initialized = False
_GLFW = {}


def glfw():
    """Import GLFW lazily and initialise it exactly once."""
    global _glfw, _initialized
    if _glfw is None:
        if sys.platform.startswith("linux"):
            # The overlay needs X11 semantics (positioning, EWMH, X Shape
            # click-through).  pyglfw's wheel ships both backends and picks
            # Wayland on a Wayland session -- force the X11 build, which works
            # fine through XWayland.
            os.environ.setdefault("PYGLFW_LIBRARY_VARIANT", "x11")
        import glfw as _glfw_mod  # noqa: F401  (import cost is ~10 ms, deferred)
        _glfw = _glfw_mod
        for name in dir(_glfw_mod):
            if name.isupper():
                _GLFW[name] = getattr(_glfw_mod, name)
    if not _initialized:
        from . import platform
        platform.init_process()
        ok = False
        if sys.platform.startswith("linux"):
            # our overlay needs X11 (X Shape click-through, EWMH always-on-top,
            # window positioning).  GLFW 3.4 can be told to use XWayland instead
            # of a native Wayland surface, which is what makes the overlay work
            # in a Wayland desktop session.
            try:
                hint = _GLFW.get("PLATFORM")
                x11 = _GLFW.get("PLATFORM_X11")
                if hint is not None and x11 is not None:
                    _glfw_mod.init_hint(hint, x11)
            except Exception:
                pass
        try:
            ok = bool(_glfw.init())
        except Exception:
            ok = False
        if not ok and sys.platform.startswith("linux"):
            # no X server at all: retry with the platform default (Wayland)
            log("glfw: X11 unavailable, retrying with the default platform")
            try:
                _glfw.init_hint(_GLFW.get("PLATFORM"), _GLFW.get("ANY_PLATFORM", 0))
            except Exception:
                pass
            ok = bool(_glfw.init())
        if not ok:
            raise RuntimeError("GLFW initialisation failed")
        _initialized = True
        log("glfw: initialised on %s", _platform_name())
    return _glfw


def _platform_name():
    """'x11' / 'wayland' / 'win32' when GLFW 3.4 can tell us, else the os."""
    try:
        plat = _glfw.get_platform()
    except Exception:
        plat = None
    return {
        _GLFW.get("PLATFORM_WIN32"): "win32",
        _GLFW.get("PLATFORM_X11"): "x11",
        _GLFW.get("PLATFORM_WAYLAND"): "wayland",
    }.get(plat, sys.platform)


def platform_name():
    return _platform_name()


def g(name, default=None):
    """GLFW constant lookup that tolerates version differences."""
    if not _GLFW:
        glfw()
    return _GLFW.get(name, default)


def terminated():
    return _glfw is None or not _initialized


def terminate():
    global _initialized
    if _glfw is not None and _initialized:
        try:
            _glfw.terminate()
        except Exception:
            pass
        _initialized = False


# --------------------------------------------------------------------------
# monitors
# --------------------------------------------------------------------------
def _video_mode_size(mode):
    """pyglfw changed GLFWvidmode between releases; support both shapes."""
    if mode is None:
        return (1920, 1080)
    size = getattr(mode, "size", None)
    if size is not None:
        try:
            return (int(size.width), int(size.height))
        except Exception:
            pass
    try:
        return (int(mode.width), int(mode.height))
    except Exception:
        return (1920, 1080)


def _handle_value(obj):
    """Stable integer identity for a GLFW handle wrapped in ctypes."""
    if obj is None:
        return 0
    try:
        return ctypes.cast(obj, ctypes.c_void_p).value or 0
    except Exception:
        try:
            return int(obj)
        except Exception:
            return id(obj)


def monitors():
    """List monitors as dicts:

    {index, x, y, w, h, work_x, work_y, work_w, work_h, scale, primary, name}
    All coordinates are physical pixels.
    """
    lib = glfw()
    out = []
    try:
        primary = lib.get_primary_monitor()
        primary_key = _handle_value(primary)
        for index, mon in enumerate(lib.get_monitors()):
            x, y = lib.get_monitor_pos(mon)
            mw, mh = _video_mode_size(lib.get_video_mode(mon))
            try:
                sx, sy = lib.get_monitor_content_scale(mon)
            except Exception:
                sx = sy = 1.0
            name = ""
            try:
                raw_name = lib.get_monitor_name(mon)
                name = raw_name.decode("utf-8", "replace") if isinstance(raw_name, bytes) else str(raw_name)
            except Exception:
                pass
            work = (x, y, mw, mh)
            try:
                wa = lib.get_monitor_workarea(mon)
                if wa and len(wa) == 4:
                    work = tuple(int(v) for v in wa)
            except Exception:
                pass
            is_primary = _handle_value(mon) == primary_key
            out.append({"index": index, "x": int(x), "y": int(y), "w": mw, "h": mh,
                        "work_x": work[0], "work_y": work[1],
                        "work_w": work[2], "work_h": work[3],
                        "scale": float(sx), "primary": is_primary, "name": name})
    except Exception:
        log_exc("monitors()")
    if not out:
        out = [{"index": 0, "x": 0, "y": 0, "w": 1920, "h": 1080,
                "work_x": 0, "work_y": 0, "work_w": 1920, "work_h": 1080,
                "scale": 1.0, "primary": True, "name": ""}]
    if not any(m["primary"] for m in out):
        # fall back: the monitor at the desktop origin is the primary one
        origin = [m for m in out if m["x"] == 0 and m["y"] == 0]
        (origin[0] if origin else out[0])["primary"] = True
    return out

def virtual_bounds():
    """Union of all monitors in physical pixels: (x, y, w, h)."""
    mons = monitors()
    x0 = min(m["x"] for m in mons)
    y0 = min(m["y"] for m in mons)
    x1 = max(m["x"] + m["w"] for m in mons)
    y1 = max(m["y"] + m["h"] for m in mons)
    return (x0, y0, max(1, x1 - x0), max(1, y1 - y0))


def primary_scale():
    for mon in monitors():
        if mon["primary"]:
            return mon["scale"]
    return 1.0


# --------------------------------------------------------------------------
# window
# --------------------------------------------------------------------------
class GLWindow(object):
    """A GLFW window with its own moderngl context."""

    def __init__(self, width, height, title="", transparent=False, decorated=False,
                 resizable=False, position=None, vsync=True, visible=False,
                 floating=True, share=None, samples=0, size_limits=None,
                 passthrough=False):
        lib = glfw()
        self.lib = lib
        lib.default_window_hints()
        hints = [
            ("CONTEXT_VERSION_MAJOR", 4),
            ("CONTEXT_VERSION_MINOR", 3),
            ("OPENGL_PROFILE", g("OPENGL_CORE_PROFILE")),
            ("OPENGL_FORWARD_COMPAT", g("TRUE")),
            ("TRANSPARENT_FRAMEBUFFER", g("TRUE") if transparent else g("FALSE")),
            ("DECORATED", g("TRUE") if decorated else g("FALSE")),
            ("RESIZABLE", g("TRUE") if resizable else g("FALSE")),
            ("FLOATING", g("TRUE") if floating else g("FALSE")),
            ("VISIBLE", g("TRUE") if visible else g("FALSE")),
            ("FOCUS_ON_SHOW", g("FALSE")),
            ("SAMPLES", int(samples)),
            ("DOUBLEBUFFER", g("TRUE")),
            ("SCALE_TO_MONITOR", g("FALSE")),
        ]
        for name, value in hints:
            const = g(name)
            if const is not None and value is not None:
                try:
                    lib.window_hint(const, value)
                except Exception:
                    pass
        if size_limits:
            try:
                lib.window_hint(g("RESIZABLE"), g("TRUE"))
                # GLFW 3.4 size limits live on the window, set after creation
            except Exception:
                pass
        win = lib.create_window(int(width), int(height), title, None, share)
        if not win:
            raise RuntimeError("could not create a %dx%d GL window" % (width, height))
        self.win = win
        self.title = title
        if position is not None:
            try:
                lib.set_window_pos(win, int(position[0]), int(position[1]))
            except Exception:
                pass
        lib.make_context_current(win)
        import moderngl
        self.mgl = moderngl
        self.gl_core = 430
        self.supports_compute = True
        try:
            self.ctx = moderngl.create_context(require=430)
        except Exception:
            # older / limited drivers: the crosshair and the UI only need 3.3
            try:
                self.ctx = moderngl.create_context(require=330)
                self.gl_core = 330
            except Exception as exc:
                raise RuntimeError(
                    "需要支持 OpenGL 3.3 以上的显卡驱动；请安装最新的显卡驱动"
                    " (This GPU/driver does not support OpenGL 3.3+)") from exc
            self.supports_compute = False
            log("gl: OpenGL 4.3 unavailable -> running the 3.3 path, "
                "the GPU spray trail is disabled")
        if self.gl_core < 430:
            self.supports_compute = False
        self._configure_ctx()
        self._vsync = bool(vsync)
        try:
            lib.swap_interval(1 if vsync else 0)
        except Exception:
            pass
        self._shown = bool(visible)
        self._closed = False
        # GLFW 3.4: query whether the surface really got an alpha channel
        self.transparent_attr = None
        try:
            self.transparent_attr = bool(lib.get_window_attrib(
                win, g("TRANSPARENT_FRAMEBUFFER")))
        except Exception:
            pass
        if passthrough:
            # click-through (GLFW 3.4 attribute; the native backends also do it).
            # Only the overlay may ever set this -- the settings window must keep
            # receiving mouse input.
            try:
                self.set_passthrough(True)
            except Exception:
                pass

    # -- context -------------------------------------------------------
    def _configure_ctx(self):
        ctx = self.ctx
        ctx.enable(self.mgl.BLEND)
        # premultiplied alpha "over": the convention DWM and X11 compositors use
        ctx.blend_func = self.mgl.ONE, self.mgl.ONE_MINUS_SRC_ALPHA
        try:
            ctx.enable(self.mgl.PROGRAM_POINT_SIZE)
        except Exception:
            pass

    def make_current(self):
        try:
            self.lib.make_context_current(self.win)
            # the swap interval is per-context state: re-apply it on every switch
            self.lib.swap_interval(1 if self._vsync else 0)
        except Exception:
            log_exc("make_current")

    # -- geometry ------------------------------------------------------
    def framebuffer_size(self):
        try:
            return self.lib.get_framebuffer_size(self.win)
        except Exception:
            return (1, 1)

    def window_size(self):
        try:
            return self.lib.get_window_size(self.win)
        except Exception:
            return (1, 1)

    def position(self):
        try:
            return self.lib.get_window_pos(self.win)
        except Exception:
            return (0, 0)

    def set_position(self, x, y):
        try:
            self.lib.set_window_pos(self.win, int(x), int(y))
        except Exception:
            pass

    def set_passthrough(self, enabled=True):
        """GLFW 3.4 mouse passthrough (also implemented natively per platform)."""
        try:
            if g("MOUSE_PASSTHROUGH") is None:
                return False
            self.lib.set_window_attrib(self.win, g("MOUSE_PASSTHROUGH"),
                                       g("TRUE") if enabled else g("FALSE"))
            return True
        except Exception:
            return False

    def set_size(self, w, h):
        try:
            self.lib.set_window_size(self.win, int(w), int(h))
        except Exception:
            pass

    def native(self):
        lib = self.lib
        try:
            if sys.platform.startswith("win"):
                return int(lib.get_win32_window(self.win))
            if "linux" in sys.platform:
                return int(lib.get_x11_window(self.win))
        except Exception:
            pass
        return self.win

    # -- lifecycle -----------------------------------------------------
    def show(self, activate=False):
        try:
            self.lib.show_window(self.win)
            self._shown = True
            if activate:
                self.lib.focus_window(self.win)
        except Exception:
            pass

    def hide(self):
        try:
            self.lib.hide_window(self.win)
            self._shown = False
        except Exception:
            pass

    def should_close(self):
        try:
            return bool(self.lib.window_should_close(self.win))
        except Exception:
            return True

    def swap(self):
        try:
            self.lib.swap_buffers(self.win)
        except Exception:
            log_exc("swap")

    def destroy(self):
        if self._closed:
            return
        self._closed = True
        try:
            self.lib.destroy_window(self.win)
        except Exception:
            pass

    def iconify(self):
        try:
            self.lib.iconify_window(self.win)
            return True
        except Exception:
            return False

    def restore(self):
        try:
            self.lib.restore_window(self.win)
            self.lib.show_window(self.win)
            self._shown = True
            return True
        except Exception:
            return False

    def is_focused(self):
        try:
            return bool(self.lib.get_window_attrib(self.win, g("FOCUSED")))
        except Exception:
            return False

    def is_iconified(self):
        try:
            return bool(self.lib.get_window_attrib(self.win, g("ICONIFIED")))
        except Exception:
            return False

    def focus(self):
        try:
            self.lib.focus_window(self.win)
        except Exception:
            pass

    @property
    def shown(self):
        return self._shown


def wait_events(timeout):
    """Block until an event arrives (or the timeout expires) -- 0 % CPU idle."""
    lib = glfw()
    try:
        lib.wait_events_timeout(float(timeout))
    except Exception:
        try:
            lib.poll_events()
        except Exception:
            log_exc("wait_events")


def poll_events(timeout=0.0):
    lib = glfw()
    try:
        if timeout > 0:
            lib.wait_events_timeout(timeout)
        else:
            lib.poll_events()
    except Exception:
        log_exc("poll_events")


def info(ctx):
    """GPU information dict for the UI / diagnostics."""
    data = {}
    try:
        data["gl_version"] = ctx.info.get("GL_VERSION", "")
        data["renderer"] = ctx.info.get("GL_RENDERER", "")
        data["vendor"] = ctx.info.get("GL_VENDOR", "")
    except Exception:
        pass
    renderer = (data.get("renderer", "") or "")
    vendor = (data.get("vendor", "") or "")
    haystack = (renderer + " " + vendor).lower()
    if any(tok in haystack for tok in ("llvmpipe", "softpipe", "swiftshader", "software",
                                       "basic render")):
        data["gpu_class"] = "software"
    elif "nvidia" in haystack:
        data["gpu_class"] = "nvidia"
    elif any(tok in haystack for tok in ("amd", "ati", "radeon")):
        data["gpu_class"] = "amd"
    elif "intel" in haystack:
        data["gpu_class"] = "intel"
    elif haystack.strip():
        data["gpu_class"] = "other"
    else:
        data["gpu_class"] = "unknown"
    data["nvidia"] = data["gpu_class"] == "nvidia"
    data["hardware"] = data["gpu_class"] not in ("software", "unknown")
    return data
