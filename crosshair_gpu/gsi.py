"""CS2 Game State Integration: know which weapon the player is holding.

CS2 can POST its game state (including the active weapon) to a local HTTP endpoint.
This module

* finds the CS2 ``cfg`` folder and installs the tiny ``gamestate_integration_*.cfg``
  that tells the game where to send that data;
* runs a local HTTP server (127.0.0.1) in a background thread and keeps the name of
  the active weapon up to date.

Everything is optional: when CS2 is not running, or the cfg was not installed, the
app simply keeps the weapon the user picked manually.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from .log import log, log_exc

PORT = 31337
AUTH = "kl-crosshair"
CFG_NAME = "gamestate_integration_klcrosshair.cfg"

#: CS2 GSI weapon name -> our spray-pattern id
WEAPON_MAP = {
    "weapon_ak47": "ak47",
    "weapon_m4a1": "m4a4",
    "weapon_m4a1_silencer": "m4a1s",
    "weapon_aug": "aug",
    "weapon_galilar": "galil",
    "weapon_sg556": "sg553",
    "weapon_famas": "famas",
    "weapon_mac10": "mac10",
    "weapon_mp9": "mp9",
    "weapon_mp7": "mp7",
    "weapon_ump45": "ump45",
    "weapon_bizon": "bizon",
    "weapon_p90": "p90",
    "weapon_mp5sd": "mp5sd",
    "weapon_cz75a": "cz75",
    "weapon_m249": "m249",
    "weapon_negev": "negev",
}

#: weapons that legitimately carry no spray pattern (knife, grenades, bomb, ...)
NO_PATTERN_PREFIX = ("weapon_knife", "weapon_bayonet", "weapon_taser",
                     "weapon_c4", "weapon_healthshot", "weapon_snowball",
                     "weapon_shield", "weapon_breachcharge", "weapon_tablet",
                     "weapon_melee", "weapon_hammer", "weapon_fists")

GSI_DATA = (
    ("provider", "1"),
    ("map", "1"),
    ("player_id", "1"),
    ("player_state", "1"),
    ("player_weapons", "1"),
    ("player_match_stats", "0"),
    ("allplayers_weapons", "0"),
    ("allplayers_match_stats", "0"),
    ("allplayers_position", "0"),
    ("allplayers_state", "0"),
    ("bomb", "1"),
    ("round", "1"),
    ("grenades", "0"),
)


def config_text(port=PORT, token=AUTH):
    """Valve KeyValues text -- what CS2 actually parses (JSON is ignored)."""
    lines = [
        '"KL Crosshair GPU"',
        "{",
        '    "uri" "http://127.0.0.1:%d/"' % port,
        '    "timeout" "5.0"',
        '    "buffer" "0.1"',
        '    "throttle" "0.1"',
        '    "heartbeat" "10.0"',
        '    "auth"',
        "    {",
        '        "token" "%s"' % token,
        "    }",
        '    "output"',
        "    {",
        '        "precision_time" "3"',
        '        "precision_position" "1"',
        '        "precision_vector" "3"',
        "    }",
        '    "data"',
        "    {",
    ]
    for key, value in GSI_DATA:
        lines.append('        "%s" "%s"' % (key, value))
    lines.extend(["    }", "}", ""])
    return "\n".join(lines)



# ---------------------------------------------------------------------------
# locate CS2
# ---------------------------------------------------------------------------
def _steam_roots():
    roots = []
    if os.name == "nt":
        try:
            import winreg
            for hive, key in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                              (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")):
                try:
                    with winreg.OpenKey(hive, key) as k:
                        for value in ("SteamPath", "InstallPath"):
                            try:
                                path = winreg.QueryValueEx(k, value)[0]
                            except OSError:
                                continue
                            if path:
                                roots.append(str(path))
                except OSError:
                    continue
        except Exception:
            pass
        for guess in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam",
                      r"D:\Steam", r"E:\Steam"):
            roots.append(guess)
    else:
        roots.extend([os.path.expanduser("~/.steam/steam"),
                      os.path.expanduser("~/.local/share/Steam")])
    seen, out = set(), []
    for root in roots:
        norm = os.path.normpath(root)
        if norm.lower() not in seen and os.path.isdir(norm):
            seen.add(norm.lower())
            out.append(norm)
    return out


def _library_folders(steam_root):
    """Read steamapps/libraryfolders.vdf to get every library path."""
    folders = [steam_root]
    vdf = os.path.join(steam_root, "steamapps", "libraryfolders.vdf")
    try:
        with open(vdf, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        for match in re.finditer(r'"path"\s+"([^"]+)"', text):
            path = match.group(1).replace("\\\\", "\\")
            if os.path.isdir(path):
                folders.append(path)
    except OSError:
        pass
    return folders


CS2_CFG_TAILS = (
    os.path.join("steamapps", "common", "Counter-Strike Global Offensive", "game", "csgo", "cfg"),
    os.path.join("Counter-Strike Global Offensive", "game", "csgo", "cfg"),
)


def find_cfg_dirs():
    """Every CS2 ``cfg`` folder we can find (empty list when CS2 is not installed)."""
    out = []
    for steam in _steam_roots():
        for lib in _library_folders(steam):
            for tail in CS2_CFG_TAILS:
                path = os.path.join(lib, tail)
                if os.path.isdir(path):
                    out.append(path)
    # dedupe, keep order
    seen, uniq = set(), []
    for path in out:
        key = os.path.normcase(os.path.normpath(path))
        if key not in seen:
            seen.add(key)
            uniq.append(path)
    return uniq


def install_config(explicit_dir=None, port=None):
    """Write the GSI cfg into the CS2 folder(s).  Returns the list of files written."""
    global PORT
    written = []
    self_port = int(port or STATE.port or PORT)
    dirs = [explicit_dir] if explicit_dir else find_cfg_dirs()
    for folder in dirs:
        try:
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, CFG_NAME)
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(config_text(self_port, AUTH))
            written.append(path)
            log("gsi: config written to %s", path)
        except OSError as exc:
            log("gsi: cannot write config in %s (%s)", folder, exc)
    return written


_CFG_CACHE = {"at": 0.0, "dirs": [], "installed": False}


def cfg_status(max_age=10.0):
    """(cfg_dirs, installed) -- cached: scanning the registry every frame is slow."""
    now = time.perf_counter()
    if (now - _CFG_CACHE["at"]) > max_age or not _CFG_CACHE["dirs"]:
        _CFG_CACHE["at"] = now
        dirs = find_cfg_dirs()
        _CFG_CACHE["dirs"] = dirs
        _CFG_CACHE["installed"] = bool(dirs) and all(
            os.path.isfile(os.path.join(d, CFG_NAME)) for d in dirs)
    return _CFG_CACHE["dirs"], _CFG_CACHE["installed"]


def config_installed():
    for folder in find_cfg_dirs():
        if os.path.isfile(os.path.join(folder, CFG_NAME)):
            return True
    return False


# ---------------------------------------------------------------------------
# state shared with the overlay
# ---------------------------------------------------------------------------
class State(object):
    def __init__(self):
        self.weapon = ""                # raw GSI name, e.g. "weapon_ak47"
        self.map = ""
        self.alive = False
        self.updated = 0.0              # perf_counter of the last POST
        self.connected = False
        self.port = PORT

    def spray_id(self, max_age=20.0):
        """Our weapon id for the held weapon, or None when there is no pattern."""
        if not self.weapon:
            return None
        if self.updated and (time.perf_counter() - self.updated) > max_age:
            return None
        for prefix in NO_PATTERN_PREFIX:
            if self.weapon.startswith(prefix):
                return None
        return WEAPON_MAP.get(self.weapon)

    def fresh(self, max_age=20.0):
        return bool(self.updated) and (time.perf_counter() - self.updated) <= max_age


STATE = State()


def handle_payload(doc):
    """Update STATE from a GSI JSON document (also used by the tests)."""
    player = doc.get("player") or {}
    mapname = (doc.get("map") or {}).get("name") or ""
    state = player.get("state") or {}
    weapons = player.get("weapons") or {}
    active = ""
    held = ("active", "reloading")      # CS2 reports loading weapons as "reloading"
    for slot, info in weapons.items():
        if isinstance(info, dict) and str(info.get("state", "")).lower() in held:
            active = str(info.get("name") or "")
            break
    if not active:
        # older/partial payloads: player.weapon carries the active weapon name
        active = str(player.get("weapon") or "")
    if not active:
        # a payload without any held weapon: keep what we had instead of flickering
        active = STATE.weapon
    names = sorted(str((info or {}).get("name") or "")
                   for info in weapons.values() if isinstance(info, dict))
    if names and names != getattr(STATE, "_last_slots", None):
        STATE._last_slots = names
        log("gsi: weapons in slots = %s", ", ".join(n for n in names if n))
    STATE.weapon = active
    STATE.map = mapname
    STATE.alive = bool(state.get("health", 0))
    STATE.updated = time.perf_counter()
    STATE.connected = True
    return active


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):        # keep the app log clean
        pass

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            doc = json.loads(raw.decode("utf-8", "replace") or "{}")
            token = (doc.get("auth") or {}).get("token")
            if AUTH and token and token != AUTH:
                log("gsi: rejected payload with a different auth token")
                self.send_response(403)
                self.end_headers()
                return
            handle_payload(doc)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"ok")
        except Exception:
            log_exc("gsi: post")
            try:
                self.send_response(400)
                self.end_headers()
            except Exception:
                pass


class Server(object):
    """Background HTTP listener; ``start()`` is safe to call twice."""

    def __init__(self, port=PORT):
        self.port = port
        self._httpd = None
        self._thread = None
        self.error = ""

    def start(self):
        if self._httpd is not None:
            return True
        try:
            httpd = HTTPServer(("127.0.0.1", self.port), _Handler)
            httpd.timeout = 1.0
        except OSError as exc:
            self.error = str(exc)
            log("gsi: cannot listen on 127.0.0.1:%d (%s)", self.port, exc)
            return False
        self._httpd = httpd
        self._thread = threading.Thread(target=self._serve, name="gsi", daemon=True)
        self._thread.start()
        log("gsi: listening on http://127.0.0.1:%d/", self.port)
        return True

    def _serve(self):
        while self._httpd is not None:
            try:
                self._httpd.handle_request()
            except Exception:
                log_exc("gsi: serve")

    def stop(self):
        httpd, self._httpd = self._httpd, None
        if httpd is not None:
            try:
                httpd.server_close()
            except Exception:
                pass
