"""Project data: clips, music tracks, save and open."""

from __future__ import annotations

import json
import os
import uuid

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm", ".wmv", ".mpg", ".mpeg", ".3gp"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif", ".tif", ".tiff", ".heic"}
AUDIO_EXTS = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".flac", ".wma"}

VIDEO_FILTER = "Video and images (" + " ".join("*" + e for e in sorted(VIDEO_EXTS | IMAGE_EXTS)) + ")"
AUDIO_FILTER = "Audio (" + " ".join("*" + e for e in sorted(AUDIO_EXTS)) + ")"
MEDIA_FILTER = "Media files (" + " ".join("*" + e for e in sorted(VIDEO_EXTS | IMAGE_EXTS | AUDIO_EXTS)) + ")"

PROJECT_VERSION = 1
PROJECT_EXT = ".spaedit"

SIZE_PRESETS = [
    ("Vertical 9:16 (Reels, Shorts, TikTok)", 1080, 1920),
    ("Landscape 1080p (YouTube, Facebook)", 1920, 1080),
    ("Landscape 720p (small files)", 1280, 720),
    ("Square 1:1 (Instagram feed)", 1080, 1080),
    ("Vertical 9:16 small (720 x 1280)", 720, 1280),
]

QUALITY_PRESETS = [
    ("High quality (bigger file)", 20, "medium"),
    ("Balanced (good default)", 23, "medium"),
    ("Small file (fast upload)", 28, "veryfast"),
]

TEXT_POSITIONS = ["Top", "Middle", "Bottom"]


def new_id() -> str:
    return uuid.uuid4().hex[:10]


