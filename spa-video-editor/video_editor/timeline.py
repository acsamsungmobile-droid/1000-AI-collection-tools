"""Helpers for the timeline strip: box positions and trim drag math.

The strip widget in main_window.py draws the clip boxes. These functions do
the numbers, so the trim rules can be tested without a screen.
"""

from __future__ import annotations

from .model import clip_duration, project_duration, resolved_transitions

GAP = 2
MIN_PX = 26


def clip_starts(clips: list[dict]) -> list[float]:
    """Timeline time where each clip starts (transitions overlap the clips)."""
    transitions = resolved_transitions(clips)
    starts: list[float] = []
    clock = 0.0
    for i, clip in enumerate(clips):
        if i > 0 and transitions[i - 1]:
            clock -= transitions[i - 1]["duration"]
        starts.append(max(0.0, clock))
        clock += clip_duration(clip)
    return starts


def layout(clips: list[dict], width: int, gap: int = GAP, min_px: int = MIN_PX) -> list[tuple[float, float]]:
    """Return one (x0, x1) box for each clip, in order, filling the width."""
    if not clips:
        return []
    width = max(1.0, float(width))
    count = len(clips)
    usable = max(1.0, width - gap * (count - 1))
    durations = [max(0.05, clip_duration(c)) for c in clips]
    total = sum(durations)
    widths = [usable * d / total for d in durations]
    if usable >= min_px * count:
        widths = [max(float(min_px), w) for w in widths]
    share = usable / sum(widths) if sum(widths) > 0 else 0.0
    widths = [w * share for w in widths]
    boxes: list[tuple[float, float]] = []
    x = 0.0
    for w in widths:
        boxes.append((x, x + w))
        x += w + gap
    return boxes


def x_to_time(clips: list[dict], x: float, width: int, gap: int = GAP, min_px: int = MIN_PX) -> float:
    """Timeline time under a mouse x position on the strip."""
    if not clips:
        return 0.0
    boxes = layout(clips, width, gap, min_px)
    starts = clip_starts(clips)
    for i, (clip, (x0, x1)) in enumerate(zip(clips, boxes)):
        if x <= x1 + gap / 2.0 or i == len(clips) - 1:
            frac = 0.0 if x1 <= x0 else max(0.0, min(1.0, (x - x0) / (x1 - x0)))
            return max(0.0, min(project_duration(clips), starts[i] + frac * clip_duration(clip)))
    return project_duration(clips)


def time_to_x(clips: list[dict], seconds: float, width: int, gap: int = GAP, min_px: int = MIN_PX) -> float:
    """Mouse x position for a timeline time (the playhead line)."""
    if not clips:
        return 0.0
    boxes = layout(clips, width, gap, min_px)
    starts = clip_starts(clips)
    for i, clip in enumerate(clips):
        start = starts[i]
        end = start + clip_duration(clip)
        if start <= seconds <= end or i == len(clips) - 1:
            frac = 0.0 if end <= start else max(0.0, min(1.0, (seconds - start) / (end - start)))
            x0, x1 = boxes[i]
            return x0 + frac * (x1 - x0)
    return float(width)


def trim_values(clip: dict, side: str, delta: float, source_len: float | None = None,
                anchor: dict | None = None) -> dict:
    """New timing values after dragging one clip edge by `delta` seconds.

    anchor holds the values from the start of the drag, so the result does not
    build up rounding errors while the mouse moves.
    """
    is_image = clip.get("kind") == "image"
    if is_image:
        base = float((anchor or {}).get("duration", clip.get("duration", 4.0)))
        return {"duration": round(max(0.5, min(120.0, base + float(delta))), 2)}

    speed = max(0.1, float((anchor or {}).get("speed", clip.get("speed", 1.0))))
    in0 = float((anchor or {}).get("in", clip.get("in", 0.0)))
    out0 = float((anchor or {}).get("out", clip.get("out", in0 + 1.0)))
    if side == "in":
        value = max(0.0, min(in0 + float(delta) * speed, out0 - 0.2))
        return {"in": round(value, 3)}
    limit = float(source_len) if source_len and source_len > in0 + 0.2 else out0
    value = max(in0 + 0.2, min(limit, out0 + float(delta) * speed))
    return {"out": round(value, 3)}
