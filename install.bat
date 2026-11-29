@echo off
setlocal
cd /d "%~dp0"
title LiveSub - install

echo.
echo  LiveSub installer
echo  =================
echo.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo  Python was not found.
    echo  Install Python 3.10 or newer from https://www.python.org/downloads/
    echo  and tick "Add python.exe to PATH" during setup. Then run this file again.
    echo.
    pause
    exit /b 1
)

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
    echo  Your Python is too old. LiveSub needs Python 3.10 or newer.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo  Creating a private Python environment in .venv ...
    %PY% -m venv .venv
    if errorlevel 1 goto :fail
)

echo  Installing LiveSub and its libraries. This downloads about 1 GB the first time...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -e .
if errorlevel 1 goto :fail

echo.
echo  Done! Double-click start.bat to run LiveSub.
echo.
pause
exit /b 0

:fail
echo.
echo  Installation failed. Scroll up to see the error, or open an issue:
echo  https://github.com/muftrn/LiveSub/issues
echo.
pause
exit /b 1
