"""Command line entry point."""
from __future__ import annotations

import argparse
import os
import sys

from . import __version__


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="kl-crosshair-gpu",
        description="KL Crosshair GPU - a GPU rendered external crosshair overlay",
        add_help=True)
    parser.add_argument("--config", "-c", default=None,
                        help="path to crosshair_config.json (default: next to the app)")
    parser.add_argument("--ui", action="store_true",
                        help="open the settings window at startup")
    parser.add_argument("--no-ui", dest="ui", action="store_false",
                        help="overlay only, no settings window")
    parser.add_argument("--reset", action="store_true",
                        help="delete the configuration and start from defaults")
    parser.add_argument("--selftest", default=None, metavar="DIR",
                        help="automated end-to-end self test, screenshots go to DIR")
    parser.add_argument("--benchmark", "--bench", action="store_true",
                        help="measure startup timings and exit")
    parser.add_argument("--gsi-watch", dest="gsi_watch", action="store_true",
                        help="print the weapon names CS2 reports (GSI diagnostics)")
    parser.add_argument("--version", action="version",
                        version="%(prog)s " + __version__)
    parser.set_defaults(ui=True)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    from .log import log, log_exc, log_path
    log("=== %s %s starting (python %s, %s) log=%s", "KL Crosshair GPU",
        __version__, sys.version.split()[0], sys.platform, log_path())
    app = None
    try:
        if getattr(args, "gsi_watch", False):
            from . import gsi
            from .app import run_gsi_watch
            return run_gsi_watch(gsi)
        from .app import App
        app = App(args)
        if args.benchmark:
            app.benchmark()
            return 0
        if args.selftest:
            return app.selftest(args.selftest)
        return app.run()
    except Exception:
        log_exc("fatal error")
        try:
            if app is not None:
                app.shutdown()
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
