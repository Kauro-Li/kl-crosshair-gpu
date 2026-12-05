@echo off
rem ===========================================================================
rem  KL Crosshair GPU - one time setup on Windows
rem
rem  * finds a Python 3.9+ interpreter (py launcher, PATH, or common folders)
rem  * creates .venv next to this script (repairs a broken one automatically)
rem  * installs moderngl / glfw from the bundled "wheels" folder -- no internet
rem    needed; falls back to PyPI only if the local wheels do not match
rem  * when started as administrator, adds a Windows Defender exclusion
rem
rem  Everything is written to install.log next to this file.
rem ===========================================================================
setlocal enableextensions enabledelayedexpansion
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
set "LOG=%~dp0install.log"
set "HERE=%~dp0"
if "%HERE:~-1%"=="\" set "HERE=%HERE:~0,-1%"

echo. > "%LOG%" 2>nul
call :both "[1/4] Looking for Python 3.9 or newer..."
goto :find_python

rem --------------------------------------------------------------- python find
:find_python
set "PY_CMD="
set "PY_KIND="

rem 1) the official launcher
where py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)" >nul 2>nul
    if not errorlevel 1 (
        set "PY_CMD=py -3"
        set "PY_KIND=py launcher"
    )
)

rem 2) python on PATH
if not defined PY_CMD (
    where python >nul 2>nul
    if not errorlevel 1 (
        python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)" >nul 2>nul
        if not errorlevel 1 (
            set "PY_CMD=python"
            set "PY_KIND=PATH"
        )
    )
)

rem 3) well known install locations
if not defined PY_CMD (
    for %%D in (
        "%LOCALAPPDATA%\Programs\Python"
        "%LOCALAPPDATA%\Python"
        "%ProgramFiles%\Python"
        "%ProgramFiles(x86)%\Python"
        "C:\Python"
    ) do (
        if not defined PY_CMD (
            for /d %%V in ("%%~D\Python3*") do (
                if not defined PY_CMD if exist "%%~V\python.exe" (
                    "%%~V\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)" >nul 2>nul
                    if not errorlevel 1 (
                        set "PY_CMD="%%~V\python.exe""
                        set "PY_KIND=%%~V"
                    )
                )
            )
            for /d %%V in ("%%~D\pythoncore-*") do (
                if not defined PY_CMD if exist "%%~V\python.exe" (
                    "%%~V\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3,9) else 1)" >nul 2>nul
                    if not errorlevel 1 (
                        set "PY_CMD="%%~V\python.exe""
                        set "PY_KIND=%%~V"
                    )
                )
            )
        )
    )
)

if not defined PY_CMD (
    echo.
    echo   Python 3.9 or newer was NOT found.
    echo.
    echo   1^) install it from https://www.python.org/downloads/windows/
    echo      ^(keep "Add python.exe to PATH" checked^)
    echo   2^) run install_windows.cmd again
    echo.
    call :both "FAILED: Python 3.9+ not found."
    pause
    exit /b 1
)

for /f "delims=" %%v in ('%PY_CMD% -c "import sys;print(sys.version.split()[0])"') do set "PYVER=%%v"
call :both "      found Python !PYVER! via !PY_KIND! (!PY_CMD!)"
call :logonly "      command: !PY_CMD!"

rem ------------------------------------------------------------- venv creation
call :both "[2/4] Creating the virtual environment (.venv)..."
if exist ".venv\Scripts\python.exe" (
    call :both "      already present, reusing it"
) else (
    if exist ".venv" (
        call :both "      found an incomplete .venv - removing it first"
        call :logonly "      removing %HERE%\.venv"
        rd /s /q ".venv" >nul 2>nul
        if exist ".venv" (
            rem long paths / locked files: mirror an empty folder over it
            mkdir "%TEMP%\kl_empty" >nul 2>nul
            robocopy "%TEMP%\kl_empty" ".venv" /MIR /NFL /NDL /NJH /NJS /NP >nul 2>nul
            rd /s /q ".venv" >nul 2>nul
            rmdir /s /q "%TEMP%\kl_empty" >nul 2>nul
        )
    )
    %PY_CMD% -m venv ".venv" >>"%LOG%" 2>&1
    if errorlevel 1 (
        call :both "      venv creation failed - full detail in install.log"
        call :tail_log
        call :both "      HINT: some Python builds (Microsoft Store / embeddable) lack the venv module."
        call :both "            install the official python.org build and try again."
        pause
        exit /b 1
    )
    call :both "      created"
)

