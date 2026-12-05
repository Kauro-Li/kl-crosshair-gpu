"""Application orchestration: config, overlay, settings window, hotkeys, loop.

Startup order is chosen for speed: the GLFW/GL context and the overlay crosshair
are brought up first (so the crosshair is on screen in a few dozen milliseconds),
and the much heavier settings UI is only created when the user opens it.
"""
from __future__ import annotations

import io
import os
import sys
import time

from . import __version__, config as config_mod, gl_windows, platform
from .log import log, log_exc
from .overlay import Overlay
from .ui.theme import Theme

ASSETS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")

_MOD_KEYS = ("CTRL", "SHIFT", "ALT", "WIN")


def parse_chord(chord):
    """'Ctrl+F10' -> ({'CTRL'}, 'F10')."""
    mods = set()
    key = None
    for part in str(chord or "").replace(" ", "").split("+"):
        if not part:
            continue
        low = part.lower()
        if low in ("ctrl", "control"):
            mods.add("CTRL")
        elif low == "shift":
            mods.add("SHIFT")
        elif low == "alt":
            mods.add("ALT")
        elif low in ("win", "super", "meta"):
            mods.add("WIN")
        else:
            key = part.upper()
    return mods, key



def _instance_file():
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~")
    folder = os.path.join(base, "KLCrosshairGPU")
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        pass
    return os.path.join(folder, "instance.pid")


def _pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    try:
        if os.name == "nt":
            import ctypes
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            handle = kernel32.OpenProcess(0x1000, False, pid)   # QUERY_LIMITED_INFORMATION
            if not handle:
                return False
            code = ctypes.c_ulong()
            kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            kernel32.CloseHandle(handle)
            return code.value == 259                          # STILL_ACTIVE
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def acquire_single_instance():
    """Return True when this process may run; False when another copy is alive."""
    path = _instance_file()
    try:
        with io.open(path, "r", encoding="utf-8") as fh:
            other = int((fh.read() or "0").strip() or 0)
    except (OSError, ValueError):
        other = 0
    if other and other != os.getpid() and _pid_alive(other):
        log("instance: another copy is already running (pid %s) -> exiting", other)
        return False
    try:
        with io.open(path, "w", encoding="utf-8") as fh:
            fh.write(str(os.getpid()))
    except OSError:
        pass
    return True


def release_single_instance():
    path = _instance_file()
    try:
        with io.open(path, "r", encoding="utf-8") as fh:
            if int((fh.read() or "0").strip() or 0) != os.getpid():
                return
        os.remove(path)
    except (OSError, ValueError):
        pass


def run_gsi_watch(gsi):
    """Console diagnostic: show the weapon CS2 reports, one line per change."""
    import time as _time
    port = int(os.environ.get("KL_GSI_PORT") or gsi.PORT)
    dirs = gsi.find_cfg_dirs()
    print("CS2 cfg folders :", dirs or "not found")
    print("GSI config file :", "installed" if gsi.config_installed() else "MISSING")
    if dirs and not gsi.config_installed():
        print("installed now   :", gsi.install_config())
    server = gsi.Server(port)
    if not server.start():
        print("cannot listen on 127.0.0.1:%d (%s)" % (port, server.error))
        return 1
    print("listening on    : http://127.0.0.1:%d/" % port)
    print("start CS2, switch weapons and watch this window; Ctrl+C to stop\n")
    last = None
    try:
        while True:
            _time.sleep(0.05)
            state = gsi.STATE
            key = (state.weapon, state.spray_id())
            if key != last:
                last = key
                age = ("%.1fs ago" % (_time.perf_counter() - state.updated)
                       if state.updated else "never")
                print("%s  game=%-28s -> pattern=%-7s  (%s)"
                      % (_time.strftime("%H:%M:%S"), state.weapon or "-",
                         state.spray_id() or "none", age))
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.stop()
    return 0


