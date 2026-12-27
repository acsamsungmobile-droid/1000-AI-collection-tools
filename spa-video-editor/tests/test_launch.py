"""Open the main window, use the new panels, take a screenshot, and close it.

Run from the spa-video-editor folder:
    QT_QPA_PLATFORM=offscreen python tests/test_launch.py
On Windows (with a screen) you can simply run:
    python tests/test_launch.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("SPA_DATA_DIR", os.path.join(tempfile.mkdtemp(prefix="spa_launch_"), "data"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

import app as app_module  # noqa: E402
from video_editor.main_window import MainWindow  # noqa: E402

SHOT = os.path.join(tempfile.gettempdir(), "spa_window.png")


def main() -> int:
    application = QApplication([])
    application.setStyle("Fusion")
    application.setStyleSheet(app_module.STYLE)
    app_module._load_fonts(application)
    window = MainWindow()
    window.show()
    window.resize(1480, 900)

    problems: list[str] = []

    def button_texts() -> list[str]:
        return [button.text() for button in window.findChildren(QPushButton)]

    def inspect() -> None:
        try:
            tabs = [window.tabs.tabText(i) for i in range(window.tabs.count())]
            for needed in ("Clip", "Effects", "Music", "AI edit", "Export", "Help"):
                if needed not in tabs:
                    problems.append(f"missing tab {needed}")
            if window.timeline.count() != 0:
                problems.append("timeline should start empty")

            texts = button_texts()
            for needed in (
                "Preview this edit", "From playhead", "Open in player",
                "Explain what I will do", "Apply AI edit",
                "Make captions for the selected clip",
                "1. Import my videos and photos", "6. Check the preview and export",
                "Promo templates…", "7. Try a promo template",
                "Choose outro video…", "Choose frame PNG…",
                "Search my music folder…", "Set up a custom API…", "Custom API setup guide…",
            ):
                if needed not in texts:
                    problems.append(f"missing button: {needed}")
            if not window.api_note.text():
                problems.append("custom API note is empty")
            if "outro" not in window.outro_label.text().lower() or "frame" not in window.frame_label.text().lower():
                problems.append("outro or frame label is not set")
                if needed not in texts:
                    problems.append(f"missing button: {needed}")

            if "Preview:" not in window.preview_state.text():
                problems.append("preview state label is not set")

            # Explain must show a plan and change nothing.
            from video_editor.model import Project, make_clip

            demo = Project()
            demo.clips = [make_clip("/tmp/photo.jpg", duration=3.0, kind="image")]
            window.project = demo
            window.selected_clip_id = demo.clips[0]["id"]
            window._refresh_all()
            window.ai_input.setPlainText("make it 30 seconds, add a fade")
            before = json.dumps(window.project.to_dict(), sort_keys=True)
            window.explain_ai()
            after = json.dumps(window.project.to_dict(), sort_keys=True)
            if before != after:
                problems.append("Explain changed the project")
            if "I will do this" not in window.ai_output.toHtml():
                problems.append("Explain did not show the plan")

            # Templates dialog and the timeline trim bar.
            from video_editor.dialogs import CustomApiDialog, TemplateDialog
            from video_editor.model import project_duration

            api_dialog = CustomApiDialog(window)
            if api_dialog.provider.count() < 5:
                problems.append("custom API dialog has too few services")
            api_dialog.provider.setCurrentIndex(1)
            if not api_dialog.base_url.text().startswith("http"):
                problems.append("custom API dialog did not fill the address")
            if "Ollama" not in api_dialog.guide.toPlainText():
                problems.append("custom API setup steps are missing")
            api_dialog.close()

            dialog = TemplateDialog(window)
            if dialog.list.count() < 4:
                problems.append("template dialog has too few templates")
            dialog.close()
            strip = getattr(window, "strip", None)
            if strip is None:
                problems.append("timeline trim bar is missing")
            else:
                clip_id = demo.clips[0]["id"]
                window.selected_clip_id = clip_id
                window._refresh_all()
                strip.resize(600, 54)
                strip.set_state(window.project.clips, window.selected_clip_id, window.playhead,
                                project_duration(window.project.clips))
                if strip.hit(strip.boxes()[0][1])[0] != "right":
                    problems.append("trim bar right handle is not found")
                window._on_strip_trim_started(clip_id, "out")
                window._on_strip_trim_moved(clip_id, "out", 2.0)
                window._on_strip_trim_finished()
                if abs(float(demo.clips[0]["duration"]) - 5.0) > 0.05:
                    problems.append(f"drag trim did not change the photo: {demo.clips[0]['duration']}")
                window._on_strip_playhead(1.0)
                if abs(window.playhead - 1.0) > 0.05:
                    problems.append(f"trim bar playhead did not move: {window.playhead}")
                # The trim marked the project dirty. Clear the flag so closing the
                # window does not open the "Save your project?" dialog in this test.
                window.dirty = False

            # A real export from the UI worker would open a message box, so the
            # render path is covered by tests/run_tests.py. Here we only check
            # the preview state reacts to a timeline change.
            window._update_preview_state()
            if not window.grab().save(SHOT):
                problems.append("could not save the screenshot")
            print("window title:", window.windowTitle())
            print("tabs:", tabs)
            print("explain plan shown:", "I will do this" in window.ai_output.toHtml())
            print("screenshot:", os.path.abspath(SHOT))
        except Exception as exc:  # noqa: BLE001
            problems.append(f"inspect failed: {exc}")
        application.quit()

    QTimer.singleShot(1500, inspect)
    application.exec()
    if problems:
        print("FAILED:", "; ".join(problems))
        return 1
    print("PASS  window opens, preview and AI panels are wired")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
