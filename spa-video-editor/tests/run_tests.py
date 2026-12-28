"""Test the editor without the window: media, project file, AI parser, real export.

Run from the spa-video-editor folder:
    python tests/run_tests.py
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

WORK = tempfile.mkdtemp(prefix="spa_test_")
os.environ["SPA_DATA_DIR"] = os.path.join(WORK, "data")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

QT_APP = None


def ensure_qt():
    """Captions are drawn to PNG with Qt, and the preview plays with Qt Multimedia."""
    global QT_APP
    if QT_APP is not None:
        return QT_APP
    try:
        from PySide6.QtWidgets import QApplication

        QT_APP = QApplication.instance() or QApplication([])
    except Exception as exc:  # text captions need Qt; the rest does not
        print("NOTE: Qt is not available, caption text will be skipped:", exc)
    return QT_APP


def play_and_measure(path: str, milliseconds: int = 2200) -> dict:
    """Open a file with Qt Multimedia and see if it really plays."""
    try:
        from PySide6.QtCore import QEventLoop, QTimer, QUrl
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    except Exception as exc:
        return {"error": str(exc), "position": 0}
    try:
        player = QMediaPlayer()
        audio = QAudioOutput()
        player.setAudioOutput(audio)
        player.setSource(QUrl.fromLocalFile(path))
        player.play()
        loop = QEventLoop()
        QTimer.singleShot(milliseconds, loop.quit)
        loop.exec()
        result = {
            "position": player.position(),
            "duration": player.duration(),
            "status": str(player.mediaStatus()),
        }
        player.stop()
        player.setSource(QUrl())
        return result
    except Exception as exc:
        return {"error": str(exc), "position": 0}

from video_editor import captions as captions_mod  # noqa: E402
from video_editor import ffmpeg_utils, paths  # noqa: E402
from video_editor import preview as preview_mod  # noqa: E402
from video_editor import templates as templates_mod  # noqa: E402
from video_editor import timeline as timeline_mod  # noqa: E402
from video_editor.ai import apply_instruction, parse_instruction  # noqa: E402
from video_editor.effects import EFFECT_BY_ID, EFFECTS, add_effect  # noqa: E402
from video_editor.model import (  # noqa: E402
    Project, clip_duration, make_clip, make_music, project_duration,
)

FAILED = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


def make_media(folder: str) -> dict:
    ffmpeg, _ = paths.find_tools()
    os.makedirs(folder, exist_ok=True)
    files = {
        "v1": os.path.join(folder, "room1.mp4"),
        "v2": os.path.join(folder, "room2.mp4"),
        "img": os.path.join(folder, "photo.jpg"),
        "music": os.path.join(folder, "song.m4a"),
    }
    commands = [
        [ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=4",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-shortest",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", files["v1"]],
        [ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "smptebars=size=640x360:rate=30:duration=3",
         "-f", "lavfi", "-i", "sine=frequency=660:duration=3", "-shortest",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", files["v2"]],
        [ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x2e6f4f:size=1600x1000:d=1",
         "-frames:v", "1", files["img"]],
        [ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=330:duration=12:sample_rate=48000",
         "-c:a", "aac", "-b:a", "128k", files["music"]],
    ]
    for cmd in commands:
        proc = run(cmd)
        if proc.returncode != 0:
            raise SystemExit("Could not make test media:\n" + proc.stderr[-2000:])
    return files


def build_project(files: dict) -> Project:
    proj = Project()
    proj.name = "test-promo"
    proj.width, proj.height, proj.fps = 1280, 720, 30

    info1 = ffmpeg_utils.probe(files["v1"])
    info2 = ffmpeg_utils.probe(files["v2"])
    info_m = ffmpeg_utils.probe(files["music"])
    check("probe finds video stream", info1["has_video"] and info1["has_audio"], str(info1))
    check("probe reads duration", abs(info1["duration"] - 4.0) < 0.5, str(info1["duration"]))

    clip1 = make_clip(files["v1"], duration=info1["duration"], kind="video")
    clip1["out"] = 3.0
    clip1["transition"] = {"type": "crossfade", "duration": 0.6}
    add_effect(clip1, "brightness", value=0.12)
    add_effect(clip1, "grade_warm")
    add_effect(clip1, "fade_in", duration=0.8)
    add_effect(clip1, "fade_out", duration=0.8)

    clip2 = make_clip(files["v2"], duration=info2["duration"], kind="video")
    clip2["in"] = 0.5
    clip2["out"] = 2.5
    clip2["speed"] = 0.5
    clip2["transition"] = {"type": "fadeblack", "duration": 0.5}
    add_effect(clip2, "sharpen", amount=1.2)
    clip2["texts"].append({"text": "Book now", "position": "Bottom", "size": 6,
                           "start": 0.5, "duration": 3.0, "color": "white"})

    clip3 = make_clip(files["img"], duration=3.0, kind="image")
    clip3["motion"] = "zoom_in"
    add_effect(clip3, "zoom_in", amount=1.2)
    add_effect(clip3, "manual_cover", x=80, y=0, w=20, h=15)
    clip3["transition"] = {"type": "none", "duration": 0.5}

    proj.clips = [clip1, clip2, clip3]
    proj.music = [make_music(files["music"], info_m["duration"])]
    proj.music[0]["volume"] = 0.35
    proj.music[0]["start"] = 1.0
    proj.music[0]["fade_in"] = 1.0
    proj.music[0]["fade_out"] = 2.0
    proj.music[0]["loop"] = True
    return proj


def test_duration(proj: Project) -> None:
    lengths = [round(clip_duration(c), 2) for c in proj.clips]
    check("clip lengths", lengths == [3.0, 4.0, 3.0], str(lengths))
    total = project_duration(proj.clips)
    # 3.0 + 4.0 + 3.0 - 0.6 crossfade - 0.5 fade to black
    check("total length with transitions", abs(total - 8.9) < 0.05, f"{total:.2f}")


def test_save_load(proj: Project) -> None:
    path = os.path.join(WORK, "project.spaedit")
    proj.save(path)
    loaded = Project.load(path)
    check("project save/load round trip",
          json.dumps(loaded.to_dict(), sort_keys=True) == json.dumps(proj.to_dict(), sort_keys=True))


def test_export(proj: Project, out_path: str) -> None:
    seen: list[int] = []
    duration = ffmpeg_utils.export_video(proj, out_path, 1280, 720, 30, 26, "veryfast",
                                         progress=lambda p: seen.append(int(p * 100)))
    check("export wrote a file", os.path.isfile(out_path) and os.path.getsize(out_path) > 20000,
          f"{os.path.getsize(out_path) if os.path.isfile(out_path) else 0} bytes")
    check("export reported about 8.9 s", abs(duration - 8.9) < 0.1, f"{duration:.2f}")
    check("progress goes up and reaches 100", bool(seen) and seen[0] <= 30 and seen[-1] == 100 and len(seen) >= 3, str(seen[:5] + seen[-2:]))

    ffmpeg, ffprobe = paths.find_tools()
    probe = run([ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", out_path])
    data = json.loads(probe.stdout or "{}")
    streams = data.get("streams", [])
    v = next((s for s in streams if s["codec_type"] == "video"), {})
    a = next((s for s in streams if s["codec_type"] == "audio"), {})
    check("video is H.264", v.get("codec_name") == "h264", str(v.get("codec_name")))
    check("audio is AAC", a.get("codec_name") == "aac", str(a.get("codec_name")))
    check("size is 1280x720", (v.get("width"), v.get("height")) == (1280, 720), f"{v.get('width')}x{v.get('height')}")
    out_duration = float(data.get("format", {}).get("duration", 0.0))
    check("file length is about 8.9 s", abs(out_duration - 8.9) < 0.3, f"{out_duration:.2f}")
    decode = run([ffmpeg, "-v", "error", "-i", out_path, "-f", "null", "-"])
    check("MP4 decodes with no errors", decode.returncode == 0 and not decode.stderr.strip(),
          decode.stderr[-300:])


def test_ai(files: dict) -> None:
    proj = build_project(files)
    steps, notes = apply_instruction(
        proj, "make it 30 seconds, add a fade, make it vertical for reels, "
              "use slow motion and a warm look, add text 'Book now' at the end")
    text = " | ".join(steps)
    check("AI returned steps", bool(steps), str(notes))
    check("AI mentioned fade", "fade" in text.lower(), text)
    check("AI set shape to vertical", (proj.width, proj.height) == (1080, 1920), f"{proj.width}x{proj.height}")
    check("AI set slow motion", all(c.get("speed", 1.0) == 0.5 for c in proj.clips if c["kind"] == "video"), "")
    check("AI added a text overlay", any(c.get("texts") for c in proj.clips), "")
    check("AI kept the edit near 30 s or shorter", project_duration(proj.clips) <= 30.5,
          f"{project_duration(proj.clips):.1f}")

    proj2 = build_project(files)
    steps2, _ = apply_instruction(proj2, "put my song at the start, music volume 40%")
    check("AI set music start", proj2.music[0]["start"] == 0.0, str(proj2.music[0]))
    check("AI set music volume", abs(proj2.music[0]["volume"] - 0.4) < 0.01, str(proj2.music[0]["volume"]))
    check("AI explained the music step", any("volume" in s.lower() for s in steps2), str(steps2))

    steps3, notes3 = apply_instruction(proj2, "please make it sparkle like magic")
    check("AI says when it does not understand", not steps3 and bool(notes3), str(steps3))

    steps4, _ = apply_instruction(proj2, "crossfade between all clips")
    check("AI set transitions", proj2.clips[0]["transition"]["type"] == "crossfade", str(proj2.clips[0]["transition"]))


def test_caption_overlay(files: dict) -> None:
    """A caption must change the picture, and only while it is shown."""
    ffmpeg, _ffprobe = paths.find_tools()

    def render(with_text: bool, out_path: str) -> str:
        proj = Project()
        proj.width, proj.height, proj.fps = 540, 960, 24
        clip = make_clip(files["img"], duration=3.0, kind="image")
        clip["motion"] = "none"
        clip["transition"] = {"type": "none", "duration": 0.5}
        if with_text:
            clip["texts"].append({"text": "Book now\nSunrise Spa", "position": "Bottom", "size": 9,
                                  "start": 0.0, "duration": 2.0, "color": "white"})
        proj.clips = [clip]
        ffmpeg_utils.export_video(proj, out_path, 540, 960, 24, 28, "ultrafast")
        frame = run([ffmpeg, "-v", "error", "-ss", "1.0", "-i", out_path, "-frames:v", "1",
                     "-f", "md5", "-"])
        return frame.stdout.strip()

    with_text = os.path.join(WORK, "caption_on.mp4")
    without_text = os.path.join(WORK, "caption_off.mp4")
    hash_on = render(True, with_text)
    hash_off = render(False, without_text)
    check("caption changes the picture", bool(hash_on) and hash_on != hash_off, f"{hash_on} vs {hash_off}")

    ffmpeg_utils.export_video(
        Project.from_dict({"app": "SpaPromoEditor", "width": 540, "height": 960, "fps": 24,
                           "clips": [{"kind": "image", "path": files["img"], "duration": 3.0,
                                      "motion": "none", "texts": [{"text": "BOOK NOW", "position": "Top",
                                                                     "size": 8, "start": 2.5, "duration": 0.5}],
                                      "effects": [], "transition": {"type": "none", "duration": 0.5}}]}),
        os.path.join(WORK, "caption_late.mp4"), 540, 960, 24, 28, "ultrafast")
    late_path = os.path.join(WORK, "caption_late.mp4")

    def top_luma(path: str, at: float) -> float:
        # Average brightness of the top part of the frame.
        result = run([ffmpeg, "-v", "info", "-ss", f"{at:.2f}", "-i", path, "-frames:v", "1",
                      "-vf", "crop=480:200:30:40,signalstats,metadata=print:key=lavfi.signalstats.YAVG",
                      "-f", "null", "-"])
        match = re.search(r"YAVG=([\d.]+)", result.stderr + result.stdout)
        return float(match.group(1)) if match else -1.0

    off = top_luma(without_text, 1.0)
    late_before = top_luma(late_path, 1.0)
    late_after = top_luma(late_path, 2.8)
    check("caption is not shown before its start time", abs(off - late_before) < 6.0,
          f"off={off:.1f} before={late_before:.1f}")
    check("caption is shown at its start time", abs(late_after - off) > 8.0,
          f"off={off:.1f} after={late_after:.1f}")


def test_ai_plan(files: dict) -> None:
    proj = build_project(files)
    before = json.dumps(proj.to_dict(), sort_keys=True)
    plan = parse_instruction(proj, "make it 30 seconds, add a fade, make it vertical for reels")
    after = json.dumps(proj.to_dict(), sort_keys=True)
    check("explain plan changes nothing", before == after)
    check("explain plan lists the steps", len(plan.explain()) >= 3, str(plan.explain()))
    check("explain plan is future tense", any(label.startswith(("cut", "add", "set", "put")) for label in plan.explain()),
          str(plan.explain()))
    done, notes = plan.apply(proj)
    check("planned actions apply", len(done) >= 3 and (proj.width, proj.height) == (1080, 1920), str(notes))
    check("plan reports real results", all(len(step) > 10 for step in done), str(done))


def test_ai_more(files: dict) -> None:
    proj = build_project(files)
    apply_instruction(proj, "cut the first 2 seconds")
    check("AI cuts the start of the first clip", abs(float(proj.clips[0]["in"]) - 2.0) < 0.05,
          str(proj.clips[0]["in"]))

    proj = build_project(files)
    apply_instruction(proj, "make each photo 5 seconds")
    photos = [c for c in proj.clips if c["kind"] == "image"]
    check("AI sets the photo length", photos and all(abs(float(c["duration"]) - 5.0) < 0.01 for c in photos),
          str([c.get("duration") for c in photos]))

    proj = build_project(files)
    apply_instruction(proj, "start the song at 5 seconds, music volume 40%")
    check("AI moves the music start", abs(float(proj.music[0]["start"]) - 5.0) < 0.01, str(proj.music[0]))
    check("AI sets music volume again", abs(float(proj.music[0]["volume"]) - 0.4) < 0.01, str(proj.music[0]))

    proj = build_project(files)
    apply_instruction(proj, "keep only the first 2 clips")
    check("AI keeps only the first clips", len(proj.clips) == 2, str(len(proj.clips)))

    proj = build_project(files)
    apply_instruction(proj, "add a 2 second fade")
    fades = [e for e in proj.clips[0].get("effects", []) if e["id"] == "fade_in"]
    check("AI uses the fade length", fades and abs(float(fades[0]["params"]["duration"]) - 2.0) < 0.01, str(fades))

    proj = build_project(files)
    apply_instruction(proj, "remove the music")
    check("AI removes the music", proj.music == [])

    proj = build_project(files)
    steps, notes = apply_instruction(proj, "make it 1:30")
    check("AI reads mm:ss time", any("90" in s for s in steps + notes), str(steps + notes))

    proj = build_project(files)
    steps, notes = apply_instruction(proj, "add some magic sparkle please")
    check("unknown sentence suggests examples", not steps and notes and "Try:" in notes[0], str(notes))


def test_preview(files: dict) -> None:
    proj = build_project(files)
    first = preview_mod.fingerprint(proj)
    check("preview fingerprint is stable", first == preview_mod.fingerprint(Project.from_dict(proj.to_dict())))
    proj.clips[0]["audio_volume"] = 0.5
    check("preview fingerprint changes after an edit", first != preview_mod.fingerprint(proj))

    original = build_project(files)
    trimmed = preview_mod.trim_project(original, 3.0)
    shorter = project_duration(original.clips) - project_duration(trimmed.clips)
    check("preview from playhead starts at the playhead", 2.0 < shorter < 4.0, f"shorter by {shorter:.2f} s")
    check("preview trim moves the music start", trimmed.music[0]["start"] == 0.0, str(trimmed.music[0]))

    small = Project()
    small.width, small.height, small.fps = 540, 960, 24
    clip = make_clip(files["v1"], duration=2.0, kind="video")
    clip["out"] = 2.0
    small.clips = [clip]
    width, height, fps, crf, preset = ffmpeg_utils.draft_settings(small)
    final = preview_mod.preview_path("edit")
    part = preview_mod.part_path(final)
    ffmpeg_utils.export_video(small, part, width, height, fps, crf, preset)
    check("draft renders to a part file", os.path.isfile(part))
    preview_mod.finalize(part, final)
    check("draft is finalized for the player", os.path.isfile(final) and not os.path.isfile(part))
    check("fresh draft is detected", preview_mod.is_fresh(small, preview_mod.fingerprint(small), 0.0, "edit"))
    played = play_and_measure(final)
    check("Qt player plays the draft", played.get("position", 0) > 500, str(played))


def test_captions(files: dict) -> None:
    available, message = captions_mod.availability()
    check("captions availability gives a clear message", available or "SETUP_CAPTIONS" in message, message[:120])

    lines = captions_mod.split_words("Sunrise Spa and Massage is open today for you", 20)
    check("caption lines stay short", all(len(line) <= 20 for line in lines), str(lines))
    check("caption lines keep all words",
          " ".join(lines).split() == "Sunrise Spa and Massage is open today for you".split(), str(lines))

    segments = [{"start": 0.0, "end": 3.0,
                 "text": "hello this is a long sentence about the spa and its relaxing massage rooms"}]
    texts = captions_mod.segments_to_texts(segments)
    check("speech becomes caption overlays", bool(texts) and all(t["position"] == "Bottom" for t in texts),
          str(texts))
    check("caption timing stays inside the speech",
          all(t["start"] >= 0 and t["start"] + t["duration"] <= 3.6 for t in texts), str(texts))

    wav = os.path.join(WORK, "speech.wav")
    duration = captions_mod.extract_audio(files["v1"], wav)
    _ffmpeg, ffprobe = paths.find_tools()
    probe = run([ffprobe, "-v", "error", "-print_format", "json", "-show_streams", wav])
    data = json.loads(probe.stdout or "{}")
    audio = next((s for s in data.get("streams", []) if s["codec_type"] == "audio"), {})
    check("caption audio extract works", os.path.isfile(wav) and duration > 2.0, f"{duration:.1f} s")
    check("caption audio is 16 kHz mono", audio.get("sample_rate") == "16000" and audio.get("channels") == 1,
          str({k: audio.get(k) for k in ("sample_rate", "channels")}))
    try:
        samples = captions_mod.read_wav_mono16(wav)
        check("caption audio loads for the speech model", len(samples) > 16000 and float(abs(samples).max()) <= 1.0,
              str(getattr(samples, "shape", None)))
    except ImportError as exc:
        print("NOTE: numpy is not installed, speech-model audio check skipped:", exc)


def test_build_files() -> None:
    def read(name: str) -> str:
        path = os.path.join(ROOT, name)
        if not os.path.isfile(path):
            return ""
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()

    spec = read("SpaPromoEditor.spec")
    check("build spec exists", bool(spec))
    check("spec imports Qt multimedia", "QtMultimediaWidgets" in spec and "hiddenimports" in spec)
    check("spec bundles ffmpeg", "ffmpeg.exe" in spec and "ffprobe.exe" in spec)
    check("spec bundles the fonts", '"assets"' in spec and "licenses" in spec)

    setup = read("SETUP_WINDOWS.bat")
    check("setup checks the Python version", "3,10" in setup or "3.10" in setup)
    check("setup installs from requirements", "requirements.txt" in setup)
    check("setup verifies ffmpeg runs", 'ffmpeg.exe" -version' in setup)
    check("setup verifies the video player", "QtMultimedia" in setup)
    check("setup has clear error paths", "pause" in setup and "Download" in setup)

    build = read("build_windows.bat")
    check("build script checks the multimedia plugin", "plugins\\multimedia" in build)
    check("build script checks ffmpeg and fonts", "ffmpeg\\ffmpeg.exe" in build and "NotoSansDevanagari" in build)
    check("build script runs the self-test", "--selftest" in build and "SELFTEST" in build)
    check("build script finds or installs Inno Setup", "ISCC.exe" in build and "winget" in build)
    check("build script builds the installer", "SpaPromoEditor-Setup.exe" in build and "installer\\SpaPromoEditor.iss" in build)
    import re as _re
    version_match = _re.search(r'APP_VERSION = "([^"]+)"', read("video_editor/__init__.py"))
    version = version_match.group(1) if version_match else ""
    check("installer version matches the app version", bool(version) and f'AppVersion "{version}"' in read("installer/SpaPromoEditor.iss"),
          version)
    here = read("START_HERE.txt")
    check("start here file covers the setup steps", all(part in here for part in
          ("Python 3.12", "Add python.exe to PATH", "SETUP_WINDOWS.bat", "SETUP_CAPTIONS.bat", "START_EDITOR.bat", "Export MP4")))
    check("caption setup script exists", os.path.isfile(os.path.join(ROOT, "SETUP_CAPTIONS.bat")))
    check("licence notes exist", os.path.isfile(os.path.join(ROOT, "licenses", "README.txt")))
    check("research notes exist", os.path.getsize(os.path.join(ROOT, "RESEARCH_video_editor.md")) > 5000)
    check("roadmap notes exist", os.path.getsize(os.path.join(ROOT, "FEATURES_ROADMAP.md")) > 3000)
    check("code review notes exist", os.path.getsize(os.path.join(ROOT, "CODE_REVIEW.md")) > 800)
    guide = read("CUSTOM_AI_SETUP.md")
    check("custom AI setup guide exists", len(guide) > 2000 and "Test connection" in guide
          and "Ollama" in guide and "OpenRouter" in guide and "Groq" in guide)
    check("build and spec include the setup guide", "CUSTOM_AI_SETUP.md" in build and "CUSTOM_AI_SETUP.md" in spec)
    check("start here mentions the setup guide", "CUSTOM_AI_SETUP.md" in here)


def test_timeline_helpers(files: dict) -> None:
    proj = build_project(files)
    boxes = timeline_mod.layout(proj.clips, 600)
    check("timeline gives one box per clip", len(boxes) == len(proj.clips), str(boxes))
    check("timeline boxes fill the bar", boxes[0][0] == 0.0 and abs(boxes[-1][1] - 600.0) < 0.6
          and all(b[1] > b[0] for b in boxes), str(boxes))
    starts = timeline_mod.clip_starts(proj.clips)
    check("timeline clip starts follow the transitions", starts[0] == 0.0 and
          all(starts[i + 1] >= starts[i] for i in range(len(starts) - 1)), str(starts))
    total = project_duration(proj.clips)
    x_end = timeline_mod.time_to_x(proj.clips, total, 600)
    back = timeline_mod.x_to_time(proj.clips, x_end, 600)
    check("timeline playhead position round trips", abs(back - total) < 0.6, f"{back:.2f} vs {total:.2f}")

    video = make_clip(files["v1"], duration=3.0, kind="video")
    anchor = {"in": 0.0, "out": 3.0, "speed": 1.0}
    values = timeline_mod.trim_values(video, "in", 1.0, 3.0, anchor)
    check("drag trim left moves In", abs(values["in"] - 1.0) < 0.01, str(values))
    values = timeline_mod.trim_values(video, "in", -5.0, 3.0, anchor)
    check("drag trim left stops at the start", values["in"] == 0.0, str(values))
    values = timeline_mod.trim_values(video, "out", 5.0, 3.0, anchor)
    check("drag trim right stops at the file end", abs(values["out"] - 3.0) < 0.01, str(values))
    values = timeline_mod.trim_values(video, "out", -10.0, 3.0, anchor)
    check("drag trim right keeps a small clip", values["out"] >= 0.2, str(values))
    values = timeline_mod.trim_values(video, "out", 1.0, 10.0, anchor)
    check("drag trim right follows the mouse", abs(values["out"] - 4.0) < 0.01, str(values))
    slow = {"in": 0.0, "out": 3.0, "speed": 0.5}
    values = timeline_mod.trim_values(video, "out", 1.0, 10.0, slow)
    check("drag trim on a slow clip follows the speed", abs(values["out"] - 3.5) < 0.01, str(values))
    image = make_clip(files["v1"], kind="image")
    values = timeline_mod.trim_values(image, "out", 1.5, None, {"duration": 3.0})
    check("drag trim changes the photo length", abs(values["duration"] - 4.5) < 0.01, str(values))
    values = timeline_mod.trim_values(image, "out", -10.0, None, {"duration": 3.0})
    check("drag trim keeps a photo at 0.5 s or more", values["duration"] == 0.5, str(values))


def test_effects_new() -> None:
    from video_editor import effects as fx

    ctx = {"width": 1080, "height": 1920, "duration": 3.0, "speed": 1.0}
    for eid in ("grade_rose", "grade_golden", "grade_ocean", "grade_matte", "grade_punch", "mirror"):
        check(f"effect {eid} exists", eid in EFFECT_BY_ID)
        filters = fx.effect_filters(fx.new_effect(eid), ctx)
        check(f"effect {eid} gives an ffmpeg filter", bool(filters), str(filters))
    check("mirror flips the picture", fx.effect_filters(fx.new_effect("mirror"), ctx) == ["hflip"])
    check("every transition choice is mapped", all(value == "none" or value in fx.XFADE_TYPES
          for _label, value in fx.TRANSITION_CHOICES), str(fx.TRANSITION_CHOICES))
    counts: dict[str, int] = {}
    for effect in EFFECTS:
        counts[effect["category"]] = counts.get(effect["category"], 0) + 1
    check("effect library has more presets", len(EFFECTS) >= 29 and counts.get("Look presets", 0) >= 13, str(counts))
    check("text styles exist", len(fx.TEXT_STYLES) >= 5 and any(s.get("size") for s in fx.TEXT_STYLES)
          and any(not s["box"] for s in fx.TEXT_STYLES))


def test_text_style_render(files: dict) -> None:
    from video_editor.textrender import render_caption

    out = os.path.join(WORK, "gold_caption.png")
    ok = render_caption({"text": "Book now", "position": "Bottom", "size": 8.5,
                         "color": "#ffd24a", "box": False}, 540, 960, out)
    check("gold outline caption renders", bool(ok) and os.path.getsize(out) > 1000, str(ok))


def test_templates(files: dict) -> None:
    proj = build_project(files)
    proj.music = [make_music(files["music"], 3.0)]
    steps = templates_mod.apply_template(proj, "spa_reel_30")
    check("template lists its steps", len(steps) >= 5, str(steps))
    check("template sets the vertical shape", (proj.width, proj.height, proj.fps) == (1080, 1920, 30))
    photos = [c for c in proj.clips if c["kind"] == "image"]
    check("template sets the photo time", photos and all(abs(float(c["duration"]) - 3.0) < 0.01 for c in photos),
          str([c.get("duration") for c in photos]))
    videos = [c for c in proj.clips if c["kind"] == "video"]
    check("template cuts long videos", videos and all(float(c["out"]) - float(c["in"]) <= 4.01 for c in videos),
          str([(c["in"], c["out"]) for c in videos]))
    check("template sets the transitions", all(c["transition"]["type"] == "crossfade" for c in proj.clips[:-1]),
          str([c["transition"] for c in proj.clips]))
    check("template adds the look to every clip",
          all(any(e["id"] == "grade_warm" for e in c.get("effects", [])) for c in proj.clips))
    first_ids = [e["id"] for e in proj.clips[0].get("effects", [])]
    last_ids = [e["id"] for e in proj.clips[-1].get("effects", [])]
    check("template adds the fades", "fade_in" in first_ids and "fade_out" in last_ids, f"{first_ids} / {last_ids}")
    track = proj.music[0]
    check("template sets the music levels", abs(float(track["volume"]) - 0.35) < 0.01 and
          track["fade_in"] == 1.5 and track["fade_out"] == 2.5 and track["loop"] is True, str(track))
    total = project_duration(proj.clips)
    check("template fits the target length", 2.0 < total <= 30.05, f"{total:.2f} s")

    single = build_project(files)
    single.clips = single.clips[:1]
    templates_mod._cut_to_target(single, 0.5)
    check("template cut never removes the last clip", len(single.clips) == 1, str(len(single.clips)))

    short = build_project(files)
    templates_mod.apply_template(short, "quick_15")
    total2 = project_duration(short.clips)
    check("quick template fits 15 s", 2.0 < total2 <= 15.05 and (short.width, short.height) == (1080, 1920), f"{total2:.2f}")

    square = build_project(files)
    templates_mod.apply_template(square, "offer_square_20")
    check("square template sets 1:1", (square.width, square.height) == (1080, 1080))
    check("all templates are complete", len(templates_mod.TEMPLATES) >= 4 and
          all(t["grade"] in EFFECT_BY_ID and t["transition"][0] in templates_mod.TRANSITION_LABELS for t in templates_mod.TEMPLATES))


def test_ai_tools(files: dict) -> None:
    proj = build_project(files)
    steps, _notes = apply_instruction(proj, "trim all videos to 2 seconds")
    videos = [c for c in proj.clips if c["kind"] == "video"]
    check("AI trims every video clip", steps and videos and
          all(float(c["out"]) - float(c["in"]) <= 2.01 for c in videos), str([(c["in"], c["out"]) for c in videos]))
    check("AI video trim is not a total length", project_duration(proj.clips) > 2.5, f"{project_duration(proj.clips):.2f}")

    proj = build_project(files)
    apply_instruction(proj, "mirror the clip and add a golden hour look")
    check("AI adds the mirror flip", any(e["id"] == "mirror" for c in proj.clips for e in c.get("effects", [])))
    check("AI adds the golden hour look", any(e["id"] == "grade_golden" for c in proj.clips for e in c.get("effects", [])))

    proj = build_project(files)
    apply_instruction(proj, "rose look")
    check("AI adds the rose look", any(e["id"] == "grade_rose" for c in proj.clips for e in c.get("effects", [])))

    proj = build_project(files)
    apply_instruction(proj, "slide left between clips")
    check("AI sets slide left transitions", all(c["transition"]["type"] == "slideleft" for c in proj.clips[:-1]),
          str([c["transition"] for c in proj.clips]))

    proj = build_project(files)
    apply_instruction(proj, "add text 'Book now' in gold at the end")
    texts = [t for c in proj.clips for t in c.get("texts", [])]
    check("AI makes gold words", texts and texts[0]["color"] == "#ffd24a" and texts[0]["box"] is True, str(texts))

    proj = build_project(files)
    apply_instruction(proj, "add text 'Relax' as outline text")
    texts = [t for c in proj.clips for t in c.get("texts", [])]
    check("AI makes outline words", texts and texts[0]["color"] == "#ffffff" and texts[0]["box"] is False, str(texts))

    proj = build_project(files)
    apply_instruction(proj, "add a warm look")
    apply_instruction(proj, "remove all effects")
    check("AI removes every effect", all(not c.get("effects") and c.get("motion") == "none" for c in proj.clips),
          str([c.get("effects") for c in proj.clips]))

    proj = build_project(files)
    apply_instruction(proj, "add text 'Hello' at the end")
    apply_instruction(proj, "remove all text")
    check("AI removes every text", all(not c.get("texts") for c in proj.clips))

    proj = build_project(files)
    steps, _notes = apply_instruction(proj, "use the spa reel template")
    check("AI applies the spa reel template", bool(steps) and (proj.width, proj.height) == (1080, 1920)
          and any("template" in s.lower() for s in steps), str(steps))

    proj = build_project(files)
    steps, _notes = apply_instruction(proj, "reverse the order")
    check("AI reverse is not taken as a mirror", len(steps) == 1 and "Reversed" in steps[0], str(steps))


def test_outro_frame(files: dict) -> None:
    proj = build_project(files)
    proj.outro = files["v2"]
    frame_png = os.path.join(WORK, "frame.png")
    ffmpeg, _ffprobe = paths.find_tools()
    run([ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i",
         "color=c=black@0.0:s=1280x720,format=rgba,drawbox=x=0:y=0:w=1280:h=80:color=gold@1:t=fill",
         "-frames:v", "1", frame_png])
    proj.frame = frame_png
    round_trip = Project.from_dict(proj.to_dict())
    check("outro and frame survive save and load", round_trip.outro == files["v2"] and round_trip.frame == frame_png)

    outro_len = float(ffmpeg_utils.probe(files["v2"])["duration"])
    expected = 8.9 + outro_len - 0.6  # last clip gets a 0.6 s crossfade into the outro
    out_path = os.path.join(WORK, "with_outro_frame.mp4")
    cmd, total, _text_dir = ffmpeg_utils.build_export(proj, out_path, 1280, 720, 30, 26, "veryfast")
    check("outro adds its length to the edit", abs(total - expected) < 0.2, f"{total:.2f} s, expected {expected:.2f}")
    check("frame overlay picture is in the render", frame_png in cmd)
    duration = ffmpeg_utils.export_video(proj, out_path, 1280, 720, 30, 26, "veryfast")
    check("export with outro and frame works", os.path.isfile(out_path) and abs(duration - expected) < 0.2,
          f"{duration:.2f} s, expected {expected:.2f}")
    data = json.loads(run([_ffprobe, "-v", "error", "-print_format", "json", "-show_format", out_path]).stdout or "{}")
    check("outro file length matches the render", abs(float(data.get("format", {}).get("duration", 0.0)) - expected) < 0.4,
          str(data.get("format", {}).get("duration")))
    decode = run([ffmpeg, "-v", "error", "-i", out_path, "-f", "null", "-"])
    check("outro and frame MP4 decodes cleanly", decode.returncode == 0 and not decode.stderr.strip(), decode.stderr[-200:])

    proj.outro = os.path.join(WORK, "missing-outro.mp4")
    proj.frame = os.path.join(WORK, "missing-frame.png")
    missing = proj.missing_files()
    check("missing outro and frame are reported", any("missing-outro" in m for m in missing) and any("missing-frame" in m for m in missing), str(missing))


def test_music_library() -> None:
    from video_editor import music_library as ml

    folder = os.path.join(WORK, "my_music")
    os.makedirs(folder, exist_ok=True)
    for name in ("Punjabi_bhangra_party.mp3", "calm_spa_relax.mp3", "random_song.m4a", "notes.txt"):
        with open(os.path.join(folder, name), "wb") as handle:
            handle.write(b"x")
    any_tracks = ml.scan_folder(folder, "any")
    check("music search finds audio files only", sorted(t["name"] for t in any_tracks) ==
          ["Punjabi_bhangra_party.mp3", "calm_spa_relax.mp3", "random_song.m4a"], str([t["name"] for t in any_tracks]))
    party = ml.scan_folder(folder, "party")
    check("music search puts party tracks first", bool(party) and party[0]["name"] == "Punjabi_bhangra_party.mp3",
          str([t["name"] for t in party]))
    relax = ml.scan_folder(folder, "relax")
    check("music search picks relaxing tracks", [t["name"] for t in relax] == ["calm_spa_relax.mp3"],
          str([t["name"] for t in relax]))
    check("music search limit works", len(ml.scan_folder(folder, "any", limit=1)) == 1)
    check("music search handles a missing folder", ml.scan_folder("/no/such/folder", "party") == [])
    check("music moods are listed", len(ml.MOODS) >= 5 and "party" in ml.mood_tags("Bhangra Party Mix")
          and "relax" in ml.mood_tags("Calm Spa Music"), str(ml.mood_tags("Bhangra Party Mix")))


def test_custom_ai(files: dict) -> None:
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from video_editor import custom_ai

    os.environ["SPA_DATA_DIR"] = os.path.join(WORK, "appdata")
    seen = {"path": "", "auth": "", "body": None}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            seen["path"] = self.path
            seen["auth"] = self.headers.get("Authorization", "")
            seen["body"] = json.loads(self.rfile.read(length).decode("utf-8"))
            answer = "make it 10 seconds, add a fade"
            if seen["body"]["messages"][-1]["content"] == "Say OK":
                answer = "OK"
            payload = json.dumps({"choices": [{"message": {"content": answer}}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *_args):
            pass

    class NoKeyHandler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            self.send_response(401)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    bad_server = HTTPServer(("127.0.0.1", 0), NoKeyHandler)
    threading.Thread(target=bad_server.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{server.server_address[1]}/v1"
        config = {"base_url": base, "api_key": "test-key", "model": "test-model"}
        check("custom AI is on only with address and model", custom_ai.is_configured(config)
              and not custom_ai.is_configured({"base_url": "", "api_key": "", "model": ""}))
        rewritten = custom_ai.rewrite_instruction("can you make this quicker please", config)
        check("custom AI rewrites a sentence", rewritten == "make it 10 seconds, add a fade", rewritten)
        check("custom AI calls the chat endpoint", seen["path"] == "/v1/chat/completions" and seen["auth"] == "Bearer test-key",
              f"{seen['path']} {seen['auth']}")
        check("custom AI sends the model name", seen["body"]["model"] == "test-model")
        check("custom AI test connection works", "ready" in custom_ai.test_connection(config).lower())
        check("custom AI cleans a pasted address",
              custom_ai.normalize_base_url("api.openai.com/v1/") == "https://api.openai.com/v1"
              and custom_ai.normalize_base_url("http://localhost:11434/v1/chat/completions")
              == "http://localhost:11434/v1"
              and custom_ai.normalize_base_url("localhost:11434/v1") == "http://localhost:11434/v1",
              custom_ai.normalize_base_url("api.openai.com/v1/"))
        check("custom AI offers setup presets", len(custom_ai.PROVIDERS) >= 4 and all(
            p["base_url"] and "note" in p for p in custom_ai.PROVIDERS)
            and custom_ai.provider_by_id("ollama").get("key_needed") is False)
        try:
            custom_ai.test_connection({"base_url": f"http://127.0.0.1:{bad_server.server_address[1]}/v1",
                                       "api_key": "wrong", "model": "test-model"}, timeout=5)
            check("custom AI explains a bad key", False, "no error was raised")
        except custom_ai.CustomAiError as exc:
            check("custom AI explains a bad key", "key was not accepted" in str(exc), str(exc))

        proj = build_project(files)
        steps, _notes = apply_instruction(proj, rewritten)
        check("custom AI answer goes through the local rules", bool(steps) and project_duration(proj.clips) <= 10.05,
              f"{project_duration(proj.clips):.2f} s")

        custom_ai.save_config(base, "secret-key", "test-model")
        loaded = custom_ai.load_config()
        check("custom AI settings stay local", loaded["base_url"] == base and loaded["model"] == "test-model"
              and loaded["api_key"] == "secret-key")
        custom_ai.save_config("", "", "")
        check("custom AI can be turned off", not custom_ai.is_configured())
        try:
            custom_ai.rewrite_instruction("make it shorter",
                                          {"base_url": "http://127.0.0.1:9/v1", "api_key": "", "model": "x"}, timeout=2)
            check("custom AI reports connection problems", False, "no error was raised")
        except custom_ai.CustomAiError as exc:
            check("custom AI reports connection problems", "Cannot reach" in str(exc), str(exc))
    finally:
        server.shutdown()
        server.server_close()
        bad_server.shutdown()
        bad_server.server_close()


def test_vertical_export(files: dict) -> None:
    proj = build_project(files)
    proj.width, proj.height = 1080, 1920
    out = os.path.join(WORK, "vertical.mp4")
    ffmpeg_utils.export_video(proj, out, 1080, 1920, 30, 30, "ultrafast")
    _ffmpeg, ffprobe = paths.find_tools()
    probe = run([ffprobe, "-v", "error", "-print_format", "json", "-show_streams", out])
    data = json.loads(probe.stdout or "{}")
    v = next((s for s in data.get("streams", []) if s["codec_type"] == "video"), {})
    check("vertical export is 1080x1920", (v.get("width"), v.get("height")) == (1080, 1920),
          f"{v.get('width')}x{v.get('height')}")


def main() -> int:
    print("Work folder:", WORK)
    ensure_qt()
    files = make_media(os.path.join(WORK, "media"))
    proj = build_project(files)
    test_duration(proj)
    test_save_load(proj)
    test_export(proj, os.path.join(WORK, "export.mp4"))
    test_ai(files)
    test_ai_plan(files)
    test_ai_more(files)
    test_ai_tools(files)
    test_caption_overlay(files)
    test_text_style_render(files)
    test_effects_new()
    test_timeline_helpers(files)
    test_templates(files)
    test_outro_frame(files)
    test_music_library()
    test_custom_ai(files)
    test_preview(files)
    test_captions(files)
    test_build_files()
    test_vertical_export(files)
    print()
    if FAILED:
        print("FAILED:", ", ".join(FAILED))
        print("Test files are kept here:", WORK)
        return 1
    print("All checks passed. Output files are in:", WORK)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
