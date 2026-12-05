@echo off
rem ===========================================================================
rem  KL Crosshair GPU - launcher
rem  If the environment is missing (or was deleted), this repairs it first.
rem ===========================================================================
setlocal enableextensions
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "HERE=%~dp0"
if "%HERE:~-1%"=="\" set "HERE=%HERE:~0,-1%"

set "VENV_PYW=%HERE%\.venv\Scripts\pythonw.exe"
set "VENV_PY=%HERE%\.venv\Scripts\python.exe"

if exist "%VENV_PY%" (
    "%VENV_PY%" -c "import moderngl, glfw" >nul 2>nul
    if not errorlevel 1 goto :launch_venv
    echo   The bundled environment is incomplete - repairing it now...
)

echo.
echo   First start (or a broken .venv was found): running install_windows.cmd
echo.
call "%HERE%\install_windows.cmd"
if errorlevel 1 (
    echo.
    echo   Setup failed - see install.log in this folder.
    echo.
    pause
    exit /b 1
)

if exist "%VENV_PY%" goto :launch_venv

rem last resort: run with the system Python when the packages are already there
where python >nul 2>nul
if not errorlevel 1 (
    python -c "import moderngl, glfw" >nul 2>nul
    if not errorlevel 1 (
        echo   Using the system Python (no .venv).
        start "" pythonw -X utf8 -m crosshair_gpu %*
        exit /b 0
    )
)
echo   Could not find a usable Python environment. Run install_windows.cmd.
pause
exit /b 1

:launch_venv
if exist "%VENV_PYW%" (
    start "" "%VENV_PYW%" -X utf8 -m crosshair_gpu %*
) else (
    start "" "%VENV_PY%" -X utf8 -m crosshair_gpu %*
)
exit /b 0
