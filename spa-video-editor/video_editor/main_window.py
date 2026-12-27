"""The main window of Spa Promo Editor."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import threading
import time
from html import escape as html_escape

from PySide6.QtCore import QObject, QPointF, QRectF, QRunnable, QSize, Qt, QThread, QThreadPool, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QIcon, QKeySequence, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
    QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QMessageBox, QProgressBar, QPushButton, QScrollArea, QSlider, QSpinBox,
    QSplitter, QTabWidget, QTextBrowser, QTextEdit, QVBoxLayout, QWidget,
)

from . import APP_NAME, APP_VERSION, captions as captions_mod, ffmpeg_utils, paths, preview as preview_mod
from . import custom_ai, music_library, timeline as timeline_helpers
from .ai import EXAMPLES, parse_instruction
from .dialogs import (
    CustomApiDialog, HELP_HTML, MusicLibraryDialog, SlideshowDialog, TemplateDialog, TextDialog,
    ask_open_project, ask_save_project,
)
from .templates import apply_template
from .effects import (
    CATEGORIES, EFFECTS, EFFECT_BY_ID, TRANSITION_CHOICES, add_effect, effect_description,
    effect_label, new_effect, remove_effect,
)
from .model import (
    AUDIO_FILTER, MEDIA_FILTER, PROJECT_EXT, Project, QUALITY_PRESETS, SIZE_PRESETS,
    clip_duration, find_clip_at, kind_for, make_clip, make_music, project_duration,
    resolved_transitions,
)

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PySide6.QtMultimediaWidgets import QVideoWidget
    MEDIA_OK = True
except Exception:  # pragma: no cover - only when Qt Multimedia is missing
    MEDIA_OK = False


# ----------------------------------------------------------------------------
# Background helpers
# ----------------------------------------------------------------------------
class ThumbSignals(QObject):
    done = Signal(str, str)


class ThumbTask(QRunnable):
    def __init__(self, path: str):
        super().__init__()
        self.path = path
        self.signals = ThumbSignals()

    def run(self) -> None:
        name = hashlib.md5(self.path.encode("utf-8", "replace")).hexdigest() + ".png"
        out_png = os.path.join(paths.thumbs_dir(), name)
        if not os.path.isfile(out_png):
            ffmpeg_utils.make_thumbnail(self.path, out_png, 0.5)
        self.signals.done.emit(self.path, out_png if os.path.isfile(out_png) else "")


class RenderWorker(QThread):
    progress = Signal(int)
    ok = Signal(str, float)
    fail = Signal(str)

    def __init__(self, project: Project, out_path: str, width: int, height: int, fps: int,
                 crf: int, preset: str, with_music: bool = True, clips_override=None):
        super().__init__()
        self.project = project
        self.out_path = out_path
        self.width = width
        self.height = height
        self.fps = fps
        self.crf = crf
        self.preset = preset
        self.with_music = with_music
        self.clips_override = clips_override
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            duration = ffmpeg_utils.export_video(
                self.project, self.out_path, self.width, self.height, self.fps,
                self.crf, self.preset, progress=lambda f: self.progress.emit(int(f * 100)),
                cancel=self.cancel_event, with_music=self.with_music,
                clips_override=self.clips_override,
            )
            self.ok.emit(self.out_path, duration)
        except ffmpeg_utils.ExportCancelled:
            self.fail.emit("The render was stopped.")
        except paths.AppError as exc:
            self.fail.emit(str(exc))
        except Exception as exc:  # keep the app alive
            self.fail.emit(f"Unexpected problem: {exc}")


class CaptionWorker(QThread):
    """Speech to text in the background (optional faster-whisper package)."""

    progress = Signal(int)
    ok = Signal(list, dict)
    fail = Signal(str)

    def __init__(self, path: str, model_size: str, language: str | None):
        super().__init__()
        self.path = path
        self.model_size = model_size
        self.language = language
        self.cancel_event = threading.Event()

    def cancel(self) -> None:
        self.cancel_event.set()

    def run(self) -> None:
        try:
            segments, info = captions_mod.transcribe(
                self.path, self.model_size, self.language,
                progress=lambda p: self.progress.emit(int(p)),
                cancel=self.cancel_event,
            )
            self.ok.emit(segments, info)
        except captions_mod.CaptionCancelled:
            self.fail.emit("Auto captions were stopped. No captions were added.")
        except paths.AppError as exc:
            self.fail.emit(str(exc))
        except Exception as exc:  # download or model problem
            self.fail.emit(
                "Auto captions could not run.\n\n" + str(exc) +
                "\n\nThe first run needs internet for the model download. "
                "After that it works offline. Base is smaller and faster than Small."
            )


class TimelineList(QListWidget):
    reordered = Signal()

    def dropEvent(self, event) -> None:
        super().dropEvent(event)
        self.reordered.emit()


class TimelineStrip(QWidget):
    """A thin bar of clip boxes under the clip list.

    Drag the orange ends of the selected box to trim a clip.
    Drag the white line to move the playhead.
    """

    trimStarted = Signal(str, str)
    trimMoved = Signal(str, str, float)
    trimFinished = Signal()
    playheadMoved = Signal(float)
    clipClicked = Signal(str)

    HANDLE = 9

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(52)
        self.setMaximumHeight(60)
        self.setMouseTracking(True)
        self.setToolTip("Drag the orange ends of the selected clip to trim it.\n"
                        "Drag the white line to move the playhead.")
        self.clips: list[dict] = []
        self.selected_id: str | None = None
        self.playhead = 0.0
        self.total = 0.0
        self._drag: dict | None = None

    def set_state(self, clips, selected_id, playhead: float, total: float) -> None:
        self.clips = clips or []
        self.selected_id = selected_id
        self.playhead = float(playhead or 0.0)
        self.total = float(total or 0.0)
        self.update()

    def boxes(self) -> list[tuple[float, float]]:
        return timeline_helpers.layout(self.clips, self.width(), timeline_helpers.GAP, timeline_helpers.MIN_PX)

    def selected_box(self):
        for clip, box in zip(self.clips, self.boxes()):
            if clip["id"] == self.selected_id:
                return clip, box
        return None, None

    def hit(self, x: float):
        """What is under x: one of ('left', clip), ('right', clip) or ('play', None)."""
        clip, box = self.selected_box()
        if clip and box:
            if clip.get("kind") != "image" and abs(x - box[0]) <= self.HANDLE:
                return "left", clip
            if abs(x - box[1]) <= self.HANDLE:
                return "right", clip
        return "play", None

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.LeftButton or not self.clips:
            return
        x = event.position().x()
        kind, clip = self.hit(x)
        if kind in ("left", "right"):
            side = "in" if kind == "left" else "out"
            self._drag = {"clip": clip, "side": side, "x0": x,
                          "pps": max(1.0, self.width() / max(0.1, self.total or project_duration(self.clips)))}
            self.trimStarted.emit(clip["id"], side)
            return
        for other, (x0, x1) in zip(self.clips, self.boxes()):
            if x0 <= x <= x1 and other["id"] != self.selected_id:
                self.clipClicked.emit(other["id"])
                return
        self._drag = {"play": True}
        self._move_playhead(x)

    def mouseMoveEvent(self, event) -> None:
        x = event.position().x()
        if not self._drag:
            kind, _clip = self.hit(x)
            self.setCursor(Qt.SizeHorCursor if kind in ("left", "right") else Qt.ArrowCursor)
            return
        if self._drag.get("play"):
            self._move_playhead(x)
            return
        delta = (x - self._drag["x0"]) / self._drag["pps"]
        self.trimMoved.emit(self._drag["clip"]["id"], self._drag["side"], delta)

    def mouseReleaseEvent(self, event) -> None:
        if not self._drag:
            return
        was_trim = "clip" in self._drag
        self._drag = None
        if was_trim:
            self.trimFinished.emit()

    def _move_playhead(self, x: float) -> None:
        self.playheadMoved.emit(timeline_helpers.x_to_time(self.clips, x, self.width()
                                                           , timeline_helpers.GAP, timeline_helpers.MIN_PX))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        width = self.width()
        height = self.height()
        painter.fillRect(0, 0, width, height, QColor("#12151c"))
        painter.setPen(QPen(QColor("#2a3140"), 1))
        painter.drawRoundedRect(QRectF(0.5, 0.5, width - 1.0, height - 1.0), 6, 6)
        if not self.clips:
            painter.setPen(QColor("#77808f"))
            painter.drawText(self.rect(), int(Qt.AlignCenter), "Trim bar: add clips to see them here")
            painter.end()
            return
        top = 8.0
        bar_h = height - 16.0
        boxes = self.boxes()
        for index, (clip, (x0, x1)) in enumerate(zip(self.clips, boxes)):
            rect = QRectF(x0, top, max(2.0, x1 - x0), bar_h)
            selected = clip["id"] == self.selected_id
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#2e6e54") if clip.get("kind") == "image" else QColor("#31476b"))
            painter.drawRoundedRect(rect, 4, 4)
            if selected:
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(QColor("#f0a23c"), 2))
                painter.drawRoundedRect(rect, 4, 4)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#f0a23c"))
                painter.drawRoundedRect(QRectF(x1 - 3.0, top, 5.0, bar_h), 2, 2)
                if clip.get("kind") != "image":
                    painter.drawRoundedRect(QRectF(x0 - 2.0, top, 5.0, bar_h), 2, 2)
            if rect.width() > 16:
                painter.setPen(QColor("#e8edf4"))
                painter.drawText(rect.adjusted(5, 0, -5, 0), int(Qt.AlignVCenter | Qt.AlignLeft), str(index + 1))
        px = timeline_helpers.time_to_x(self.clips, self.playhead, width,
                                        timeline_helpers.GAP, timeline_helpers.MIN_PX)
        painter.setPen(QPen(QColor("#ffffff"), 2))
        painter.drawLine(QPointF(px, 2.0), QPointF(px, height - 2.0))
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QPointF(px, 5.0), 3.0, 3.0)
        painter.end()


def show_error(parent, title: str, message: str, details: str | None = None) -> None:
    """One clear error dialog. The long ffmpeg text goes under 'Show details'."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Critical)
    box.setWindowTitle(title)
    lines = (message or title).splitlines()
    box.setText(lines[0][:400])
    rest = "\n".join(lines[1:]).strip()
    if rest:
        box.setInformativeText(rest[:2000])
    extra = details or ("\n".join(lines[6:]).strip() if len(lines) > 6 else "")
    if extra:
        box.setDetailedText(extra[:8000])
    box.setStandardButtons(QMessageBox.Ok)
    box.exec()


