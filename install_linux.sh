#!/usr/bin/env bash
# ===========================================================================
#  KL Crosshair GPU - one time setup on Linux
# ===========================================================================
set -eu
cd "$(dirname "$(readlink -f "$0")")"

echo "[1/4] Checking Python..."
if ! command -v python3 >/dev/null 2>&1; then
    echo "  python3 not found. Install it with:"
    echo "    Debian/Ubuntu : sudo apt install python3 python3-venv python3-pip"
    echo "    Fedora        : sudo dnf install python3 python3-pip"
    echo "    Arch          : sudo pacman -S python python-pip"
    exit 1
fi
python3 - <<'PY'
import sys
if sys.version_info < (3, 9):
    raise SystemExit("  Python 3.9 or newer is required (found %s)" % sys.version.split()[0])
print("      found Python", sys.version.split()[0])
PY

echo "[2/4] Checking GL / X11 system libraries..."
missing=""
for lib in libGL.so.1 libX11.so.6 libXext.so.6 libXrandr.so.2 libXinerama.so.1 \
           libXcursor.so.1 libXi.so.6 libXfixes.so.3 libxkbcommon.so.0; do
    if ! ldconfig -p 2>/dev/null | grep -q "$lib"; then
        missing="$missing $lib"
    fi
done
if [ -n "$missing" ]; then
    echo "      missing:$missing"
    echo "      Debian/Ubuntu : sudo apt install libgl1 libx11-6 libxext6 libxrandr2 libxinerama1 \\
                            libxcursor1 libxi6 libxfixes3 libxkbcommon0"
    echo "      Fedora        : sudo dnf install mesa-libGL libX11 libXext libXrandr libXinerama \\
                            libXcursor libXi libXfixes libxkbcommon"
    echo "      Arch          : sudo pacman -S mesa libx11 libxext libxrandr libxinerama \\
                            libxcursor libxi libxfixes libxkbcommon"
    echo "      (an NVIDIA driver package provides libGL for NVIDIA GPUs)"
    exit 1
fi
if [ "${XDG_SESSION_TYPE:-}" = "wayland" ] && [ -z "${DISPLAY:-}" ]; then
    echo "      NOTE: this is a Wayland session without XWayland. The overlay needs"
    echo "            X11 (it is run through XWayland); install/enable XWayland."
fi

echo "[3/4] Creating the virtual environment (.venv)..."
if [ ! -x ".venv/bin/python" ]; then
    python3 -m venv .venv || {
        echo "  Could not create the venv. On Debian/Ubuntu install python3-venv."
        exit 1
    }
fi

echo "[4/4] Installing runtime packages (moderngl, glfw)..."
.venv/bin/python -m pip install --upgrade pip --quiet --disable-pip-version-check
.venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
.venv/bin/python -m compileall -q crosshair_gpu >/dev/null 2>&1 || true

chmod +x run_linux.sh install_linux.sh 2>/dev/null || true
echo
echo "  Done.  Start the crosshair with:  ./run_linux.sh"
echo
echo "  Hotkeys:  Ctrl+F10  settings    F2  show/hide crosshair"
echo "            F3        spray path  Ctrl+F12  quit"
echo
echo "  Notes:"
echo "   * X11 session required (Wayland works through XWayland, but a native"
echo "     X11 session gives the overlay the best transparency support)."
echo "   * Use a compositing window manager (mutter, kwin, picom, xfwm4+tint2...)."
echo
