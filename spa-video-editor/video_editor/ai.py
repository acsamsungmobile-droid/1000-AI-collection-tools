"""Offline AI edit helper.

Two steps:
1. `parse_instruction` reads a plain English sentence with typed rules and
   returns a Plan. The plan describes each change in future tense and changes
   nothing.
2. `plan.apply(project)` runs the plan and returns what actually happened.

No internet, no model file, no hidden service. Hindi song names and English
words both work, because the rules match English command words only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from .effects import add_effect
from .model import clip_duration, project_duration

EXAMPLES = [
    "Make it 30 seconds, add a fade",
    "Song at the start, volume 40%",
    "Make it vertical for reels",
    "Slow motion and a warm look",
    "Add text 'Book now' at the end",
    "Crossfade between all clips",
    "Make each photo 3 seconds",
    "Cut the first 2 seconds",
    "Trim all videos to 4 seconds",
    "Use the spa reel template",
]

TIME = r"(\d{1,3}:\d{2}|\d+(?:\.\d+)?)"


@dataclass
class Action:
    label: str
    run: Callable[[object], str]


@dataclass
class Plan:
    actions: list[Action] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def explain(self) -> list[str]:
        return [action.label for action in self.actions]

    @property
    def empty(self) -> bool:
        return not self.actions

    def apply(self, project) -> tuple[list[str], list[str]]:
        done: list[str] = []
        notes = list(self.notes)
        for action in self.actions:
            try:
                message = action.run(project)
            except Exception as exc:  # keep the rest of the plan usable
                notes.append(f"One step could not run: {exc}")
                continue
            if message:
                done.append(message)
        return done, notes


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def to_seconds(token: str) -> float | None:
    token = str(token).strip()
    try:
        if ":" in token:
            minutes, seconds = token.split(":", 1)
            return int(minutes) * 60 + float(seconds)
        return float(token)
    except (TypeError, ValueError):
        return None


def _pct(lower: str) -> float | None:
    match = re.search(r"(\d{1,3})\s*%", lower)
    if match:
        return max(0.0, min(100.0, float(match.group(1))))
    return None


def _selected(project, selected_id: str | None):
    if selected_id:
        return next((c for c in project.clips if c["id"] == selected_id), None)
    return None


def _last_music(project):
    return project.music[-1] if project.music else None


# ---------------------------------------------------------------------------
# Actions (they change the project and return a plain sentence)
# ---------------------------------------------------------------------------
def _do_target_duration(project, target: float) -> str:
    clips = project.clips
    before = project_duration(clips)
    removed = trimmed = 0
    guard = 0
    while clips and project_duration(clips) > target + 0.05 and guard < 300:
        guard += 1
        last = clips[-1]
        excess = project_duration(clips) - target
        length = clip_duration(last)
        if length - excess > 0.3:
            if last["kind"] == "image":
                last["duration"] = max(0.3, float(last["duration"]) - excess)
            else:
                speed = float(last.get("speed", 1.0))
                last["out"] = max(float(last["in"]) + 0.1, float(last["out"]) - excess * speed)
            trimmed += 1
        else:
            clips.pop()
            removed += 1
    if not clips:
        return "The clips were shorter than that target, so the timeline is now empty. Use Undo to get them back."
    after = project_duration(clips)
    bits = []
    if removed:
        bits.append(f"removed {removed} clip{'s' if removed != 1 else ''} from the end")
    if trimmed:
        bits.append(f"trimmed the last clip{'s' if trimmed != 1 else ''}")
    if not bits:
        bits.append("no cut was needed")
    message = (f"Target length {target:.1f} s. The edit was {before:.1f} s, so I " + " and ".join(bits) +
               f". New length: {after:.1f} s.")
    if after < target - 0.5:
        message += " The footage is shorter than the target, so the video stays at this length."
    return message


def _do_trim_start(project, seconds: float) -> str:
    clip = project.clips[0]
    length = clip_duration(clip)
    if length - seconds < 0.3:
        seconds = max(0.1, length - 0.3)
    if clip["kind"] == "image":
        clip["duration"] = max(0.3, float(clip["duration"]) - seconds)
    else:
        speed = float(clip.get("speed", 1.0))
        clip["in"] = min(float(clip["in"]) + seconds * speed, float(clip["out"]) - 0.2)
    return f"Cut the first {seconds:.1f} s from '{clip['name']}'."


def _do_trim_end(project, seconds: float) -> str:
    clip = project.clips[-1]
    length = clip_duration(clip)
    if length - seconds < 0.3:
        seconds = max(0.1, length - 0.3)
    if clip["kind"] == "image":
        clip["duration"] = max(0.3, float(clip["duration"]) - seconds)
    else:
        speed = float(clip.get("speed", 1.0))
        clip["out"] = max(float(clip["in"]) + 0.2, float(clip["out"]) - seconds * speed)
    return f"Cut the last {seconds:.1f} s from '{clip['name']}'."


def _do_image_duration(project, seconds: float) -> str:
    count = 0
    for clip in project.clips:
        if clip["kind"] == "image":
            clip["duration"] = seconds
            count += 1
    if not count:
        return "There are no photo clips, so the photo length was not changed."
    return f"Set each of the {count} photo clip{'s' if count != 1 else ''} to {seconds:.1f} s."


def _do_music_remove(project) -> str:
    count = len(project.music)
    project.music.clear()
    return f"Removed {count} music track{'s' if count != 1 else ''}."


def _do_music_start(project, start: float) -> str:
    track = _last_music(project)
    if not track:
        return "No song is added yet, so the music start did not change."
    track["start"] = max(0.0, start)
    return f"Song '{track['name']}' now starts at {track['start']:.1f} s."


def _do_music_volume(project, pct: float) -> str:
    track = _last_music(project)
    if not track:
        return "No song is added yet, so the music volume did not change."
    track["volume"] = round(max(0.0, min(1.5, pct / 100.0)), 2)
    return f"Set the music volume to {pct:.0f}%."


def _do_music_loop(project) -> str:
    track = _last_music(project)
    if not track:
        return "No song is added yet."
    track["loop"] = True
    return f"Made '{track['name']}' loop to fill the video."


def _do_music_fade(project, fade_in: float, fade_out: float) -> str:
    track = _last_music(project)
    if not track:
        return "No song is added yet."
    track["fade_in"] = fade_in
    track["fade_out"] = fade_out
    return f"Music: fade in {fade_in:g} s, fade out {fade_out:g} s."


def _do_mute(project) -> str:
    for clip in project.clips:
        clip["audio_volume"] = 0.0
    return "Set the sound from all clips to 0% (music only)."


def _do_clip_volume(project, pct: float) -> str:
    for clip in project.clips:
        clip["audio_volume"] = round(max(0.0, min(2.0, pct / 100.0)), 2)
    return f"Set the clip sound to {pct:.0f}%."


def _do_speed(project, speed: float, only_ids: list[str] | None) -> str:
    changed = 0
    for clip in project.clips:
        if clip["kind"] != "video":
            continue
        if only_ids is not None and clip["id"] not in only_ids:
            continue
        clip["speed"] = speed
        changed += 1
    if not changed:
        return "No video clip was changed (photos have no speed)."
    return f"Set the speed of {changed} video clip{'s' if changed != 1 else ''} to {speed:g}x."


def _do_look(project, effect_id: str, params: dict, only_ids: list[str] | None) -> str:
    count = 0
    for clip in project.clips:
        if only_ids is not None and clip["id"] not in only_ids:
            continue
        add_effect(clip, effect_id, **params)
        count += 1
    from .effects import EFFECT_BY_ID
    name = EFFECT_BY_ID.get(effect_id, {}).get("name", effect_id)
    return f"Applied the {name} effect to {count} clip{'s' if count != 1 else ''}."


def _do_shape(project, width: int, height: int, label: str) -> str:
    project.width, project.height = width, height
    return f"Set the video shape to {label} ({width} x {height})."


def _do_text(project, body: str, position: str, at_end: bool, only_ids: list[str] | None,
             size: float = 5.5, color: str = "#ffffff", box: bool = True) -> str:
    targets = [c for c in project.clips if only_ids is None or c["id"] in only_ids]
    if not targets:
        return "No clip was found for the text."
    clip = targets[0]
    length = clip_duration(clip)
    if at_end:
        start = max(0.0, length - 4.0)
    else:
        start = 0.0
    duration = min(4.0, length - start) if at_end else min(6.0, length)
    clip.setdefault("texts", []).append({
        "text": body,
        "position": position,
        "size": size,
        "start": round(start, 2),
        "duration": round(max(0.8, duration), 2),
        "color": color,
        "box": bool(box),
    })
    where = "near the end" if at_end else "at the start"
    look = "" if color == "#ffffff" and box else (" in a coloured style" if box else " as outline text")
    return f"Added the text \"{body}\"{look} {where} of '{clip['name']}' ({position.lower()})."


def _do_motion(project, motion: str, only_ids: list[str] | None) -> str:
    count = 0
    for clip in project.clips:
        if only_ids is not None and clip["id"] not in only_ids:
            continue
        if clip["kind"] != "image" and only_ids is None:
            continue
        clip["motion"] = motion
        add_effect(clip, motion)
        count += 1
    if not count:
        return "Zoom and pan work best on photo clips. Add a photo first."
    return f"Added {motion.replace('_', ' ')} to {count} clip{'s' if count != 1 else ''}."


def _do_transitions(project, ttype: str, duration: float) -> str:
    count = 0
    for clip in project.clips[:-1]:
        clip["transition"] = {"type": ttype, "duration": duration}
        count += 1
    if not count:
        return "You need at least two clips for a transition."
    label = "fade to black" if ttype == "fadeblack" else "crossfade"
    return f"Set a {label} of {duration:g} s between all {count} clip change{'s' if count != 1 else ''}."


def _do_fades(project, mode: str, duration: float) -> str:
    clips = project.clips
    if not clips:
        return "There are no clips, so no fade was added."
    targets = []
    if mode in ("in", "both"):
        targets.append((clips[0], "fade_in"))
    if mode in ("out", "both"):
        targets.append((clips[-1], "fade_out"))
    for clip, effect in targets:
        add_effect(clip, effect, duration=duration)
    if mode == "in":
        return f"Added a {duration:g} s fade in on the first clip."
    if mode == "out":
        return f"Added a {duration:g} s fade out on the last clip."
    return f"Added a {duration:g} s fade in on the first clip and a fade out on the last clip."


def _do_remove(project, which: str) -> str:
    if not project.clips:
        return "The timeline is already empty."
    if which == "first":
        name = project.clips.pop(0).get("name", "clip")
        return f"Removed the first clip ('{name}')."
    name = project.clips.pop().get("name", "clip")
    return f"Removed the last clip ('{name}')."


def _do_keep_first(project, count: int) -> str:
    removed = max(0, len(project.clips) - count)
    if removed == 0:
        return f"The timeline already has {len(project.clips)} clip(s)."
    del project.clips[count:]
    return f"Kept the first {count} clip{'s' if count != 1 else ''} and removed {removed}."


def _do_reverse(project) -> str:
    project.clips.reverse()
    return "Reversed the clip order."


def _do_trim_videos(project, seconds: float, only_ids: list[str] | None) -> str:
    changed = 0
    for clip in project.clips:
        if clip["kind"] != "video":
            continue
        if only_ids is not None and clip["id"] not in only_ids:
            continue
        speed = max(0.1, float(clip.get("speed", 1.0)))
        start = float(clip.get("in", 0.0))
        end = min(float(clip.get("out", start + seconds * speed)), start + seconds * speed)
        clip["out"] = round(max(start + 0.2, end), 3)
        changed += 1
    if not changed:
        return "No video clip was changed (photos show for the photo length)."
    return f"Trimmed {changed} video clip{'s' if changed != 1 else ''} to {seconds:g} s each."


def _do_clear_effects(project, only_ids: list[str] | None) -> str:
    changed = 0
    for clip in project.clips:
        if only_ids is not None and clip["id"] not in only_ids:
            continue
        if clip.get("effects") or clip.get("motion") not in (None, "none"):
            changed += 1
        clip["effects"] = []
        clip["motion"] = "none"
    if not changed:
        return "There were no effects to remove."
    return f"Removed all effects and motion from {changed} clip{'s' if changed != 1 else ''}."


def _do_clear_text(project, only_ids: list[str] | None) -> str:
    removed = 0
    for clip in project.clips:
        if only_ids is not None and clip["id"] not in only_ids:
            continue
        removed += len(clip.get("texts", []))
        clip["texts"] = []
    if not removed:
        return "There was no text to remove."
    return f"Removed {removed} text caption{'s' if removed != 1 else ''}."


def _do_template(project, template_id: str) -> str:
    from .templates import TEMPLATE_BY_ID, apply_template

    steps = apply_template(project, template_id)
    name = TEMPLATE_BY_ID.get(template_id, {}).get("name", template_id)
    return f"Applied the '{name}' template. " + " ".join(steps)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------
def parse_instruction(project, text: str, selected_id: str | None = None) -> Plan:
    raw = (text or "").strip()
    plan = Plan()
    if not raw:
        plan.notes.append("Type an instruction first, for example: make it 30 seconds, add a fade.")
        return plan
    if not project.clips:
        plan.notes.append("The timeline is empty. Add clips first, then use AI edit.")
        return plan

    lower = " ".join(raw.lower().split())
    selected = _selected(project, selected_id)
    only_selected = bool(re.search(r"\bthis clip\b|\bselected clip\b|\bthis image\b|\bthis photo\b", lower)) and selected is not None
    only_ids = [selected["id"]] if only_selected else None

    def add(label: str, func, *args) -> None:
        plan.actions.append(Action(label, lambda p, f=func, a=args: f(p, *a)))

    # 1. target length -----------------------------------------------------
    # Do not read "cut the first 2 seconds" or "each photo 5 seconds" as a total length.
    edge_cut = bool(re.search(r"\b(cut|trim|remove|drop|skip)\s+(?:the\s+)?(?:first|last|start|end)", lower))
    per_item = bool(re.search(r"\b(photo|image|picture|slide)s?\b|\beach\b|\bper\b", lower))
    # "trim all videos to 4 seconds" is about each video, not the whole edit.
    video_trim = bool(re.search(r"(?:trim|cut|shorten)\s+(?:all\s+|each\s+|every\s+)?(?:the\s+)?videos?|(?:each|every|all)\s+videos?\s+(?:to\s+|at\s+)?\d", lower))
    target = None
    if not edge_cut and not per_item and not video_trim:
        match = re.search(
            rf"(?:make|cut|trim|set|keep|length|duration|total)[^.]{{0,26}}?{TIME}\s*(?:s\b|secs?\b|seconds?\b|long\b|video\b|edit\b)",
            lower,
        )
        if not match:
            match = re.search(rf"{TIME}\s*(?:second|sec)s?\s*(?:video|edit|promo|reel|long)", lower)
        if match:
            target = to_seconds(match.group(1))
        elif re.search(r"\d{1,3}:\d{2}", lower) and re.search(r"make|cut|trim|set|length|duration|total|shorten", lower):
            # "make it 1:30" has no unit after the time.
            target = to_seconds(re.search(r"(\d{1,3}:\d{2})", lower).group(1))
    if target and target >= 1.0:
        add(f"cut the edit to about {target:.0f} s (cut from the end; leave it shorter if the footage is short)",
            _do_target_duration, target)

    # 2. cut first / last seconds -----------------------------------------
    match = re.search(rf"(?:cut|trim|remove|drop|skip)\s+(?:the\s+)?(?:first|start(?:ing)?)\s+{TIME}\s*(?:s\b|secs?\b|seconds?\b)", lower)
    if match:
        seconds = to_seconds(match.group(1))
        if seconds:
            add(f"cut the first {seconds:g} s from the first clip", _do_trim_start, seconds)
    match = re.search(rf"(?:cut|trim|remove|drop)\s+(?:the\s+)?(?:last|end(?:ing)?)\s+{TIME}\s*(?:s\b|secs?\b|seconds?\b)", lower)
    if match:
        seconds = to_seconds(match.group(1))
        if seconds:
            add(f"cut the last {seconds:g} s from the last clip", _do_trim_end, seconds)

    # 3. photo length ------------------------------------------------------
    match = re.search(rf"{TIME}\s*(?:s\b|secs?\b|seconds?)\s*(?:per|each|for each)\s*(?:photo|image|picture|slide)", lower)
    if not match:
        match = re.search(rf"(?:photo|image|picture|slide)s?\s*(?:length|duration)?\s*(?:to|of|at)?\s*{TIME}\s*(?:s\b|secs?\b|seconds?)", lower)
    if match:
        seconds = to_seconds(match.group(1))
        if seconds and seconds >= 0.5:
            add(f"set every photo clip to {seconds:g} s", _do_image_duration, seconds)

    # 4. music -------------------------------------------------------------
    mentions_music = bool(re.search(r"\b(song|music|soundtrack|bgm|track)\b", lower))
    music_removed = bool(re.search(r"\b(?:remove|delete|drop|no|without)\b[^.]{0,24}\b(?:music|song|soundtrack|bgm)\b", lower))
    if mentions_music and music_removed:
        add("remove all music tracks", _do_music_remove)
    elif mentions_music:
        if not project.music:
            plan.notes.append("No song is added yet. Open the Music tab and add a song first. "
                              "The AI here never downloads music.")
        if re.search(r"\bmusic\b[^.]{0,20}\bfade\b|\bfade\b[^.]{0,20}\bmusic\b", lower):
            fade_in = 1.5
            fade_out = 2.5
            amount = _pct(lower)
            if amount and amount < 10:
                fade_in = fade_out = amount
            add(f"fade the music in over {fade_in:g} s and out over {fade_out:g} s",
                _do_music_fade, fade_in, fade_out)
        if re.search(r"\bsong\b|\bmusic\b|\btrack\b|\bbgm\b", lower):
            volume = _pct(lower)
            if volume is not None:
                add(f"set the music volume to {volume:.0f}%", _do_music_volume, volume)
            elif re.search(r"\b(quieter|lower|softer)\b", lower):
                add("lower the music volume to 25%", _do_music_volume, 25.0)
            elif re.search(r"\b(louder|louden|boost)\b", lower):
                add("raise the music volume to 70%", _do_music_volume, 70.0)
        start_match = re.search(rf"(?:start|begin|put|move)[^.]{{0,30}}(?:song|music|track)[^.]{{0,24}}?(?:at|from)\s+{TIME}", lower)
        if not start_match:
            start_match = re.search(rf"(?:song|music|track)[^.]{{0,24}}?(?:start|begin|from)\s+(?:at\s+|from\s+)?{TIME}", lower)
        if start_match:
            seconds = to_seconds(start_match.group(1))
            if seconds is not None:
                add(f"start the song at {seconds:g} s", _do_music_start, seconds)
        elif re.search(r"\b(start|beginning|top)\b", lower) and re.search(r"\b(song|music|track)\b", lower):
            add("start the song at 0.0 s", _do_music_start, 0.0)
        if re.search(r"\b(loop|repeat)\b", lower):
            add("make the song loop", _do_music_loop)

    if re.search(r"\bmute\b[^.]{0,20}\b(clip|original|video|sound)?|\bmusic only\b|no clip sound|silence the clips?", lower):
        add("set the sound from the clips to 0% (music only)", _do_mute)
    else:
        match = re.search(r"(?:clip|original)\s*(?:sound|audio)\s*(?:to|at)\s*(\d{1,3})\s*%", lower)
        if match:
            add(f"set the clip sound to {match.group(1)}%", _do_clip_volume, float(match.group(1)))

    # 5. speed -------------------------------------------------------------
    speed = None
    match = re.search(r"(\d+(?:\.\d+)?)\s*x\b", lower)
    if match and 0.25 <= float(match.group(1)) <= 4.0:
        speed = float(match.group(1))
    elif re.search(r"slow motion|slow-motion|slower|slow down|slow it", lower):
        speed = 0.5
    elif re.search(r"speed up|faster|fast forward|hurry", lower):
        speed = 2.0
    if speed:
        who = "the selected clip" if only_selected else "all video clips"
        add(f"set {who} to {speed:g}x speed", _do_speed, speed, only_ids)

    # 6. colour and look ---------------------------------------------------
    looks = [
        (r"black and white|black & white|b&w|monochrome|no colour|no color", "grade_bw", "black and white", {}),
        (r"golden hour|\bgolden\b", "grade_golden", "golden hour", {}),
        (r"\bwarm\b|\bsunset\b", "grade_warm", "warm", {}),
        (r"\brose\b|\bpink\b", "grade_rose", "rose glow", {}),
        (r"\bocean\b|\bfresh\b|\bsea\b", "grade_ocean", "ocean fresh", {}),
        (r"\bmatte\b|soft look|dreamy", "grade_matte", "soft matte", {}),
        (r"high contrast|strong contrast", "grade_punch", "high contrast", {}),
        (r"\bmirror\b|\bflip (?:the )?(?:clip|video|image|photo|picture)\b|\bflip it\b", "mirror", "mirror flip", {}),
        (r"\bcool\b|cold tone", "grade_cool", "cool", {}),
        (r"cinematic|film look|movie look", "grade_cinematic", "cinematic", {}),
        (r"vintage|retro|old look", "grade_vintage", "vintage", {}),
        (r"vivid|punchy|more colour|more color", "grade_vivid", "vivid", {}),
        (r"brighten|brighter|more light", "brightness", "brightness", {"value": 0.12}),
        (r"darken|darker|less light", "brightness", "darker", {"value": -0.10}),
        (r"sharpen|sharper|crisp", "sharpen", "sharpen", {}),
        (r"\bblur\b|soft focus", "blur", "blur", {}),
        (r"vignette", "vignette", "vignette", {}),
        (r"grain|film noise", "grain", "grain", {}),
    ]
    applied_looks: set[str] = set()
    for pattern, effect_id, label, params in looks:
        if effect_id in applied_looks or not re.search(pattern, lower):
            continue
        applied_looks.add(effect_id)
        who = "the selected clip" if only_selected else "all clips"
        add(f"apply the {label} effect to {who}", _do_look, effect_id, params, only_ids)

    # 7. video shape -------------------------------------------------------
    if re.search(r"vertical|9\s*[:x/]\s*16|\breels?\b|\bshorts\b|tiktok", lower):
        add("set the shape to vertical 9:16 for Reels, Shorts and TikTok", _do_shape, 1080, 1920, "vertical 9:16")
    elif re.search(r"square|1\s*[:x/]\s*1|feed post", lower):
        add("set the shape to square 1:1", _do_shape, 1080, 1080, "square 1:1")
    elif re.search(r"landscape|horizontal|16\s*[:x/]\s*9|youtube", lower):
        add("set the shape to landscape 16:9", _do_shape, 1920, 1080, "landscape 16:9")

    # 8. text --------------------------------------------------------------
    if re.search(r"(?:add|put|write|show)[^.]{0,40}(?:text|caption|title|words?)", lower) or \
            re.search(r"(?:text|caption|title)\s*[\"“']", lower):
        match = re.search(r"[\"“']([^\"”']{1,90})[\"”']", raw)
        if not match:
            match = re.search(r"(?:text|caption|title|words?)\s*(?:saying|that says|:)?\s*(.{1,90})$", raw, re.I)
        body = match.group(1).strip(" .,") if match else ""
        if body:
            position = "Top" if re.search(r"\btop\b", lower) else (
                "Middle" if re.search(r"\bmiddle\b|\bcenter\b|\bcentre\b", lower) else "Bottom")
            at_end = bool(re.search(r"\bend\b|\blast\b", lower))
            color, box, size = "#ffffff", True, 5.5
            if re.search(r"\bgold\b|\byellow\b", lower):
                color = "#ffd24a"
            elif re.search(r"\bpink\b|\brose\b", lower):
                color = "#ff6f91"
            elif re.search(r"\bgreen\b|\bmint\b", lower):
                color = "#7ff0c0"
            if re.search(r"outline|no box|no background", lower):
                box = False
            if re.search(r"\bbig\b|bigger|larger|huge", lower):
                size, box = 8.5, False
            add(f"add the text \"{body}\" at the {position.lower()} of the {'selected clip' if only_selected else 'first clip'}",
                _do_text, body, position, at_end, only_ids, size, color, box)
        else:
            plan.notes.append("Tell me the words in quotes: add text 'Book now' at the end.")

    # 9. motion ------------------------------------------------------------
    if re.search(r"\bzoom\b|ken burns|slow zoom", lower):
        motion = "zoom_out" if "zoom out" in lower else "zoom_in"
        add(f"add a slow {motion.replace('_', ' ')} to the clips", _do_motion, motion, only_ids)
    elif re.search(r"\bpan\b", lower):
        motion = "pan_left" if "left" in lower else "pan_right"
        add(f"add {motion.replace('_', ' ')} to the clips", _do_motion, motion, only_ids)

    # 10. transitions ------------------------------------------------------
    if re.search(r"crossfade|dissolve|transition|smooth change|fade between|\bslide\b|\bwipe\b|\bcircle\b", lower) or \
            ("fade" in lower and "between" in lower):
        ttype = "crossfade"
        for words, kind in [
            ("fade to white", "fadewhite"), ("white", "fadewhite"), ("black", "fadeblack"),
            ("slide right", "slideright"), ("slide left", "slideleft"),
            ("slide up", "slideup"), ("slide down", "slidedown"), ("slide", "slideleft"),
            ("wipe right", "wiperight"), ("wipe up", "wipeup"), ("wipe", "wipeleft"),
            ("circle close", "circleclose"), ("circle", "circleopen"),
            ("smooth right", "smoothright"), ("smooth", "smoothleft"),
        ]:
            if words in lower:
                ttype = kind
                break
        duration = 0.6
        match = re.search(rf"(?:(\d+(?:\.\d+)?)\s*s\b|{TIME})", lower)
        if match and re.search(r"\b(second|sec|s)\b|:", lower):
            candidate = to_seconds(match.group(1))
            if candidate and 0.2 <= candidate <= 3.0:
                duration = candidate
        from .effects import TRANSITION_CHOICES
        trans_label = next((label for label, value in TRANSITION_CHOICES if value == ttype), "crossfade")
        add(f"put a {trans_label.lower()} of {duration:g} s between all clips",
            _do_transitions, ttype, duration)

    # 11. plain fades ------------------------------------------------------
    no_fade = bool(re.search(r"\bno fade\b|\bwithout (?:a )?fade\b|\bdon'?t fade\b", lower))
    if re.search(r"\bfade\b", lower) and not no_fade and not ("between" in lower):
        duration = 1.0
        match = re.search(rf"{TIME}\s*(?:s\b|secs?\b|seconds?)\b", lower)
        if match:
            candidate = to_seconds(match.group(1))
            if candidate and 0.2 <= candidate <= 5.0:
                duration = candidate
        if re.search(r"fade\s*in", lower) and not re.search(r"fade\s*out", lower):
            add(f"add a {duration:g} s fade in on the first clip", _do_fades, "in", duration)
        elif re.search(r"fade\s*out", lower) and not re.search(r"fade\s*in", lower):
            add(f"add a {duration:g} s fade out on the last clip", _do_fades, "out", duration)
        else:
            add(f"add a {duration:g} s fade in on the first clip and a fade out on the last clip",
                _do_fades, "both", duration)

    # 12. clip list changes ------------------------------------------------
    if re.search(r"(?:remove|delete|drop)\s+(?:the\s+)?(?:first|1st)\s*(?:clip|video|image|photo)", lower):
        add("remove the first clip", _do_remove, "first")
    if re.search(r"(?:remove|delete|drop)\s+(?:the\s+)?(?:last|final)\s*(?:clip|video|image|photo)", lower):
        add("remove the last clip", _do_remove, "last")
    match = re.search(r"(?:keep|use|only)\s+(?:only\s+)?(?:the\s+)?(?:first|top)\s+(\d{1,2})\s+clips?", lower)
    if match:
        add(f"keep only the first {match.group(1)} clips", _do_keep_first, int(match.group(1)))
    if re.search(r"\breverse\b|backwards|flip the order", lower):
        add("reverse the clip order", _do_reverse)

    # 13. trim every video clip -------------------------------------------
    match = re.search(rf"(?:trim|cut|shorten)\s+(?:all\s+|each\s+|every\s+)?(?:the\s+)?videos?(?:\s+clips?)?\s+(?:to|at|down to)\s+{TIME}\s*(?:s\b|secs?\b|seconds?\b)", lower if video_trim else "")
    if not match:
        match = re.search(rf"(?:each|every|all)\s+videos?\s+(?:to\s+|at\s+)?{TIME}\s*(?:s\b|secs?\b|seconds?\b)", lower)
    if match:
        seconds = to_seconds(match.group(1))
        if seconds and seconds >= 0.5:
            add(f"trim each video clip to {seconds:g} s", _do_trim_videos, seconds, only_ids)

    # 14. clear effects or text -------------------------------------------
    if re.search(r"(?:remove|clear|delete|reset)\s+(?:all\s+)?(?:the\s+)?effects?", lower) or \
            re.search(r"\breset (?:the )?look\b", lower):
        add("remove all effects and motion from the clips", _do_clear_effects, only_ids)
    if re.search(r"(?:remove|clear|delete)\s+(?:all\s+)?(?:the\s+)?(?:texts?|captions?|titles?)\b", lower) and \
            not re.search(r"speech|auto", lower):
        add("remove all text captions", _do_clear_text, only_ids)

    # 15. one-click promo template ----------------------------------------
    if re.search(r"\btemplate\b|\bpromo style\b|\bone[- ]click\b", lower):
        from .templates import TEMPLATE_BY_ID
        chosen = None
        if re.search(r"\bquick\b|\b15\b", lower):
            chosen = "quick_15"
        elif re.search(r"\bcalm\b|\bstory\b|\b40\b", lower):
            chosen = "calm_40"
        elif re.search(r"\bsquare\b|\boffer\b|\bfeed\b|\b20\b", lower):
            chosen = "offer_square_20"
        elif re.search(r"\bspa\b|\breel\b|\b30\b", lower):
            chosen = "spa_reel_30"
        if chosen:
            name = TEMPLATE_BY_ID[chosen]["name"]
            add(f"apply the '{name}' template (shape, timing, transition, look, fades and music)",
                _do_template, chosen)

    if plan.empty:
        plan.notes.append(
            "I did not find an edit I can do in that sentence. "
            "Try: 'make it 30 seconds', 'add a 2 second fade', 'cut the first 3 seconds', "
            "'make each photo 3 seconds', 'trim all videos to 4 seconds', 'use slow motion', "
            "'add a warm look', 'crossfade between all clips', 'slide left between clips', "
            "'put my song at the start, volume 40%', 'add text \"Book now\" in gold at the end', "
            "'use the spa reel template', or 'keep only the first 3 clips'."
        )
    return plan


def apply_instruction(project, text: str, selected_id: str | None = None) -> tuple[list[str], list[str]]:
    """Parse and apply in one go. Returns (what changed, notes)."""
    plan = parse_instruction(project, text, selected_id)
    return plan.apply(project)
