@echo off
rem Build the Windows program folder and the installer in one go.
rem Run SETUP_WINDOWS.bat first, so .venv and the ffmpeg folder are ready.
rem 1. PyInstaller builds dist\SpaPromoEditor.
rem 2. The script checks the bundled files and runs the program self-test.
rem 3. Inno Setup builds installer\Output\SpaPromoEditor-Setup.exe.
rem    If Inno Setup is missing, the script tries to install it with winget.
setlocal EnableExtensions
cd /d "%~dp0"
title Spa Promo Editor - build

if not exist ".venv\Scripts\python.exe" (
  echo Run SETUP_WINDOWS.bat first.
  pause
  exit /b 1
)
if not exist "ffmpeg\ffmpeg.exe" (
  echo The ffmpeg folder is missing. Run SETUP_WINDOWS.bat first.
  pause
  exit /b 1
)

echo [1/6] Installing PyInstaller ...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --upgrade pyinstaller
if errorlevel 1 (
  echo PyInstaller install failed. Check the internet connection.
  pause
  exit /b 1
)

echo [2/6] Cleaning old build folders ...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

echo [3/6] Building SpaPromoEditor.exe ...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean SpaPromoEditor.spec
if errorlevel 1 (
  echo.
  echo The build failed. Read the errors above.
  pause
  exit /b 1
)

rem ---- checks: these files go missing silently, so test them ---------------
set "APPDIR=dist\SpaPromoEditor"
set "INTERNAL=%APPDIR%\_internal"
set "PROBLEM="

set "MULTIMEDIA="
if exist "%INTERNAL%\PySide6\plugins\multimedia" set "MULTIMEDIA=1"
if exist "%INTERNAL%\PySide6\Qt\plugins\multimedia" set "MULTIMEDIA=1"

if not exist "%APPDIR%\SpaPromoEditor.exe" set "PROBLEM=program"
if not exist "%INTERNAL%\ffmpeg\ffmpeg.exe" if not exist "%APPDIR%\ffmpeg\ffmpeg.exe" set "PROBLEM=ffmpeg"
if not exist "%INTERNAL%\ffmpeg\ffprobe.exe" if not exist "%APPDIR%\ffmpeg\ffprobe.exe" set "PROBLEM=ffmpeg"
if not exist "%INTERNAL%\assets\NotoSansDevanagari.ttf" if not exist "%APPDIR%\assets\NotoSansDevanagari.ttf" set "PROBLEM=assets"
if not defined MULTIMEDIA set "PROBLEM=multimedia"

if not "%PROBLEM%"=="" (
  echo.
  echo BUILD CHECK FAILED: %PROBLEM% is missing from the program folder.
  echo Read RESEARCH_video_editor.md, section 4, and check SpaPromoEditor.spec.
  echo.
  pause
  exit /b 1
)

copy /y "README.md" "%APPDIR%\README.md" >nul 2>nul
copy /y "RESEARCH_video_editor.md" "%APPDIR%\RESEARCH_video_editor.md" >nul 2>nul
copy /y "START_HERE.txt" "%APPDIR%\START_HERE.txt" >nul 2>nul
copy /y "FEATURES_ROADMAP.md" "%APPDIR%\FEATURES_ROADMAP.md" >nul 2>nul
copy /y "CODE_REVIEW.md" "%APPDIR%\CODE_REVIEW.md" >nul 2>nul
copy /y "CUSTOM_AI_SETUP.md" "%APPDIR%\CUSTOM_AI_SETUP.md" >nul 2>nul

echo [4/6] Running the program self-test ...
"%APPDIR%\SpaPromoEditor.exe" --selftest
if errorlevel 1 (
  echo.
  echo SELFTEST FAILED. The program folder is not complete.
  echo Send the text above to your helper.
  pause
  exit /b 1
)

echo [5/6] Looking for Inno Setup ...
set "ISCC="
for %%P in (
  "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
  "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
  "%ProgramFiles%\Inno Setup 6\ISCC.exe"
) do if not defined ISCC if exist "%%~P" set "ISCC=%%~P"
if defined ISCC goto :have_inno

where ISCC.exe >nul 2>nul
if not errorlevel 1 set "ISCC=ISCC.exe"
if defined ISCC goto :have_inno

where winget >nul 2>nul
if errorlevel 1 goto :no_inno
echo Inno Setup is not installed. Trying to install it with winget ...
winget install --id JRSoftware.InnoSetup -e --silent --accept-package-agreements --accept-source-agreements
for %%P in (
  "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
  "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
  "%ProgramFiles%\Inno Setup 6\ISCC.exe"
) do if not defined ISCC if exist "%%~P" set "ISCC=%%~P"
if not defined ISCC goto :no_inno

:have_inno
echo [6/6] Building the installer with Inno Setup ...
if not exist "installer\Output" mkdir "installer\Output"
if exist "installer\Output\SpaPromoEditor-Setup.exe" del /q "installer\Output\SpaPromoEditor-Setup.exe"
"%ISCC%" "installer\SpaPromoEditor.iss"
if errorlevel 1 goto :inno_fail
if not exist "installer\Output\SpaPromoEditor-Setup.exe" goto :inno_fail

echo.
echo ==========================================
echo  Build finished.
echo  Program folder: %APPDIR%\SpaPromoEditor.exe
echo  Installer:      installer\Output\SpaPromoEditor-Setup.exe
echo.
echo  Test the installer on a clean Windows PC.
echo ==========================================
echo.
pause
exit /b 0

:no_inno
echo.
echo The program folder is ready, but the installer was not built.
echo Inno Setup was not found and winget could not install it.
echo Install Inno Setup from https://jrsoftware.org/isdl.php
echo Then run build_windows.bat again.
echo.
pause
exit /b 1

:inno_fail
echo.
echo The installer build failed. Read the Inno Setup text above.
echo The program folder %APPDIR% is still ready to use.
echo.
pause
exit /b 1
