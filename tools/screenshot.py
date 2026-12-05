"""Capture full virtual screen to a PNG for UI verification."""
import ctypes
import sys
import time

import ctypes.wintypes as wt

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SetProcessDPIAware()

path = sys.argv[1] if len(sys.argv) > 1 else "shot.png"

from PIL import ImageGrab  # noqa: E402

img = ImageGrab.grab(all_screens=True)
img.save(path)
print("saved", path, img.size)
