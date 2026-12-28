"""Small dialogs and the in-app help text."""

from __future__ import annotations

import os
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
    QPushButton, QSpinBox, QTextBrowser, QVBoxLayout,
)

from . import custom_ai, music_library
from .effects import MOTION_BY_EFFECT, TEXT_STYLES
from .templates import TEMPLATES


HELP_HTML = """
<h2>Spa Promo Editor - simple steps</h2>
<p>This app makes short promo videos on your own Windows computer. It works offline.
You need ffmpeg on the computer one time. SETUP_WINDOWS.bat does that for you.</p>

<h3>Preview: look at your edit</h3>
<ol>
<li>Click <b>Preview this edit</b> under the black window. The app makes a small draft video and plays it.</li>
<li>The second click is fast: the app keeps the draft until you change something.</li>
<li><b>From playhead</b> starts the draft at the playhead. Use it to check the middle of a long edit.</li>
<li>If the black window has a problem, click <b>Open in player</b>. The draft opens in the Windows video player.</li>
</ol>

<h3>1. Start a project</h3>
<ol>
<li>Click <b>File &gt; New project</b>.</li>
<li>Click <b>Export</b> (right side) and choose the video shape: vertical 9:16 is best for Reels, Shorts and TikTok.</li>
</ol>

<h3>2. Put your clips in</h3>
<ol>
<li>Click <b>Import files</b> on the left and choose your videos and photos.</li>
<li>Click a file, then click <b>Add to timeline</b>.</li>
<li>To make a slideshow: click <b>Make slideshow</b>, choose your photos, set the seconds for each photo, then click <b>Add clips</b>.</li>
</ol>

<h3>3. Fix the order and cut</h3>
<ol>
<li>Drag a clip up or down in the timeline list to change the order.</li>
<li>Click a clip. On the right, in the <b>Clip</b> tab, set <b>In</b> and <b>Out</b> to cut the start and the end.</li>
<li>Move the <b>Playhead</b> slider, then click <b>Split at playhead</b> to cut a clip into two parts.
Delete the part you do not want with <b>Delete clip</b>.</li>
<li>Click <b>Use playhead as In</b> or <b>Use playhead as Out</b> to remove a piece from the start or the end.</li>
<li>For a photo clip, set <b>Clip length</b> to the seconds you want.</li>
<li>Or use the <b>trim bar</b> under the clip list: click a clip, then drag the orange end on the left or right.
Dragging an end changes In, Out or the photo length. Drag the white line to move the playhead.</li>
</ol>

<h3>Promo templates (one click)</h3>
<ol>
<li>Add your clips and, if you want, your song.</li>
<li>Click <b>Promo templates…</b> on the left and pick a style: 30 s spa reel, quick 15 s promo, calm 40 s story, or a square 20 s offer post.</li>
<li>Click <b>Apply template</b>. The app sets the shape, photo timing, transitions, look, fades and music levels.</li>
<li>Click <b>Preview this edit</b> to check it. <b>Ctrl+Z</b> undoes it.</li>
</ol>

<h3>4. Add effects</h3>
<ol>
<li>Click a clip, then open the <b>Effects</b> tab.</li>
<li>Click an effect name. Move the sliders. Click <b>Apply to clip</b> or <b>Apply to all clips</b>.</li>
<li>Click <b>Preview this clip</b> to see and hear the result.</li>
<li>For a change between two clips, use <b>Transition to next clip</b> in the Clip tab.</li>
<li>For words: click <b>Text caption</b>, or click <b>Add text…</b> in the Clip tab. Pick a <b>Text style</b>:
classic, outline only, gold, rose, mint or big bold.</li>
</ol>

<h3>5. Add a song</h3>
<ol>
<li>No song name in mind? Open <b>Music</b>, pick a mood (relaxing, party, Punjabi, ...),
click <b>Search my music folder…</b> and choose a folder with your own songs.
The app suggests tracks from the file names and adds the one you pick. It never downloads music.</li>
<li>Open the <b>Music</b> tab and click <b>Add music file</b>. Pick your Hindi or Pakistani song.</li>
<li>Set <b>Start</b>, <b>Volume</b>, <b>Fade in</b> and <b>Fade out</b>.</li>
<li>Keep <b>Loop</b> on when the song is shorter than the video.</li>
<li>You can add more than one song. Each song has its own settings.</li>
</ol>
<p><b>Music rights:</b> use songs you have a licence for. Platform music is often for personal posts only.
A business promo should use royalty-free music (Meta Sound Collection, YouTube Audio Library) or music you bought.
Keep your licence proof.</p>

<h3>6. AI edit</h3>
<ol>
<li>Open the <b>AI edit</b> tab and type a simple sentence, for example:
<b>make it 30 seconds, add a fade</b>.</li>
<li>Click <b>Explain what I will do</b>. The app shows the plan. Nothing changes yet.</li>
<li>Click <b>Apply AI edit</b>. The app lists what it changed.</li>
<li>The AI is a local rule parser. It reads the sentence on your computer. It has no internet.</li>
<li>If it cannot understand a sentence, it says so. <b>Edit &gt; Undo</b> (Ctrl+Z) reverses a change.</li>
<li>New sentences: <b>trim all videos to 4 seconds</b>, <b>mirror the clip</b>, <b>golden hour look</b>,
<b>rose look</b>, <b>slide left between clips</b>, <b>fade to white between clips</b>,
<b>remove all effects</b>, <b>remove all text</b>, <b>add text "Book now" in gold at the end</b>,
<b>use the spa reel template</b>.</li>
</ol>

<h3>7. Auto captions from speech (optional)</h3>
<ol>
<li>Double-click <b>SETUP_CAPTIONS.bat</b> one time. It installs the free faster-whisper package.</li>
<li>Select a video clip in the timeline. Open <b>AI edit</b> and scroll to the bottom.</li>
<li>Choose <b>Base</b> (fast) or <b>Small</b> (better), then click <b>Make captions for the selected clip</b>.</li>
<li>The first run needs internet to download the model. After that it is offline.</li>
<li>Check the words. Edit or remove them in the <b>Clip</b> tab, under Text.</li>
</ol>

<h3>8. Save and export</h3>
<ol>
<li>Optional: in the <b>Export</b> tab, pick <b>Choose outro video…</b> to add your own company video
at the end of every export and preview. Pick <b>Choose frame PNG…</b> to put a frame picture
with a clear middle over the whole video.</li>
<li>Click <b>File &gt; Save project</b> to keep your edit. Open it later with <b>File &gt; Open project</b>.</li>
<li>Open the <b>Export</b> tab. Choose the size, the quality and the save folder.</li>
<li>Click <b>Export MP4</b>. Wait for the green bar. The video is H.264 with AAC sound. You can click <b>Stop</b> any time.</li>
<li>Click <b>Play last export</b> to check the video inside the app.</li>
</ol>

<h3>Good to know</h3>
<ul>
<li><b>Save the project before a big edit.</b> AI edit can be undone with Ctrl+Z.</li>
<li><b>Photos:</b> use big photos (at least 1080 pixels wide).</li>
<li><b>Hindi or Urdu text:</b> the app has its own fonts, so Hindi letters join correctly. Keep the words short.</li>
<li><b>Speed:</b> slow motion works on video clips. Photos have no speed.</li>
<li><b>Manual cleanup tools</b> (in Effects &gt; Manual cleanup) only crop your own frame or put a solid box over an area.
They are manual tools. They do not remove a watermark.</li>
<li><b>Not included:</b> downloading other salons' videos or photos from social media, and removing watermarks or logos.
Those are not in this app.</li>
</ul>

<h3>Custom AI API (optional)</h3>
<p>The app reads your sentences on this computer with its own rules. You do not need this part.
If you want a smarter reader for long or unusual sentences, you can connect a service that uses the
OpenAI chat format. The API is used only when the local parser cannot read a sentence.
Its answer is checked by the same local rules, so it cannot do more than the local parser.</p>
<ol>
<li>Open <b>AI edit</b> &gt; <b>Set up a custom API…</b>.</li>
<li>In <b>Choose a service</b>, pick the service you want. The app fills the address and the model name for you.</li>
<li>If the service needs a key, make one on the service website and paste it in <b>API key</b>. Never share the key.</li>
<li>Click <b>Test connection</b>. Wait for the green words "It is ready".</li>
<li>Click <b>Save</b>. Then type a test sentence in the AI tab and click <b>Explain what I will do</b>.</li>
<li>To turn it off, clear the address and the model name, then click <b>Save</b>.</li>
</ol>
<p>Free and offline: <b>Ollama</b> or <b>LM Studio</b> on your own computer. Free online: <b>OpenRouter</b> or <b>Groq</b>.
The full steps are in <b>CUSTOM_AI_SETUP.md</b> in the app folder, and in the custom API window.</p>

<h3>If something goes wrong</h3>
<ul>
<li>If ffmpeg is missing, run SETUP_WINDOWS.bat again.</li>
<li>If a clip shows as missing, the file was moved. Delete the clip and import it again.</li>
<li>Long videos take longer to export. Use 720p and "Small file" for a quick test.</li>
<li>Error boxes have a <b>Show Details</b> button. Send that text to your developer if a problem stays.</li>
</ul>

<p>Need the long version? Open README.md in the app folder. For the technical reasons behind the design, open RESEARCH_video_editor.md.</p>
"""