set "VENV_PY=%HERE%\.venv\Scripts\python.exe"
if not exist "%VENV_PY%" (
    call :both "FAILED: .venv\Scripts\python.exe is missing after creation."
    call :tail_log
    pause
    exit /b 1
)

rem smoke test: the interpreter must actually start
"%VENV_PY%" -c "import sys;print(sys.version.split()[0])" >>"%LOG%" 2>&1
if errorlevel 1 (
    call :both "FAILED: the new .venv\Scripts\python.exe cannot start (see install.log)."
    call :tail_log
    call :both "      HINT: antivirus may be blocking it - add the folder to the exclusion list,"
    call :both "            or run this script as administrator."
    pause
    exit /b 1
)

rem ------------------------------------------------------------- dependencies
call :both "[3/4] Installing runtime packages (moderngl, glfw)..."
set "OFFLINE_OK="
if exist "wheels\*.whl" (
    call :both "      using the bundled wheels (no internet required)"
    "%VENV_PY%" -m pip install --no-index --find-links "%HERE%\wheels" -r "%HERE%\requirements.txt" >>"%LOG%" 2>&1
    if not errorlevel 1 set "OFFLINE_OK=1"
    if not defined OFFLINE_OK call :both "      bundled wheels did not match this Python - trying the internet"
)
if not defined OFFLINE_OK (
    "%VENV_PY%" -m pip install --only-binary :all: -r "%HERE%\requirements.txt" >>"%LOG%" 2>&1
    if errorlevel 1 (
        call :both "FAILED: could not install moderngl / glfw."
        call :tail_log
        call :both "      Check the internet connection, or run this script again as administrator."
        pause
        exit /b 1
    )
)

"%VENV_PY%" -c "import moderngl, glfw; print('moderngl', moderngl.__version__, '| glfw', glfw.__version__)" >>"%LOG%" 2>&1
if errorlevel 1 (
    call :both "FAILED: the packages installed but cannot be imported."
    call :tail_log
    pause
    exit /b 1
)
call :both "      ok: moderngl + glfw import fine"

rem ------------------------------------------------------------- extras
call :both "[4/4] Finishing up..."
net session >nul 2>&1
if not errorlevel 1 (
    powershell -NoProfile -Command "Add-MpPreference -ExclusionPath '%HERE%' -ErrorAction SilentlyContinue; Add-MpPreference -ExclusionPath '%HERE%\.venv' -ErrorAction SilentlyContinue" >nul 2>nul
    if not errorlevel 1 call :both "      Windows Defender exclusion added for this folder"
) else (
    call :both "      (not administrator - skipped the Defender exclusion)"
)

call :blank
call :both " Done. Start the crosshair with run_windows.cmd"
call :blank
call :both " Hotkeys:  Ctrl+F10  settings    F2  show/hide crosshair"
call :both "           F3        spray path  Ctrl+F12  quit"
call :blank
call :logonly "=== finished OK ==="
exit /b 0

rem ----------------------------------------------------------------- helpers
:blank
echo.
echo. >>"%LOG%"
exit /b 0

:both
echo.%~1
echo.%~1 >>"%LOG%"
exit /b 0

:logonly
echo %~1 >>"%LOG%"
exit /b 0

:tail_log
echo   ---- last lines of install.log ----
powershell -NoProfile -Command "Get-Content -LiteralPath '%LOG%' -Tail 18 -ErrorAction SilentlyContinue | ForEach-Object { '   ' + $_ }"
echo   ---------------------------------
exit /b 0
