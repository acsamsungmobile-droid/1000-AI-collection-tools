"""Talk to ffmpeg: read media info, make thumbnails, render the final video."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
from fractions import Fraction

from . import paths
from .effects import XFADE_TYPES
from .model import clip_duration, find_clip_at, resolved_transitions, project_duration

SAMPLE_RATE = 48000
MOTION_IDS = ("zoom_in", "zoom_out", "pan_left", "pan_right")
_probe_cache: dict[str, dict] = {}


class ExportCancelled(Exception):
    pass


# ----------------------------------------------------------------------------
# Media info
# ----------------------------------------------------------------------------
def probe(path: str) -> dict:
    """Read duration, size and streams of a media file."""
    ffmpeg, ffprobe = paths.find_tools()
    try:
        stamp = os.path.getmtime(path)
    except OSError:
        raise paths.AppError(f"File not found:\n{path}")
    key = f"{path}|{stamp}"
    if key in _probe_cache:
        return _probe_cache[key]

    cmd = [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path]
    proc = subprocess.run(cmd, capture_output=True, text=True, **subprocess_flags())
    if proc.returncode != 0:
        raise paths.AppError(f"ffmpeg cannot read this file:\n{path}\n\n{proc.stderr.strip()[:300]}")
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        raise paths.AppError(f"Could not read media info for:\n{path}")

    streams = data.get("streams", [])
    fmt = data.get("format", {})
    vstream = next((s for s in streams if s.get("codec_type") == "video" and not _is_cover(s)), None)
    astream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    duration = 0.0
    for candidate in (fmt.get("duration"), (vstream or {}).get("duration"), (astream or {}).get("duration")):
        try:
            duration = float(candidate)
            if duration > 0:
                break
        except (TypeError, ValueError):
            continue

    fps = 30.0
    if vstream:
        for rate_key in ("avg_frame_rate", "r_frame_rate"):
            raw = vstream.get(rate_key)
            try:
                val = float(Fraction(raw)) if raw and raw != "0/0" else 0.0
                if 1.0 < val < 240.0:
                    fps = val
                    break
            except (ValueError, ZeroDivisionError):
                continue

    info = {
        "duration": duration,
        "has_video": vstream is not None,
        "has_audio": astream is not None,
        "width": int((vstream or {}).get("width") or 0),
        "height": int((vstream or {}).get("height") or 0),
        "fps": fps,
        "vcodec": (vstream or {}).get("codec_name", ""),
    }
    _probe_cache[key] = info
    return info


def _is_cover(stream: dict) -> bool:
    return bool((stream.get("disposition") or {}).get("attached_pic"))


def subprocess_flags() -> dict:
    """Hide the black console window on Windows."""
    if os.name == "nt":
        return {"creationflags": 0x08000000}  # CREATE_NO_WINDOW
    return {}


def make_thumbnail(path: str, out_png: str, at: float = 0.0) -> bool:
    """Write a small PNG preview of a media file."""
    try:
        ffmpeg, _ffprobe = paths.find_tools()
    except paths.AppError:
        return False
    is_image = os.path.splitext(path)[1].lower() in (".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff")
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    if not is_image and at > 0:
        cmd += ["-ss", f"{at:.2f}"]
    cmd += ["-i", path, "-frames:v", "1", "-vf", "scale=240:-2", out_png]
    try:
        proc = subprocess.run(cmd, capture_output=True, **subprocess_flags())
    except OSError:
        return False
    return proc.returncode == 0 and os.path.isfile(out_png)


# ----------------------------------------------------------------------------
# Filter graph helpers
# ----------------------------------------------------------------------------
def _num(value, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _atempo_chain(speed: float) -> list[str]:
    speed = max(0.25, min(4.0, speed))
    parts: list[str] = []
    while speed > 2.0:
        parts.append("atempo=2.0")
        speed /= 2.0
    while speed < 0.5:
        parts.append("atempo=0.5")
        speed /= 0.5
    if abs(speed - 1.0) > 1e-6:
        parts.append(f"atempo={speed:.4f}")
    return parts


def _motion_amount(clip: dict, motion: str) -> float:
    for eff in clip.get("effects", []):
        if eff.get("id") == motion:
            return max(1.02, min(2.0, _num(eff.get("params", {}).get("amount"), 1.15)))
    return 1.15


def _zoompan(motion: str, amount: float, frames: int, width: int, height: int, fps: int) -> str:
    amount = max(1.02, amount)
    frames = max(1, frames)
    center_x = "iw/2-(iw/zoom/2)"
    center_y = "ih/2-(ih/zoom/2)"
    if motion == "zoom_out":
        z = f"max({amount:.3f}-({amount:.3f}-1)*on/{frames},1)"
        x, y = center_x, center_y
    elif motion == "pan_right":
        z = f"{amount:.3f}"
        x = f"(iw-iw/zoom)*on/{frames}"
        y = center_y
    elif motion == "pan_left":
        z = f"{amount:.3f}"
        x = f"(iw-iw/zoom)*(1-on/{frames})"
        y = center_y
    else:  # zoom_in
        z = f"min(1+({amount:.3f}-1)*on/{frames},{amount:.3f})"
        x, y = center_x, center_y
    return (
        f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={width}x{height}:fps={fps}"
    )


def _caption_entries(clips: list[dict], width: int, height: int, text_dir: str) -> list[list[dict]]:
    """Draw every caption to a transparent PNG and work out its timing."""
    from .textrender import render_caption

    result: list[list[dict]] = []
    for clip_index, clip in enumerate(clips):
        duration = clip_duration(clip)
        items: list[dict] = []
        for text_index, text in enumerate(clip.get("texts", [])):
            body = str(text.get("text", "")).strip()
            if not body:
                continue
            png = os.path.join(text_dir, f"cap_{clip_index}_{text_index}.png")
            if not render_caption(text, width, height, png):
                continue
            start = max(0.0, _num(text.get("start"), 0.0))
            if start >= duration - 0.05:
                start = max(0.0, duration - 0.1)
            length = _num(text.get("duration"), 0.0)
            if length <= 0:
                length = duration - start
            end = min(duration, start + length)
            items.append({"png": png, "start": start, "end": end, "duration": duration})
        result.append(items)
    return result


# ----------------------------------------------------------------------------
# Build the ffmpeg command
# ----------------------------------------------------------------------------
def build_export(project, out_path: str, width: int | None = None, height: int | None = None,
                 fps: int | None = None, crf: int = 23, preset: str = "medium",
                 with_music: bool = True, clips_override: list[dict] | None = None):
    """Return (command list, total seconds, temp folder to delete)."""
    ffmpeg, _ = paths.find_tools()
    clips = list(clips_override) if clips_override is not None else list(project.clips)
    if clips_override is None and getattr(project, "outro", None) and os.path.isfile(project.outro):
        # The brand outro is the user's own video, added after the last clip.
        from .model import make_clip
        try:
            outro_info = probe(project.outro)
        except paths.AppError:
            outro_info = {}
        if outro_info.get("has_video") and float(outro_info.get("duration", 0.0)) > 0.2:
            outro_clip = make_clip(project.outro, duration=float(outro_info["duration"]), kind="video")
            if clips:
                last = dict(clips[-1])
                last["transition"] = {"type": "crossfade", "duration": 0.6}
                clips[-1] = last
                outro_clip["transition"] = {"type": "none", "duration": 0.5}
                clips.append(outro_clip)
    if not clips:
        raise paths.AppError("The timeline is empty.\nAdd at least one clip before you export or preview.")
    W = int(width or project.width)
    H = int(height or project.height)
    FPS = int(fps or project.fps)
    W -= W % 2
    H -= H % 2

    for clip in clips:
        if not os.path.isfile(clip.get("path", "")):
            raise paths.AppError(f"A clip file is missing:\n{clip.get('path')}\n\nRemove the clip or put the file back.")

    text_dir = tempfile.mkdtemp(prefix="spa_text_", dir=paths.temp_dir())
    captions = _caption_entries(clips, W, H, text_dir)
    caption_total = sum(len(items) for items in captions)
    caption_base = len(clips)
    inputs: list[str] = []
    filters: list[str] = []
    durations: list[float] = []
    transitions = resolved_transitions(clips)

    for i, clip in enumerate(clips):
        is_image = clip.get("kind") == "image"
        info = probe(clip["path"])
        speed = 1.0 if is_image else max(0.25, min(4.0, _num(clip.get("speed"), 1.0)))

        if is_image:
            dur = clip_duration(clip)
            inputs += ["-loop", "1", "-t", f"{dur:.3f}", "-i", clip["path"]]
            has_audio = False
        else:
            start_in = max(0.0, _num(clip.get("in"), 0.0))
            end_out = _num(clip.get("out"), start_in + 1.0)
            if end_out <= start_in + 0.02:
                end_out = start_in + 0.5
            dur = (end_out - start_in) / speed
            inputs += ["-ss", f"{start_in:.3f}", "-t", f"{end_out - start_in:.3f}", "-i", clip["path"]]
            has_audio = bool(info.get("has_audio"))
        durations.append(max(0.1, dur))
        src_dur = durations[-1]

        motion = clip.get("motion", "none") if (is_image or clip.get("motion") in MOTION_IDS) else "none"
        frames = max(1, int(round(src_dur * FPS)))

        # ---- video chain ----
        chain: list[str] = [f"fps={FPS}"]
        if is_image and motion in MOTION_IDS:
            chain += [
                f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase",
                f"crop={W * 2}:{H * 2}",
                _zoompan(motion, _motion_amount(clip, motion), frames, W, H, FPS),
            ]
        else:
            chain += [
                f"scale={W}:{H}:force_original_aspect_ratio=decrease",
                f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black",
            ]
        chain.append("setsar=1")

        if not is_image and abs(speed - 1.0) > 1e-6:
            chain.append(f"setpts=PTS/{speed:.4f}")

        # colour / focus / manual effects
        for eff in clip.get("effects", []):
            eid = eff.get("id", "")
            if eid in MOTION_IDS or eid in ("fade_in", "fade_out", "text", "transition"):
                continue
            chain += effect_filters_safe(eff, {"width": W, "height": H, "duration": src_dur, "speed": speed})

        # video motion (zoompan on video frames)
        if (not is_image) and motion in MOTION_IDS:
            chain.append(_zoompan(motion, _motion_amount(clip, motion), frames, W, H, FPS))
            chain.append("setsar=1")

        # fades
        for eff in clip.get("effects", []):
            if eff.get("id") == "fade_in":
                d = max(0.1, min(_num(eff.get("params", {}).get("duration"), 1.0), src_dur / 2.0))
                chain.append(f"fade=t=in:st=0:d={d:.3f}")
            elif eff.get("id") == "fade_out":
                d = max(0.1, min(_num(eff.get("params", {}).get("duration"), 1.0), src_dur / 2.0))
                chain.append(f"fade=t=out:st={max(0.0, src_dur - d):.3f}:d={d:.3f}")

        # the clip picture, then each caption PNG on top of it
        filters.append(f"[{i}:v]" + ",".join(chain) + f"[v{i}base]")
        current = f"v{i}base"
        caption_offset = sum(len(items) for items in captions[:i])
        for k, cap in enumerate(captions[i]):
            cap_input = caption_base + caption_offset + k
            enable = f"enable='between(t,{cap['start']:.3f},{cap['end']:.3f})'"
            filters.append(f"[{cap_input}:v]format=rgba,setpts=PTS-STARTPTS[cimg{i}_{k}]")
            filters.append(f"[{current}][cimg{i}_{k}]overlay=0:0:format=auto:{enable}[cap{i}_{k}]")
            current = f"cap{i}_{k}"
        # A final fps filter keeps the frame rate known for xfade between every kind of clip.
        filters.append(f"[{current}]fps={FPS},format=yuv420p[v{i}]")

        # ---- audio chain ----
        fade_in = fade_out = None
        for eff in clip.get("effects", []):
            if eff.get("id") == "fade_in":
                fade_in = max(0.1, min(_num(eff.get("params", {}).get("duration"), 1.0), src_dur / 2.0))
            elif eff.get("id") == "fade_out":
                fade_out = max(0.1, min(_num(eff.get("params", {}).get("duration"), 1.0), src_dur / 2.0))

        if has_audio:
            volume = max(0.0, min(3.0, _num(clip.get("audio_volume"), 1.0)))
            achain = [f"aformat=sample_fmts=fltp:sample_rates={SAMPLE_RATE}:channel_layouts=stereo"]
            if abs(speed - 1.0) > 1e-6:
                achain += _atempo_chain(speed)
            achain.append(f"volume={volume:.3f}")
            achain += ["apad", f"atrim=0:{src_dur:.3f}", "asetpts=N/SR/TB"]
            if fade_in:
                achain.append(f"afade=t=in:st=0:d={fade_in:.3f}")
            if fade_out:
                achain.append(f"afade=t=out:st={max(0.0, src_dur - fade_out):.3f}:d={fade_out:.3f}")
            filters.append(f"[{i}:a]" + ",".join(achain) + f"[a{i}]")
        else:
            filters.append(
                f"anullsrc=channel_layout=stereo:sample_rate={SAMPLE_RATE},"
                f"atrim=0:{src_dur:.3f},asetpts=N/SR/TB[a{i}]"
            )

    # add the caption PNG pictures as inputs after the clips
    for items in captions:
        for cap in items:
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{cap['duration']:.3f}", "-i", cap["png"]]

    # ---- join clips ----
    cur_v, cur_a = "v0", "a0"
    total = durations[0]
    for i in range(1, len(clips)):
        trans = transitions[i - 1]
        if trans:
            ttype = XFADE_TYPES.get(trans["type"], "dissolve")
            d = trans["duration"]
            offset = max(0.0, total - d)
            filters.append(f"[{cur_v}][v{i}]xfade=transition={ttype}:duration={d:.3f}:offset={offset:.3f}[vx{i}]")
            filters.append(f"[{cur_a}][a{i}]acrossfade=d={d:.3f}:c1=tri:c2=tri[ax{i}]")
            total = total + durations[i] - d
        else:
            filters.append(f"[{cur_v}][v{i}]concat=n=2:v=1:a=0[vx{i}]")
            filters.append(f"[{cur_a}][a{i}]concat=n=2:v=0:a=1[ax{i}]")
            total = total + durations[i]
        cur_v, cur_a = f"vx{i}", f"ax{i}"
    total = max(0.2, total)

    # ---- frame overlay (PNG with a clear middle, drawn over the whole video) ----
    input_index = len(clips) + caption_total
    if getattr(project, "frame", None) and os.path.isfile(project.frame):
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{total:.3f}", "-i", project.frame]
        filters.append(f"[{input_index}:v]scale={W}:{H},format=rgba,setpts=PTS-STARTPTS[frame]")
        filters.append(f"[{cur_v}][frame]overlay=0:0:format=auto:shortest=1[vframe]")
        cur_v = "vframe"
        input_index += 1

    # ---- music ----
    music_labels: list[str] = []
    if with_music and getattr(project, "music", None):
        for track in project.music:
            if not os.path.isfile(track.get("path", "")):
                continue
            start = max(0.0, _num(track.get("start"), 0.0))
            if start >= total - 0.1:
                continue
            volume = max(0.0, min(3.0, _num(track.get("volume"), 0.35)))
            fade_in = max(0.0, min(total - start, _num(track.get("fade_in"), 1.0)))
            fade_out = max(0.0, min(total - start, _num(track.get("fade_out"), 2.0)))
            loop = bool(track.get("loop", True))
            if loop:
                inputs += ["-stream_loop", "-1", "-t", f"{int(total + 2)}", "-i", track["path"]]
            else:
                inputs += ["-i", track["path"]]
            parts = [
                f"aformat=sample_fmts=fltp:sample_rates={SAMPLE_RATE}:channel_layouts=stereo",
                f"volume={volume:.3f}",
                f"atrim=0:{max(0.1, total - start):.3f}",
            ]
            if fade_in > 0.05:
                parts.append(f"afade=t=in:st=0:d={fade_in:.3f}")
            delay_ms = int(round(start * 1000))
            if delay_ms > 0:
                parts.append(f"adelay={delay_ms}|{delay_ms}")
            parts += ["apad", f"atrim=0:{total:.3f}", "asetpts=N/SR/TB"]
            if fade_out > 0.05:
                parts.append(f"afade=t=out:st={max(0.0, total - fade_out):.3f}:d={fade_out:.3f}")
            label = f"m{len(music_labels)}"
            filters.append(f"[{input_index}:a]" + ",".join(parts) + f"[{label}]")
            music_labels.append(label)
            input_index += 1

    if music_labels:
        mix_in = "".join(f"[{lbl}]" for lbl in [cur_a] + music_labels)
        filters.append(f"{mix_in}amix=inputs={len(music_labels) + 1}:duration=longest:normalize=0:dropout_transition=0,"
                       f"alimiter=limit=0.95:level=false,atrim=0:{total:.3f},asetpts=N/SR/TB[aout]")
        out_a = "aout"
    else:
        filters.append(f"[{cur_a}]alimiter=limit=0.95:level=false,atrim=0:{total:.3f},asetpts=N/SR/TB[aout]")
        out_a = "aout"

    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-nostats", "-progress", "pipe:1"]
    cmd += inputs
    cmd += ["-filter_complex", ";".join(filters)]
    cmd += ["-map", f"[{cur_v}]", "-map", f"[{out_a}]"]
    cmd += [
        "-c:v", "libx264", "-preset", preset, "-crf", str(int(crf)),
        "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "160k", "-ar", str(SAMPLE_RATE), "-ac", "2",
        "-movflags", "+faststart", "-t", f"{total:.3f}", out_path,
    ]
    return cmd, total, text_dir


def effect_filters_safe(effect: dict, ctx: dict) -> list[str]:
    from .effects import effect_filters
    try:
        return effect_filters(effect, ctx)
    except Exception:
        return []


# ----------------------------------------------------------------------------
# Run the export
# ----------------------------------------------------------------------------
def export_video(project, out_path: str, width: int, height: int, fps: int, crf: int, preset: str,
                 progress=None, cancel: threading.Event | None = None, with_music: bool = True,
                 clips_override: list[dict] | None = None) -> float:
    """Render the project. Returns the duration in seconds."""
    cmd, total, text_dir = build_export(project, out_path, width, height, fps, crf, preset,
                                        with_music=with_music, clips_override=clips_override)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    log_tail: list[str] = []
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1, encoding="utf-8", errors="replace", **subprocess_flags()
        )
        try:
            for line in proc.stdout:
                line = line.strip()
                if cancel is not None and cancel.is_set():
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    raise ExportCancelled()
                if line.startswith("out_time_ms="):
                    try:
                        seconds = int(line.split("=", 1)[1]) / 1_000_000.0
                        if progress:
                            progress(max(0.0, min(1.0, seconds / total)))
                    except ValueError:
                        pass
                elif line.startswith("progress=end"):
                    if progress:
                        progress(1.0)
                elif line and "=" not in line:
                    log_tail.append(line)
                    if len(log_tail) > 40:
                        log_tail.pop(0)
            proc.wait()
        finally:
            if proc.stdout:
                proc.stdout.close()
        if proc.returncode != 0:
            detail = "\n".join(log_tail[-12:]) or "No details from ffmpeg."
            raise paths.AppError("The export failed.\n\n" + detail)
        if not os.path.isfile(out_path) or os.path.getsize(out_path) < 1000:
            raise paths.AppError("The export finished but no video file was written.\n\n" + "\n".join(log_tail[-12:]))
        if progress:
            progress(1.0)
        return total
    finally:
        _cleanup_dir(text_dir)


def _cleanup_dir(folder: str) -> None:
    try:
        for name in os.listdir(folder):
            os.remove(os.path.join(folder, name))
        os.rmdir(folder)
    except OSError:
        pass


def draft_settings(project) -> tuple[int, int, int, int, str]:
    """Small, fast settings for the preview render."""
    scale = min(1.0, 540.0 / max(1, project.width))
    w = max(2, int(project.width * scale) // 2 * 2)
    h = max(2, int(project.height * scale) // 2 * 2)
    fps = min(24, project.fps)
    return w, h, fps, 30, "veryfast"
