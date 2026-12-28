"""The effect library shown in the Effects tab.

Each effect has a plain-English description and optional sliders.
`effect_filters()` turns one effect into ffmpeg filter text.
"""

from __future__ import annotations

# Category order for the effect library panel.
CATEGORIES = ["Colour", "Look presets", "Focus", "Motion", "Fades", "Text", "Transitions", "Manual cleanup"]

EFFECTS: list[dict] = [
    # ---- colour ----
    {"id": "brightness", "name": "Brightness", "category": "Colour",
     "help": "Make the whole clip lighter or darker.",
     "params": [{"key": "value", "label": "Light", "min": -0.4, "max": 0.4, "default": 0.08, "step": 0.01}]},
    {"id": "contrast", "name": "Contrast", "category": "Colour",
     "help": "Make the bright parts brighter and the dark parts darker.",
     "params": [{"key": "value", "label": "Contrast", "min": -0.5, "max": 0.8, "default": 0.15, "step": 0.01}]},
    {"id": "saturation", "name": "Saturation", "category": "Colour",
     "help": "Make the colours stronger or weaker.",
     "params": [{"key": "value", "label": "Colour strength", "min": -1.0, "max": 1.5, "default": 0.2, "step": 0.01}]},
    # ---- look presets ----
    {"id": "grade_warm", "name": "Warm grade", "category": "Look presets",
     "help": "Adds a soft golden light. Good for spa and massage rooms.", "params": []},
    {"id": "grade_cool", "name": "Cool grade", "category": "Look presets",
     "help": "Adds a clean blue tone. Good for pools and showers.", "params": []},
    {"id": "grade_cinematic", "name": "Cinematic", "category": "Look presets",
     "help": "Less colour, a little contrast. Looks like a film.", "params": []},
    {"id": "grade_vintage", "name": "Vintage", "category": "Look presets",
     "help": "Old-photo colours with soft contrast.", "params": []},
    {"id": "grade_vivid", "name": "Vivid", "category": "Look presets",
     "help": "Strong, bright colours for social media.", "params": []},
    {"id": "grade_bw", "name": "Black and white", "category": "Look presets",
     "help": "Removes all colour.", "params": []},
    {"id": "grade_rose", "name": "Rose glow", "category": "Look presets",
     "help": "Soft pink light. Good for facials and skin care shots.", "params": []},
    {"id": "grade_golden", "name": "Golden hour", "category": "Look presets",
     "help": "Strong warm sunset light.", "params": []},
    {"id": "grade_ocean", "name": "Ocean fresh", "category": "Look presets",
     "help": "A clean cool blue-green tone. Good for pools and spas.", "params": []},
    {"id": "grade_matte", "name": "Soft matte", "category": "Look presets",
     "help": "Low contrast and gentle colour. Calm and modern.", "params": []},
    {"id": "grade_punch", "name": "High contrast", "category": "Look presets",
     "help": "Strong contrast for a bold, clear look.", "params": []},
    {"id": "vignette", "name": "Soft vignette", "category": "Look presets",
     "help": "Darkens the four corners a little.", "params": []},
    {"id": "grain", "name": "Film grain", "category": "Look presets",
     "help": "Adds fine noise for a film look.",
     "params": [{"key": "amount", "label": "Grain", "min": 2, "max": 40, "default": 10, "step": 1, "integer": True}]},
    # ---- focus ----
    {"id": "blur", "name": "Blur", "category": "Focus",
     "help": "Softens the clip. Use a small value for a dreamy look.",
     "params": [{"key": "radius", "label": "Blur", "min": 1, "max": 30, "default": 6, "step": 1, "integer": True}]},
    {"id": "sharpen", "name": "Sharpen", "category": "Focus",
     "help": "Makes edges crisper.",
     "params": [{"key": "amount", "label": "Sharpness", "min": 0.2, "max": 3.0, "default": 1.0, "step": 0.1}]},
    # ---- motion ----
    {"id": "zoom_in", "name": "Zoom in", "category": "Motion",
     "help": "Slowly moves closer. Works on images and video.",
     "params": [{"key": "amount", "label": "Zoom size", "min": 1.05, "max": 1.5, "default": 1.15, "step": 0.01}]},
    {"id": "zoom_out", "name": "Zoom out", "category": "Motion",
     "help": "Starts close and slowly moves back.",
     "params": [{"key": "amount", "label": "Zoom size", "min": 1.05, "max": 1.5, "default": 1.15, "step": 0.01}]},
    {"id": "pan_right", "name": "Pan right", "category": "Motion",
     "help": "The picture slides to the right. Nice for wide room shots.",
     "params": [{"key": "amount", "label": "Move size", "min": 1.05, "max": 1.4, "default": 1.12, "step": 0.01}]},
    {"id": "pan_left", "name": "Pan left", "category": "Motion",
     "help": "The picture slides to the left.",
     "params": [{"key": "amount", "label": "Move size", "min": 1.05, "max": 1.4, "default": 1.12, "step": 0.01}]},
    {"id": "mirror", "name": "Mirror flip", "category": "Motion",
     "help": "Flips the picture left to right. Use it when a clip faces the wrong way.", "params": []},
    # ---- fades ----
    {"id": "fade_in", "name": "Fade in", "category": "Fades",
     "help": "The clip starts from black and the sound comes up.",
     "params": [{"key": "duration", "label": "Seconds", "min": 0.2, "max": 5.0, "default": 1.0, "step": 0.1}]},
    {"id": "fade_out", "name": "Fade out", "category": "Fades",
     "help": "The clip ends on black and the sound goes down.",
     "params": [{"key": "duration", "label": "Seconds", "min": 0.2, "max": 5.0, "default": 1.0, "step": 0.1}]},
    # ---- text ----
    {"id": "text", "name": "Text caption", "category": "Text",
     "help": "Writes words on the clip. You can type Hindi or Urdu text."},
    # ---- transitions ----
    {"id": "transition", "name": "Transition to next clip", "category": "Transitions",
     "help": "Choose how this clip changes into the next clip."},
    # ---- manual cleanup ----
    {"id": "manual_crop", "name": "Crop edges (manual)", "category": "Manual cleanup",
     "help": "Cuts the edges of the frame. This is a manual tool. Cut a little on each side.",
     "params": [
         {"key": "left", "label": "Left %", "min": 0, "max": 40, "default": 5, "step": 1, "integer": True},
         {"key": "right", "label": "Right %", "min": 0, "max": 40, "default": 5, "step": 1, "integer": True},
         {"key": "top", "label": "Top %", "min": 0, "max": 40, "default": 0, "step": 1, "integer": True},
         {"key": "bottom", "label": "Bottom %", "min": 0, "max": 40, "default": 0, "step": 1, "integer": True},
     ]},
    {"id": "manual_cover", "name": "Cover an area (manual)", "category": "Manual cleanup",
     "help": "Puts a solid coloured box over one part of the frame. This is a manual tool. It does not remove watermarks.",
     "params": [
         {"key": "x", "label": "Box left %", "min": 0, "max": 95, "default": 5, "step": 1, "integer": True},
         {"key": "y", "label": "Box top %", "min": 0, "max": 95, "default": 5, "step": 1, "integer": True},
         {"key": "w", "label": "Box width %", "min": 2, "max": 100, "default": 25, "step": 1, "integer": True},
         {"key": "h", "label": "Box height %", "min": 2, "max": 100, "default": 12, "step": 1, "integer": True},
     ]},
]

