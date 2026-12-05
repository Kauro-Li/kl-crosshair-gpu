#!/usr/bin/env bash
# ===========================================================================
#  KL Crosshair GPU - Linux launcher
#  Usage:  ./run_linux.sh [options]        (see ./run_linux.sh --help)
# ===========================================================================
set -u
cd "$(dirname "$(readlink -f "$0")")"

VENV_PY=".venv/bin/python"
if [ ! -x "$VENV_PY" ]; then
    echo "[KL Crosshair GPU] First start - setting up the local Python environment..."
    ./install_linux.sh || { echo "Setup failed. Run ./install_linux.sh manually."; exit 1; }
fi
# The overlay uses X11 semantics; on a Wayland desktop it runs through XWayland.
# pyglfw's wheel ships both backends and would pick Wayland, so pin the X11 build.
export PYGLFW_LIBRARY_VARIANT="${PYGLFW_LIBRARY_VARIANT:-x11}"
exec "$VENV_PY" -X utf8 -m crosshair_gpu "$@"
