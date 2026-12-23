@echo off
title AI Model Trim
cd /d "%~dp0"
set PYTHONDONTWRITEBYTECODE=1
if exist ".venv\Scripts\pythonw.exe" if exist "engine\installed.txt" goto run
echo First start: setting up. This downloads up to about 800 MB.
echo.
set PY=
rem Really run it: Windows can have a "python" that only opens the Microsoft Store.
set OK=-c "import sys; sys.exit(sys.version_info < (3, 10))"
py -3 %OK% >nul 2>nul
if not errorlevel 1 set PY=py -3
if defined PY goto setup
python %OK% >nul 2>nul
if not errorlevel 1 set PY=python
:setup
if not defined PY (
  echo Python 3.10 or newer is needed. Get it from https://www.python.org/downloads/
  echo In the installer, tick "Add python.exe to PATH". Then open this file again.
  pause
  exit /b 1
)
%PY% install.py
if errorlevel 1 (
  pause
  exit /b 1
)
:run
".venv\Scripts\python.exe" app\selfcheck.py
if errorlevel 1 (
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" app\server.py