class SlideshowDialog(QDialog):
    """Make clips from a set of photos."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Make a slideshow from photos")
        self.files: list[str] = []

        layout = QVBoxLayout(self)
        info = QLabel("Choose photos. Each photo becomes one clip with a slow zoom or pan.")
        info.setWordWrap(True)
        layout.addWidget(info)

        row = QHBoxLayout()
        self.file_label = QLabel("No photos chosen yet.")
        pick = QPushButton("Choose photos…")
        pick.clicked.connect(self._pick)
        row.addWidget(self.file_label, 1)
        row.addWidget(pick)
        layout.addLayout(row)

        form = QFormLayout()
        self.duration = QDoubleSpinBox()
        self.duration.setRange(0.5, 60.0)
        self.duration.setSingleStep(0.5)
        self.duration.setValue(3.5)
        self.duration.setSuffix(" s")
        form.addRow("Seconds for each photo", self.duration)

        self.motion = QComboBox()
        for label, value in [
            ("Zoom in slowly", "zoom_in"),
            ("Zoom out slowly", "zoom_out"),
            ("Pan left", "pan_left"),
            ("Pan right", "pan_right"),
            ("No motion", "none"),
        ]:
            self.motion.addItem(label, value)
        form.addRow("Motion", self.motion)

        self.transition = QComboBox()
        for label, value in [
            ("Crossfade", "crossfade"),
            ("Fade to black", "fadeblack"),
            ("None (cut)", "none"),
        ]:
            self.transition.addItem(label, value)
        form.addRow("Between photos", self.transition)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Add clips")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(520, 300)

    def _pick(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Choose photos", "",
            "Images (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff)"
        )
        if files:
            self.files = files
            self.file_label.setText(f"{len(files)} photos chosen.")

    def _accept(self) -> None:
        if not self.files:
            QMessageBox.information(self, "No photos", "Click 'Choose photos…' first.")
            return
        self.accept()


class TextDialog(QDialog):
    """Add or edit a text caption on a clip."""

    def __init__(self, parent=None, text: dict | None = None, clip_length: float = 5.0):
        super().__init__(parent)
        self.setWindowTitle("Text caption")
        self.clip_length = clip_length
        text = dict(text or {})

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.edit = QLineEdit(str(text.get("text", "")))
        self.edit.setPlaceholderText("For example: Relax in our spa today")
        form.addRow("Words", self.edit)

        self.position = QComboBox()
        self.position.addItems(["Top", "Middle", "Bottom"])
        self.position.setCurrentText(str(text.get("position", "Bottom")))
        form.addRow("Place", self.position)

        self.size = QSpinBox()
        self.size.setRange(2, 20)
        self.size.setValue(int(float(text.get("size", 5.5))))
        self.size.setSuffix(" % of frame")
        form.addRow("Text size", self.size)

        self.start = QDoubleSpinBox()
        self.start.setRange(0.0, max(0.1, clip_length))
        self.start.setSingleStep(0.5)
        self.start.setValue(float(text.get("start", 0.0)))
        self.start.setSuffix(" s")
        form.addRow("Starts at", self.start)

        self.duration = QDoubleSpinBox()
        self.duration.setRange(0.2, max(0.2, clip_length))
        self.duration.setSingleStep(0.5)
        self.duration.setValue(float(text.get("duration", min(5.0, clip_length))))
        self.duration.setSuffix(" s")
        form.addRow("Shows for", self.duration)

        self.style = QComboBox()
        for style in TEXT_STYLES:
            self.style.addItem(style["name"], style["id"])
        current_style = "classic"
        if text:
            for style in TEXT_STYLES:
                if style["color"] == str(text.get("color", "#ffffff")).lower() and style["box"] == bool(text.get("box", True)):
                    current_style = style["id"]
                    break
        index = self.style.findData(current_style)
        self.style.setCurrentIndex(index if index >= 0 else 0)
        form.addRow("Text style", self.style)

        self.dark_box = QCheckBox("Put a soft box behind the words (if the style has one)")
        self.dark_box.setChecked(bool(text.get("box", True)))
        form.addRow("", self.dark_box)
        layout.addLayout(form)

        note = QLabel("Tip: Hinglish, Hindi and Urdu letters work. Use short lines.")
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Save text")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(440, 330)

    def value(self) -> dict:
        style = next((s for s in TEXT_STYLES if s["id"] == self.style.currentData()), TEXT_STYLES[0])
        size = float(style.get("size", self.size.value()))
        return {
            "text": self.edit.text().strip(),
            "position": self.position.currentText(),
            "size": size,
            "start": round(self.start.value(), 2),
            "duration": round(self.duration.value(), 2),
            "color": style["color"],
            "box": bool(self.dark_box.isChecked()) and bool(style["box"]),
            "style": style["id"],
        }


class TemplateDialog(QDialog):
    """Pick a ready-made promo style for the clips on the timeline."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Promo templates")
        layout = QVBoxLayout(self)
        info = QLabel("Pick a template. It sets the shape, the photo and video timing, the transitions, "
                      "the look, the fades and the music levels. Nothing is downloaded.")
        info.setWordWrap(True)
        layout.addWidget(info)

        self.list = QListWidget()
        for template in TEMPLATES:
            item = QListWidgetItem(template["name"])
            item.setData(Qt.UserRole, template["id"])
            self.list.addItem(item)
        self.list.setCurrentRow(0)
        self.list.currentRowChanged.connect(self._show_help)
        layout.addWidget(self.list)

        self.help = QLabel("")
        self.help.setWordWrap(True)
        layout.addWidget(self.help)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Apply template")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._show_help(0)
        self.resize(520, 380)

    def _show_help(self, row: int) -> None:
        if 0 <= row < len(TEMPLATES):
            self.help.setText(TEMPLATES[row]["help"])

    def template_id(self) -> str:
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else ""