class App(object):
    def __init__(self, args=None):
        self.args = args
        self.version = __version__
        self.assets_dir = ASSETS_DIR
        self.start_ts = time.perf_counter()
        self.startup_ms = 0.0
        self.first_frame_ms = 0.0
        self.gpu_info = {}
        self.gpu_is_nvidia = False
        self.gpu_class = "unknown"
        self.gpu_hw = False
        self.ui = None
        self._running = True
        self._keys_prev = set()
        self._autosave_at = None
        self._overlay_ready = False
        self._debug_perf = os.environ.get("KL_DEBUG_PERF") == "1"
        self._dirty_count = 0
        self._render_count = 0
        self._save_count = 0
        self._perf_t = time.perf_counter()
        self._last_saved_text = None
        self._ui_foreground = None

        try:
            platform.init_process()
        except Exception:
            log_exc("platform init")

        gl_windows.glfw()
        config_path = getattr(args, "config", None) if args is not None else None
        if getattr(args, "reset", False) and config_path:
            try:
                os.remove(config_path)
            except OSError:
                pass
        self.cfg = config_mod.load_app_config(config_path)
        # first run: adopt the original C# settings if they exist
        own_path = config_mod.own_config_path(config_path)
        if not os.path.isfile(own_path):
            for cand in config_mod.candidate_paths(config_path):
                try:
                    if (os.path.isfile(cand) and
                            os.path.abspath(cand) != os.path.abspath(own_path)):
                        import shutil
                        shutil.copyfile(cand, own_path)
                        self.cfg.path = own_path
                        log("app: imported existing settings from %s", cand)
                        break
                except OSError:
                    continue
        self.lang = self.cfg.ui.get("language", "zh")
        self.theme = Theme(self.cfg.ui.get("accent", "#3D7BFF"))
        self.overlay = Overlay(self.cfg)
        t0 = time.perf_counter()
        self.overlay.render()
        self.first_frame_ms = (time.perf_counter() - t0) * 1000.0
        try:
            self.hotkeys_event = platform.install_hotkeys(self.overlay.window.native())
        except Exception:
            self.hotkeys_event = False
        try:
            platform.set_app_user_model_id()
        except Exception:
            pass
        self.gsi_server = None
        self._start_gsi()
        self._overlay_ready = True
        self._collect_gpu()
        self.startup_ms = (time.perf_counter() - self.start_ts) * 1000.0
        log("app: overlay ready in %.0f ms (first frame %.1f ms), GPU=%s, alpha-surface=%s",
            self.startup_ms, self.first_frame_ms, self.gpu_info.get("renderer", "?"),
            getattr(self.overlay.window, "transparent_attr", None))
        if (not sys.platform.startswith("win") and
                getattr(self.overlay.window, "transparent_attr", True) is False):
            log("app: WARNING - the window has no alpha channel; a compositing "
                "window manager (mutter/kwin/picom) is required for transparency")

    # ------------------------------------------------------------------
    def _collect_gpu(self):
        info = gl_windows.info(self.overlay.window.ctx)
        info["compute"] = False
        try:
            ctx = self.overlay.window.ctx
            prog = ctx.compute_shader(
                "#version 430\nlayout(local_size_x=1) in;\n"
                "uniform float u_in;\nlayout(std430, binding=0) buffer B { float v[]; };\n"
                "void main(){ v[0] = u_in; }")
            buf = ctx.buffer(reserve=16)
            buf.bind_to_storage_buffer(0)
            try:
                prog["u_in"].value = 1.0
            except KeyError:
                pass
            prog.run(1)
            ctx.finish()
            info["compute"] = True
        except Exception:
            info["compute"] = False
        self.gpu_info = info
        self.gpu_is_nvidia = bool(info.get("nvidia"))
        self.gpu_class = info.get("gpu_class", "unknown")
        self.gpu_hw = bool(info.get("hardware"))
        self.gpu_compute = bool(getattr(self.overlay.window, "supports_compute", True))

    # ------------------------------------------------------------------
    def ensure_ui(self):
        if self.ui is not None:
            return self.ui
        from .ui.settings_window import SettingsWindow
        t0 = time.perf_counter()
        self.ui = SettingsWindow(self, self.cfg, self.assets_dir, self.theme, self.lang)
        log("app: settings UI ready in %.0f ms", (time.perf_counter() - t0) * 1000.0)
        return self.ui

    def toggle_ui(self):
        """Ctrl+F10: minimise / restore the settings window.

        It is deliberately NOT hidden: a hidden window has no taskbar button, which
        previously left the user with no way to bring it back or close the app.
        """
        ui = self.ensure_ui()
        wnd = ui.window
        if wnd is not None and wnd.is_iconified():
            wnd.restore()
            ui.visible = True
            ui._first_present = True
            ui.raise_above()
            return True
        if ui.visible and wnd is not None:
            # visible but buried behind other windows -> summon it instead of hiding
            if not wnd.is_focused():
                platform.raise_window(wnd.native())
                return True
            wnd.iconify()
            return False
        ui.visible = True
        ui._first_present = True
        ui.show()
        ui.raise_above()
        return True

    def window_position(self):
        if self.ui is not None and self.ui.window is not None:
            return self.ui.window.position()
        return (0, 0)

    def cursor_screen(self):
        """Absolute cursor position in screen pixels."""
        try:
            import ctypes
            import ctypes.wintypes as wt
            pt = wt.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            return (int(pt.x), int(pt.y))
        except Exception:
            return None

    def mouse_left_down(self):
        try:
            return bool(platform.mouse_left_down())
        except Exception:
            return True

    def move_window(self, x, y):
        if self.ui is not None and self.ui.window is not None:
            self.ui.window.set_position(int(x), int(y))

    # ------------------------------------------------------------------
    def mark_dirty(self):
        self._dirty_count = getattr(self, "_dirty_count", 0) + 1
        self.overlay.invalidate()
        self._autosave_at = time.perf_counter() + 0.5

    def save_config(self, toast=False, force=False):
        try:
            text = self.cfg.to_json_text()
        except Exception:
            text = None
        if not force and text is not None and text == getattr(self, "_last_saved_text", None):
            self._autosave_at = None
            return True                     # nothing changed -> no disk write
        self._save_count = getattr(self, "_save_count", 0) + 1
        ok = self.cfg.save()
        self._last_saved_text = text
        self._autosave_at = None
        if ok:
            log("config saved to %s", self.cfg.path)
        return ok

    def reload_config(self):
        path = self.cfg.path
        self.cfg = config_mod.load_app_config(path)
        self.lang = self.cfg.ui.get("language", "zh")
        self.theme.with_accent(self.cfg.ui.get("accent", "#3D7BFF"))
        if self.ui is not None:
            self.ui.cfg = self.cfg
            self.ui.ui.cfg = self.cfg
            self.ui.theme = self.theme
            self.ui.ui.th = self.theme
        self.overlay.cfg = self.cfg
        self.overlay.invalidate()

    def import_cs_config(self):
        """Find the C# app's config next to us and load it."""
        candidates = [
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                         "KL外置准星_C#", "bin", "Release", "net8.0-windows",
                         "win-x64", "crosshair_config.json"),
        ]
        for path in candidates:
            if os.path.isfile(path):
                from . import compat
                native, _extras, ok = compat.load_native(path)
                if ok:
                    for name in compat.FIELD_NAMES:
                        setattr(self.cfg.primary, name, getattr(native, name))
                    self.mark_dirty()
                    self.overlay.render()
                    return True
        return False

    def open_config_folder(self):
        import subprocess
        folder = os.path.dirname(os.path.abspath(self.cfg.path))
        try:
            if sys.platform.startswith("win"):
                os.startfile(folder)  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception:
            log_exc("open folder")

    def copy_text(self, text):
        return platform.clipboard_set(text)

    def get_clipboard(self):
        return platform.clipboard_get()

    # ------------------------------------------------------------------
    def _hotkey_action(self, name):
        if name == "open_settings":
            self.toggle_ui()
        elif name == "quit":
            self.quit()
        elif name == "toggle_crosshair":
            # keep the UI switch and the overlay flag in sync: one source of truth
            try:
                prof = self.cfg.profile_at(int(self.cfg.active_profile))
                native = prof.native
            except Exception:
                native = None
            new_state = not bool((native.enabled if native is not None else True)
                                 and self.cfg.overlay.get("visible", True))
            if native is not None:
                native.enabled = new_state
            self.cfg.overlay["visible"] = new_state
            self.mark_dirty()
            try:
                if self.ui is not None and self.ui.visible:
                    self.ui.ui.toast("crosshair_on" if new_state else "crosshair_off")
            except Exception:
                pass
        elif name == "toggle_spray":
            self.cfg.spray["show"] = not bool(self.cfg.spray.get("show"))
            self.mark_dirty()
        elif name == "next_profile":
            total = len(self.cfg.all_profiles())
            self.cfg.active_profile = (int(self.cfg.active_profile) + 1) % max(1, total)
            self.mark_dirty()
            if self.ui is not None:
                self.ui.ui.page = "crosshair"
                self.ui.ui.ui.toast("Profile %d" % (self.cfg.active_profile + 1))
        elif name == "spray_step":
            shots = int(self.cfg.spray.get("bullets", 30))
            self.cfg.spray["bullets"] = 1 + (shots % 60)
            self.cfg.spray["show"] = True
            self.mark_dirty()
        elif name == "reload":
            self.reload_config()

    def _poll_hotkey_events(self):
        """Raw-input keys arrive as events: evaluate chords on key down only."""
        try:
            events = platform.poll_key_events()
        except Exception:
            events = []
        if not events:
            return
        down = platform.keys_down()
        for name, is_down in events:
            if not is_down:
                continue
            for action, chord in (self.cfg.hotkeys or {}).items():
                mods, key = parse_chord(chord)
                if not key or key != name:
                    continue
                if mods and not mods.issubset(down):
                    continue
                try:
                    self._hotkey_action(action)
                except Exception:
                    log_exc("hotkey %s", action)
                break

    def _poll_game_window(self):
        """Keep the overlay above CS2 and detect exclusive fullscreen."""
        try:
            from . import winstate
        except Exception:
            return
        now = time.perf_counter()
        if now - getattr(self, "_game_t", 0.0) < 2.0:
            return
        self._game_t = now
        try:
            win = winstate.find_game_window()
        except Exception:
            return
        if not win:
            if getattr(self, "_game_seen", False):
                self._game_seen = False
                log("fullscreen: cs2 window gone")
            return
        if not getattr(self, "_game_seen", False):
            self._game_seen = True
            log("fullscreen: %s %dx%d fullscreen=%s borderless=%s",
                win["title"], win["width"], win["height"],
                win["fullscreen"], win["borderless"])
        if win["fullscreen"]:
            # the game may take the top spot when it goes fullscreen: re-assert ours
            try:
                platform.keep_topmost(self.overlay.window.native())
            except Exception:
                pass
            disabled, _path = winstate.fso_disabled()
            if disabled and not getattr(self, "_fso_warned", False):
                self._fso_warned = True
                log("fullscreen: fullscreen optimizations are DISABLED for cs2.exe "
                    "- the overlay cannot cover exclusive fullscreen")
                if self.ui is not None:
                    try:
                        self.ui.ui.toast(
                            "检测到 CS2 关闭了「全屏优化」→ 准星在全屏下无法显示。"
                            "设置页可一键修复")
                    except Exception:
                        pass

    def _fix_fullscreen(self):
        """Turn CS2's fullscreen optimizations back on (needs a game restart)."""
        try:
            from . import winstate
        except Exception:
            return False
        ok, path = winstate.enable_fso()
        if ok:
            log("fullscreen: optimizations enabled for %s (restart CS2)", path or "cs2.exe")
        if self.ui is not None:
            try:
                self.ui.ui.toast("已为 CS2 开启全屏优化 · 重启游戏后生效" if ok
                                 else "修复失败：请手动右键 cs2.exe → 属性 → 兼容性")
            except Exception:
                pass
        return ok

    def _poll_gsi(self):
        """Redraw the overlay when CS2 reports a different weapon."""
        try:
            from . import gsi
        except Exception:
            return
        weapon = gsi.STATE.weapon if gsi.STATE.fresh() else ""
        key = (weapon, gsi.STATE.spray_id())
        if key != getattr(self, "_gsi_key", None):
            self._gsi_key = key
            try:
                self.overlay.invalidate()
            except Exception:
                pass

    def _poll_hotkeys(self):
        if getattr(self, "hotkeys_event", False) or platform.hotkeys_event_driven():
            self._poll_hotkey_events()
            return
        try:
            keys = platform.poll_keys()
        except Exception:
            return
        pressed = keys - self._keys_prev
        self._keys_prev = keys
        if not pressed:
            return
        for name, chord in (self.cfg.hotkeys or {}).items():
            mods, key = parse_chord(chord)
            if not key or key not in pressed:
                continue
            if mods and not mods.issubset(keys):
                continue
            try:
                self._hotkey_action(name)
            except Exception:
                log_exc("hotkey %s" % name)

    # ------------------------------------------------------------------
    def run(self):
        if not acquire_single_instance():
            return 0
        if getattr(self.args, "ui", False):
            self.ensure_ui()
        last = time.perf_counter()
        frames = 0
        try:
            while self._running:
                now = time.perf_counter()
                dt = now - last
                last = now
                gl_windows.poll_events(0.0)
                self._poll_hotkeys()
                self._poll_gsi()
                self._poll_game_window()
                busy = False
                if self.overlay.dirty:
                    # always draw the crosshair while it is enabled -- it must be
                    # visible even when the settings window is in the foreground,
                    # otherwise users think it is off
                    self.overlay.render()
                    self._render_count += 1
                    busy = True
                if self.ui is not None and self.ui.visible:
                    # frame() returns False when nothing changed -> stay idle
                    if self.ui.frame(dt):
                        busy = True
                if self._autosave_at is not None and time.perf_counter() >= self._autosave_at:
                    holding = self.ui is not None and any(
                        getattr(self.ui.input, "mouse", [False]))
                    if holding:
                        self._autosave_at = time.perf_counter() + 0.25
                    else:
                        self.save_config()
                if os.environ.get("KL_DEBUG_LOOP") in ("1", "diag"):
                    self._loop_iters = getattr(self, "_loop_iters", 0) + 1
                    now_l = time.perf_counter()
                    if now_l - getattr(self, "_loop_t", 0.0) >= 1.0:
                        log("loop: iters/s=%d busy=%s dirty=%s renders=%d ui=%s",
                            self._loop_iters, busy, self.overlay.dirty,
                            getattr(self, "_render_count", 0),
                            None if self.ui is None else self.ui.needs_frame())
                        self._loop_iters = 0
                        self._loop_t = now_l
                if not busy:
                    # nothing to draw: block until an input message arrives
                    if getattr(self, "hotkeys_event", False) or platform.hotkeys_event_driven():
                        gl_windows.wait_events(0.05)
                    else:
                        gl_windows.poll_events(0.03)
                frames += 1
        except KeyboardInterrupt:
            pass
        except Exception:
            log_exc("main loop")
        finally:
            self.shutdown()
        return 0

    # ------------------------------------------------------------------
    def quit(self):
        self._running = False

    def _start_gsi(self):
        """Listen for CS2 game-state updates so the weapon follows the game."""
        try:
            from . import gsi
        except Exception:
            return
        if not (self.cfg.spray or {}).get("auto_weapon", True):
            return
        try:
            gsi.STATE.port = int((self.cfg.spray or {}).get("gsi_port") or gsi.PORT)
            server = gsi.Server(gsi.STATE.port)
            if server.start():
                self.gsi_server = server
            dirs = gsi.find_cfg_dirs()
            if dirs and not gsi.config_installed():
                written = gsi.install_config()
                log("gsi: installed %d config file(s) for CS2", len(written))
            elif not dirs:
                log("gsi: CS2 folder not found, weapon detection unavailable")
        except Exception:
            log_exc("gsi: start")

    def shutdown(self):
        release_single_instance()
        try:
            if getattr(self, "gsi_server", None) is not None:
                self.gsi_server.stop()
        except Exception:
            pass
        try:
            self.cfg.save()
        except Exception:
            log_exc("save on exit")
        try:
            if self.ui is not None:
                self.ui.destroy()
        except Exception:
            log_exc("destroy ui")
        try:
            self.overlay.close()
        except Exception:
            log_exc("close overlay")
        try:
            gl_windows.terminate()
        except Exception:
            pass
        log("app: exit")

    # ------------------------------------------------------------------

    def selftest(self, outdir):
        """Automated end-to-end check: overlay, UI window, hotkey, screenshots."""
        import json
        try:
            os.makedirs(outdir, exist_ok=True)
        except OSError:
            pass
        report = {"startup_ms": round(self.startup_ms, 1),
                  "first_frame_ms": round(self.first_frame_ms, 1),
                  "renderer": self.gpu_info.get("renderer"),
                  "nvidia": self.gpu_is_nvidia,
            "gpu_class": self.gpu_class,
            "compute": self.gpu_compute,
                  "compute": self.gpu_info.get("compute")}

        def grab(name, crop=None):
            try:
                from PIL import ImageGrab
                img = ImageGrab.grab(all_screens=True)
                path = os.path.join(outdir, name)
                img.save(path)
                if crop:
                    img.crop(crop).save(path.replace(".png", "_crop.png"))
                return path
            except Exception as exc:
                report.setdefault("screenshot_errors", []).append(str(exc))
                return None

        self.overlay.render()
        gl_windows.poll_events(0.2)
        time.sleep(0.15)
        cx, cy = self.overlay.primary_center()
        cam = (int(cx) - 220, int(cy) - 220, int(cx) + 220, int(cy) + 220)
        grab("01_overlay.png", cam)
        t0 = time.perf_counter()
        ui = self.ensure_ui()
        report["ui_open_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
        ui.show()
        for _ in range(24):
            ui.frame(1.0 / 60.0)
            gl_windows.poll_events(0.004)
        time.sleep(0.15)
        pos = ui.window.position()
        size = ui.window.window_size()
        report["ui_window"] = {"pos": pos, "size": size, "visible": ui.window.shown}
        grab("02_ui.png", (max(0, pos[0] - 20), max(0, pos[1] - 20),
                           pos[0] + size[0] + 20, pos[1] + size[1] + 20))
        before = bool(self.cfg.overlay.get("visible", True))
        try:
            platform.key_down("F2")
            for _ in range(12):
                self._poll_hotkeys()
                gl_windows.poll_events(0.004)
                time.sleep(0.004)
            platform.key_up("F2")
            for _ in range(4):
                self._poll_hotkeys()
                gl_windows.poll_events(0.004)
                time.sleep(0.004)
        except Exception:
            log_exc("selftest: send_key")
        after = bool(self.cfg.overlay.get("visible", True))
        report["hotkey_toggle_works"] = (before != after)
        # restore the state the F2 test toggled so the selftest never edits the
        # user's configuration
        if before != after:
            try:
                prof = self.cfg.profile_at(int(self.cfg.active_profile))
                prof.native.enabled = before
            except Exception:
                pass
            self.cfg.overlay["visible"] = before
        if self.overlay.dirty:
            self.overlay.render()
        gl_windows.poll_events(0.2)
        time.sleep(0.15)
        grab("03_hotkey_toggled.png", cam)
        self.cfg.overlay["visible"] = before
        self.overlay.render()
        try:
            from . import compat
            text = self.cfg.to_json_text()
            native, _extras = compat.parse_native(text)
            report["config_roundtrip"] = (
                compat.dump_native(self.cfg.primary) == compat.dump_native(native))
            report["config_path"] = self.cfg.path
        except Exception:
            log_exc("selftest: config")
            report["config_roundtrip"] = False
        print(json.dumps(report, indent=2, ensure_ascii=False))
        with io.open(os.path.join(outdir, "selftest.json"), "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
        self.shutdown()
        return 0 if report.get("hotkey_toggle_works") else 1

    def benchmark(self):
        """Print startup timings and exit (used by --benchmark)."""
        info = {
            "startup_ms": round(self.startup_ms, 1),
            "first_frame_ms": round(self.first_frame_ms, 1),
            "renderer": self.gpu_info.get("renderer"),
            "nvidia": self.gpu_is_nvidia,
            "gpu_class": self.gpu_class,
            "compute": self.gpu_compute,
            "compute": self.gpu_info.get("compute"),
            "config": self.cfg.path,
        }
        t0 = time.perf_counter()
        self.ensure_ui()
        info["ui_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
        t1 = time.perf_counter()
        self.ui.frame(1.0 / 60.0)
        info["ui_first_frame_ms"] = round((time.perf_counter() - t1) * 1000.0, 1)
        for key, value in info.items():
            print("%-20s %s" % (key, value))
        self.shutdown()
        return info