def kind_for(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in AUDIO_EXTS:
        return "audio"
    return "video"


def make_clip(path: str, duration: float = 0.0, kind: str | None = None) -> dict:
    kind = kind or kind_for(path)
    if kind == "image":
        duration = duration or 4.0
        return {
            "id": new_id(),
            "kind": "image",
            "path": path,
            "name": os.path.basename(path),
            "duration": float(duration),
            "speed": 1.0,
            "motion": "zoom_in",
            "effects": [],
            "texts": [],
            "audio_volume": 0.0,
            "transition": {"type": "crossfade", "duration": 0.5},
        }
    length = duration or 5.0
    return {
        "id": new_id(),
        "kind": "video",
        "path": path,
        "name": os.path.basename(path),
        "in": 0.0,
        "out": float(length),
        "speed": 1.0,
        "motion": "none",
        "effects": [],
        "texts": [],
        "audio_volume": 1.0,
        "transition": {"type": "none", "duration": 0.5},
    }


def make_music(path: str, duration: float = 0.0) -> dict:
    return {
        "id": new_id(),
        "path": path,
        "name": os.path.basename(path),
        "start": 0.0,
        "volume": 0.35,
        "fade_in": 1.0,
        "fade_out": 2.0,
        "loop": True,
        "source_duration": float(duration or 0.0),
    }


def clip_duration(clip: dict) -> float:
    """Length this clip takes in the final video."""
    if clip.get("kind") == "image":
        return max(0.2, float(clip.get("duration", 4.0)))
    speed = max(0.1, float(clip.get("speed", 1.0)))
    return max(0.0, (float(clip["out"]) - float(clip["in"])) / speed)


def clip_source_length(clip: dict) -> float:
    """Length of the source file part that this clip uses."""
    if clip.get("kind") == "image":
        return float(clip.get("duration", 4.0))
    return max(0.0, float(clip["out"]) - float(clip["in"]))


def resolved_transitions(clips: list[dict]) -> list[dict | None]:
    """Transition after each clip. None means a hard cut."""
    result: list[dict | None] = []
    for i in range(len(clips) - 1):
        trans = clips[i].get("transition") or {}
        typ = trans.get("type", "none")
        dur = float(trans.get("duration", 0.5))
        if typ in ("none", "cut", "", None) or dur <= 0:
            result.append(None)
            continue
        limit = min(clip_duration(clips[i]) / 2.0, clip_duration(clips[i + 1]) / 2.0)
        if limit <= 0.15:
            result.append(None)
            continue
        result.append({"type": typ, "duration": max(0.1, min(dur, limit))})
    return result


def project_duration(clips: list[dict]) -> float:
    if not clips:
        return 0.0
    total = clip_duration(clips[0])
    transitions = resolved_transitions(clips)
    for i in range(1, len(clips)):
        total += clip_duration(clips[i])
        trans = transitions[i - 1]
        if trans:
            total -= trans["duration"]
    return max(0.0, total)


def find_clip_at(clips: list[dict], time_s: float) -> tuple[int, float] | None:
    """Return (clip index, seconds inside the clip) at a timeline time."""
    transitions = resolved_transitions(clips)
    start = 0.0
    for i, clip in enumerate(clips):
        length = clip_duration(clip)
        if i > 0 and transitions[i - 1]:
            start -= transitions[i - 1]["duration"]
        if start <= time_s < start + length:
            return i, max(0.0, time_s - start)
        start += length
    if clips and time_s >= start:
        return len(clips) - 1, clip_duration(clips[-1])
    return None


def total_duration(project: "Project") -> float:
    return project_duration(project.clips)


class Project:
    """The whole edit: canvas, clips, music and settings."""

    def __init__(self) -> None:
        self.width = 1080
        self.height = 1920
        self.fps = 30
        self.clips: list[dict] = []
        self.music: list[dict] = []
        self.name = "New promo"
        self.path: str | None = None
        self.quality_index = 1
        self.outro: str | None = None   # my own brand video, added at the end
        self.frame: str | None = None   # PNG frame with a clear middle, drawn over the video

    # ----- audio -----
    def music_track(self, track_id: str) -> dict | None:
        for track in self.music:
            if track["id"] == track_id:
                return track
        return None

    # ----- save / open -----
    def to_dict(self) -> dict:
        return {
            "app": "SpaPromoEditor",
            "version": PROJECT_VERSION,
            "name": self.name,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "quality_index": self.quality_index,
            "outro": self.outro,
            "frame": self.frame,
            "clips": self.clips,
            "music": self.music,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        if not isinstance(data, dict):
            raise ValueError("This file is not a Spa Promo Editor project.")
        if data.get("app") not in (None, "SpaPromoEditor"):
            raise ValueError("This file was not made by Spa Promo Editor.")
        proj = cls()
        proj.name = str(data.get("name", "Promo"))
        proj.width = int(data.get("width", 1080))
        proj.height = int(data.get("height", 1920))
        proj.fps = int(data.get("fps", 30))
        proj.quality_index = int(data.get("quality_index", 1))
        proj.outro = str(data["outro"]) if data.get("outro") else None
        proj.frame = str(data["frame"]) if data.get("frame") else None
        proj.clips = []
        for raw in data.get("clips", []):
            clip = dict(raw)
            clip.setdefault("id", new_id())
            clip.setdefault("kind", kind_for(clip.get("path", "")))
            clip.setdefault("name", os.path.basename(clip.get("path", "")))
            clip.setdefault("speed", 1.0)
            clip.setdefault("motion", "none")
            clip.setdefault("effects", [])
            clip.setdefault("texts", [])
            clip.setdefault("audio_volume", 1.0)
            clip.setdefault("transition", {"type": "none", "duration": 0.5})
            if clip["kind"] == "image":
                clip.setdefault("duration", 4.0)
            else:
                clip.setdefault("in", 0.0)
                clip.setdefault("out", float(clip.get("in", 0.0)) + 5.0)
            proj.clips.append(clip)
        proj.music = []
        for raw in data.get("music", []):
            track = dict(raw)
            track.setdefault("id", new_id())
            track.setdefault("start", 0.0)
            track.setdefault("volume", 0.35)
            track.setdefault("fade_in", 1.0)
            track.setdefault("fade_out", 2.0)
            track.setdefault("loop", True)
            track.setdefault("source_duration", 0.0)
            track.setdefault("name", os.path.basename(track.get("path", "")))
            proj.music.append(track)
        return proj

    def save(self, path: str) -> None:
        payload = self.to_dict()
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
        self.path = path
        root, _ext = os.path.splitext(path)
        self.name = os.path.basename(root)

    @classmethod
    def load(cls, path: str) -> "Project":
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        proj = cls.from_dict(data)
        proj.path = path
        proj.name = os.path.splitext(os.path.basename(path))[0]
        return proj

    def missing_files(self) -> list[str]:
        missing = [c["path"] for c in self.clips if not os.path.isfile(c.get("path", ""))]
        missing += [m["path"] for m in self.music if not os.path.isfile(m.get("path", ""))]
        for extra in (self.outro, self.frame):
            if extra and not os.path.isfile(extra):
                missing.append(extra)
        return missing
