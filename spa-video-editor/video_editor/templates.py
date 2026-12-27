"""One-click promo templates.

A template sets the shape, the photo and video timing, the transition, the look,
the fades and the music levels. It works on the clips that are already on the
timeline. It never downloads music or photos.
"""

from __future__ import annotations

from .effects import EFFECT_BY_ID, MOTION_BY_EFFECT, TRANSITION_CHOICES, add_effect
from .model import clip_duration, project_duration

MOTION_IDS = tuple(MOTION_BY_EFFECT)

TEMPLATES: list[dict] = [
    {
        "id": "spa_reel_30",
        "name": "Spa reel - 30 seconds (vertical)",
        "help": "Best for Reels, Shorts and TikTok. Photos show for 3 s with a slow zoom. "
                "Videos are cut to 4 s. Warm look, 0.6 s crossfades, fades at the start and end. "
                "Music: 35% volume, 1.5 s fade in, 2.5 s fade out, loop on.",
        "width": 1080, "height": 1920, "fps": 30, "target": 30.0,
        "photo_seconds": 3.0, "video_seconds": 4.0,
        "transition": ("crossfade", 0.6),
        "motion": ["zoom_in", "zoom_out", "pan_right", "pan_left"],
        "grade": "grade_warm", "fade": 1.0,
        "music_volume": 0.35, "music_fade_in": 1.5, "music_fade_out": 2.5,
    },
    {
        "id": "quick_15",
        "name": "Quick 15-second promo (vertical)",
        "help": "Fast cuts for a short offer or a story. Photos show for 2.5 s. Videos are cut to 3 s. "
                "Vivid look, 0.4 s crossfades and short fades. Music: 40% volume, 1 s fade in, 1.5 s fade out.",
        "width": 1080, "height": 1920, "fps": 30, "target": 15.0,
        "photo_seconds": 2.5, "video_seconds": 3.0,
        "transition": ("crossfade", 0.4),
        "motion": ["zoom_in", "pan_right"],
        "grade": "grade_vivid", "fade": 0.6,
        "music_volume": 0.40, "music_fade_in": 1.0, "music_fade_out": 1.5,
    },
    {
        "id": "calm_40",
        "name": "Calm spa story - 40 seconds (vertical)",
        "help": "A slower, peaceful video. Photos show for 4.5 s. Videos are cut to 5 s. "
                "Rose glow look, 0.8 s fade to black between clips, soft fades. "
                "Music: 30% volume, 2 s fade in, 3 s fade out.",
        "width": 1080, "height": 1920, "fps": 30, "target": 40.0,
        "photo_seconds": 4.5, "video_seconds": 5.0,
        "transition": ("fadeblack", 0.8),
        "motion": ["zoom_in", "zoom_out", "pan_left"],
        "grade": "grade_rose", "fade": 1.5,
        "music_volume": 0.30, "music_fade_in": 2.0, "music_fade_out": 3.0,
    },
    {
        "id": "offer_square_20",
        "name": "Square offer post - 20 seconds (1:1)",
        "help": "For an Instagram or Facebook feed post. Photos show for 2.8 s. Videos are cut to 3.5 s. "
                "Golden hour look, 0.5 s crossfades. Music: 35% volume, 1 s fade in, 2 s fade out.",
        "width": 1080, "height": 1080, "fps": 30, "target": 20.0,
        "photo_seconds": 2.8, "video_seconds": 3.5,
        "transition": ("crossfade", 0.5),
        "motion": ["zoom_in", "pan_left"],
        "grade": "grade_golden", "fade": 0.8,
        "music_volume": 0.35, "music_fade_in": 1.0, "music_fade_out": 2.0,
    },
]

TEMPLATE_BY_ID = {t["id"]: t for t in TEMPLATES}
TRANSITION_LABELS = {value: label for label, value in TRANSITION_CHOICES}