EFFECT_BY_ID = {e["id"]: e for e in EFFECTS}

MOTION_BY_EFFECT = {"zoom_in": "zoom_in", "zoom_out": "zoom_out", "pan_left": "pan_left", "pan_right": "pan_right"}

TRANSITION_CHOICES = [
    ("None (cut)", "none"),
    ("Crossfade", "crossfade"),
    ("Fade to black", "fadeblack"),
    ("Fade to white", "fadewhite"),
    ("Slide left", "slideleft"),
    ("Slide right", "slideright"),
    ("Slide up", "slideup"),
    ("Slide down", "slidedown"),
    ("Wipe left", "wipeleft"),
    ("Wipe right", "wiperight"),
    ("Wipe up", "wipeup"),
    ("Circle open", "circleopen"),
    ("Circle close", "circleclose"),
    ("Smooth left", "smoothleft"),
    ("Smooth right", "smoothright"),
]

XFADE_TYPES = {
    "crossfade": "dissolve",
    "fadeblack": "fadeblack",
    "fadewhite": "fadewhite",
    "slideleft": "slideleft",
    "slideright": "slideright",
    "slideup": "slideup",
    "slidedown": "slidedown",
    "wipeleft": "wipeleft",
    "wiperight": "wiperight",
    "wipeup": "wipeup",
    "circleopen": "circleopen",
    "circleclose": "circleclose",
    "smoothleft": "smoothleft",
    "smoothright": "smoothright",
}

# Ready-made text looks for the Text caption dialog and the AI edit panel.
TEXT_STYLES = [
    {"id": "classic", "name": "Classic - white words, soft dark box", "color": "#ffffff", "box": True},
    {"id": "outline", "name": "Outline only - white words, no box", "color": "#ffffff", "box": False},
    {"id": "gold", "name": "Gold - warm yellow words", "color": "#ffd24a", "box": True},
    {"id": "rose", "name": "Rose - pink words", "color": "#ff6f91", "box": True},
    {"id": "mint", "name": "Mint - light green words", "color": "#7ff0c0", "box": True},
    {"id": "big", "name": "Big bold - large words, no box", "color": "#ffffff", "box": False, "size": 8.5},
]

