# PyInstaller spec for Spa Promo Editor (Windows onedir build).
# Build with:  .venv\Scripts\python.exe -m PyInstaller --noconfirm --clean SpaPromoEditor.spec
#
# Notes from the packaging research:
# - Qt Multimedia uses its FFmpeg plugin. PyInstaller's Qt hooks collect it,
#   but only when QtMultimedia is imported in the code (it is, in main_window).
# - The app must find ffmpeg next to the .exe or inside _internal/ffmpeg.
#   paths.py checks both.
# - Data files land in _internal when frozen, so paths.resource_root() uses
#   sys._MEIPASS.

import os
import sys

from PyInstaller.utils.hooks import collect_submodules

APP_NAME = "SpaPromoEditor"
ROOT = os.path.abspath(SPECPATH)

datas = [
    (os.path.join(ROOT, "assets"), "assets"),
    (os.path.join(ROOT, "README.md"), "."),
    (os.path.join(ROOT, "RESEARCH_video_editor.md"), "."),
    (os.path.join(ROOT, "FEATURES_ROADMAP.md"), "."),
    (os.path.join(ROOT, "CODE_REVIEW.md"), "."),
    (os.path.join(ROOT, "CUSTOM_AI_SETUP.md"), "."),
    (os.path.join(ROOT, "START_HERE.txt"), "."),
]
licenses_dir = os.path.join(ROOT, "licenses")
if os.path.isdir(licenses_dir):
    datas.append((licenses_dir, "licenses"))

# Bundle ffmpeg.exe and ffprobe.exe. On Linux (for a build check only) the
# names have no .exe.
binaries = []
for name in ("ffmpeg.exe", "ffprobe.exe", "ffmpeg", "ffprobe"):
    path = os.path.join(ROOT, "ffmpeg", name)
    if os.path.isfile(path):
        binaries.append((path, "ffmpeg"))

hiddenimports = [
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "video_editor.captions",
    "video_editor.preview",
    "video_editor.textrender",
    "video_editor.timeline",
    "video_editor.templates",
    "video_editor.music_library",
    "video_editor.custom_ai",
]
# Optional: faster-whisper is only bundled if it was installed when building.
try:
    import faster_whisper  # noqa: F401

    hiddenimports += collect_submodules("faster_whisper")
except Exception:
    pass

a = Analysis(
    [os.path.join(ROOT, "app.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy.testing"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX can break Qt plugins
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name=APP_NAME,
)