class MusicLibraryDialog(QDialog):
    """Pick a song from the user's own music folder."""

    def __init__(self, parent=None, tracks: list[dict] | None = None, mood_label: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Music from my folder")
        self.tracks = tracks or []
        layout = QVBoxLayout(self)
        info = QLabel(f"Found {len(self.tracks)} track(s). Mood: {mood_label}.\n"
                      "The app reads the file names only. Your music stays on your computer.")
        info.setWordWrap(True)
        layout.addWidget(info)
        self.list = QListWidget()
        for track in self.tracks:
            item = QListWidgetItem(f"{track['name']}  ({music_library.format_tags(track['tags'])})")
            item.setData(Qt.UserRole, track)
            item.setToolTip(track["path"])
            self.list.addItem(item)
        if self.tracks:
            self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda _item: self.accept())
        layout.addWidget(self.list)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Add this song")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(560, 360)

    def selected_track(self) -> dict | None:
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else None


SETUP_STEPS_HTML = """
<h3>Setup steps for the custom AI API (optional)</h3>
<p>The app already reads your sentences on this computer. This part is only for long or
unusual sentences. You can skip it.</p>

<h4>Free and offline: Ollama on this computer</h4>
<ol>
<li>Go to <b>ollama.com</b> and install Ollama for Windows. It is free.</li>
<li>Open a Command Prompt and run: <b>ollama pull llama3.1</b>. This downloads about 5 GB.</li>
<li>Keep Ollama running in the background.</li>
<li>In this window, choose <b>Ollama on this computer</b>. The address is <b>http://localhost:11434/v1</b>.</li>
<li>Model name: <b>llama3.1</b>. Leave the API key empty.</li>
<li>Click <b>Test connection</b>. Then click <b>Save</b>.</li>
</ol>
<p>Ollama runs on a normal CPU but slowly. A small model gives answers in a few seconds.</p>

<h4>Free and offline: LM Studio</h4>
<ol>
<li>Install LM Studio from <b>lmstudio.ai</b>. It is free for personal use.</li>
<li>Download a small model, load it, then click <b>Start server</b>.</li>
<li>In this window, choose <b>LM Studio on this computer</b>. The address is <b>http://localhost:1234/v1</b>.</li>
<li>Paste the model name that LM Studio shows. No API key is needed.</li>
<li>Click <b>Test connection</b>. Then click <b>Save</b>.</li>
</ol>

<h4>Free online: OpenRouter</h4>
<ol>
<li>Make a free account at <b>openrouter.ai</b>.</li>
<li>Open the <b>Keys</b> page and click <b>Create key</b>. Copy the key.</li>
<li>In this window, choose <b>OpenRouter</b>. Address: <b>https://openrouter.ai/api/v1</b>.</li>
<li>Model name: <b>openrouter/free</b>, or any name that ends with <b>:free</b>.</li>
<li>Paste the key in the <b>API key</b> box.</li>
<li>Click <b>Test connection</b>. Then click <b>Save</b>.</li>
</ol>

<h4>Free online: Groq</h4>
<ol>
<li>Make a free account at <b>console.groq.com</b>.</li>
<li>Open <b>API Keys</b> and make a key. Copy it.</li>
<li>In this window, choose <b>Groq</b>. Address: <b>https://api.groq.com/openai/v1</b>.</li>
<li>Copy a model name from the Groq console, for example a small Llama model.</li>
<li>Paste the key in the <b>API key</b> box.</li>
<li>Click <b>Test connection</b>. Then click <b>Save</b>.</li>
</ol>

<h4>After the test</h4>
<ol>
<li>Open the <b>AI edit</b> tab and type a test sentence, for example: <b>make it 30 seconds</b>.</li>
<li>Click <b>Explain what I will do</b>. If the plan is wrong, the local rules said no and nothing changed.</li>
<li>To turn the API off, clear the address and the model name, then click <b>Save</b>.</li>
</ol>

<h4>Good to know</h4>
<ul>
<li>The key is saved on this computer only, in a private app folder. Never share it.</li>
<li>The app sends one short sentence to the API, and only when the local parser cannot read it.</li>
<li>The API cannot do more than the local parser: its answer goes through the same local rules.</li>
<li>No internet? Use Ollama or LM Studio. Neither one needs a key.</li>
</ul>
"""