def _cut_to_target(project, target: float) -> tuple[int, int]:
    """Cut from the end until the edit fits the target length. Returns (removed, trimmed)."""
    removed = trimmed = 0
    guard = 0
    clips = project.clips
    # Never remove the last clip: an image or video clip can always be trimmed.
    while len(clips) > 1 and project_duration(clips) > target + 0.05 and guard < 400:
        guard += 1
        last = clips[-1]
        excess = project_duration(clips) - target
        length = clip_duration(last)
        if length - excess > 0.3:
            if last["kind"] == "image":
                last["duration"] = max(0.3, float(last.get("duration", 4.0)) - excess)
            else:
                speed = max(0.1, float(last.get("speed", 1.0)))
                last["out"] = max(float(last.get("in", 0.0)) + 0.1, float(last["out"]) - excess * speed)
            trimmed += 1
        else:
            clips.pop()
            removed += 1
    return removed, trimmed


def apply_template(project, template_id: str) -> list[str]:
    """Change the project to match a template. Returns plain sentences for the user."""
    template = TEMPLATE_BY_ID.get(template_id)
    if not template:
        raise ValueError(f"Unknown template: {template_id}")
    if not project.clips:
        raise ValueError("The timeline is empty. Add your videos or photos first.")

    project.width, project.height, project.fps = template["width"], template["height"], template["fps"]
    motions = template.get("motion", [])
    for index, clip in enumerate(project.clips):
        clip["effects"] = [e for e in clip.get("effects", []) if e.get("id") not in MOTION_IDS]
        if clip["kind"] == "image":
            clip["duration"] = template["photo_seconds"]
            motion = motions[index % len(motions)] if motions else "none"
            clip["motion"] = motion
            if motion != "none":
                clip["effects"].append({"id": motion, "params": {"amount": 1.15}})
        else:
            limit = template["video_seconds"] * max(0.1, float(clip.get("speed", 1.0)))
            start = float(clip.get("in", 0.0))
            if float(clip.get("out", start + 1.0)) - start > limit:
                clip["out"] = round(start + limit, 3)
        clip["transition"] = {"type": template["transition"][0], "duration": template["transition"][1]}
        for old in ("fade_in", "fade_out"):
            clip["effects"] = [e for e in clip.get("effects", []) if e.get("id") != old]
    for clip in project.clips:
        add_effect(clip, template["grade"])

    add_effect(project.clips[0], "fade_in", duration=template["fade"])
    add_effect(project.clips[-1], "fade_out", duration=template["fade"])
    removed, trimmed = _cut_to_target(project, template["target"])
    # The last clip may be new after the cut, so add the fade out again.
    add_effect(project.clips[-1], "fade_out", duration=template["fade"])

    for track in project.music:
        track["volume"] = template["music_volume"]
        track["fade_in"] = template["music_fade_in"]
        track["fade_out"] = template["music_fade_out"]
        track["loop"] = True

    total = project_duration(project.clips)
    grade_name = EFFECT_BY_ID.get(template["grade"], {}).get("name", template["grade"])
    trans_label = TRANSITION_LABELS.get(template["transition"][0], template["transition"][0]).lower()
    transition = template["transition"]
    steps = [
        f"Set the shape to {template['width']} x {template['height']} at {template['fps']} fps.",
        f"Set each photo to {template['photo_seconds']:g} s and cut each video to {template['video_seconds']:g} s.",
        f"Put a {transition[1]:g} s {trans_label} between clips.",
        f"Applied the {grade_name} look to all clips.",
        f"Added a {template['fade']:g} s fade in on the first clip and a fade out on the last clip.",
    ]
    if project.music:
        steps.append(f"Music: volume {template['music_volume'] * 100:.0f}%, fade in {template['music_fade_in']:g} s, "
                     f"fade out {template['music_fade_out']:g} s, loop on.")
    else:
        steps.append("No song is added yet. Add one in the Music tab and apply the template again to set its volume and fades.")
    if removed or trimmed:
        steps.append(f"Cut the end so the edit is {total:.1f} s, near the {template['target']:g} s target.")
    else:
        steps.append(f"The edit is {total:.1f} s long.")
    return steps
