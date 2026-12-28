"""Start spa-video-editor."""

from __future__ import annotations

import os
import sys
import traceback

os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication, QMessageBox

from video_editor import APP_NAME, APP_VERSION
from video_editor.main_window import MainWindow
from video_editor.paths import app_root, resource_root

STYLE = """
QWidget { background-color: #0f1319; color: #e7ecf3; font-size: 13px; font-family: "Segoe UI", "DejaVu Sans", Arial; }
QMainWindow, QDialog { background-color: #0b0f15; }
QMenuBar { background-color: #0b0f15; color: #cfd6e2; padding: 2px; }
QMenuBar::item { padding: 6px 10px; border-radius: 6px; }
QMenuBar::item:selected { background-color: #1c2330; color: #ffffff; }
QMenu { background-color: #151a24; border: 1px solid #262d3a; border-radius: 8px; padding: 4px; }
QMenu::item { padding: 6px 14px; border-radius: 6px; }
QMenu::item:selected { background-color: #23304a; color: #ffffff; }
QStatusBar { background-color: #090c12; color: #8a95a6; font-size: 12px; }
QLabel#panelTitle { font-size: 15px; font-weight: 700; color: #ffffff; letter-spacing: 0.3px; }
QLabel#hint { color: #8a95a6; font-size: 12px; }
QLabel#totalLabel { color: #6fd3a3; font-weight: 700; }
QLabel#effectHelp { background-color: #131a26; border: 1px solid #23304a; border-radius: 8px; padding: 8px; color: #cfd6e2; }
QFrame#sidePanel { background-color: #121722; border: 1px solid #1e2532; border-radius: 10px; }
QFrame#startBox { background-color: #141c2a; border: 1px solid #2a3a55; border-radius: 10px; }
QFrame#previewPanel { background-color: #090c12; border: 1px solid #1e2532; border-radius: 10px; }
QLabel#videoFallback { background-color: #000000; color: #6b7688; border-radius: 8px; }
QPushButton { background-color: #1b2230; border: 1px solid #2a3344; border-radius: 8px; padding: 7px 12px; color: #e7ecf3; font-weight: 500; }
QPushButton:hover { background-color: #252d3d; border-color: #3a4558; }
QPushButton:pressed { background-color: #1a202c; }
QPushButton:disabled { color: #4b5566; background-color: #121722; border-color: #1e2532; }
QPushButton#primary { background-color: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #3fa07a, stop:1 #2d7a5c); border-color: #4ab88a; color: #ffffff; font-weight: 600; }
QPushButton#primary:hover { background-color: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #4ab386, stop:1 #348a66); border-color: #6fd3a3; }
QPushButton#primary:pressed { background-color: #2d7a5c; }
QListWidget { background-color: #0d1118; border: 1px solid #1e2532; border-radius: 8px; alternate-background-color: #11161f; outline: 0; }
QListWidget::item { padding: 6px 8px; border-bottom: 1px solid #141a24; color: #e7ecf3; border-radius: 4px; }
QListWidget::item:hover { background-color: #161d29; }
QListWidget::item:selected { background-color: #1e2a42; color: #ffffff; border: 1px solid #2f4568; }
QListWidget::item:alternate:selected { background-color: #1e2a42; color: #ffffff; }
QWidget#tabPage { background-color: #121722; }
QScrollArea > QWidget > QWidget { background-color: #121722; }
QTabWidget::pane { border: 1px solid #1e2532; border-radius: 8px; background-color: #121722; margin-top: -1px; }
QTabBar::tab { background-color: #0d1118; padding: 8px 14px; border: 1px solid #1e2532; border-bottom: none; border-top-left-radius: 8px; border-top-right-radius: 8px; color: #9aa4b2; margin-right: 2px; }
QTabBar::tab:selected { background-color: #1e2a42; color: #ffffff; border-color: #2f4568; }
QTabBar::tab:hover:!selected { background-color: #151a24; color: #cfd6e2; }
QLineEdit, QTextEdit, QTextBrowser, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #0d1118; border: 1px solid #242d3c; border-radius: 8px; padding: 6px 8px; color: #e7ecf3; selection-background-color: #2f4568; }
QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color: #4ab88a; }
QComboBox QAbstractItemView { background-color: #151a24; border: 1px solid #242d3c; selection-background-color: #1e2a42; border-radius: 6px; padding: 4px; }
QProgressBar { border: 1px solid #242d3c; border-radius: 8px; text-align: center; background-color: #0d1118; color: #cfd6e2; height: 20px; }
QProgressBar::chunk { background-color: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #2d7a5c, stop:1 #6fd3a3); border-radius: 7px; }
QSlider::groove:horizontal { height: 6px; background: #1e2532; border-radius: 3px; }
QSlider::handle:horizontal { background: qradialgradient(cx:0.5,cy:0.5,radius:0.5, stop:0 #6fd3a3, stop:1 #2d7a5c); width: 16px; margin: -6px 0; border-radius: 8px; border: 1px solid #0b0f15; }
QSlider::sub-page:horizontal { background: #2d7a5c; border-radius: 3px; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: #0d1118; width: 10px; border-radius: 5px; margin: 2px; }
QScrollBar::handle:vertical { background: #2a3344; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #3a4558; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: #0d1118; height: 10px; border-radius: 5px; margin: 2px; }
QScrollBar::handle:horizontal { background: #2a3344; border-radius: 5px; min-width: 30px; }
QSplitter::handle { background-color: #141a24; height: 5px; border-radius: 2px; }
QSplitter::handle:hover { background-color: #2d7a5c; }
QCheckBox { spacing: 10px; color: #cfd6e2; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid #2a3344; background: #0d1118; }
QCheckBox::indicator:checked { background: #2d7a5c; border-color: #4ab88a; image: none; }
QGroupBox { border: 1px solid #1e2532; border-radius: 8px; margin-top: 10px; padding-top: 12px; color: #9aa4b2; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 6px; color: #cfd6e2; }
QToolTip { background-color: #151a24; color: #e7ecf3; border: 1px solid #2a3344; border-radius: 6px; padding: 4px 8px; }
"""



