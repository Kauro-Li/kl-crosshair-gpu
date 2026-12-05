"""Logging helpers: file + stderr, never raises."""
from __future__ import annotations

import os
import sys
import time

_STATE = {"path": None, "ready": False}


def _log_dir():
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(base, "KLCrosshairGPU")
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "kl-crosshair-gpu")


def log_path():
    if _STATE["path"] is None:
        _STATE["path"] = os.path.join(_log_dir(), "log.txt")
    return _STATE["path"]


def _ensure():
    if _STATE["ready"]:
        return
    _STATE["ready"] = True
    try:
        os.makedirs(_log_dir(), exist_ok=True)
        # keep the log from growing forever
        p = log_path()
        try:
            if os.path.getsize(p) > 512 * 1024:
                os.replace(p, p + ".1")
        except OSError:
            pass
    except OSError:
        pass


def log(msg, *args):
    if args:
        try:
            msg = msg % args
        except Exception:
            msg = " ".join([str(msg)] + [str(a) for a in args])
    line = "%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        _ensure()
        with open(log_path(), "a", encoding="utf-8", errors="replace") as fh:
            fh.write(line + "\n")
    except OSError:
        pass
    try:
        if sys.stderr is not None:
            sys.stderr.write(line + "\n")
    except Exception:
        pass


def log_exc(msg="exception"):
    try:
        import traceback
        log("%s\n%s", msg, traceback.format_exc())
    except Exception:
        pass
