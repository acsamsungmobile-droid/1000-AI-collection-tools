Licences for Spa Promo Editor
=============================

This app itself is a private tool for Sam. It uses these free parts:

1. ffmpeg (video engine)
   - The app calls ffmpeg.exe and ffprobe.exe as separate programs. It does not
     link ffmpeg into the app.
   - The Windows build that SETUP_WINDOWS.bat downloads comes from gyan.dev
     (https://www.gyan.dev/ffmpeg/builds/). Those builds are GPLv3.
   - FFmpeg project licence page: https://ffmpeg.org/legal.html
   - If you give this app to other people, keep the ffmpeg licence text with
     it and give them the exact ffmpeg source for the build you ship.
     gyan.dev publishes the source on the same download page.
   - For paid closed-source distribution, use an LGPL build of ffmpeg
     (built without --enable-gpl) instead, and read the checklist on the
     FFmpeg legal page.

2. PySide6 / Qt for Python
   - LGPLv3 for the Qt libraries. PySide6 wheel: https://pypi.org/project/PySide6/
   - The PyInstaller build keeps Qt as separate DLL files in the program
     folder, so a user can replace them.

3. Fonts in the assets folder
   - DejaVuSans.ttf, DejaVuSans-Bold.ttf: DejaVu licence (see DejaVu-LICENSE.txt)
   - NotoSansDevanagari.ttf: SIL Open Font License 1.1
     (see OFL-NotoSansDevanagari.txt)

4. PyInstaller bootloader (only in the built .exe)
   - GPLv2-or-later with a special exception that allows distributing built
     programs under any licence. https://pyinstaller.org/

Music
-----
The app does not include music. Sam must use songs he has the right to use
for commercial posts. See the README and the in-app Help for short notes.

This note is practical information, not legal advice.
