@echo off
rem Optional one-time setup for auto captions (speech to text).
setlocal EnableExtensions
cd /d "%~dp0"
title Spa Promo Editor - auto captions setup

echo ==========================================
echo  Auto captions (speech to text) - optional
echo ==========================================
echo.
echo This adds the free faster-whisper package. About 120 MB download.
echo It runs on the normal CPU. A graphics card is not needed.
echo The first caption run downloads a speech model (about 145 MB for Base).
echo.

if not exist ".venv\Scripts\python.exe" (
  echo Please run SETUP_WINDOWS.bat first.
  echo.
  pause
  exit /b 1
)

".venv\Scripts\python.exe" -m pip install --disable-pip-version-check faster-whisper
if errorlevel 1 (
  echo.
  echo The install failed. Check the internet connection and try again.
  echo.
  pause
  exit /b 1
)

".venv\Scripts\python.exe" -c "import faster_whisper, ctranslate2; print('faster-whisper is ready')"
if errorlevel 1 (
  echo.
  echo faster-whisper was installed but it does not load on this computer.
  echo Some older CPUs do not support the needed instructions.
  echo.
  pause
  exit /b 1
)

echo.
echo ==========================================
echo  Done. Open START_EDITOR.bat.
echo  In the app: AI edit tab, bottom part, "Auto captions".
echo ==========================================
echo.
pause