class CustomApiDialog(QDialog):
    """Settings for an optional OpenAI-compatible API. The key stays on this PC."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Custom AI API (optional)")
        self._test_result: tuple[bool, str] | None = None
        config = custom_ai.load_config()
        layout = QVBoxLayout(self)
        info = QLabel("The app works fully offline with its own rule parser. This window is optional.\n"
                      "It connects a service that uses the OpenAI chat format (Ollama, LM Studio, OpenRouter, "
                      "Groq, OpenAI). The API is used only when the local parser cannot read a sentence, "
                      "and its answer is checked by the same local rules.")
        info.setWordWrap(True)
        layout.addWidget(info)

        form = QFormLayout()
        self.provider = QComboBox()
        self.provider.addItem("Choose a service to fill the boxes…", "")
        for provider in custom_ai.PROVIDERS:
            self.provider.addItem(provider["name"], provider["id"])
        self.provider.currentIndexChanged.connect(self._provider_changed)
        form.addRow("Choose a service", self.provider)

        self.base_url = QLineEdit(config.get("base_url", "https://api.openai.com/v1"))
        self.base_url.setPlaceholderText("For example: http://localhost:11434/v1")
        form.addRow("API address", self.base_url)

        self.model = QLineEdit(config.get("model", ""))
        self.model.setPlaceholderText("For example: llama3.1")
        form.addRow("Model name", self.model)

        self.api_key = QLineEdit(config.get("api_key", ""))
        self.api_key.setEchoMode(QLineEdit.Password)
        self.api_key.setPlaceholderText("Paste your key here (not needed for Ollama or LM Studio)")
        form.addRow("API key", self.api_key)
        layout.addLayout(form)

        self.provider_note = QLabel("")
        self.provider_note.setWordWrap(True)
        self.provider_note.setObjectName("hint")
        layout.addWidget(self.provider_note)

        self.status = QLabel("Test the connection before you save.")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        row = QHBoxLayout()
        self.test_btn = QPushButton("Test connection")
        self.test_btn.setToolTip("Sends one tiny test message. It takes a few seconds and shows a clear answer.")
        self.test_btn.clicked.connect(self._test)
        row.addWidget(self.test_btn)
        self.guide_btn = QPushButton("Show setup steps")
        self.guide_btn.setCheckable(True)
        self.guide_btn.toggled.connect(self._toggle_guide)
        row.addWidget(self.guide_btn)
        row.addStretch(1)
        layout.addLayout(row)

        self.guide = QTextBrowser()
        self.guide.setOpenExternalLinks(True)
        self.guide.setHtml(SETUP_STEPS_HTML)
        self.guide.setVisible(False)
        self.guide.setMinimumHeight(240)
        layout.addWidget(self.guide, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Save")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(600, 520)

        # The test runs in a background thread, so the window never freezes.
        self._poll = QTimer(self)
        self._poll.setInterval(200)
        self._poll.timeout.connect(self._check_test_result)

    def _values(self) -> dict:
        return {
            "base_url": custom_ai.normalize_base_url(self.base_url.text()),
            "api_key": self.api_key.text().strip(),
            "model": self.model.text().strip(),
        }

    def _provider_changed(self, _index: int) -> None:
        provider = custom_ai.provider_by_id(self.provider.currentData() or "")
        if not provider:
            self.provider_note.setText("")
            return
        self.base_url.setText(provider["base_url"])
        if provider["model"]:
            self.model.setText(provider["model"])
        else:
            self.model.clear()
        self.provider_note.setText(provider["note"])
        self.api_key.setPlaceholderText("Paste your key here" if provider["key_needed"]
                                        else "No key needed for this service. Leave it empty.")
        self.status.setText("Now click Test connection.")

    def _toggle_guide(self, shown: bool) -> None:
        self.guide.setVisible(shown)
        self.guide_btn.setText("Hide setup steps" if shown else "Show setup steps")

    def _test(self) -> None:
        values = self._values()
        if not values["base_url"] or not values["model"]:
            self.status.setText("Fill in the API address and the model name first.")
            return
        self._test_result = None
        self.test_btn.setEnabled(False)
        self.status.setText("Testing… this can take a few seconds.")
        thread = threading.Thread(target=self._run_test, args=(values,), daemon=True)
        thread.start()
        self._poll.start()

    def _run_test(self, values: dict) -> None:
        try:
            self._test_result = (True, custom_ai.test_connection(values, timeout=20))
        except custom_ai.CustomAiError as exc:
            self._test_result = (False, str(exc))
        except Exception as exc:  # keep the window alive
            self._test_result = (False, "The test stopped: " + str(exc))

    def _check_test_result(self) -> None:
        if self._test_result is None:
            return
        self._poll.stop()
        self.test_btn.setEnabled(True)
        ok, message = self._test_result
        self._test_result = None
        self.status.setText(("\u2714 " if ok else "\u26a0 ") + message)

    def _save(self) -> None:
        values = self._values()
        if not values["base_url"] and not values["model"]:
            custom_ai.save_config("", "", "")
            self.accept()
            return
        if not values["base_url"] or not values["model"]:
            self.status.setText("Fill in both the API address and the model name, or clear both to turn it off.")
            return
        custom_ai.save_config(values["base_url"], values["api_key"], values["model"])
        self.accept()


def ask_save_project(parent) -> str:
    path, _ = QFileDialog.getSaveFileName(
        parent, "Save project", os.path.join(os.path.expanduser("~"), "Documents", "my-promo.spaedit"),
        "Spa Promo project (*.spaedit)"
    )
    return path


def ask_open_project(parent) -> str:
    path, _ = QFileDialog.getOpenFileName(
        parent, "Open project", os.path.join(os.path.expanduser("~"), "Documents"),
        "Spa Promo project (*.spaedit)"
    )
    return path
