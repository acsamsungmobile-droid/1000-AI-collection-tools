"""Find ffmpeg, fonts and work folders on the user's computer."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile


class AppError(Exception):
    """A problem we can show to the user in a plain dialog."""


def app_root() -> str:
    """Folder that holds the app program (works for source runs and for the built .exe)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_root() -> str:
    """Folder that holds data files (assets, README).

    PyInstaller puts data under _internal (sys._MEIPASS), not next to the .exe.
    """
    bundle = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and bundle:
        return bundle
    return app_root()


def _exe_names() -> tuple[str, str]:
    if os.name == "nt":
        return "ffmpeg.exe", "ffprobe.exe"
    return "ffmpeg", "ffprobe"


def find_tools() -> tuple[str, str]:
    """Return (ffmpeg, ffprobe) paths. Search bundled folders, then PATH."""
    ff_name, fp_name = _exe_names()
    roots = [app_root()]
    bundle = resource_root()
    if bundle not in roots:
        roots.append(bundle)
    folders = [os.environ.get("SPA_FFMPEG_DIR", "")]
    for root in roots:
        folders += [
            os.path.join(root, "ffmpeg"),
            os.path.join(root, "vendor", "ffmpeg"),
            os.path.join(root, "ffmpeg", "bin"),
        ]
    for folder in folders:
        if not folder:
            continue
        ffm = os.path.join(folder, ff_name)
        fpr = os.path.join(folder, fp_name)
        if os.path.isfile(ffm) and os.path.isfile(fpr):
            return ffm, fpr

    ffm = shutil.which("ffmpeg")
    fpr = shutil.which("ffprobe")
    if ffm and fpr:
        return ffm, fpr

    raise AppError(
        "ffmpeg was not found.\n\n"
        "Run SETUP_WINDOWS.bat one time. It puts ffmpeg inside the 'ffmpeg' folder.\n"
        "Or put ffmpeg.exe and ffprobe.exe into a folder named 'ffmpeg' next to this app."
    )


def work_dir() -> str:
    """Private folder for temporary previews and thumbnails."""
    base = os.environ.get("SPA_DATA_DIR")
    if not base:
        if os.name == "nt":
            base = os.path.join(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()), "SpaPromoEditor")
        else:
            base = os.path.join(os.path.expanduser("~"), ".spa_promo_editor")
    for sub in ("", "temp", "thumbs"):
        os.makedirs(os.path.join(base, sub), exist_ok=True)
    return base


def temp_dir() -> str:
    return os.path.join(work_dir(), "temp")


def thumbs_dir() -> str:
    return os.path.join(work_dir(), "thumbs")


def documents_dir() -> str:
    return os.path.join(os.path.expanduser("~"), "Documents")


_FONT_CACHE: dict[str, str] = {}


def find_font(for_text: str = "") -> str:
    """Pick a font file. Hindi text needs a Devanagari font, so we look for one."""
    devanagari = any("\u0900" <= ch <= "\u097f" for ch in for_text)
    key = "deva" if devanagari else "latin"
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]

    assets = os.path.join(resource_root(), "assets")
    if devanagari:
        candidates = [
            os.path.join(assets, "NotoSansDevanagari.ttf"),
            "C:/Windows/Fonts/Nirmala.ttf",
            "C:/Windows/Fonts/NirmalaUI.ttf",
            "C:/Windows/Fonts/mangal.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    else:
        candidates = [
            os.path.join(assets, "DejaVuSans-Bold.ttf"),
            os.path.join(assets, "DejaVuSans.ttf"),
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    for path in candidates:
        if os.path.isfile(path):
            _FONT_CACHE[key] = path
            return path

    # Last resort: any .ttf below the system font folder that ffmpeg can read.
    for folder in ("/usr/share/fonts/truetype", "C:/Windows/Fonts"):
        for root, _dirs, files in os.walk(folder):
            for name in sorted(files):
                if name.lower().endswith(".ttf"):
                    found = os.path.join(root, name)
                    _FONT_CACHE[key] = found
                    return found
    raise AppError("No font file was found for the text overlay.")


def filter_path(path: str) -> str:
    """Escape a file path so ffmpeg can use it inside a filter option."""
    return path.replace("\\", "/").replace(":", "\\:")
