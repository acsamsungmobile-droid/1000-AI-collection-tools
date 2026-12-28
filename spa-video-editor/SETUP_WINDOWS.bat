@echo off
rem One-time setup for Windows. Needs internet one time only.
setlocal EnableExtensions
cd /d "%~dp0"
title Spa Promo Editor setup

echo ==========================================
echo  Spa Promo Editor - one time setup
echo ==========================================
echo.

rem ---- 1. Python -----------------------------------------------------------
python --version >nul 2>nul
if errorlevel 1 goto :no_python

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 goto :old_python

echo [1/4] Python is here:
python --version

if not exist ".venv\Scripts\python.exe" (
  echo       Making the private Python folder .venv ...
  python -m venv .venv
  if errorlevel 1 goto :venv_failed
)
if not exist ".venv\Scripts\python.exe" goto :venv_failed

rem ---- 2. PySide6 ----------------------------------------------------------
echo [2/4] Installing the window library PySide6. This can take a few minutes ...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --upgrade pip
if errorlevel 1 goto :pip_failed
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :pip_failed

echo       Checking PySide6 and the video player ...
".venv\Scripts\python.exe" -c "import PySide6; from PySide6.QtMultimedia import QMediaPlayer; from PySide6.QtMultimediaWidgets import QVideoWidget; print('       PySide6', PySide6.__version__, 'with video playback')"
if errorlevel 1 goto :qt_failed

rem ---- 3. ffmpeg -----------------------------------------------------------
echo [3/4] Checking ffmpeg ...
if not exist "ffmpeg" mkdir "ffmpeg"
if exist "ffmpeg\ffmpeg.exe" if exist "ffmpeg\ffprobe.exe" goto :ffmpeg_ready

echo       Downloading ffmpeg (about 80 MB). Please wait ...
del /q "ffmpeg.zip" 2>nul
where curl >nul 2>nul
if not errorlevel 1 (
  curl -L --fail --output "ffmpeg.zip" "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -Uri 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip' -OutFile 'ffmpeg.zip'"
)
if not exist "ffmpeg.zip" goto :download_failed

echo       Unpacking ffmpeg ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -Path 'ffmpeg.zip' -DestinationPath 'ffmpeg_unpack' -Force"
if errorlevel 1 goto :unzip_failed
for /d %%D in ("ffmpeg_unpack\*") do (
  if exist "%%D\bin\ffmpeg.exe" (
    copy /y "%%D\bin\ffmpeg.exe" "ffmpeg\ffmpeg.exe" >nul
    copy /y "%%D\bin\ffprobe.exe" "ffmpeg\ffprobe.exe" >nul
  )
)
rmdir /s /q "ffmpeg_unpack" 2>nul
del /q "ffmpeg.zip" 2>nul

:ffmpeg_ready
if not exist "ffmpeg\ffmpeg.exe" goto :download_failed
"ffmpeg\ffmpeg.exe" -version >nul 2>nul
if errorlevel 1 goto :ffmpeg_broken
echo       ffmpeg is ready.

rem ---- 4. app files --------------------------------------------------------
echo [4/4] Checking the app files ...
if not exist "assets\DejaVuSans.ttf" echo       WARNING: the assets folder is incomplete. Text captions may not work.
if not exist "assets\NotoSansDevanagari.ttf" echo       WARNING: the Hindi font is missing from assets.

echo.
echo ==========================================
echo  Setup finished.
echo  Double-click START_EDITOR.bat to open the app.
echo  Optional: double-click SETUP_CAPTIONS.bat to add auto speech captions.
echo ==========================================
echo.
pause
exit /b 0

rem ---- error paths ---------------------------------------------------------
:no_python
echo.
echo Python was not found on this computer.
echo.
echo 1. Open https://www.python.org/downloads/windows/
echo 2. Download Python 3.12 and install it.
echo 3. Tick "Add python.exe to PATH" in the installer.
echo 4. Run this SETUP_WINDOWS.bat again.
echo.
pause
exit /b 1

:old_python
echo.
echo Your Python is too old. This app needs Python 3.10 or newer.
echo Please install Python 3.12 from https://www.python.org/downloads/windows/
echo.
pause
exit /b 1

:venv_failed
echo.
echo The private Python folder could not be made.
echo Close other programs, then run SETUP_WINDOWS.bat again.
echo.
pause
exit /b 1

:pip_failed
echo.
echo The PySide6 install failed.
echo Check the internet connection and any company proxy, then run this file again.
echo If it keeps failing, try this command by hand in this folder:
echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
echo.
pause
exit /b 1

:qt_failed
echo.
echo PySide6 is installed, but the video player part did not load.
echo Please run SETUP_WINDOWS.bat again.
echo If the problem stays, send this message to your developer.
echo.
pause
exit /b 1

:download_failed
echo.
echo The ffmpeg download failed.
echo.
echo Check the internet connection, then run SETUP_WINDOWS.bat again.
echo Or download ffmpeg by hand from https://www.gyan.dev/ffmpeg/builds/
echo and put ffmpeg.exe and ffprobe.exe into the "ffmpeg" folder next to this file.
echo.
pause
exit /b 1

:unzip_failed
echo.
echo The ffmpeg zip did not unpack. Download it by hand from
echo https://www.gyan.dev/ffmpeg/builds/ and put ffmpeg.exe and ffprobe.exe
echo into the "ffmpeg" folder.
echo.
pause
exit /b 1

:ffmpeg_broken
echo.
echo ffmpeg.exe is in the ffmpeg folder, but it does not run.
echo Delete the "ffmpeg" folder, then run SETUP_WINDOWS.bat again.
echo.
pause
exit /b 1
