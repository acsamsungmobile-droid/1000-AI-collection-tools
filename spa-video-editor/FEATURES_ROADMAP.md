# Spa Promo Editor - feature research and roadmap

This file lists what was added in version 1.3, what could be added next, and
what this app will not do (and why). It is written for the owner and for a helper
who builds the Windows version.

---

## 1. What this version adds

| Feature | Where | Notes |
| --- | --- | --- |
| Trim bar (drag the ends to trim, drag the line to move the playhead) | Timeline | One undo step per drag |
| Promo templates | Left panel | 30 s spa reel, 15 s quick, 40 s calm story, 20 s square offer |
| More looks, mirror flip, more transitions | Effects / Clip tab | Rose glow, Golden hour, Ocean fresh, Soft matte, High contrast, Mirror flip; slide right/down, wipe right/up, circle close, smooth right |
| Text styles | Text dialog | Classic, Outline only, Gold, Rose, Mint, Big bold |
| More AI sentences | AI edit | Trim all videos, mirror, new looks, gold/outline text, slide/wipe/fade-to-white, remove all effects/text, templates |
| Brand outro | Export tab | Your own company video plays once at the end of export and preview |
| Frame overlay | Export tab | PNG frame with a clear middle, stretched over the whole video |
| Music folder search | Music tab | Pick a mood, choose a folder with your own songs, the app suggests tracks from file names and adds the one you pick |
| Optional custom AI API | AI edit | OpenAI-compatible address/model/key. Used only when the local parser cannot read a sentence. The answer is checked by the local rules |
| One-click Windows build | build_windows.bat | Builds the .exe, runs the self-test, installs Inno Setup with winget if missing, builds the installer |

---

## 2. What this app will not do

These items were requested but are not in this app, on purpose:

- **No automatic search or download from Instagram, Facebook or TikTok.**
  Other salons' photos and videos belong to them. Platform rules also forbid
  scraping and re-posting. The app only uses files you import from your own computer.
- **No automatic removal of watermarks, logos, text or icons from other people's videos.**
  The only cleanup tools are the clearly labelled manual ones: Crop edges (manual)
  and Cover an area (manual). Use them only on your own footage.

If a salon gives you written permission (or you work for them), download their files
by hand and import them like any other file.

---

## 3. Free AI that works offline on a normal Windows PC

| Need | Free tool | Size | Needs GPU? | Status in the app |
| --- | --- | --- | --- | --- |
| Sentence reading for the edit panel | The built-in rule parser | 0 MB | No | Built in, works offline |
| Speech to text captions | faster-whisper Base | about 145 MB | No | Built in, optional setup |
| Better speech to text | faster-whisper Small | about 480 MB | No | Built in, optional setup |
| Smart sentence reading | Any local model through Ollama or LM Studio (OpenAI-compatible) | 2-8 GB | Not for 3B-8B models | Supported through the optional custom API |
| Free cloud models | Any free-tier OpenAI-compatible API (for example a free model name from OpenRouter/Groq) | 0 MB | No | Supported through the optional custom API |
| Photo animation | Built-in zoom in, zoom out, pan left, pan right | 0 MB | No | Built in |

Notes:
- A GPU is not needed for captions or the rule parser. A local language model
  runs on a normal CPU but is slower; a free cloud API is faster if you have internet.
- The custom API key stays on this computer in the app data folder. Never share it.
- Use `Test connection` in the custom API window before you rely on it. The test runs in a
  background thread, so the window stays usable. Each error (bad key, bad model, busy free
  tier, timeout, no internet) has its own plain message.
- Setup steps for Ollama, LM Studio, OpenRouter, Groq and OpenAI are in `CUSTOM_AI_SETUP.md`
  and inside the dialog under `Show setup steps`.

### Why there is no built-in "photo to video" AI generator
Free image-to-video models (for example Stable Video Diffusion) need a strong NVIDIA
card with 8 GB or more video memory, and each clip takes minutes. That breaks the
rule of running on a lower-end PC. The safe, fast solution is the built-in photo
motion (Ken Burns zoom and pan), which works on every PC. If you still want AI
image-to-video, use a free online tool by hand and import the result.

---

## 4. Ideas for the next versions (most useful first)

### Editing
1. **Trim by numbers on the trim bar** - show In and Out while dragging.
2. **More templates** - save your own project as a template (for example "Diwali offer").
3. **Watermark for your own footage** - put your own logo on your own videos (a text or PNG overlay with opacity and corner).
4. **Split screen and collage** - two clips side by side, or 2x2 photo grid.
5. **Emoji and sticker library** - small drawings and symbols drawn with code (stars, sparkles, hearts) so Hindi text stays correct.
6. **More frame overlays** - a simple frame builder: corner style, border width and colour.
7. **Beat markers** - mark the music beat so cuts and transitions land on it.
8. **Auto speed ramp** - slow motion on a chosen part of a clip.
9. **Colour correction with a preview image** - show a before/after picture in the Effects tab.
10. **Multiple scenes** - a short intro, body and outro with separate settings.

### Music
11. **Music library tags file** - a small text file next to your songs to set mood by hand.
12. **Volume ducking** - lower the music automatically while a person speaks.
13. **Music preview button** - play 5 seconds of the song before you add it.

### Output
14. **One export, many shapes** - make vertical, square and landscape in one click.
15. **Subtitle (SRT) export** - use the captions for YouTube or Facebook upload.
16. **Batch export** - export several saved projects one after another.
17. **Thumbnail image** - save a cover image from a chosen frame.

### Speed and low-end PCs
18. **Preview quality setting** - 360 px draft for very old PCs.
19. **Clear preview cache button** - free disk space.
20. **Pause heavy work** - stop the preview render when the window is hidden.

### Packaging
21. **Silent installer updates** - one command to build and sign the setup file.
22. **32-bit check** - friendly message on a 32-bit Windows.

---

## 5. Resource rules used in the code (keep these)

- Draft preview renders at 540 px wide, 24 fps, CRF 30, veryfast preset.
- Drafts are cached by a fingerprint, so an unchanged edit is not rendered twice.
- Captions use CPU int8 with at most `min(8, cpu_count // 2)` threads.
- Thumbnails are pooled and small (240 px wide).
- ffmpeg runs as a separate process. "Stop" ends it, and the text picture folder is removed.
- Each machine-wide ffmpeg job is one process; do not start two exports at once.
- The bundled app adds about 250-350 MB (Qt + ffmpeg). Memory while editing is
  usually 150-300 MB; an export adds ffmpeg (about 200-500 MB).

---

## 6. Legal and privacy limits (do not change)

- Only use files you own or have permission to use.
- Only use music you have a licence for. Platform music libraries are usually for
  personal posts only. Keep proof of your licence.
- Do not download other businesses' social media content. Do not remove watermarks,
  logos or burned-in text from other people's footage.
- Custom API: the sentence text you type in the AI box goes to the API you configure.
  Nothing else is sent. The app has no telemetry.
