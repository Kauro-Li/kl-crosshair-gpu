"""KL Crosshair GPU - GPU rendered external crosshair for CS2 and other shooters.

Public package. Importing this package must stay cheap: no OpenGL, no platform
libraries, no heavy third-party imports at import time.
"""

__version__ = "1.0.3"
APP_NAME = "KL Crosshair GPU"
APP_NAME_ZH = "KL外置准星 GPU"

__all__ = ["__version__", "APP_NAME", "APP_NAME_ZH"]
