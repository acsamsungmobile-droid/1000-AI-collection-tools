"""Optional auto captions from speech.

Uses faster-whisper on the CPU. The package is optional and heavy, so the app
checks for it and shows how to install it. Everything runs offline after the
one-time model download.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import threading

from . import paths

MODELS = [
    ("Base - fast (145 MB)", "base"),
    ("Small - better (480 MB)", "small"),
]

LANGUAGES = [
    ("Detect the language automatically", None),
    ("English", "en"),
    ("Hindi", "hi"),
    ("Urdu", "ur"),
]

INSTALL_HINT = (
    "Auto captions need one extra free package: faster-whisper.\n\n"
    "On Windows, double-click SETUP_CAPTIONS.bat one time.\n"
    "Then open the app again.\n\n"
    "The first caption run downloads a speech model (about 145 MB for Base).\n"
    "After that it works offline. No GPU is needed."
)


class CaptionCancelled(Exception):
    pass


def _windows_hidden() -> dict:
    if os.name == "nt":
        return {"creationflags": 0x08000000}
    return {}


def availability() -> tuple[bool, str]:
    """Is the optional speech package installed?"""
    try:
        import faster_whisper  # noqa: F401
    except Exception:
        return False, INSTALL_HINT
    return True, "faster-whisper is installed."


def cache_dir() -> str:
    folder = os.path.join(paths.work_dir(), "whisper-models")
    os.makedirs(folder, exist_ok=True)
    return folder


def extract_audio(path: str, out_wav: str, cancel: threading.Event | None = None) -> float:
    """Write 16 kHz mono WAV for the speech model. Returns the length in seconds."""
    ffmpeg, ffprobe = paths.find_tools()
    info = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True, **_windows_hidden(),
    )
    try:
        duration = float(info.stdout.strip().splitlines()[0])
    except (IndexError, ValueError):
        duration = 0.0

    proc = subprocess.Popen(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", path,
         "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", out_wav],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, **_windows_hidden(),
    )
    while proc.poll() is None:
        if cancel is not None and cancel.is_set():
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            raise CaptionCancelled()
        try:
            proc.wait(timeout=0.2)
        except subprocess.TimeoutExpired:
            continue
    if proc.returncode != 0 or not os.path.isfile(out_wav):
        detail = (proc.stderr.read() if proc.stderr else "") or "ffmpeg could not read the sound."
        raise paths.AppError("Could not read the speech from this clip.\n\n" + detail[-500:])
    return duration


def read_wav_mono16(path: str):
    """Read our 16 kHz mono PCM WAV to a float32 array.

    faster-whisper normally decodes with PyAV, and some PyAV releases break it.
    Reading the WAV ourselves keeps captions working with every version.
    """
    import wave

    import numpy as np

    with wave.open(path, "rb") as handle:
        frames = handle.readframes(handle.getnframes())
        channels = handle.getnchannels()
    audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    return audio


def transcribe(path: str, model_size: str = "base", language: str | None = None,
               progress=None, cancel: threading.Event | None = None) -> tuple[list[dict], dict]:
    """Speech to text. Returns (segments, info). Segments are plain dicts."""
    from faster_whisper import WhisperModel  # optional package

    temp_dir = tempfile.mkdtemp(prefix="spa_speech_", dir=paths.temp_dir())
    wav = os.path.join(temp_dir, "speech.wav")
    try:
        duration = extract_audio(path, wav, cancel=cancel)
        audio = read_wav_mono16(wav)
        if progress:
            progress(2)
        model = WhisperModel(
            model_size,
            device="cpu",
            compute_type="int8",
            download_root=cache_dir(),
            cpu_threads=max(1, min(8, (os.cpu_count() or 4) // 2)),
        )
        segments_iter, info = model.transcribe(
            audio,
            language=language,
            beam_size=5,
            vad_filter=True,
            condition_on_previous_text=False,
        )
        total = float(getattr(info, "duration", 0.0) or duration or 1.0)
        results: list[dict] = []
        for segment in segments_iter:
            if cancel is not None and cancel.is_set():
                raise CaptionCancelled()
            text = str(segment.text or "").strip()
            if text:
                results.append({
                    "start": float(segment.start),
                    "end": float(segment.end),
                    "text": text,
                })
            if progress:
                progress(min(99, int(4 + 94 * min(1.0, float(segment.end) / max(0.1, total)))))
        return results, {
            "language": str(getattr(info, "language", language or "")),
            "duration": total,
        }
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# Caption text shaping (tested without a model)
# ---------------------------------------------------------------------------
def split_words(text: str, max_chars: int) -> list[str]:
    """Break a line between words only, never inside a word."""
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = (current + " " + word).strip()
        if current and len(candidate) > max_chars:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def segments_to_texts(segments: list[dict], max_chars: int = 38, max_lines: int = 2,
                      min_show: float = 1.0, max_show: float = 6.0) -> list[dict]:
    """Turn speech segments into short two-line text overlays."""
    overlays: list[dict] = []
    for segment in segments:
        words = str(segment.get("text", "")).split()
        if not words:
            continue
        start = max(0.0, float(segment.get("start", 0.0)))
        end = max(start + min_show, float(segment.get("end", start + 1.0)))
        end = min(end, start + max_show)

        chunks: list[list[str]] = []
        chunk: list[str] = []
        limit = max_chars * max_lines
        for word in words:
            if chunk and len(" ".join(chunk + [word])) > limit:
                chunks.append(chunk)
                chunk = [word]
            else:
                chunk.append(word)
        if chunk:
            chunks.append(chunk)

        total_words = sum(len(c) for c in chunks) or 1
        cursor = start
        for words_chunk in chunks:
            share = (end - start) * (len(words_chunk) / total_words)
            chunk_start = cursor
            chunk_end = min(end, max(chunk_start + min_show, chunk_start + share))
            cursor = chunk_end
            body = "\n".join(split_words(" ".join(words_chunk), max_chars))
            overlays.append({
                "text": body,
                "position": "Bottom",
                "size": 4.2,
                "start": round(chunk_start, 2),
                "duration": round(max(0.6, chunk_end - chunk_start), 2),
                "color": "white",
                "box": True,
            })
    return overlays


def speech_length(segments: list[dict]) -> float:
    if not segments:
        return 0.0
    return max(float(s.get("end", 0.0)) for s in segments)
