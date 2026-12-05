"""Test runner (no pytest needed):  python tests/run_tests.py"""
from __future__ import annotations

import importlib
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

MODULES = ["test_compat", "test_config", "test_cs2", "test_spray", "test_gsi",
           "test_aspect"]


def main():
    total = failed = 0
    for name in MODULES:
        path = os.path.join(HERE, name + ".py")
        if not os.path.isfile(path):
            print("skip (missing) ", name)
            continue
        print("\n=== %s ===" % name)
        module = importlib.import_module(name)
        for attr in sorted(dir(module)):
            if not attr.startswith("test_"):
                continue
            func = getattr(module, attr)
            if not callable(func):
                continue
            total += 1
            try:
                func()
                print("  PASS", attr)
            except AssertionError as exc:
                failed += 1
                print("  FAIL", attr, "-", exc)
            except Exception as exc:
                failed += 1
                print("  ERROR", attr, "-", exc)
                traceback.print_exc()
    print("\n%d/%d tests passed" % (total - failed, total))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