GRADE_FILTERS = {
    "grade_warm": "colorbalance=rs=0.12:gs=0.02:bs=-0.10,eq=saturation=1.06",
    "grade_cool": "colorbalance=rs=-0.09:gs=0.0:bs=0.12,eq=saturation=1.02",
    "grade_cinematic": "eq=contrast=1.16:saturation=0.82:brightness=-0.02,colorbalance=rs=0.05:bs=0.09",
    "grade_vintage": "curves=vintage,eq=saturation=0.82:contrast=0.95",
    "grade_vivid": "eq=saturation=1.38:contrast=1.08",
    "grade_bw": "hue=s=0",
    "grade_rose": "colorbalance=rs=0.10:bs=0.05,eq=saturation=1.06:brightness=0.03",
    "grade_golden": "colorbalance=rs=0.16:gs=0.06:bs=-0.14,eq=contrast=1.05:saturation=1.12",
    "grade_ocean": "colorbalance=rs=-0.06:gs=0.03:bs=0.10,eq=saturation=1.10",
    "grade_matte": "eq=contrast=0.90:brightness=0.05:saturation=0.85",
    "grade_punch": "eq=contrast=1.25:saturation=1.05",
    "vignette": "vignette=PI/5",
    "grain": "noise=alls={amount}:allf=t",
}


def new_effect(effect_id: str, **params) -> dict:
    spec = EFFECT_BY_ID.get(effect_id)
    inst = {"id": effect_id, "params": {}}
    if spec:
        for p in spec.get("params", []):
            inst["params"][p["key"]] = p["default"]
    inst["params"].update({k: v for k, v in params.items() if v is not None})
    return inst


def effect_label(effect: dict) -> str:
    spec = EFFECT_BY_ID.get(effect.get("id", ""))
    return spec["name"] if spec else effect.get("id", "?")


def effect_description(effect: dict) -> str:
    spec = EFFECT_BY_ID.get(effect.get("id", ""))
    if not spec:
        return ""
    bits = []
    for key, value in effect.get("params", {}).items():
        bits.append(f"{key} {value:g}" if isinstance(value, (int, float)) else f"{key} {value}")
    extra = " (" + ", ".join(bits) + ")" if bits else ""
    return spec["help"] + extra


def effect_filters(effect: dict, ctx: dict) -> list[str]:
    """Return ffmpeg filters for this effect.

    ctx has: width, height, duration, speed.
    Motion, text, transition and speed are handled by the export builder.
    """
    eid = effect.get("id", "")
    params = effect.get("params", {})

    def num(key, default):
        try:
            return float(params.get(key, default))
        except (TypeError, ValueError):
            return default

    if eid == "brightness":
        return [f"eq=brightness={num('value', 0.08):.3f}"]
    if eid == "contrast":
        return [f"eq=contrast={max(0.05, 1.0 + num('value', 0.15)):.3f}"]
    if eid == "saturation":
        return [f"eq=saturation={max(0.0, 1.0 + num('value', 0.2)):.3f}"]
    if eid == "blur":
        radius = max(1, int(num("radius", 6)))
        return [f"boxblur=luma_radius={radius}:luma_power=1"]
    if eid == "sharpen":
        return [f"unsharp=5:5:{max(0.0, num('amount', 1.0)):.2f}:5:5:0"]
    if eid == "mirror":
        return ["hflip"]
    if eid in GRADE_FILTERS:
        template = GRADE_FILTERS[eid]
        if "{amount}" in template:
            template = template.format(amount=max(2, int(num("amount", 10))))
        return [template]
    if eid == "manual_crop":
        left = min(79.0, max(0.0, num("left", 0))) / 100.0
        right = min(79.0, max(0.0, num("right", 0))) / 100.0
        top = min(79.0, max(0.0, num("top", 0))) / 100.0
        bottom = min(79.0, max(0.0, num("bottom", 0))) / 100.0
        w = max(0.2, 1.0 - left - right)
        h = max(0.2, 1.0 - top - bottom)
        width = ctx["width"]
        height = ctx["height"]
        return [
            f"crop=trunc(iw*{w:.4f}/2)*2:trunc(ih*{h:.4f}/2)*2:trunc(iw*{left:.4f}/2)*2:trunc(ih*{top:.4f}/2)*2",
            f"scale={width}:{height}",
            "setsar=1",
        ]
    if eid == "manual_cover":
        x = min(100.0, max(0.0, num("x", 5))) / 100.0
        y = min(100.0, max(0.0, num("y", 5))) / 100.0
        w = max(0.01, min(1.0, num("w", 25) / 100.0))
        h = max(0.01, min(1.0, num("h", 12) / 100.0))
        return [f"drawbox=x=iw*{x:.4f}:y=ih*{y:.4f}:w=iw*{w:.4f}:h=ih*{h:.4f}:color=black@1.0:t=fill"]
    return []


def add_effect(clip: dict, effect_id: str, **params) -> dict:
    """Add an effect once per clip (replaces the old one with the same id)."""
    clip["effects"] = [e for e in clip.get("effects", []) if e.get("id") != effect_id]
    inst = new_effect(effect_id, **params)
    clip.setdefault("effects", []).append(inst)
    if effect_id in ("zoom_in", "zoom_out", "pan_left", "pan_right"):
        clip["motion"] = effect_id
    return inst


def remove_effect(clip: dict, effect_id: str) -> None:
    clip["effects"] = [e for e in clip.get("effects", []) if e.get("id") != effect_id]
    if clip.get("motion") == effect_id:
        clip["motion"] = "none"
