@echo off
rem Start Spa Promo Editor on Windows.
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo The app is not set up yet.
  echo Please double-click SETUP_WINDOWS.bat one time.
  echo.
  pause
  exit /b 1
)

if not exist "ffmpeg\ffmpeg.exe" (
  echo ffmpeg is missing in the "ffmpeg" folder.
  echo Please run SETUP_WINDOWS.bat one time, or put ffmpeg.exe and ffprobe.exe into "ffmpeg".
  echo.
  pause
  exit /b 1
)

start "" ".venv\Scripts\pythonw.exe" "%~dp0app.py"
exit /b 0