def _excepthook(exc_type, exc_value, exc_tb) -> None:
    text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    try:
        QMessageBox.critical(None, "Unexpected problem", text[:4000])
    except Exception:
        print(text, file=sys.stderr)


def _load_fonts(app: QApplication) -> None:
    """Use the bundled fonts, so text looks the same on every computer."""
    families = set(QFontDatabase.families())
    loaded: list[str] = []
    for name in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "NotoSansDevanagari.ttf"):
        path = os.path.join(resource_root(), "assets", name)
        if os.path.isfile(path):
            family = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(path))
            loaded.extend(family)
    preferred = ["Segoe UI", "DejaVu Sans", "Arial"]
    for family in preferred:
        if family in families or family in loaded:
            font = QFont(family, 10)
            font.setStyleStrategy(QFont.PreferAntialias)
            app.setFont(font)
            break


def selftest() -> int:
    """Check the parts that break silently in a packaged build.

    Run:  SpaPromoEditor.exe --selftest
    """
    from video_editor import paths as app_paths

    ok = True
    try:
        ffmpeg, ffprobe = app_paths.find_tools()
        print("ffmpeg :", ffmpeg)
        print("ffprobe:", ffprobe)
    except Exception as exc:
        print("ffmpeg : FAILED -", exc)
        ok = False
    try:
        from PySide6.QtMultimedia import QMediaPlayer  # noqa: F401
        from PySide6.QtMultimediaWidgets import QVideoWidget  # noqa: F401
        print("video  : Qt Multimedia is available")
    except Exception as exc:
        print("video  : FAILED -", exc)
        ok = False
    for name in ("DejaVuSans-Bold.ttf", "NotoSansDevanagari.ttf"):
        path = os.path.join(app_paths.resource_root(), "assets", name)
        print("font   :", name, "OK" if os.path.isfile(path) else "MISSING")
        ok = ok and os.path.isfile(path)
    plugin_roots = [app_paths.resource_root(), app_paths.app_root()]
    if not getattr(sys, "frozen", False):
        try:
            import PySide6
            plugin_roots.append(os.path.dirname(PySide6.__file__))
        except Exception:
            pass
    plugin_found = ""
    for root in plugin_roots:
        for rel in (
            ("PySide6", "plugins", "multimedia"),
            ("PySide6", "Qt", "plugins", "multimedia"),
            ("plugins", "multimedia"),
            ("Qt", "plugins", "multimedia"),
        ):
            folder = os.path.join(root, *rel)
            if os.path.isdir(folder):
                plugin_found = folder
                break
        if plugin_found:
            break
    print("plugin :", plugin_found if plugin_found else "MISSING Qt multimedia plugin")
    ok = ok and bool(plugin_found)
    for name in ("README.md", "RESEARCH_video_editor.md"):
        path = os.path.join(app_paths.resource_root(), name)
        print("doc    :", name, "OK" if os.path.isfile(path) else "MISSING")
    print("SELFTEST", "OK" if ok else "FAILED")
    return 0 if ok else 1


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    _load_fonts(app)
    sys.excepthook = _excepthook
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