# ----------------------------------------------------------------------------
# Main window
# ----------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.project = Project()
        self.media_paths: list[str] = []
        self.thumb_cache: dict[str, QIcon] = {}
        self.thumb_tasks: set = set()
        self.pool = QThreadPool.globalInstance()
        self.selected_clip_id: str | None = None
        self.selected_music_id: str | None = None
        self.undo_stack: list[str] = []
        self.playhead = 0.0
        self.last_export: str | None = None
        self.render_worker: RenderWorker | None = None
        self.render_purpose: str = ""
        self.preview_fingerprint: str | None = None
        self.preview_start: float = 0.0
        self.pending_preview: dict | None = None
        self.ai_plan = None
        self.ai_plan_text = ""
        self._api_rewrites: dict[str, str] = {}
        self.trim_anchor: dict | None = None
        self.caption_worker: CaptionWorker | None = None
        self.caption_cancel: threading.Event | None = None
        self._loading = False
        self.dirty = False
        self.param_widgets: dict[str, QDoubleSpinBox] = {}
        self.current_effect_id: str | None = None

        self.setWindowTitle(APP_NAME)
        self.resize(1480, 900)

        try:
            paths.find_tools()
        except paths.AppError as exc:
            QMessageBox.warning(self, "ffmpeg is missing", str(exc))

        self._build_ui()
        self._build_menu()
        self._refresh_all()

    # ------------------------------------------------------------------ UI
    def _build_menu(self) -> None:
        menu = self.menuBar()
        file_menu = menu.addMenu("&File")
        for label, shortcut, slot in [
            ("New project", QKeySequence.New, self.new_project),
            ("Open project…", QKeySequence.Open, self.open_project),
            ("Save project", QKeySequence.Save, self.save_project),
            ("Save project as…", QKeySequence.SaveAs, self.save_project_as),
        ]:
            action = QAction(label, self)
            action.setShortcut(shortcut)
            action.triggered.connect(slot)
            file_menu.addAction(action)
        file_menu.addSeparator()
        export_action = QAction("Export MP4…", self)
        export_action.setShortcut("Ctrl+E")
        export_action.triggered.connect(lambda: self.tabs.setCurrentWidget(self.export_tab))
        file_menu.addAction(export_action)
        file_menu.addSeparator()
        quit_action = QAction("Exit", self)
        quit_action.setShortcut("Ctrl+Q")
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        edit_menu = menu.addMenu("&Edit")
        undo_action = QAction("Undo", self)
        undo_action.setShortcut(QKeySequence.Undo)
        undo_action.triggered.connect(self.undo)
        edit_menu.addAction(undo_action)

        view_menu = menu.addMenu("&View")
        preview_action = QAction("Preview this edit", self)
        preview_action.setShortcut("Ctrl+R")
        preview_action.triggered.connect(self.preview_edit)
        view_menu.addAction(preview_action)
        from_playhead = QAction("Preview from the playhead", self)
        from_playhead.setShortcut("Ctrl+Shift+R")
        from_playhead.triggered.connect(self.preview_from_playhead)
        view_menu.addAction(from_playhead)
        open_player = QAction("Open the draft in the video player", self)
        open_player.triggered.connect(self.open_preview_in_player)
        view_menu.addAction(open_player)

        help_menu = menu.addMenu("&Help")
        steps_action = QAction("Step-by-step help", self)
        steps_action.triggered.connect(lambda: self.tabs.setCurrentWidget(self.help_tab))
        help_menu.addAction(steps_action)
        readme_action = QAction("Open README file", self)
        readme_action.triggered.connect(self._open_readme)
        help_menu.addAction(readme_action)
        research_action = QAction("Open research notes", self)
        research_action.triggered.connect(self._open_research)
        help_menu.addAction(research_action)
        about_action = QAction("About", self)
        about_action.triggered.connect(self._about)
        help_menu.addAction(about_action)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(10, 8, 10, 8)
        outer.setSpacing(10)

        outer.addWidget(self._build_left_panel())
        outer.addWidget(self._build_center_panel(), 1)
        outer.addWidget(self._build_right_panel())
        self.statusBar().showMessage("Ready. Import your clips on the left.")

    # ---- left: media library
    def _build_left_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("sidePanel")
        panel.setFixedWidth(310)
        layout = QVBoxLayout(panel)
        layout.setSpacing(8)

        title = QLabel("1. Media library")
        title.setObjectName("panelTitle")
        layout.addWidget(title)

        hint = QLabel("Your videos and photos stay on your computer. Nothing is uploaded.")
        hint.setWordWrap(True)
        hint.setObjectName("hint")
        layout.addWidget(hint)

        self.media_list = QListWidget()
        self.media_list.setIconSize(QSize(112, 64))
        self.media_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.media_list.itemDoubleClicked.connect(lambda _item: self.add_media_to_timeline())
        layout.addWidget(self.media_list, 1)

        import_btn = QPushButton("Import files…")
        import_btn.clicked.connect(self.import_media)
        layout.addWidget(import_btn)

        add_btn = QPushButton("Add to timeline")
        add_btn.setObjectName("primary")
        add_btn.clicked.connect(self.add_media_to_timeline)
        layout.addWidget(add_btn)

        slideshow_btn = QPushButton("Make slideshow from photos…")
        slideshow_btn.clicked.connect(self.make_slideshow)
        layout.addWidget(slideshow_btn)

        templates_btn = QPushButton("Promo templates…")
        templates_btn.setToolTip("Pick a ready-made style: shape, timing, transitions, look, fades and music levels.")
        templates_btn.clicked.connect(self.make_template)
        layout.addWidget(templates_btn)

        remove_btn = QPushButton("Remove from list")
        remove_btn.clicked.connect(self.remove_media)
        layout.addWidget(remove_btn)

        return panel

    # ---- center: preview + timeline
    def _build_center_panel(self) -> QWidget:
        splitter = QSplitter(Qt.Vertical)

        preview_panel = QFrame()
        preview_panel.setObjectName("previewPanel")
        pv = QVBoxLayout(preview_panel)
        pv.setContentsMargins(8, 8, 8, 8)
        pv.setSpacing(6)

        preview_title = QLabel("2. Preview")
        preview_title.setObjectName("panelTitle")
        pv.addWidget(preview_title)

        if MEDIA_OK:
            self.video_widget = QVideoWidget()
            self.video_widget.setMinimumHeight(240)
            self.player = QMediaPlayer(self)
            self.audio_output = QAudioOutput(self)
            self.audio_output.setVolume(0.9)
            self.player.setAudioOutput(self.audio_output)
            self.player.setVideoOutput(self.video_widget)
            self.player.errorOccurred.connect(self._media_error)
            pv.addWidget(self.video_widget, 1)
        else:
            self.video_widget = QLabel("The video preview needs Qt Multimedia.\n"
                                       "Use 'Open in player' to check the draft in your video player.")
            self.video_widget.setAlignment(Qt.AlignCenter)
            self.video_widget.setMinimumHeight(240)
            self.video_widget.setObjectName("videoFallback")
            self.player = None
            pv.addWidget(self.video_widget, 1)

        controls = QHBoxLayout()
        self.preview_btn = QPushButton("Preview this edit")
        self.preview_btn.setObjectName("primary")
        self.preview_btn.setToolTip("Renders a small draft video of the timeline and plays it here. "
                                   "A second click on an unchanged edit plays the saved draft at once.")
        self.preview_btn.clicked.connect(self.preview_edit)
        controls.addWidget(self.preview_btn)

        self.preview_from_btn = QPushButton("From playhead")
        self.preview_from_btn.setToolTip("Renders a draft that starts at the playhead. Useful for checking the middle of a long edit.")
        self.preview_from_btn.clicked.connect(self.preview_from_playhead)
        controls.addWidget(self.preview_from_btn)

        self.play_btn = QPushButton("Play / Pause")
        self.play_btn.clicked.connect(self.toggle_play)
        self.play_btn.setEnabled(MEDIA_OK)
        controls.addWidget(self.play_btn)

        self.open_player_btn = QPushButton("Open in player")
        self.open_player_btn.setToolTip("Open the draft MP4 in the Windows video player, if the preview window has a problem.")
        self.open_player_btn.clicked.connect(self.open_preview_in_player)
        controls.addWidget(self.open_player_btn)

        self.render_label = QLabel("No preview yet.")
        self.render_label.setObjectName("hint")
        controls.addWidget(self.render_label, 1)

        self.cancel_btn = QPushButton("Stop")
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self.cancel_all)
        controls.addWidget(self.cancel_btn)
        pv.addLayout(controls)

        self.preview_state = QLabel("Preview: add clips, then click Preview this edit.")
        self.preview_state.setObjectName("hint")
        pv.addWidget(self.preview_state)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setVisible(False)
        pv.addWidget(self.progress)
        splitter.addWidget(preview_panel)

        splitter.addWidget(self._build_timeline_panel())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 4)
        splitter.setSizes([420, 380])
        return splitter

    def _build_timeline_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("sidePanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        head = QHBoxLayout()
        title = QLabel("3. Timeline")
        title.setObjectName("panelTitle")
        head.addWidget(title)
        head.addStretch(1)
        self.total_label = QLabel("0.0 s")
        self.total_label.setObjectName("totalLabel")
        head.addWidget(self.total_label)
        layout.addLayout(head)

        self.timeline = TimelineList()
        self.timeline.setIconSize(QSize(84, 48))
        self.timeline.setSelectionMode(QAbstractItemView.SingleSelection)
        self.timeline.setDragDropMode(QAbstractItemView.InternalMove)
        self.timeline.setDefaultDropAction(Qt.MoveAction)
        self.timeline.setAlternatingRowColors(True)
        self.timeline.itemSelectionChanged.connect(self._on_timeline_selection)
        self.timeline.reordered.connect(self._on_timeline_reordered)
        layout.addWidget(self.timeline, 1)

        self.strip = TimelineStrip()
        self.strip.trimStarted.connect(self._on_strip_trim_started)
        self.strip.trimMoved.connect(self._on_strip_trim_moved)
        self.strip.trimFinished.connect(self._on_strip_trim_finished)
        self.strip.playheadMoved.connect(self._on_strip_playhead)
        self.strip.clipClicked.connect(self._on_strip_clip_clicked)
        layout.addWidget(self.strip)

        play_row = QHBoxLayout()
        play_row.addWidget(QLabel("Playhead"))
        self.playhead_slider = QSlider(Qt.Horizontal)
        self.playhead_slider.setRange(0, 1000)
        self.playhead_slider.valueChanged.connect(self._on_playhead_changed)
        play_row.addWidget(self.playhead_slider, 1)
        self.playhead_label = QLabel("0.0 s")
        self.playhead_label.setFixedWidth(70)
        play_row.addWidget(self.playhead_label)
        layout.addLayout(play_row)

        buttons = QHBoxLayout()
        up_btn = QPushButton("Move up")
        up_btn.clicked.connect(lambda: self.move_clip(-1))
        down_btn = QPushButton("Move down")
        down_btn.clicked.connect(lambda: self.move_clip(1))
        split_btn = QPushButton("Split at playhead")
        split_btn.clicked.connect(self.split_clip)
        delete_btn = QPushButton("Delete clip")
        delete_btn.clicked.connect(self.delete_clip)
        for btn in (up_btn, down_btn, split_btn, delete_btn):
            buttons.addWidget(btn)
        layout.addLayout(buttons)

        hint = QLabel("Drag a clip up or down to change the order. Drag the orange ends in the trim bar to trim the selected clip. Drag the white line to move the playhead.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return panel

    # ---- right: tabs
    def _build_right_panel(self) -> QWidget:
        self.tabs = QTabWidget()
        self.tabs.setFixedWidth(470)
        self.tabs.setDocumentMode(True)
        for title, page in [
            ("Clip", self._build_clip_tab()),
            ("Effects", self._build_effects_tab()),
            ("Music", self._build_music_tab()),
            ("AI edit", self._build_ai_tab()),
            ("Export", self._build_export_tab()),
        ]:
            self.tabs.addTab(self._wrap_scroll(page), title)
        self.help_tab = self._build_help_tab()
        self.tabs.addTab(self.help_tab, "Help")
        return self.tabs

    @staticmethod
    def _wrap_scroll(page: QWidget) -> QScrollArea:
        """Let a tall tab page scroll on small screens instead of being cut off."""
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        page.setMinimumWidth(420)
        scroll.setWidget(page)
        return scroll

    def _build_clip_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QFormLayout()

        self.clip_title = QLabel("No clip selected")
        self.clip_title.setObjectName("panelTitle")
        self.clip_title.setWordWrap(True)
        layout.addWidget(self.clip_title)

        self.in_spin = QDoubleSpinBox()
        self.in_spin.setRange(0.0, 100000.0)
        self.in_spin.setDecimals(2)
        self.in_spin.setSuffix(" s")
        self.in_spin.setSingleStep(0.1)
        self.in_spin.valueChanged.connect(self._clip_timing_changed)
        form.addRow("Start in the file (In)", self.in_spin)

        self.out_spin = QDoubleSpinBox()
        self.out_spin.setRange(0.1, 100000.0)
        self.out_spin.setDecimals(2)
        self.out_spin.setSuffix(" s")
        self.out_spin.setSingleStep(0.1)
        self.out_spin.valueChanged.connect(self._clip_timing_changed)
        form.addRow("End in the file (Out)", self.out_spin)

        self.image_length = QDoubleSpinBox()
        self.image_length.setRange(0.5, 120.0)
        self.image_length.setDecimals(1)
        self.image_length.setSuffix(" s")
        self.image_length.setSingleStep(0.5)
        self.image_length.valueChanged.connect(self._clip_timing_changed)
        form.addRow("Photo clip length", self.image_length)

        self.speed_combo = QComboBox()
        for value in (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0):
            self.speed_combo.addItem(f"{value:g}x" + (" (slow motion)" if value < 1 else ""), value)
        self.speed_combo.currentIndexChanged.connect(self._clip_speed_changed)
        form.addRow("Speed", self.speed_combo)

        self.motion_combo = QComboBox()
        for label, value in [
            ("No motion", "none"), ("Slow zoom in", "zoom_in"), ("Slow zoom out", "zoom_out"),
            ("Pan left", "pan_left"), ("Pan right", "pan_right"),
        ]:
            self.motion_combo.addItem(label, value)
        self.motion_combo.currentIndexChanged.connect(self._clip_motion_changed)
        form.addRow("Zoom / pan", self.motion_combo)

        self.sound_slider = QSlider(Qt.Horizontal)
        self.sound_slider.setRange(0, 100)
        self.sound_slider.valueChanged.connect(self._clip_sound_changed)
        form.addRow("Sound from this clip", self.sound_slider)

        self.transition_combo = QComboBox()
        for label, value in TRANSITION_CHOICES:
            self.transition_combo.addItem(label, value)
        self.transition_combo.currentIndexChanged.connect(self._clip_transition_changed)
        form.addRow("Transition to next clip", self.transition_combo)

        self.transition_dur = QDoubleSpinBox()
        self.transition_dur.setRange(0.2, 3.0)
        self.transition_dur.setDecimals(1)
        self.transition_dur.setSingleStep(0.1)
        self.transition_dur.setSuffix(" s")
        self.transition_dur.valueChanged.connect(self._clip_transition_changed)
        form.addRow("Transition length", self.transition_dur)
        layout.addLayout(form)

        cut_row = QHBoxLayout()
        use_in = QPushButton("Use playhead as In")
        use_in.clicked.connect(lambda: self.use_playhead("in"))
        use_out = QPushButton("Use playhead as Out")
        use_out.clicked.connect(lambda: self.use_playhead("out"))
        cut_row.addWidget(use_in)
        cut_row.addWidget(use_out)
        layout.addLayout(cut_row)

        texts_label = QLabel("<b>Text on this clip</b>")
        layout.addWidget(texts_label)
        self.texts_list = QListWidget()
        self.texts_list.setMaximumHeight(90)
        layout.addWidget(self.texts_list)
        text_row = QHBoxLayout()
        add_text = QPushButton("Add text…")
        add_text.clicked.connect(self.add_text)
        edit_text = QPushButton("Edit…")
        edit_text.clicked.connect(self.edit_text)
        remove_text = QPushButton("Remove")
        remove_text.clicked.connect(self.remove_text)
        for btn in (add_text, edit_text, remove_text):
            text_row.addWidget(btn)
        layout.addLayout(text_row)

        preview_clip = QPushButton("Preview this clip")
        preview_clip.setObjectName("primary")
        preview_clip.clicked.connect(self.preview_clip)
        layout.addWidget(preview_clip)
        layout.addStretch(1)
        return page

    def _build_effects_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        info = QLabel("Click an effect, change the sliders, then apply it. Effects work on the selected clip or on all clips.")
        info.setWordWrap(True)
        info.setObjectName("hint")
        layout.addWidget(info)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        grid = QGridLayout(inner)
        grid.setSpacing(6)
        row = 0
        for category in CATEGORIES:
            heading = QLabel(f"<b>{category}</b>")
            grid.addWidget(heading, row, 0, 1, 2)
            row += 1
            items = [e for e in EFFECTS if e["category"] == category]
            for index, effect in enumerate(items):
                btn = QPushButton(effect["name"])
                btn.setToolTip(effect["help"])
                btn.setMinimumHeight(30)
                btn.clicked.connect(lambda _checked=False, eid=effect["id"]: self._select_effect(eid))
                grid.addWidget(btn, row + index // 2, index % 2)
            row += (len(items) + 1) // 2
        grid.setRowStretch(row, 1)
        scroll.setWidget(inner)
        layout.addWidget(scroll, 2)

        self.effect_help = QLabel("Pick an effect above.")
        self.effect_help.setWordWrap(True)
        self.effect_help.setObjectName("effectHelp")
        layout.addWidget(self.effect_help)

        self.param_box = QWidget()
        self.param_layout = QFormLayout(self.param_box)
        self.param_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.param_box)

        apply_row = QHBoxLayout()
        self.apply_clip_btn = QPushButton("Apply to clip")
        self.apply_clip_btn.setObjectName("primary")
        self.apply_clip_btn.clicked.connect(lambda: self.apply_effect(False))
        self.apply_all_btn = QPushButton("Apply to all clips")
        self.apply_all_btn.clicked.connect(lambda: self.apply_effect(True))
        apply_row.addWidget(self.apply_clip_btn)
        apply_row.addWidget(self.apply_all_btn)
        layout.addLayout(apply_row)

        layout.addWidget(QLabel("<b>Effects on the selected clip</b>"))
        self.applied_list = QListWidget()
        self.applied_list.setMaximumHeight(110)
        self.applied_list.itemClicked.connect(self._show_applied_help)
        layout.addWidget(self.applied_list)
        remove_row = QHBoxLayout()
        remove_btn = QPushButton("Remove selected effect")
        remove_btn.clicked.connect(self.remove_applied_effect)
        remove_row.addWidget(remove_btn)
        preview_btn = QPushButton("Preview clip")
        preview_btn.clicked.connect(self.preview_clip)
        remove_row.addWidget(preview_btn)
        layout.addLayout(remove_row)
        return page

    def _build_music_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        info = QLabel("Add a Hindi or Pakistani song. Set where it starts, how loud it is, and its fades. "
                      "The song mixes with the sound of your clips.")
        info.setWordWrap(True)
        info.setObjectName("hint")
        layout.addWidget(info)

        add_btn = QPushButton("Add music file…")
        add_btn.setObjectName("primary")
        add_btn.clicked.connect(self.add_music)
        layout.addWidget(add_btn)

        layout.addWidget(QLabel("<b>Find music in my folder</b>"))
        find_row = QHBoxLayout()
        self.music_mood = QComboBox()
        for label, value in music_library.MOODS:
            self.music_mood.addItem(label, value)
        find_row.addWidget(self.music_mood, 1)
        find_btn = QPushButton("Search my music folder…")
        find_btn.setToolTip("Pick a folder with your own songs. The app suggests tracks by mood from the file names. "
                            "It never downloads music.")
        find_btn.clicked.connect(self.find_music)
        find_row.addWidget(find_btn)
        layout.addLayout(find_row)

        self.music_list = QListWidget()
        self.music_list.setMaximumHeight(120)
        self.music_list.itemSelectionChanged.connect(self._on_music_selection)
        layout.addWidget(self.music_list)

        form = QFormLayout()
        self.music_start = QDoubleSpinBox()
        self.music_start.setRange(0.0, 3600.0)
        self.music_start.setSuffix(" s")
        self.music_start.setSingleStep(0.5)
        self.music_start.valueChanged.connect(self._music_changed)
        form.addRow("Music starts at", self.music_start)

        self.music_volume = QSlider(Qt.Horizontal)
        self.music_volume.setRange(0, 100)
        self.music_volume.valueChanged.connect(self._music_changed)
        form.addRow("Music volume", self.music_volume)

        self.music_fade_in = QDoubleSpinBox()
        self.music_fade_in.setRange(0.0, 10.0)
        self.music_fade_in.setSuffix(" s")
        self.music_fade_in.valueChanged.connect(self._music_changed)
        form.addRow("Fade in", self.music_fade_in)

        self.music_fade_out = QDoubleSpinBox()
        self.music_fade_out.setRange(0.0, 10.0)
        self.music_fade_out.setSuffix(" s")
        self.music_fade_out.valueChanged.connect(self._music_changed)
        form.addRow("Fade out at end", self.music_fade_out)

        self.music_loop = QCheckBox("Loop this song to fill the video")
        self.music_loop.toggled.connect(self._music_changed)
        form.addRow("", self.music_loop)
        layout.addLayout(form)

        row = QHBoxLayout()
        remove_btn = QPushButton("Remove song")
        remove_btn.clicked.connect(self.remove_music)
        row.addWidget(remove_btn)
        listen_btn = QPushButton("Preview edit with music")
        listen_btn.clicked.connect(self.preview_edit)
        row.addWidget(listen_btn)
        layout.addLayout(row)
        layout.addStretch(1)
        return page

    def _build_ai_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        info = QLabel("Type a simple instruction. The app reads it on your computer. "
                      "Click Explain first to see the plan, then Apply. Nothing changes until you apply.")
        info.setWordWrap(True)
        info.setObjectName("hint")
        layout.addWidget(info)

        self.ai_input = QTextEdit()
        self.ai_input.setPlaceholderText("Example: make it 30 seconds, add a fade, put my song at the start")
        self.ai_input.setMaximumHeight(80)
        layout.addWidget(self.ai_input)

        examples = QLabel("<b>Try one of these:</b>")
        layout.addWidget(examples)
        grid = QGridLayout()
        for index, example in enumerate(EXAMPLES):
            btn = QPushButton(example)
            btn.setMinimumHeight(30)
            btn.clicked.connect(lambda _c=False, text=example: self.ai_input.setPlainText(text))
            grid.addWidget(btn, index // 2, index % 2)
        layout.addLayout(grid)

        buttons = QHBoxLayout()
        explain_btn = QPushButton("Explain what I will do")
        explain_btn.clicked.connect(self.explain_ai)
        buttons.addWidget(explain_btn)
        apply_btn = QPushButton("Apply AI edit")
        apply_btn.setObjectName("primary")
        apply_btn.clicked.connect(self.apply_ai)
        buttons.addWidget(apply_btn)
        layout.addLayout(buttons)

        self.ai_output = QTextBrowser()
        self.ai_output.setOpenExternalLinks(False)
        self.ai_output.setMinimumHeight(150)
        self.ai_output.setHtml("<p>Type an instruction above. Click <b>Explain what I will do</b> to see the plan "
                               "before anything changes.</p>")
        layout.addWidget(self.ai_output, 1)
        undo_btn = QPushButton("Undo the last AI or clip change")
        undo_btn.clicked.connect(self.undo)
        layout.addWidget(undo_btn)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        layout.addWidget(line)
        captions_title = QLabel("<b>Auto captions from speech</b> (optional)")
        layout.addWidget(captions_title)
        self.captions_note = QLabel("Checking for the speech package…")
        self.captions_note.setWordWrap(True)
        self.captions_note.setObjectName("hint")
        layout.addWidget(self.captions_note)

        cap_row = QHBoxLayout()
        self.caption_model = QComboBox()
        for label, value in captions_mod.MODELS:
            self.caption_model.addItem(label, value)
        cap_row.addWidget(self.caption_model, 1)
        self.caption_lang = QComboBox()
        for label, value in captions_mod.LANGUAGES:
            self.caption_lang.addItem(label, value)
        cap_row.addWidget(self.caption_lang, 1)
        layout.addLayout(cap_row)

        self.caption_btn = QPushButton("Make captions for the selected clip")
        self.caption_btn.clicked.connect(self.auto_captions)
        layout.addWidget(self.caption_btn)

        self.caption_bar = QProgressBar()
        self.caption_bar.setRange(0, 100)
        self.caption_bar.setVisible(False)
        layout.addWidget(self.caption_bar)
        self.caption_status = QLabel("Uses the computer only. Select a video clip first.")
        self.caption_status.setWordWrap(True)
        self.caption_status.setObjectName("hint")
        layout.addWidget(self.caption_status)
        self._refresh_captions_note()

        line2 = QFrame()
        line2.setFrameShape(QFrame.HLine)
        layout.addWidget(line2)
        api_title = QLabel("<b>Custom AI API</b> (optional)")
        layout.addWidget(api_title)
        self.api_note = QLabel("")
        self.api_note.setWordWrap(True)
        self.api_note.setObjectName("hint")
        layout.addWidget(self.api_note)
        api_btn = QPushButton("Set up a custom API…")
        api_btn.setToolTip("Connect your own API (OpenAI-compatible) if you want a smarter sentence reader. "
                           "The app works without it.")
        api_btn.clicked.connect(self.open_custom_api)
        layout.addWidget(api_btn)
        guide_btn = QPushButton("Custom API setup guide…")
        guide_btn.setToolTip("Open the step-by-step guide for a free offline or free online AI service.")
        guide_btn.clicked.connect(self.open_custom_ai_guide)
        layout.addWidget(guide_btn)
        self._refresh_api_note()
        return page

    def _build_export_tab(self) -> QWidget:
        page = QWidget()
        page.setObjectName("tabPage")
        layout = QVBoxLayout(page)
        info = QLabel("Make the final MP4 (H.264 video and AAC sound). This file works on Facebook, Instagram, YouTube and TikTok.")
        info.setWordWrap(True)
        info.setObjectName("hint")
        layout.addWidget(info)

        form = QFormLayout()
        self.size_combo = QComboBox()
        for label, width, height in SIZE_PRESETS:
            self.size_combo.addItem(label, (width, height))
        self.size_combo.currentIndexChanged.connect(self._size_changed)
        form.addRow("Video shape", self.size_combo)

        self.quality_combo = QComboBox()
        for label, crf, preset in QUALITY_PRESETS:
            self.quality_combo.addItem(label, (crf, preset))
        self.quality_combo.currentIndexChanged.connect(self._quality_changed)
        form.addRow("Quality", self.quality_combo)

        self.fps_combo = QComboBox()
        for value in (24, 30, 60):
            self.fps_combo.addItem(f"{value} frames per second", value)
        self.fps_combo.currentIndexChanged.connect(self._fps_changed)
        form.addRow("Frame rate", self.fps_combo)
        layout.addLayout(form)

        layout.addWidget(QLabel("<b>Brand outro and frame overlay (optional)</b>"))
        outro_row = QHBoxLayout()
        self.outro_label = QLabel("No outro yet.")
        self.outro_label.setObjectName("hint")
        self.outro_label.setWordWrap(True)
        choose_outro = QPushButton("Choose outro video…")
        choose_outro.setToolTip("Pick your own company video. It plays once at the end of every export and preview.")
        choose_outro.clicked.connect(self.choose_outro)
        clear_outro = QPushButton("Remove")
        clear_outro.clicked.connect(self.clear_outro)
        outro_row.addWidget(self.outro_label, 1)
        outro_row.addWidget(choose_outro)
        outro_row.addWidget(clear_outro)
        layout.addLayout(outro_row)

        frame_row = QHBoxLayout()
        self.frame_label = QLabel("No frame overlay yet.")
        self.frame_label.setObjectName("hint")
        self.frame_label.setWordWrap(True)
        choose_frame = QPushButton("Choose frame PNG…")
        choose_frame.setToolTip("Pick a PNG with a clear middle. It is stretched over the whole video, like a photo frame.")
        choose_frame.clicked.connect(self.choose_frame)
        clear_frame = QPushButton("Remove")
        clear_frame.clicked.connect(self.clear_frame)
        frame_row.addWidget(self.frame_label, 1)
        frame_row.addWidget(choose_frame)
        frame_row.addWidget(clear_frame)
        layout.addLayout(frame_row)

        layout.addWidget(QLabel("<b>Save the MP4 in this folder</b>"))
        path_row = QHBoxLayout()
        self.export_path = QLineEdit(self._default_export_path())
        path_row.addWidget(self.export_path, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.browse_export_path)
        path_row.addWidget(browse)
        layout.addLayout(path_row)

        self.export_btn = QPushButton("Export MP4")
        self.export_btn.setObjectName("primary")
        self.export_btn.setMinimumHeight(40)
        self.export_btn.clicked.connect(self.start_export)
        layout.addWidget(self.export_btn)

        self.export_progress = QProgressBar()
        self.export_progress.setRange(0, 100)
        layout.addWidget(self.export_progress)
        self.export_status = QLabel("Ready to export.")
        self.export_status.setObjectName("hint")
        self.export_status.setWordWrap(True)
        layout.addWidget(self.export_status)

        row = QHBoxLayout()
        play_btn = QPushButton("Play last export")
        play_btn.clicked.connect(self.play_last_export)
        open_folder = QPushButton("Open folder")
        open_folder.clicked.connect(self.open_export_folder)
        row.addWidget(play_btn)
        row.addWidget(open_folder)
        layout.addLayout(row)

        draft_btn = QPushButton("Quick draft preview (faster)")
        draft_btn.clicked.connect(self.preview_edit)
        layout.addWidget(draft_btn)
        layout.addStretch(1)
        return page

    def _build_help_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)

        start = QFrame()
        start.setObjectName("startBox")
        start_layout = QVBoxLayout(start)
        title = QLabel("Start here: make a promo video in 6 steps")
        title.setObjectName("panelTitle")
        start_layout.addWidget(title)
        steps = [
            ("1. Import my videos and photos", self.import_media,
             "Choose your own files. They stay on your computer."),
            ("2. Add clips to the timeline", self.add_media_to_timeline,
             "Click a file in the media list, then this button."),
            ("3. Make a photo slideshow", self.make_slideshow,
             "Photos become clips with a slow zoom."),
            ("4. Cut and add effects", lambda: self.tabs.setCurrentIndex(0),
             "Use Split at playhead in the timeline and the Effects tab."),
            ("5. Add a song", lambda: self.tabs.setCurrentIndex(2),
             "Add your own music file and set the volume."),
            ("6. Check the preview and export", self.preview_edit,
             "Preview the edit, then export the MP4 in the Export tab."),
        ]
        grid = QGridLayout()
        extra = [("7. Try a promo template", self.make_template,
                  "One click sets the length, transitions, look and music fades.")]
        for index, (label, slot, hint) in enumerate(steps + extra):
            button = QPushButton(label)
            button.setMinimumHeight(30)
            button.clicked.connect(lambda _c=False, s=slot: s())
            grid.addWidget(button, index, 0)
            note = QLabel(hint)
            note.setWordWrap(True)
            note.setObjectName("hint")
            grid.addWidget(note, index, 1)
        start_layout.addLayout(grid)
        layout.addWidget(start)

        view = QTextBrowser()
        view.setHtml(HELP_HTML)
        layout.addWidget(view, 1)
        row = QHBoxLayout()
        readme = QPushButton("Open README.md")
        readme.clicked.connect(self._open_readme)
        row.addWidget(readme)
        examples = QPushButton("Go to AI edit")
        examples.clicked.connect(lambda: self.tabs.setCurrentIndex(3))
        row.addWidget(examples)
        research = QPushButton("Open research notes")
        research.clicked.connect(self._open_research)
        row.addWidget(research)
        layout.addLayout(row)
        return page

    # ------------------------------------------------------------------ helpers
    def ai_tab_widget(self) -> QWidget:
        return self.tabs.widget(3)

    def _ai_page(self) -> QWidget:
        """The AI page inside its scroll area (for setCurrentWidget)."""
        widget = self.tabs.widget(3)
        if isinstance(widget, QScrollArea):
            return widget.widget() or widget
        return widget

    def _selected_clip(self) -> dict | None:
        if not self.selected_clip_id:
            return None
        return next((c for c in self.project.clips if c["id"] == self.selected_clip_id), None)

    def _set_status(self, text: str) -> None:
        self.statusBar().showMessage(text, 12000)

    def _mark_dirty(self) -> None:
        self.dirty = True
        self._update_title()
        self._update_preview_state()

    def _update_title(self) -> None:
        name = self.project.name or "New promo"
        mark = " *" if self.dirty else ""
        self.setWindowTitle(f"{name}{mark} - {APP_NAME}")

    def _snapshot(self) -> None:
        try:
            snapshot = json.dumps(self.project.to_dict(), ensure_ascii=False)
        except Exception:
            return
        self.undo_stack.append(snapshot)
        if len(self.undo_stack) > 30:
            self.undo_stack.pop(0)

    def undo(self) -> None:
        if not self.undo_stack:
            self._set_status("Nothing to undo.")
            return
        data = json.loads(self.undo_stack.pop())
        self.project = Project.from_dict(data)
        self.selected_clip_id = None
        self.selected_music_id = None
        self._refresh_all()
        self._mark_dirty()
        self._set_status("Undid the last change.")

    def _default_export_path(self) -> str:
        name = (self.project.name or "promo").replace(" ", "-").lower()
        stamp = time.strftime("%Y%m%d-%H%M")
        return os.path.join(paths.documents_dir(), f"{name}-{stamp}.mp4")

    # ------------------------------------------------------------------ media
    def import_media(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Import videos, photos or music", "", MEDIA_FILTER)
        if not files:
            return
        added = failed = 0
        for path in files:
            if path in self.media_paths:
                continue
            kind = kind_for(path)
            if kind == "audio":
                try:
                    info = ffmpeg_utils.probe(path)
                except paths.AppError as exc:
                    QMessageBox.warning(self, "Cannot read file", str(exc))
                    failed += 1
                    continue
                self.project.music.append(make_music(path, info.get("duration", 0.0)))
                added += 1
                continue
            try:
                info = ffmpeg_utils.probe(path)
            except paths.AppError as exc:
                QMessageBox.warning(self, "Cannot read file", str(exc))
                failed += 1
                continue
            if not info.get("has_video"):
                QMessageBox.warning(self, "No video stream", f"This file has no video:\n{os.path.basename(path)}")
                failed += 1
                continue
            if kind == "video" and info.get("duration", 0) < 0.1:
                QMessageBox.warning(self, "Cannot read file", f"This video has no usable length:\n{os.path.basename(path)}")
                failed += 1
                continue
            self.media_paths.append(path)
            added += 1
            item = QListWidgetItem(os.path.basename(path))
            if kind == "video":
                item.setText(f"{os.path.basename(path)}\n{info.get('duration', 0):.1f} s · {info.get('width')}x{info.get('height')}")
            else:
                item.setText(f"{os.path.basename(path)}\nphoto")
            item.setData(Qt.UserRole, path)
            item.setToolTip(path)
            if path in self.thumb_cache:
                item.setIcon(self.thumb_cache[path])
            self.media_list.addItem(item)
            self._queue_thumbnail(path)
        if added:
            self._mark_dirty()
        if failed:
            self._set_status(f"{added} file(s) added. {failed} could not be read.")
        else:
            self._set_status(f"{added} file(s) added to the media library.")
        self._refresh_music_list()

    def _queue_thumbnail(self, path: str) -> None:
        task = ThumbTask(path)
        task.signals.done.connect(self._thumbnail_ready)
        self.thumb_tasks.add(task)
        self.pool.start(task)

    def _thumbnail_ready(self, path: str, png: str) -> None:
        if png:
            icon = QIcon(png)
            self.thumb_cache[path] = icon
            for i in range(self.media_list.count()):
                item = self.media_list.item(i)
                if item.data(Qt.UserRole) == path:
                    item.setIcon(icon)
            for i in range(self.timeline.count()):
                item = self.timeline.item(i)
                if item.data(Qt.UserRole) == path:
                    item.setIcon(icon)

    def remove_media(self) -> None:
        item = self.media_list.currentItem()
        if not item:
            return
        path = item.data(Qt.UserRole)
        self.media_paths = [p for p in self.media_paths if p != path]
        self.media_list.takeItem(self.media_list.row(item))

    def add_media_to_timeline(self) -> None:
        item = self.media_list.currentItem()
        if not item:
            QMessageBox.information(self, "No file chosen", "Click a file in the media library first.")
            return
        path = item.data(Qt.UserRole)
        try:
            info = ffmpeg_utils.probe(path)
        except paths.AppError as exc:
            QMessageBox.warning(self, "Cannot read file", str(exc))
            return
        self._snapshot()
        clip = make_clip(path, duration=info.get("duration", 5.0), kind=kind_for(path))
        self.project.clips.append(clip)
        self.selected_clip_id = clip["id"]
        self._refresh_all()
        self._mark_dirty()
        self._set_status(f"Added '{clip['name']}' to the timeline.")

    def make_template(self) -> None:
        if not self.project.clips:
            QMessageBox.information(self, "No clips yet",
                                    "Import your videos or photos and add them to the timeline first.\n\n"
                                    "Then pick a template. The app sets the length, transitions, look, "
                                    "fades and music levels for you.")
            return
        dialog = TemplateDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        template_id = dialog.template_id()
        if not template_id:
            return
        self._snapshot()
        try:
            steps = apply_template(self.project, template_id)
        except Exception as exc:
            if self.undo_stack:
                self.undo_stack.pop()
            show_error(self, "Template problem", str(exc))
            return
        self.selected_clip_id = self.project.clips[0]["id"] if self.project.clips else None
        self.playhead = 0.0
        self._refresh_all()
        self._mark_dirty()
        self._set_status("Template applied. Click Preview this edit to check it.")
        QMessageBox.information(self, "Template applied",
                                "The template did this:\n\n• " + "\n• ".join(steps) +
                                "\n\nClick Preview this edit to check it. Ctrl+Z undoes it.")

    def make_slideshow(self) -> None:
        dialog = SlideshowDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._snapshot()
        added = 0
        for path in dialog.files:
            if not os.path.isfile(path):
                continue
            clip = make_clip(path, duration=dialog.duration.value(), kind="image")
            clip["motion"] = dialog.motion.currentData()
            clip["transition"] = {"type": dialog.transition.currentData(), "duration": 0.5}
            if clip["motion"] == "none":
                clip["motion"] = "none"
            self.project.clips.append(clip)
            if path not in self.media_paths:
                self.media_paths.append(path)
                item = QListWidgetItem(os.path.basename(path))
                item.setData(Qt.UserRole, path)
                item.setToolTip(path)
                self.media_list.addItem(item)
                self._queue_thumbnail(path)
            added += 1
        self._refresh_all()
        self._mark_dirty()
        self._set_status(f"Added {added} photo clip(s) with {dialog.motion.currentText().lower()}.")

    # ------------------------------------------------------------------ timeline
    def _refresh_timeline(self) -> None:
        self.timeline.blockSignals(True)
        self.timeline.clear()
        transitions = resolved_transitions(self.project.clips)
        for index, clip in enumerate(self.project.clips):
            length = clip_duration(clip)
            trans = transitions[index] if index < len(transitions) else None
            extra = []
            if clip.get("motion") not in (None, "none"):
                extra.append(clip["motion"].replace("_", " "))
            if clip.get("effects"):
                extra.append(f"{len(clip['effects'])} effect(s)")
            if trans:
                extra.append(trans["type"].replace("_", " "))
            text = f"{index + 1}. {clip['name']}\n{length:.1f} s" + (" · " + " · ".join(extra) if extra else "")
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, clip["id"])
            item.setData(Qt.UserRole + 1, clip["path"])
            item.setToolTip(f"{clip['path']}\n{length:.1f} s")
            if clip["path"] in self.thumb_cache:
                item.setIcon(self.thumb_cache[clip["path"]])
            self.timeline.addItem(item)
            if clip["id"] == self.selected_clip_id:
                item.setSelected(True)
                self.timeline.setCurrentItem(item)
        self.timeline.blockSignals(False)
        total = project_duration(self.project.clips)
        self.total_label.setText(f"Total {total:.1f} s")
        self.playhead_slider.blockSignals(True)
        self.playhead_slider.setRange(0, max(1, int(total * 100)))
        self.playhead_slider.setValue(int(min(self.playhead, total) * 100))
        self.playhead_slider.blockSignals(False)
        self.playhead = min(self.playhead, total)
        self.playhead_label.setText(f"{self.playhead:.1f} s")
        if hasattr(self, "strip"):
            self.strip.set_state(self.project.clips, self.selected_clip_id, self.playhead, total)

    def _on_timeline_selection(self) -> None:
        item = self.timeline.currentItem()
        if not item:
            self.selected_clip_id = None
            self._load_clip_panel()
        else:
            self.selected_clip_id = item.data(Qt.UserRole)
            self._load_clip_panel()
        if hasattr(self, "strip"):
            self.strip.set_state(self.project.clips, self.selected_clip_id, self.playhead,
                                 project_duration(self.project.clips))

    # ---- timeline strip: drag edges to trim, drag the line to move the playhead
    def _on_strip_playhead(self, seconds: float) -> None:
        total = project_duration(self.project.clips)
        self.playhead = max(0.0, min(total, float(seconds)))
        self.playhead_slider.blockSignals(True)
        self.playhead_slider.setValue(int(self.playhead * 100))
        self.playhead_slider.blockSignals(False)
        self.playhead_label.setText(f"{self.playhead:.1f} s")
        self.strip.set_state(self.project.clips, self.selected_clip_id, self.playhead, total)

    def _on_strip_clip_clicked(self, clip_id: str) -> None:
        self.selected_clip_id = clip_id
        self._refresh_timeline()
        self._load_clip_panel()

    def _on_strip_trim_started(self, clip_id: str, side: str) -> None:
        clip = next((c for c in self.project.clips if c["id"] == clip_id), None)
        if not clip:
            return
        self.selected_clip_id = clip_id
        self.trim_anchor = {
            "id": clip_id, "side": side, "snapshotted": False,
            "duration": float(clip.get("duration", 4.0)),
            "in": float(clip.get("in", 0.0)),
            "out": float(clip.get("out", 0.0)),
            "speed": max(0.1, float(clip.get("speed", 1.0))),
        }
        self._set_status("Drag to trim. Release the mouse to keep the new length.")

    def _source_length(self, clip: dict) -> float | None:
        if clip.get("kind") == "image":
            return None
        try:
            return float(ffmpeg_utils.probe(clip["path"]).get("duration") or 0.0) or None
        except paths.AppError:
            return None

    def _on_strip_trim_moved(self, clip_id: str, side: str, delta: float) -> None:
        anchor = getattr(self, "trim_anchor", None)
        clip = next((c for c in self.project.clips if c["id"] == clip_id), None)
        if not clip or not anchor or anchor.get("id") != clip_id:
            return
        if not anchor.get("snapshotted"):
            # One undo step per drag, and only when the drag really changes something.
            self._snapshot()
            anchor["snapshotted"] = True
        clip.update(timeline_helpers.trim_values(clip, side, delta, self._source_length(clip), anchor))
        self.selected_clip_id = clip_id
        self._refresh_timeline()
        self._load_clip_panel()
        self._mark_dirty()

    def _on_strip_trim_finished(self) -> None:
        self.trim_anchor = None
        clip = self._selected_clip()
        if clip:
            self._refresh_timeline()
            self._load_clip_panel()
            self._set_status(f"Trimmed '{clip['name']}' to {clip_duration(clip):.1f} s. Ctrl+Z undoes it.")

    def _on_timeline_reordered(self) -> None:
        order = {}
        for i in range(self.timeline.count()):
            item = self.timeline.item(i)
            order[item.data(Qt.UserRole)] = i
        if len(order) != len(self.project.clips):
            self._refresh_timeline()
            return
        self._snapshot()
        self.project.clips.sort(key=lambda c: order.get(c["id"], 0))
        self._refresh_timeline()
        self._mark_dirty()
        self._set_status("Clip order changed.")

    def _on_playhead_changed(self, value: int) -> None:
        self.playhead = value / 100.0
        self.playhead_label.setText(f"{self.playhead:.1f} s")
        if hasattr(self, "strip"):
            self.strip.set_state(self.project.clips, self.selected_clip_id, self.playhead,
                                 project_duration(self.project.clips))

    def move_clip(self, direction: int) -> None:
        clip = self._selected_clip()
        if not clip:
            QMessageBox.information(self, "No clip chosen", "Click a clip in the timeline first.")
            return
        index = self.project.clips.index(clip)
        new_index = index + direction
        if new_index < 0 or new_index >= len(self.project.clips):
            return
        self._snapshot()
        self.project.clips.insert(new_index, self.project.clips.pop(index))
        self._refresh_timeline()
        self._mark_dirty()

    def delete_clip(self) -> None:
        clip = self._selected_clip()
        if not clip:
            QMessageBox.information(self, "No clip chosen", "Click a clip in the timeline first.")
            return
        self._snapshot()
        self.project.clips.remove(clip)
        self.selected_clip_id = None
        self._refresh_all()
        self._mark_dirty()
        self._set_status("Clip deleted. Use Edit > Undo if this was a mistake.")

    def split_clip(self) -> None:
        if not self.project.clips:
            return
        found = find_clip_at(self.project.clips, self.playhead)
        if not found:
            self._set_status("Move the playhead onto a clip first.")
            return
        index, offset = found
        clip = self.project.clips[index]
        length = clip_duration(clip)
        if offset <= 0.2 or offset >= length - 0.2:
            self._set_status("The playhead is too close to the clip start or end. Move it a little.")
            return
        self._snapshot()
        right = copy.deepcopy(clip)
        right["id"] = os.urandom(5).hex()
        if clip["kind"] == "image":
            clip["duration"] = max(0.2, offset)
            right["duration"] = max(0.2, length - offset)
        else:
            speed = float(clip.get("speed", 1.0))
            source_point = float(clip["in"]) + offset * speed
            if source_point <= float(clip["in"]) + 0.1 or source_point >= float(clip["out"]) - 0.1:
                self._set_status("This clip is too short to split here.")
                return
            clip["out"] = source_point
            right["in"] = source_point
        clip["transition"] = {"type": "none", "duration": 0.5}
        self.project.clips.insert(index + 1, right)
        self.selected_clip_id = right["id"]
        self._refresh_all()
        self._mark_dirty()
        self._set_status(f"Split the clip at {self.playhead:.1f} s. Delete the part you do not want.")

    def _clip_span(self, index: int) -> tuple[float, float]:
        transitions = resolved_transitions(self.project.clips)
        start = 0.0
        for i in range(index):
            start += clip_duration(self.project.clips[i])
            if i < len(transitions) and transitions[i]:
                start -= transitions[i]["duration"]
        end = start + clip_duration(self.project.clips[index])
        return start, end

    def use_playhead(self, side: str) -> None:
        clip = self._selected_clip()
        if not clip:
            QMessageBox.information(self, "No clip chosen", "Click a clip in the timeline first.")
            return
        index = self.project.clips.index(clip)
        start, end = self._clip_span(index)
        if not (start <= self.playhead <= end):
            self._set_status("Move the playhead inside the selected clip first.")
            return
        local = max(0.0, self.playhead - start)
        if clip["kind"] == "image":
            if side == "in":
                clip["duration"] = max(0.3, clip_duration(clip) - local)
            else:
                clip["duration"] = max(0.3, local)
        else:
            speed = float(clip.get("speed", 1.0))
            source = float(clip["in"]) + local * speed
            self._snapshot()
            if side == "in":
                clip["in"] = min(source, float(clip["out"]) - 0.2)
            else:
                clip["out"] = max(source, float(clip["in"]) + 0.2)
        self._refresh_all()
        self._mark_dirty()
        self._set_status(f"Cut the {side} of '{clip['name']}' at the playhead.")

    # ------------------------------------------------------------------ clip panel
    def _load_clip_panel(self) -> None:
        clip = self._selected_clip()
        self._loading = True
        is_image = bool(clip and clip["kind"] == "image")
        for widget in (self.in_spin, self.out_spin, self.image_length, self.speed_combo,
                       self.motion_combo, self.sound_slider, self.transition_combo, self.transition_dur):
            widget.setEnabled(clip is not None)
        self.in_spin.setVisible(bool(clip) and not is_image)
        self.out_spin.setVisible(bool(clip) and not is_image)
        self.image_length.setVisible(is_image)

        if not clip:
            self.clip_title.setText("No clip selected")
            self.texts_list.clear()
            self._loading = False
            self._refresh_applied_list()
            return

        self.clip_title.setText(f"Clip: {clip['name']}")
        if is_image:
            self.image_length.setValue(float(clip.get("duration", 4.0)))
        else:
            try:
                info = ffmpeg_utils.probe(clip["path"])
                max_len = max(1.0, info.get("duration", 60.0))
            except paths.AppError:
                max_len = 3600.0
            self.in_spin.setRange(0.0, max_len)
            self.out_spin.setRange(0.1, max_len)
            self.in_spin.setValue(float(clip["in"]))
            self.out_spin.setValue(float(clip["out"]))
            self.speed_combo.setEnabled(True)
            index = self.speed_combo.findData(float(clip.get("speed", 1.0)))
            self.speed_combo.setCurrentIndex(index if index >= 0 else 3)
        motion_index = self.motion_combo.findData(clip.get("motion", "none"))
        self.motion_combo.setCurrentIndex(motion_index if motion_index >= 0 else 0)
        self.sound_slider.setValue(int(round(float(clip.get("audio_volume", 1.0)) * 100)))
        trans = clip.get("transition") or {}
        tindex = self.transition_combo.findData(trans.get("type", "none"))
        self.transition_combo.setCurrentIndex(tindex if tindex >= 0 else 0)
        self.transition_dur.setValue(float(trans.get("duration", 0.5)))
        self.transition_combo.setEnabled(True)
        self.transition_dur.setEnabled(True)

        self._refresh_texts_list()
        self._refresh_applied_list()
        self._loading = False

    def _refresh_texts_list(self) -> None:
        self.texts_list.clear()
        clip = self._selected_clip()
        if not clip:
            return
        for text in clip.get("texts", []):
            item = QListWidgetItem(f"\"{text.get('text', '')}\" · {text.get('position', 'Bottom')} · "
                                   f"{float(text.get('start', 0)):.1f} s")
            self.texts_list.addItem(item)

    def _clip_timing_changed(self) -> None:
        if self._loading:
            return
        clip = self._selected_clip()
        if not clip:
            return
        if clip["kind"] == "image":
            clip["duration"] = self.image_length.value()
        else:
            start = self.in_spin.value()
            end = self.out_spin.value()
            if end <= start + 0.15:
                end = start + 0.2
                self._loading = True
                self.out_spin.setValue(end)
                self._loading = False
            clip["in"] = start
            clip["out"] = end
        self._refresh_timeline()
        self._mark_dirty()

    def _clip_speed_changed(self) -> None:
        if self._loading:
            return
        clip = self._selected_clip()
        if not clip:
            return
        clip["speed"] = float(self.speed_combo.currentData())
        self._refresh_timeline()
        self._mark_dirty()
        self._set_status(f"Speed of '{clip['name']}' is now {clip['speed']:g}x.")

    def _clip_motion_changed(self) -> None:
        if self._loading:
            return
        clip = self._selected_clip()
        if not clip:
            return
        motion = self.motion_combo.currentData()
        clip["motion"] = motion
        clip["effects"] = [e for e in clip.get("effects", [])
                           if e.get("id") not in ("zoom_in", "zoom_out", "pan_left", "pan_right")]
        if motion != "none":
            clip["effects"].append(new_effect(motion))
        self._refresh_timeline()
        self._refresh_applied_list()
        self._mark_dirty()

    def _clip_sound_changed(self) -> None:
        if self._loading:
            return
        clip = self._selected_clip()
        if not clip:
            return
        clip["audio_volume"] = self.sound_slider.value() / 100.0
        self._mark_dirty()

    def _clip_transition_changed(self) -> None:
        if self._loading:
            return
        clip = self._selected_clip()
        if not clip:
            return
        clip["transition"] = {
            "type": self.transition_combo.currentData(),
            "duration": float(self.transition_dur.value()),
        }
        self._refresh_timeline()
        self._mark_dirty()

    # ------------------------------------------------------------------ text
    def add_text(self, edit_index: int | None = None) -> None:
        clip = self._selected_clip()
        if not clip:
            QMessageBox.information(self, "No clip chosen", "Click a clip in the timeline first.")
            return
        existing = None
        if edit_index is not None and 0 <= edit_index < len(clip.get("texts", [])):
            existing = clip["texts"][edit_index]
        dialog = TextDialog(self, existing, clip_duration(clip))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        value = dialog.value()
        if not value["text"]:
            return
        self._snapshot()
        if existing is not None:
            clip["texts"][edit_index] = value
        else:
            clip.setdefault("texts", []).append(value)
        self._refresh_texts_list()
        self._mark_dirty()
        self._set_status("Text saved. Use 'Preview this clip' to check it.")

    def edit_text(self) -> None:
        index = self.texts_list.currentRow()
        if index < 0:
            QMessageBox.information(self, "No text chosen", "Click a text line first.")
            return
        self.add_text(index)

    def remove_text(self) -> None:
        clip = self._selected_clip()
        index = self.texts_list.currentRow()
        if not clip or index < 0:
            return
        self._snapshot()
        clip["texts"].pop(index)
        self._refresh_texts_list()
        self._mark_dirty()

    # ------------------------------------------------------------------ effects
    def _select_effect(self, effect_id: str) -> None:
        self.current_effect_id = effect_id
        spec = EFFECT_BY_ID[effect_id]
        self.effect_help.setText(f"<b>{spec['name']}</b><br>{spec['help']}")
        self._clear_layout(self.param_layout)
        self.param_widgets = {}
        for param in spec.get("params", []):
            spin = QDoubleSpinBox()
            spin.setRange(float(param["min"]), float(param["max"]))
            spin.setSingleStep(float(param.get("step", 0.1)))
            spin.setDecimals(0 if param.get("integer") else 2)
            spin.setValue(float(param["default"]))
            self.param_layout.addRow(param["label"], spin)
            self.param_widgets[param["key"]] = spin
        if effect_id in ("text", "transition"):
            self.apply_clip_btn.setText("Open settings")
            self.apply_all_btn.setEnabled(False)
        else:
            self.apply_clip_btn.setText("Apply to clip")
            self.apply_all_btn.setEnabled(True)

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def apply_effect(self, to_all: bool) -> None:
        effect_id = self.current_effect_id
        if not effect_id:
            return
        if effect_id == "text":
            self.add_text()
            return
        if effect_id == "transition":
            self.tabs.setCurrentIndex(0)
            self._set_status("Choose the transition in the Clip tab under 'Transition to next clip'.")
            return
        clips = self.project.clips if to_all else ([self._selected_clip()] if self._selected_clip() else [])
        if not clips:
            QMessageBox.information(self, "No clip chosen", "Click a clip in the timeline, or use 'Apply to all clips'.")
            return
        params = {key: widget.value() for key, widget in self.param_widgets.items()}
        self._snapshot()
        for clip in clips:
            add_effect(clip, effect_id, **params)
        self._refresh_timeline()
        self._refresh_applied_list()
        self._mark_dirty()
        name = EFFECT_BY_ID[effect_id]["name"]
        self._set_status(f"Applied '{name}' to {len(clips)} clip(s). Preview to check it.")

    def _refresh_applied_list(self) -> None:
        self.applied_list.clear()
        clip = self._selected_clip()
        if not clip:
            return
        for effect in clip.get("effects", []):
            item = QListWidgetItem(effect_label(effect))
            item.setData(Qt.UserRole, effect.get("id"))
            item.setToolTip(effect_description(effect))
            self.applied_list.addItem(item)
        for text in clip.get("texts", []):
            item = QListWidgetItem(f"Text: {text.get('text', '')}")
            item.setData(Qt.UserRole, "__text__")
            self.applied_list.addItem(item)

    def _show_applied_help(self, item: QListWidgetItem) -> None:
        clip = self._selected_clip()
        if not clip:
            return
        effect_id = item.data(Qt.UserRole)
        for effect in clip.get("effects", []):
            if effect.get("id") == effect_id:
                self.effect_help.setText(f"<b>{effect_label(effect)}</b><br>{effect_description(effect)}")
                return

    def remove_applied_effect(self) -> None:
        clip = self._selected_clip()
        item = self.applied_list.currentItem()
        if not clip or not item:
            return
        effect_id = item.data(Qt.UserRole)
        self._snapshot()
        if effect_id == "__text__":
            index = self.applied_list.currentRow() - len(clip.get("effects", []))
            if 0 <= index < len(clip.get("texts", [])):
                clip["texts"].pop(index)
        else:
            remove_effect(clip, effect_id)
        self._refresh_applied_list()
        self._refresh_timeline()
        self._mark_dirty()

    # ------------------------------------------------------------------ music
    def add_music(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Add music", "", AUDIO_FILTER)
        if not files:
            return
        self._snapshot()
        added = 0
        for path in files:
            try:
                info = ffmpeg_utils.probe(path)
            except paths.AppError as exc:
                QMessageBox.warning(self, "Cannot read song", str(exc))
                continue
            track = make_music(path, info.get("duration", 0.0))
            self.project.music.append(track)
            added += 1
        self.selected_music_id = self.project.music[-1]["id"] if self.project.music else None
        self._refresh_music_list()
        self._mark_dirty()
        self._set_status(f"{added} song(s) added. Set the start time and volume.")

    def _refresh_music_list(self) -> None:
        self.music_list.blockSignals(True)
        self.music_list.clear()
        for track in self.project.music:
            duration = float(track.get("source_duration", 0.0))
            item = QListWidgetItem(f"{track['name']}  ({duration:.0f} s)" if duration else track["name"])
            item.setData(Qt.UserRole, track["id"])
            self.music_list.addItem(item)
            if track["id"] == self.selected_music_id:
                self.music_list.setCurrentItem(item)
        self.music_list.blockSignals(False)
        if self.music_list.currentItem() is None and self.music_list.count():
            self.music_list.setCurrentRow(0)
        self._load_music_form()

    def _on_music_selection(self) -> None:
        item = self.music_list.currentItem()
        self.selected_music_id = item.data(Qt.UserRole) if item else None
        self._load_music_form()

    # ------------------------------------------------------------------ outro and frame
    def _refresh_output_extras(self) -> None:
        if not hasattr(self, "outro_label"):
            return
        outro = self.project.outro
        self.outro_label.setText(f"Outro: {os.path.basename(outro)} (plays at the end)" if outro
                                 else "No outro yet. Pick your own company video to play at the end.")
        frame = self.project.frame
        self.frame_label.setText(f"Frame: {os.path.basename(frame)}" if frame
                                 else "No frame overlay yet. Pick a PNG with a clear middle.")

    def choose_outro(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose your brand outro video", "",
                                              "Video (*.mp4 *.mov *.m4v *.avi *.mkv *.webm)")
        if not path:
            return
        try:
            info = ffmpeg_utils.probe(path)
        except paths.AppError as exc:
            show_error(self, "Cannot read the outro video", str(exc))
            return
        if not info.get("has_video"):
            QMessageBox.information(self, "Not a video", "Choose a video file for the outro.")
            return
        self._snapshot()
        self.project.outro = path
        self._mark_dirty()
        self._refresh_output_extras()
        self._set_status(f"Outro set: {os.path.basename(path)} ({info.get('duration', 0):.1f} s). "
                         "It plays once at the end. Use your own company video.")

    def clear_outro(self) -> None:
        if not self.project.outro:
            return
        self._snapshot()
        self.project.outro = None
        self._mark_dirty()
        self._refresh_output_extras()
        self._set_status("Outro removed.")

    def choose_frame(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a frame overlay PNG", "",
                                              "PNG image with clear middle (*.png)")
        if not path:
            return
        self._snapshot()
        self.project.frame = path
        self._mark_dirty()
        self._refresh_output_extras()
        self._set_status(f"Frame overlay set: {os.path.basename(path)}. It is stretched over the whole video.")

    def clear_frame(self) -> None:
        if not self.project.frame:
            return
        self._snapshot()
        self.project.frame = None
        self._mark_dirty()
        self._refresh_output_extras()
        self._set_status("Frame overlay removed.")

    def _load_music_form(self) -> None:
        track = self.project.music_track(self.selected_music_id) if self.selected_music_id else None
        self._loading = True
        self.music_start.setValue(float(track.get("start", 0.0)) if track else 0.0)
        self.music_volume.setValue(int(round(float(track.get("volume", 0.35)) * 100)) if track else 35)
        self.music_fade_in.setValue(float(track.get("fade_in", 1.0)) if track else 1.0)
        self.music_fade_out.setValue(float(track.get("fade_out", 2.0)) if track else 2.0)
        self.music_loop.setChecked(bool(track.get("loop", True)) if track else True)
        self._loading = False

    def _music_changed(self) -> None:
        if self._loading:
            return
        track = self.project.music_track(self.selected_music_id) if self.selected_music_id else None
        if not track:
            return
        track["start"] = self.music_start.value()
        track["volume"] = self.music_volume.value() / 100.0
        track["fade_in"] = self.music_fade_in.value()
        track["fade_out"] = self.music_fade_out.value()
        track["loop"] = self.music_loop.isChecked()
        self._mark_dirty()

    def find_music(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose a folder with your own music files")
        if not folder:
            return
        mood = self.music_mood.currentData() or "any"
        tracks = music_library.scan_folder(folder, mood, 60)
        if not tracks:
            QMessageBox.information(self, "No music found",
                                    "No audio files in that folder fit this mood.\n\n"
                                    "Try 'Any music in the folder', or another folder.\n"
                                    "The app does not download music.")
            return
        dialog = MusicLibraryDialog(self, tracks, self.music_mood.currentText())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        chosen = dialog.selected_track()
        if not chosen:
            return
        try:
            info = ffmpeg_utils.probe(chosen["path"])
        except paths.AppError as exc:
            show_error(self, "Cannot read this song", str(exc))
            return
        self._snapshot()
        entry = make_music(chosen["path"], info.get("duration", 0.0))
        self.project.music.append(entry)
        self.selected_music_id = entry["id"]
        self._refresh_music_list()
        self._mark_dirty()
        self._set_status(f"Added '{chosen['name']}' from your folder. Volume and fades are set below.")

    def remove_music(self) -> None:
        if not self.selected_music_id:
            return
        self._snapshot()
        self.project.music = [t for t in self.project.music if t["id"] != self.selected_music_id]
        self.selected_music_id = None
        self._refresh_music_list()
        self._mark_dirty()

    # ------------------------------------------------------------------ AI
    def _current_plan(self):
        text = self.ai_input.toPlainText().strip()
        plan = parse_instruction(self.project, text, self.selected_clip_id)
        if not plan.empty or not text or not self.project.clips:
            return text, plan
        rewritten = self._api_rewrite(text)
        if not rewritten:
            return text, plan
        api_plan = parse_instruction(self.project, rewritten, self.selected_clip_id)
        if api_plan.empty:
            return text, plan
        api_plan.notes.append("The custom AI understood your sentence as: " + rewritten +
                              ". The local rules checked it.")
        return text, api_plan

    def _api_rewrite(self, text: str) -> str:
        if text in self._api_rewrites:
            return self._api_rewrites[text]
        config = custom_ai.load_config()
        if not custom_ai.is_configured(config):
            return ""
        self._set_status("Asking the custom AI to read your sentence…")
        try:
            rewritten = custom_ai.rewrite_instruction(text, config)
        except custom_ai.CustomAiError as exc:
            self._set_status("Custom AI problem: " + str(exc))
            return ""
        if rewritten:
            self._api_rewrites[text] = rewritten
        return rewritten

    def _refresh_api_note(self) -> None:
        if not hasattr(self, "api_note"):
            return
        config = custom_ai.load_config()
        if custom_ai.is_configured(config):
            self.api_note.setText(f"Custom AI is on: {config['model']} at {config['base_url']}. "
                                  "It is used only when the local parser cannot read a sentence.")
        else:
            self.api_note.setText("Custom AI API: not set. The free local parser reads every sentence. "
                                  "You can connect your own API any time.")

    def open_custom_api(self) -> None:
        dialog = CustomApiDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._api_rewrites.clear()
            self._refresh_api_note()
            self._set_status("Custom AI settings saved on this computer. "
                            "Type a test sentence in the AI tab to check it.")

    def open_custom_ai_guide(self) -> None:
        path = os.path.join(paths.resource_root(), "CUSTOM_AI_SETUP.md")
        if os.path.isfile(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
            return
        QMessageBox.information(
            self, "Custom API setup guide",
            "The guide file is missing.\n\n"
            "Open the Help tab and read the section 'Custom AI API'.\n"
            "You can also click 'Set up a custom API…' and then 'Show setup steps'.")

    def _show_plan(self, text: str, plan) -> None:
        html = [f"<p><b>You said:</b> {html_escape(text)}</p>"]
        if plan.actions:
            html.append("<p><b>I will do this:</b></p><ol>")
            html.extend(f"<li>{html_escape(label)}</li>" for label in plan.explain())
            html.append("</ol>")
            html.append("<p style='color:#7fd1a8'>Nothing has changed yet. Click <b>Apply AI edit</b> to do it.</p>")
        else:
            html.append("<p style='color:#e0a040'><b>I cannot do that sentence yet.</b></p>")
        if plan.notes:
            html.append("<p style='color:#e0a040'>" + "<br>".join(html_escape(n) for n in plan.notes) + "</p>")
        self.ai_output.setHtml("".join(html))

    def explain_ai(self) -> None:
        text, plan = self._current_plan()
        if not text:
            self._set_status("Type an instruction in the AI box first.")
            return
        self.ai_plan = plan
        self.ai_plan_text = text
        self._show_plan(text, plan)
        self.tabs.setCurrentIndex(3)
        self._set_status("Plan shown. Nothing changed yet.")

    def apply_ai(self) -> None:
        text, fresh_plan = self._current_plan()
        if not text:
            self._set_status("Type an instruction in the AI box first.")
            return
        if self.ai_plan is not None and self.ai_plan_text == text:
            plan = self.ai_plan
        else:
            plan = fresh_plan
            self.ai_plan = plan
            self.ai_plan_text = text
        if plan.empty:
            self._show_plan(text, plan)
            self._set_status("I could not understand that sentence. The notes below show what I can do.")
            return
        self._snapshot()
        before = json.dumps(self.project.to_dict(), ensure_ascii=False)
        steps, notes = plan.apply(self.project)
        after = json.dumps(self.project.to_dict(), ensure_ascii=False)
        if before == after:
            if self.undo_stack:
                self.undo_stack.pop()
        self._refresh_all()
        if before != after:
            self._mark_dirty()
        html = [f"<p><b>You said:</b> {html_escape(text)}</p>"]
        if steps:
            html.append("<p><b>What I changed:</b></p><ol>")
            html.extend(f"<li>{html_escape(step)}</li>" for step in steps)
            html.append("</ol>")
        if notes:
            html.append("<p style='color:#e0a040'><b>Note:</b> " + "<br>".join(html_escape(n) for n in notes) + "</p>")
        if not steps:
            html.append("<p style='color:#e0a040'><b>Nothing changed.</b> Try a sentence from the examples above.</p>")
        html.append("<p style='color:#9aa4b2'>This is a rule-based helper. It runs on this computer. "
                    "Use the preview to check the result. Ctrl+Z undoes it.</p>")
        self.ai_output.setHtml("".join(html))
        self.ai_plan = None
        self.tabs.setCurrentIndex(3)
        if steps:
            self._set_status(f"AI edit applied {len(steps)} change(s).")

    # ------------------------------------------------------------------ captions
    def _refresh_captions_note(self) -> None:
        available, message = captions_mod.availability()
        self.caption_btn.setEnabled(available)
        if available:
            self.captions_note.setText("Ready. Base is fast. Small is more accurate but slower. "
                                       "The first run downloads the model one time (internet needed once).")
        else:
            self.captions_note.setText("Not installed yet. To add speech to text, double-click "
                                       "SETUP_CAPTIONS.bat one time, then open the app again.")
            self.caption_btn.setToolTip(message)

    def auto_captions(self) -> None:
        available, message = captions_mod.availability()
        if not available:
            QMessageBox.information(self, "Auto captions are not installed", message)
            return
        clip = self._selected_clip()
        if not clip or clip["kind"] != "video":
            QMessageBox.information(self, "Select a video clip",
                                    "Click a video clip in the timeline first, then click the button again.\n\n"
                                    "Auto captions use the speech in that clip.")
            return
        if self.caption_worker is not None and self.caption_worker.isRunning():
            self._set_status("Auto captions are already running.")
            return
        if self.render_worker is not None and self.render_worker.isRunning():
            self._set_status("Wait for the render to finish first.")
            return
        self.caption_cancel = threading.Event()
        worker = CaptionWorker(clip["path"], self.caption_model.currentData(), self.caption_lang.currentData())
        worker.cancel_event = self.caption_cancel
        worker.progress.connect(self._on_caption_progress)
        worker.ok.connect(self._on_caption_ok)
        worker.fail.connect(self._on_caption_fail)
        self.caption_worker = worker
        self.caption_bar.setVisible(True)
        self.caption_bar.setValue(0)
        self.caption_btn.setEnabled(False)
        self.cancel_btn.setVisible(True)
        self.caption_status.setText("Listening to the speech. The first run downloads the model. "
                                    "This can take a few minutes. Click Stop to cancel.")
        self._set_status("Auto captions running…")
        worker.start()

    def _on_caption_progress(self, percent: int) -> None:
        self.caption_bar.setValue(percent)
        self.caption_status.setText(f"Working on the speech… {percent}%")

    def _caption_finished(self) -> None:
        self.caption_worker = None
        self.caption_cancel = None
        self.caption_bar.setVisible(False)
        self.cancel_btn.setVisible(False)
        self.caption_btn.setEnabled(captions_mod.availability()[0])

    def _on_caption_ok(self, segments: list, info: dict) -> None:
        self._caption_finished()
        clip = self._selected_clip()
        if not clip:
            self._set_status("The clip was removed, so the captions were not added.")
            return
        texts = captions_mod.segments_to_texts(segments)
        length = clip_duration(clip)
        kept = []
        for text in texts:
            if float(text["start"]) >= length - 0.2:
                continue
            text["duration"] = round(min(float(text["duration"]), max(0.6, length - float(text["start"]))), 2)
            kept.append(text)
        if not kept:
            self.caption_status.setText("No speech was found in this clip.")
            QMessageBox.information(self, "No speech found",
                                    "I could not hear speech in this clip.\n\n"
                                    "Try the Small model, or check that the clip has clear sound.")
            return
        self._snapshot()
        clip.setdefault("texts", []).extend(kept)
        self._refresh_texts_list()
        self._refresh_applied_list()
        self._mark_dirty()
        language = str(info.get("language", "") or "?").upper()
        self.caption_status.setText(f"Added {len(kept)} captions from {len(segments)} speech parts (language {language}). "
                                    "Edit or remove them in the Clip tab.")
        self._set_status(f"{len(kept)} captions added. Check them before you export.")

    def _on_caption_fail(self, message: str) -> None:
        self._caption_finished()
        self.caption_status.setText("Auto captions stopped.")
        show_error(self, "Auto captions", message)

    def cancel_all(self) -> None:
        if self.caption_cancel is not None:
            self.caption_cancel.set()
        if self.caption_worker is not None:
            self.caption_worker.cancel()
            self._set_status("Stopping auto captions…")
        if self.render_worker is not None:
            self.render_worker.cancel()
            self._set_status("Stopping the render…")

    # ------------------------------------------------------------------ export / preview
    def _size_changed(self) -> None:
        if self._loading:
            return
        data = self.size_combo.currentData()
        if data:
            self.project.width, self.project.height = int(data[0]), int(data[1])
            self._mark_dirty()

    def _quality_changed(self) -> None:
        if self._loading:
            return
        self.project.quality_index = self.quality_combo.currentIndex()
        self._mark_dirty()

    def _fps_changed(self) -> None:
        if self._loading:
            return
        self.project.fps = int(self.fps_combo.currentData())
        self._mark_dirty()

    def browse_export_path(self) -> None:
        current = self.export_path.text() or self._default_export_path()
        path, _ = QFileDialog.getSaveFileName(self, "Save the MP4 as", current, "MP4 video (*.mp4)")
        if path:
            if not path.lower().endswith(".mp4"):
                path += ".mp4"
            self.export_path.setText(path)

    def start_export(self) -> None:
        if not self._check_ready():
            return
        path = self.export_path.text().strip() or self._default_export_path()
        if not path.lower().endswith(".mp4"):
            path += ".mp4"
        self.export_path.setText(path)
        if os.path.exists(path):
            answer = QMessageBox.question(self, "Replace the file?",
                                          f"This file already exists:\n{path}\n\nReplace it?")
            if answer != QMessageBox.Yes:
                return
        crf, preset = QUALITY_PRESETS[self.quality_combo.currentIndex()][1:]
        snapshot = Project.from_dict(self.project.to_dict())
        self._start_render(snapshot, path, self.project.width, self.project.height, self.project.fps,
                           crf, preset, "export")

    def preview_edit(self, from_playhead: bool = False) -> None:
        if not self._check_ready():
            return
        start = self.playhead if from_playhead else 0.0
        total = project_duration(self.project.clips)
        if start > 0.05 and start >= total - 0.4:
            self._set_status("Move the playhead to an earlier place, away from the end.")
            return
        final = preview_mod.preview_path("edit")
        if preview_mod.is_fresh(self.project, self.preview_fingerprint, start, "edit"):
            self._play_file(final)
            self.render_label.setText("Playing the saved draft.")
            self._set_status("The preview is up to date. Playing it now.")
            return
        width, height, fps, crf, preset = ffmpeg_utils.draft_settings(self.project)
        source = preview_mod.trim_project(self.project, start) if start > 0.05 else self.project
        snapshot = Project.from_dict(source.to_dict())
        part = preview_mod.part_path(final)
        self.pending_preview = {
            "fingerprint": preview_mod.fingerprint(self.project, start, "edit"),
            "part": part,
            "final": final,
            "start": start,
        }
        self._start_render(snapshot, part, width, height, fps, crf, preset, "preview")

    def preview_from_playhead(self) -> None:
        self.preview_edit(from_playhead=True)

    def preview_clip(self) -> None:
        clip = self._selected_clip()
        if not clip:
            QMessageBox.information(self, "No clip chosen", "Click a clip in the timeline first.")
            return
        width, height, fps, crf, preset = ffmpeg_utils.draft_settings(self.project)
        single = copy.deepcopy(clip)
        single["transition"] = {"type": "none", "duration": 0.5}
        final = preview_mod.preview_path("clip")
        snapshot = Project.from_dict(self.project.to_dict())
        snapshot.clips = [single]
        snapshot.music = []
        snapshot.outro = None
        snapshot.frame = None
        self.pending_preview = {"fingerprint": None, "part": preview_mod.part_path(final),
                                "final": final, "start": 0.0}
        self._start_render(snapshot, self.pending_preview["part"], width, height, fps, crf, preset, "clip")

    def open_preview_in_player(self) -> None:
        for path in (preview_mod.preview_path("edit"), self.last_export or ""):
            if path and os.path.isfile(path):
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))
                return
        self._set_status("There is no preview file yet. Click Preview this edit first.")

    def _update_preview_state(self) -> None:
        if not hasattr(self, "preview_state"):
            return
        if not self.project.clips:
            self.preview_state.setText("Preview: add clips, then click Preview this edit.")
            return
        fresh = preview_mod.is_fresh(self.project, self.preview_fingerprint, self.preview_start, "edit")
        if fresh:
            text = "Preview is up to date. Click Play to watch it."
            if self.preview_start > 0.05:
                text += f" The draft starts at {self.preview_start:.1f} s."
        else:
            text = "Preview is out of date. Click Preview this edit to make a new draft."
        self.preview_state.setText(text)

    def _check_ready(self) -> bool:
        if not self.project.clips:
            QMessageBox.information(self, "Timeline is empty", "Add at least one clip to the timeline first.")
            return False
        if self.render_worker is not None and self.render_worker.isRunning():
            QMessageBox.information(self, "Please wait", "A render is already running. Stop it first if you need to.")
            return False
        if self.caption_worker is not None and self.caption_worker.isRunning():
            QMessageBox.information(self, "Please wait", "Auto captions are running. Stop them first if you need to.")
            return False
        try:
            paths.find_tools()
        except paths.AppError as exc:
            show_error(self, "ffmpeg is missing", str(exc))
            return False
        return True

    def _start_render(self, project: Project, path: str, width: int, height: int, fps: int,
                      crf: int, preset: str, purpose: str) -> None:
        self.render_purpose = purpose
        self.render_worker = RenderWorker(project, path, width, height, fps, crf, preset)
        self.render_worker.progress.connect(self._on_render_progress)
        self.render_worker.ok.connect(self._on_render_ok)
        self.render_worker.fail.connect(self._on_render_fail)
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.export_progress.setValue(0)
        self.cancel_btn.setVisible(True)
        label = {"export": "Exporting the MP4…", "preview": "Making a draft preview…", "clip": "Making a clip preview…"}
        self.render_label.setText(label.get(purpose, "Working…"))
        self.export_status.setText(label.get(purpose, "Working…"))
        self.render_worker.start()

    def _on_render_progress(self, percent: int) -> None:
        self.progress.setValue(percent)
        self.export_progress.setValue(percent)
        if self.render_purpose == "export":
            self.export_status.setText(f"Exporting… {percent}%")
        else:
            self.render_label.setText(f"Rendering preview… {percent}%")

    def _on_render_ok(self, path: str, duration: float) -> None:
        purpose = self.render_purpose
        self.progress.setVisible(False)
        self.cancel_btn.setVisible(False)
        self.render_worker = None
        if purpose == "export":
            self.last_export = path
            self.export_status.setText(f"Saved: {path}  ({duration:.1f} s)")
            self.render_label.setText("Export finished.")
            self._play_file(path)
            QMessageBox.information(self, "Export finished",
                                    f"The MP4 is saved here:\n{path}\n\nLength: {duration:.1f} s.\n"
                                    "It plays in the preview window now.")
        else:
            info = self.pending_preview or {}
            play_path = path
            if info.get("part") and info.get("final"):
                try:
                    preview_mod.finalize(info["part"], info["final"])
                    play_path = info["final"]
                except OSError:
                    play_path = path
            if purpose == "preview" and info.get("fingerprint"):
                self.preview_fingerprint = info["fingerprint"]
                self.preview_start = float(info.get("start", 0.0))
            self.pending_preview = None
            self.render_label.setText(f"Preview ready ({duration:.1f} s draft).")
            self.export_status.setText("Preview ready.")
            self._play_file(play_path)
            self._update_preview_state()

    def _on_render_fail(self, message: str) -> None:
        purpose = self.render_purpose
        self.progress.setVisible(False)
        self.cancel_btn.setVisible(False)
        self.render_worker = None
        self.pending_preview = None
        self.render_label.setText("Render stopped.")
        self.export_status.setText(message.splitlines()[0] if message else "Render failed.")
        self._update_preview_state()
        title = "Export problem" if purpose == "export" else "Preview problem"
        show_error(self, title,
                   "The render did not finish.\n\n" + message +
                   "\n\nTips: use 720p and the Small file quality for a quick test. "
                   "Check that every clip file still exists.")

    def cancel_render(self) -> None:
        """Old name kept for the menu code. Stops every long task."""
        self.cancel_all()

    def _play_file(self, path: str) -> None:
        if not path or not os.path.isfile(path):
            self._set_status("The video file is not there yet. Render the preview first.")
            return
        if not MEDIA_OK:
            self._set_status("The preview window is not available. Use 'Open in player' instead.")
            return
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()
        self._set_status(f"Playing {os.path.basename(path)}. Click Play / Pause to stop.")

    def toggle_play(self) -> None:
        if not MEDIA_OK or self.player is None:
            return
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _media_error(self, *_args) -> None:
        self.render_label.setText("The preview cannot play this file. Use 'Open in player' for the system video player.")
        self._set_status("The built-in player cannot play this file. Use 'Open in player'.")

    def play_last_export(self) -> None:
        if self.last_export and os.path.isfile(self.last_export):
            self._play_file(self.last_export)
        else:
            self._set_status("There is no export yet. Click 'Export MP4' first.")

    def open_export_folder(self) -> None:
        path = self.export_path.text().strip()
        folder = os.path.dirname(path) if path else paths.documents_dir()
        if os.path.isdir(folder):
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    # ------------------------------------------------------------------ project files
    def new_project(self) -> None:
        if not self._maybe_save():
            return
        self.project = Project()
        self.media_paths = []
        self.media_list.clear()
        self.selected_clip_id = None
        self.selected_music_id = None
        self.undo_stack.clear()
        self.playhead = 0.0
        self.dirty = False
        self._refresh_all()
        self._set_status("New project started. Import your clips on the left.")

    def open_project(self) -> None:
        if not self._maybe_save():
            return
        path = ask_open_project(self)
        if not path:
            return
        try:
            project = Project.load(path)
        except Exception as exc:
            QMessageBox.warning(self, "Cannot open project", str(exc))
            return
        self.project = project
        self.selected_clip_id = None
        self.selected_music_id = None
        self.undo_stack.clear()
        self.dirty = False
        self.media_paths = []
        self.media_list.clear()
        for media_path in list(dict.fromkeys([c["path"] for c in project.clips] + [m["path"] for m in project.music])):
            if os.path.isfile(media_path):
                self.media_paths.append(media_path)
                item = QListWidgetItem(os.path.basename(media_path))
                item.setData(Qt.UserRole, media_path)
                item.setToolTip(media_path)
                self.media_list.addItem(item)
                self._queue_thumbnail(media_path)
        self.playhead = 0.0
        self._refresh_all()
        missing = project.missing_files()
        if missing:
            QMessageBox.warning(self, "Some files are missing",
                                "These files were moved or deleted:\n" + "\n".join(missing[:8]) +
                                "\n\nRemove those clips and import the files again.")
        self._set_status(f"Opened project '{project.name}'.")

    def save_project(self) -> None:
        if not self.project.path:
            self.save_project_as()
            return
        try:
            self.project.save(self.project.path)
        except OSError as exc:
            QMessageBox.warning(self, "Cannot save", str(exc))
            return
        self.dirty = False
        self._update_title()
        self._set_status(f"Project saved: {self.project.path}")

    def save_project_as(self) -> None:
        path = ask_save_project(self)
        if not path:
            return
        if not path.lower().endswith(PROJECT_EXT):
            path += PROJECT_EXT
        try:
            self.project.save(path)
        except OSError as exc:
            QMessageBox.warning(self, "Cannot save", str(exc))
            return
        self.dirty = False
        self._update_title()
        self._set_status(f"Project saved: {path}")

    def _maybe_save(self) -> bool:
        if not self.dirty:
            return True
        answer = QMessageBox.question(
            self, "Save your project?",
            "Do you want to save this project before you go on?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
        )
        if answer == QMessageBox.Cancel:
            return False
        if answer == QMessageBox.Save:
            self.save_project()
            return not self.dirty
        return True

    def closeEvent(self, event) -> None:
        if self.render_worker is not None and self.render_worker.isRunning():
            self.render_worker.cancel()
            self.render_worker.wait(3000)
        if not self._maybe_save():
            event.ignore()
            return
        event.accept()

    # ------------------------------------------------------------------ misc
    def _refresh_all(self) -> None:
        self._loading = True
        index = self.size_combo.findData((self.project.width, self.project.height))
        self.size_combo.setCurrentIndex(index if index >= 0 else 0)
        self.quality_combo.setCurrentIndex(max(0, min(len(QUALITY_PRESETS) - 1, self.project.quality_index)))
        fps_index = self.fps_combo.findData(self.project.fps)
        self.fps_combo.setCurrentIndex(fps_index if fps_index >= 0 else 1)
        self._loading = False
        self._refresh_timeline()
        self._refresh_music_list()
        self._refresh_applied_list()
        self._load_clip_panel()
        self._refresh_output_extras()
        self._update_title()
        self._update_preview_state()

    def _open_readme(self) -> None:
        for name in ("README.md", "README.txt"):
            path = os.path.join(paths.resource_root(), name)
            if os.path.isfile(path):
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))
                return
        QMessageBox.information(self, "README", "The README file is in the app folder next to the app program.")

    def _open_research(self) -> None:
        path = os.path.join(paths.resource_root(), "RESEARCH_video_editor.md")
        if os.path.isfile(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
            return
        QMessageBox.information(self, "Research notes",
                                "RESEARCH_video_editor.md is in the app folder next to the app program.")

    def _about(self) -> None:
        QMessageBox.about(
            self, f"About {APP_NAME}",
            f"<b>{APP_NAME}</b> {APP_VERSION}<br><br>"
            "An offline video editor for short promo videos.<br>"
            "Made with Python, PySide6 and ffmpeg.<br><br>"
            "The AI edit helper is a local rule parser. It does not use the internet.<br><br>"
            "Not included: downloading other people's videos or images, and removing watermarks or logos."
        )
