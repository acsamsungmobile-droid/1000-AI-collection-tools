"""Draft preview files.

The editor is render-based: it makes a small draft MP4 with ffmpeg, then the
window plays that file with Qt Multimedia. This module keeps the draft file
names, a fingerprint so an unchanged edit is not rendered twice, and the
"start at the playhead" copy of the project.
"""

from __future__ import annotations

import hashlib
import json
import os

from . import paths
from .model import Project, clip_duration, project_duration, resolved_transitions

PREVIEW_EDIT = "preview-edit.mp4"
PREVIEW_CLIP = "preview-clip.mp4"


def preview_dir() -> str:
    folder = os.path.join(paths.temp_dir(), "preview")
    os.makedirs(folder, exist_ok=True)
    return folder


def preview_path(kind: str = "edit") -> str:
    name = PREVIEW_CLIP if kind == "clip" else PREVIEW_EDIT
    return os.path.join(preview_dir(), name)


def part_path(final_path: str) -> str:
    """ffmpeg writes here first. Qt never opens a half-written file."""
    base, ext = os.path.splitext(final_path)
    return base + ".part" + (ext or ".mp4")


def finalize(part: str, final: str) -> None:
    os.replace(part, final)


def fingerprint(project: Project, start_at: float = 0.0, kind: str = "edit") -> str:
    """A short string that changes whenever the rendered result would change."""
    payload = project.to_dict()
    payload.pop("name", None)  # renaming a project does not change the picture
    payload["_start_at"] = round(max(0.0, start_at), 2)
    payload["_kind"] = kind
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha1(blob).hexdigest()[:16]


def is_fresh(project: Project, current: str | None, start_at: float = 0.0, kind: str = "edit") -> bool:
    if not current:
        return False
    path = preview_path(kind)
    return current == fingerprint(project, start_at, kind) and os.path.isfile(path) and os.path.getsize(path) > 1000


def trim_project(project: Project, start_time: float) -> Project:
    """Copy of the project that starts at `start_time` on the timeline.

    Used by "Preview from playhead". Transitions are cut to hard cuts at the
    new start, and music start times move with the cut.
    """
    copy = Project.from_dict(project.to_dict())
    if start_time <= 0.05 or not copy.clips:
        return copy

    durations = [clip_duration(c) for c in copy.clips]
    transitions = resolved_transitions(copy.clips)
    starts = []
    clock = 0.0
    for index, duration in enumerate(durations):
        starts.append(clock)
        clock += duration
        if index < len(transitions) and transitions[index]:
            clock -= transitions[index]["duration"]

    index = len(copy.clips) - 1
    for i, (start, duration) in enumerate(zip(starts, durations)):
        if start + duration > start_time + 0.01:
            index = i
            break

    offset = max(0.0, start_time - starts[index])
    kept = copy.clips[index:]
    first = kept[0]
    if first.get("kind") == "image":
        first["duration"] = max(0.3, float(first.get("duration", 3.0)) - offset)
    else:
        speed = max(0.1, float(first.get("speed", 1.0)))
        new_in = float(first["in"]) + offset * speed
        first["in"] = min(new_in, float(first["out"]) - 0.2)
    first["transition"] = {"type": "none", "duration": 0.5}
    copy.clips = kept

    for track in copy.music:
        track["start"] = max(0.0, float(track.get("start", 0.0)) - start_time)
    length = project_duration(copy.clips)
    copy.music = [t for t in copy.music if float(t.get("start", 0.0)) < max(0.2, length)]
    return copy
