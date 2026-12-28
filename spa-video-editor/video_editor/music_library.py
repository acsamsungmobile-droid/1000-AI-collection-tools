"""Find music in the user's own folders.

The app never downloads songs. It scans a folder the user picks, reads the file
names, and suggests tracks for a mood (relaxing, party, romantic, desi, ...).
"""

from __future__ import annotations

import os

from .model import AUDIO_EXTS

MOODS: list[tuple[str, str]] = [
    ("Any music in the folder", "any"),
    ("Relaxing / spa", "relax"),
    ("Party / Bhangra", "party"),
    ("Punjabi / Hindi / desi beat", "desi"),
    ("Love / soft", "romantic"),
    ("Devotional / calm chant", "devotional"),
    ("Energetic / gym", "energetic"),
]

MOOD_KEYWORDS: dict[str, list[str]] = {
    "relax": ["relax", "spa", "calm", "soft", "zen", "ambient", "sleep", "meditat", "slow", "peace", "massage", "nature", "flute", "sitar"],
    "party": ["party", "bhangra", "dhol", "dance", "club", "beat", "remix", "dj", "celebration", "wedding", "jaimala", "dancefloor"],
    "desi": ["hindi", "punjabi", "bollywood", "desi", "india", "indian", "pakistan", "pakistani", "bhangra", "gurbani", "kavita", "song"],
    "romantic": ["love", "romantic", "pyaar", "dil", "mohabbat", "ishq", "tender", "piano", "heart"],
    "devotional": ["bhakti", "devotion", "mantra", "om", "waheguru", "gurbani", "aarti", "shanti", "temple", "prayer", "naat", "qawwali"],
    "energetic": ["energy", "energetic", "gym", "workout", "fast", "power", "pump", "running", "sport", "rock"],
}

MAX_SCAN = 4000


def mood_tags(name: str) -> list[str]:
    """Moods a file name suggests, from its words."""
    lower = name.lower()
    tags: list[str] = []
    for mood, words in MOOD_KEYWORDS.items():
        if any(word in lower for word in words):
            tags.append(mood)
    return tags


def scan_folder(folder: str, mood: str = "any", limit: int = 40) -> list[dict]:
    """Audio files in a folder that fit a mood, best matches first.

    Only file names are read. No audio is opened or downloaded.
    """
    if not folder or not os.path.isdir(folder):
        return []
    found: list[dict] = []
    scanned = 0
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in sorted(dirs) if not d.startswith(".")][:40]
        for name in sorted(files):
            if os.path.splitext(name)[1].lower() not in AUDIO_EXTS:
                continue
            scanned += 1
            if scanned > MAX_SCAN:
                break
            tags = mood_tags(os.path.splitext(name)[0])
            if mood != "any" and mood not in tags:
                continue
            found.append({
                "path": os.path.join(root, name),
                "name": name,
                "tags": tags,
            })
        if scanned > MAX_SCAN:
            break
    wanted = MOOD_KEYWORDS.get(mood, [])
    def score(item: dict) -> tuple:
        lower = item["name"].lower()
        hits = sum(1 for word in wanted if word in lower)
        return (-hits, -len(item["tags"]), lower)
    found.sort(key=score)
    limit = max(1, int(limit))
    return found[:limit]


def format_tags(tags: list[str]) -> str:
    return ", ".join(tags) if tags else "no mood tag"
