# Research notes for Spa Promo Editor

Practical notes for this app. Sources are listed at the end.
Written for a Windows 10/11 computer that must work offline, with no cloud service.

---

## 1. Which stack to use?

**Decision: keep Python + PySide6 + ffmpeg. Do not rewrite.**

| Option | Installer size (approx.) | Notes for this app | Verdict |
| --- | --- | --- | --- |
| **PySide6 + ffmpeg** (current) | 140–220 MB with ffmpeg | Native Qt widgets, `QMediaPlayer` plays MP4 through Qt's FFmpeg backend, one Python process calls `ffmpeg.exe`, easy PyInstaller build, works offline | **Keep** |
| Electron + ffmpeg | 320–470 MB installed (Chromium is most of it) | Good `<video>` preview, but large and heavy for a shop laptop, and the Node side adds a second language | No |
| Tauri 2 + Rust + ffmpeg | 10–60 MB shell, but needs WebView2 and a Rust toolchain | Smallest installer, but the code is split over Rust/JS and every ffmpeg edge case needs a Rust wrapper. More work than it saves here | No |
| .NET WPF + FFmpeg | 60–120 MB self-contained | Very solid on Windows and easy MSI/EXE, but it is a full rewrite of 3000 lines of working Python UI | No |

Reasons to keep PySide6:

1. The timeline logic, project format, exporter and AI parser are already written and tested. A rewrite adds risk and no user value.
2. Qt Multimedia on Windows uses the **FFmpeg media backend** by default (Qt 6.8+/6.10+). Qt for Python ships `ffmpegmediaplugin` with `libavcodec`, `libavformat`, `libavutil`, `libswresample` and `libswscale` inside the wheel. A quick check:

   ```bash
   python -c "import PySide6, os; p=os.path.dirname(PySide6.__file__); print(p)"
   ls <p>/Qt/plugins/multimedia/     # libffmpegmediaplugin.so / ffmpegmediaplugin.dll
   ```
3. ffmpeg is called as a separate process. That keeps the graphics code out of Python, so a crash in ffmpeg cannot take the window down.
4. PyInstaller + Inno Setup gives a normal Windows installer with no extra runtime.

**What NOT to do:** do not try to draw video frames into Qt with `QImage` from a separate ffmpeg pipe. It is frame accurate but jittery and slow in Python. Use a small rendered draft file and `QMediaPlayer`, which is what the app now does.

---

## 2. Correct ffmpeg filter graphs

The whole export is one `ffmpeg` process with one `-filter_complex` graph. All clip pictures are normalised first. This is the part that most tutorials get wrong.

### 2.1 Trim

Use input seeking, then a duration limit. Put `-ss` before `-i` for speed, and keep the cut on a keyframe-safe re-encode:

```bash
ffmpeg -ss 3.5 -t 4.0 -i input.mp4 -c:v libx264 -c:a aac out.mp4
```

- `-ss` before `-i` is fast; ffmpeg still seeks accurately when re-encoding (`-accurate_seek`, on by default).
- After cutting, timestamps can start above zero. In a filter graph, reset them: `setpts=PTS-STARTPTS` for video, `asetpts=N/SR/TB` for audio.
- Do not combine `-ss` with `-copyts` here. It breaks the `xfade` timeline.

### 2.2 Normalise before concat / xfade

Both `concat` and `xfade` need the same size, pixel format, SAR, frame rate and timebase:

```text
[1:v]fps=30,scale=1280:720:force_original_aspect_ratio=decrease,
     pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,
     format=yuv420p[v1]
```

- `concat` says "all segments must start at timestamp 0" and "all corresponding streams must have the same parameters". Resolution must be converted explicitly.
- `xfade` errors look like:
  - `First input link main parameters (size ...) do not match ...`
  - `First input link main timebase (1/12288) do not match ...`
  - `First input link main frame rate (30/1) do not match the corresponding second input link xfade frame rate (1/0)`

  **We hit the last one** with a still-image stream (stills have no frame rate). The fix in this app is a final `fps=30` after every clip chain, including caption overlays:

  ```text
  ... ,fps=30,format=yuv420p[v0]
  ```

### 2.3 Join clips

Without a transition use `concat`:

```text
[v0][v1]concat=n=2:v=1:a=0[vx1]
[a0][a1]concat=n=2:v=0:a=1[ax1]
```

With a transition use `xfade` on video and `acrossfade` on audio. `xfade` never touches audio:

```text
[v0][v1]xfade=transition=dissolve:duration=0.6:offset=2.4[vx1]
[a0][a1]acrossfade=d=0.6:c1=tri:c2=tri[ax1]
```

- **Offset rule:** `offset = length of clip A - transition duration`, measured on the accumulated output for clip 3 and later:

  ```text
  offset(n+1) = (length of clips 1..n) - n * duration
  ```
  Our code keeps `total` and uses `offset = total - d`, then `total += dur - d`.
- A wrong offset does not always raise an error. If the offset is past the end of clip A, the transition never happens and clip B is dropped. If it is too early, the end of clip A is lost. Both still produce a "valid" MP4.
- `acrossfade` has no offset; it always overlaps the end of the first stream.
- Use the same `d` for both, or audio drifts by the difference at every join.

### 2.4 Slideshow with zoom/pan (Ken Burns)

Loop a still image, normalise to a 2x canvas, then `zoompan` on every frame:

```text
[3:v]fps=30,
     scale=2160:3840:force_original_aspect_ratio=increase,
     crop=2160:3840,
     zoompan=z='min(1+(1.15-1)*on/90,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=30,
     setsar=1,format=yuv420p
```

Input for that stream: `-loop 1 -t 3.0 -i photo.jpg`.

- `d=1` means "one output frame per input frame". With a looped still and `on` (output frame index) you get a smooth zoom. `on` counts frames, so the expression must use `frames = duration * fps`.
- Scale up first (2x) and let `zoompan` write the final size, or the zoom looks soft.
- `zoompan` resets SAR and frame rate. Add `setsar=1` and the final `fps` again.
- For pan: `x='(iw-iw/zoom)*on/FRAMES'`, `y` centred.
- `-loop 1 -t N` gives the still a real duration. Do not rely on the image demuxer default.

### 2.5 Colour effects

Use `eq`, `colorbalance`, `curves`, `hue`, `unsharp`, `boxblur`, `vignette`, `noise`.

```text
eq=brightness=0.10:contrast=1.15:saturation=1.20
colorbalance=rs=0.12:gs=0.02:bs=-0.10            # warm
curves=vintage,eq=saturation=0.82                # vintage
hue=s=0                                          # black and white
unsharp=5:5:1.2:5:5:0                            # sharpen
boxblur=luma_radius=6:luma_power=1               # blur
vignette=PI/5
noise=alls=10:allf=t
```

- `eq` values are multipliers except brightness, which is added: brightness range about -1..1, contrast/saturation 0..4.
- `boxblur` radius above ~30 is very slow at 1080p.
- Put colour filters before fades and captions, so a fade also fades the grade.

### 2.6 Text captions, and Hindi/Urdu

**Do not use `drawtext` for Hindi or Urdu.** This is the main finding:

- `drawtext` needs `--enable-libfreetype` and `--enable-libharfbuzz` just to exist. Many Windows builds (and the static builds we tested) have no `drawtext` at all: `No such filter: 'drawtext'`.
- Even with HarfBuzz, Devanagari has long-standing shaping bugs in `drawtext` (FFmpeg ticket #9200; the `subtitles` filter disables HarfBuzz on purpose). Half letters (`क्ष`), conjuncts and the `ि` matra come out in the wrong place, with exit code 0 and no warning.
- Windows ships **Nirmala UI as `Nirmala.ttc`**, not `Nirmala.ttf`; code that looks for the `.ttf` name finds nothing. On top of that, a non-ASCII path can fail FreeType on Windows.
- Text must break between words, not inside a word: naive wrapping shows `वास्तव|िक`.

**What this app does instead (and why):** it draws each caption with Qt into a transparent PNG, then overlays it:

```python
# textrender.py: Qt with HarfBuzz shaping, bundled fonts, word wrap
image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
image.fill(Qt.transparent)
painter.setFont(QFont("Noto Sans Devanagari", pixel_size, QFont.Bold))
painter.drawText(rect, Qt.AlignHCenter | Qt.TextWordWrap, body)
image.save(png, "PNG")
```

```text
[2:v]format=rgba,setpts=PTS-STARTPTS[cimg2_0];
[cap2_0][cimg2_0]overlay=0:0:format=auto:enable='between(t,2.5,4.5)'[vout]
```

Benefits: works with every ffmpeg build, no font path trouble, correct Hindi/Urdu joining, and a soft box + outline that are easy to style. Cost: one extra input per caption, and captions are pictures, not editable text in the MP4 (the project file keeps the text).

Result verified in this repo: the frame `frame-hindi.png` (removed after the check) showed `बुक करें / अभी शुरू करें` with joined letters and the correct matra placement.

If a build must use `drawtext` anyway: `-vf "drawtext=fontfile='C\:/Windows/Fonts/Nirmala.ttc':textfile=cap.txt:..."`, keep the text in a UTF-8 file (`textfile`, never inline), escape `:` in paths, and check one frame by eye — errors are silent.

### 2.7 Audio mixing: volume and fades

Per clip, force a common audio format, pad / trim to the picture length, and fade:

```text
[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,
     volume=1.0,apad,atrim=0:3.000,asetpts=N/SR/TB,
     afade=t=in:st=0:d=0.8,afade=t=out:st=2.2:d=0.8[a0]
```

A clip without sound gets silence of the same length so `concat` stays happy:

```text
anullsrc=channel_layout=stereo:sample_rate=48000,atrim=0:3.000,asetpts=N/SR/TB[a1]
```

Music is delayed, faded, trimmed and mixed:

```text
[4:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,
     volume=0.35,atrim=0:7.9,afade=t=in:st=0:d=1.0,
     adelay=1000|1000,apad,atrim=0:8.9,asetpts=N/SR/TB,
     afade=t=out:st=6.9:d=2.0[m0];
[ax2][m0]amix=inputs=2:duration=longest:normalize=0:dropout_transition=0,
          alimiter=limit=0.95,atrim=0:8.9[aout]
```

- `amix` with `normalize=0` keeps the set volumes. With the default `normalize=1` every track gets quieter as tracks are added.
- `adelay=1000|1000` is one value per channel (ms), not a single value for stereo.
- Add `alimiter` after the mix, or a loud clip plus a loud song clips into distortion.
- Loop music with `-stream_loop -1 -t <total+2> -i song.mp3`, then trim in the filter. Do not omit `-t`; a looping input with no limit makes ffmpeg read forever.
- Fade-out must start at `total - fade`, measured after padding, or the tail is silent.

### 2.8 Speed change

Video: `setpts=PTS/2.0` (double speed), `setpts=PTS/0.5` (half speed).
Audio: `atempo` accepts 0.5–2.0 per instance, so chain it:

```python
def atempo_chain(speed):        # 0.25x .. 4x
    parts = []
    while speed > 2.0: parts.append("atempo=2.0"); speed /= 2.0
    while speed < 0.5: parts.append("atempo=0.5"); speed /= 0.5
    if abs(speed - 1.0) > 1e-6: parts.append(f"atempo={speed:.4f}")
    return parts
```

- Keep audio and video lengths equal: after `atempo`, `apad` and `atrim=0:<new length>`.
- Clip length in the timeline becomes `(out - in) / speed`. The transition limit uses that length.
- Avoid `-filter:v setpts` with `-r` alone; that copies/drops frames and looks stuttery.

### 2.9 H.264 + AAC MP4 for social media

```bash
ffmpeg -y -i ... -filter_complex "..." \
  -map "[vout]" -map "[aout]" \
  -c:v libx264 -preset medium -crf 23 -pix_fmt yuv420p -profile:v high -r 30 \
  -c:a aac -b:a 160k -ar 48000 -ac 2 \
  -movflags +faststart -t 8.9 out.mp4
```

- `-pix_fmt yuv420p` matters: phones and browsers do not play `yuv444p` or `yuvj420p` in many players.
- `+faststart` moves the index to the front, so social platforms can start reading before the full upload.
- Vertical 9:16 = 1080x1920, square = 1080x1080. Keep even dimensions (`x - x % 2`); odd sizes break yuv420p.
- CRF 20 high, 23 balanced, 28 small. `preset` trades time for size; `ultrafast` is right for drafts.
- FFmpeg progress: `-progress pipe:1 -nostats`, read `out_time_ms=` lines (microseconds) and divide by the expected duration.

---

## 3. Smooth preview inside the app

The app is a "render-based" editor: the timeline is a filter graph, not a live compositor. Two realistic options:

1. **Draft render + embedded `QMediaPlayer`** (chosen).
   - Render a small file (540 px wide, 24 fps, CRF 30, `ultrafast`) to a temp folder, then play it in the window.
   - Measured in this container: a 9 s, 3-clip project with effects, captions, transitions and music rendered as a 540x960 draft in a few seconds, and `QMediaPlayer` played it (status `BufferedMedia`, position advanced 2.4 s in 2.5 s).
   - Add a project fingerprint so an unchanged edit does not render twice, and an "out of date" label after an edit.
   - Render to `preview.part.mp4` and `os.replace()` on success. Qt then never opens a half-written file.
2. **Proxy files per source clip** (not added yet). Convert each imported clip to a small all-intra MPEG-4/MJPEG proxy (`-g 1`) once, then seek in the proxy instead of the original. This is what real editors do (e.g. FrameDeck uses all-intra MJPEG proxies). It gives instant scrubbing, but needs a real timeline player and a proxy cache. Too much for this app now.

Not realistic now: frame-accurate scrubbing through the `-filter_complex` graph, because each seek restarts ffmpeg and caption/text rendering. A draft render plus "preview from playhead" covers the need.

Fallback: if Qt Multimedia cannot load (missing codecs, broken deployment), open the draft MP4 in the system player with `QDesktopServices.openUrl`. That path also helps Sam when a codec is odd.

Packaging note from the field: PyInstaller does not always collect the Qt multimedia backend plugin and its FFmpeg DLLs. Then the preview is black while export still works, because export uses `ffmpeg.exe`. The spec must add `PySide6.QtMultimedia`/`QtMultimediaWidgets` and the build script must verify the plugin folder exists (see §4).

---

## 4. Packaging

### PyInstaller vs Nuitka

- **PyInstaller (chosen):** onedir build, hooks for Qt are mature, one spec file, fast iteration. Add `--noconsole`, bundle `ffmpeg.exe`, `ffprobe.exe`, `assets/` and `README.md`.
- **Nuitka:** compiles Python to C, starts a little faster and is harder to decompile, but Qt plugin/data collection needs more manual flags, builds take 10–30 minutes on Windows, and every PySide6 upgrade can break the build. Not worth it for one app.

Expected sizes (64-bit Windows, PyInstaller onedir before compression):
- PySide6 runtime part used here: about 80–120 MB.
- gyan.dev `ffmpeg-release-essentials` (two static exes): about 180 MB unpacked.
- app code, fonts, README: under 2 MB.
- Installer with LZMA2 (Inno Setup): about 70–110 MB. Installed folder: about 250–320 MB.

### Spec essentials

```python
# SpaPromoEditor.spec (excerpt)
hiddenimports = [
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
    "video_editor.captions", "video_editor.preview", "video_editor.textrender",
]
binaries = [("ffmpeg/ffmpeg.exe", "ffmpeg"), ("ffmpeg/ffprobe.exe", "ffmpeg")]
datas = [("assets", "assets"), ("README.md", "."), ("licenses", "licenses")]
```

Then verify after the build:

```bat
if not exist "dist\SpaPromoEditor\_internal\PySide6\Qt\plugins\multimedia" (
  echo ERROR: Qt multimedia plugin missing. Check the PyInstaller Qt hooks.
)
if not exist "dist\SpaPromoEditor\_internal\ffmpeg\ffmpeg.exe" echo ERROR: ffmpeg missing
```

`paths.py` must look for ffmpeg in `sys._MEIPASS` too, and for data files (fonts, README) in `_MEIPASS` when frozen, because PyInstaller 6 puts `datas`/`binaries` under `_internal`.

Inno Setup: `PrivilegesRequired=lowest` (per-user install, no admin prompt), `Compression=lzma2`, a desktop shortcut, and the `licenses/` folder included. Run the built `.exe` from a clean Windows VM before sending it to Sam.

### ffmpeg licensing (important, but simple)

- FFmpeg is LGPL-2.1+ by default. With `--enable-gpl` (needed for libx264 H.264 encoding) the build becomes **GPL v2+/v3**.
- gyan.dev Windows builds are **GPLv3**, static, and include libx264. The app calls `ffmpeg.exe` as a **separate process**, which is the usual way to ship a GPL tool next to your own program. FFmpeg's own licence still applies to that binary.
- Practical compliance for this app:
  - keep a `licenses/` folder with the FFmpeg licence text and a note on which build it is;
  - ship or link the exact FFmpeg source for the binary you bundle (gyan.dev publishes the source next to the build);
  - do not claim FFmpeg is yours;
  - if the app ever becomes closed-source paid software, switch to an LGPL build (no `--enable-gpl`). Then H.264 encoding needs another encoder path (or an LGPL-friendly build), and you must keep the libraries replaceable.
- H.264 itself has patent pools (Via LA). Small free apps usually rely on the platform/OS licences, but a paid product should get advice.
- The fonts bundled here are DejaVu (free licence) and Noto Sans Devanagari (SIL OFL). Keep their licence files in `assets/` / `licenses/`.

---

## 5. Local AI on a normal Windows PC

### 5.1 Plain-English edit panel

A local LLM is possible but heavy: a 7B model needs 4–8 GB of RAM/VRAM and adds a 4 GB download. For a fixed set of editing commands, a **typed grammar / rule parser is more reliable, testable and instant**. Current design (improved from the first version):

1. Parse the sentence into a **plan**: a list of actions with a future-tense label ("I will trim the last clip to reach 30 s").
2. Show the plan in the panel. Sam can click **Explain** first; nothing changes yet.
3. **Apply** runs the same actions and returns what actually happened, with any notes the parser could not use.
4. Every action is a plain Python function over the project dict. That makes it testable without ffmpeg.

Grammar ideas that paid off (all covered now): units (`30s`, `30 seconds`, `1:30`), `mm:ss`, "this clip" vs "all clips", "first/last N seconds", "photos 3 seconds each", "start the song at 5 seconds", "volume 40%", "1.5x", "without music" negation, quoted caption text, position words, and a fallback message listing what it can do.

If a model is added later, keep the parser as the fast path and use the model only for `intent -> JSON plan`, with the same action layer.

### 5.2 Speech-to-text auto captions with faster-whisper

Measured figures:

| Model (int8, CPU) | Download | RAM | Speed on normal CPU |
| --- | --- | --- | --- |
| `base` | ~145 MB | ~350–450 MB | ~7–15x faster than real time on a desktop; ~1.5–3x on a weak laptop |
| `small` | ~480 MB | ~650–700 MB | ~2.5–5x faster than real time on a desktop; about 0.5–0.6x real time on a busy laptop (30–35 s per 60 s clip) |

Official faster-whisper README: `small` int8, 8 threads, i7-12700K, 13 minutes of audio in 1 min 42 s (7.6x), 1.5 GB RAM. Laptop tests: `small.en` 30–35 s per 60 s clip.

- CPU only is fine for `base`; `small` is usable but slower. A GPU (CUDA) is only worth it for `medium`/`large` or long videos.
- CTranslate2 needs AVX2 on x86-64. Any CPU from about 2013 onward has it; check with `python -c "import ctranslate2"` after install.
- First run downloads the model from Hugging Face. After that it is fully offline.
- Install is optional and heavy (~120 MB of Python packages + model): keep it out of the default setup, offer `SETUP_CAPTIONS.bat`.
- Use `vad_filter=True` to skip silence, `word_timestamps=True` for tighter caption timing, and cut segments into short two-line captions.
- Hindi and Urdu: Whisper handles both; set `language="hi"` or `"ur"` if auto-detect picks the wrong one. Urdu is RTL — Qt's text renderer shapes it, but the caption PNG stays LTR-positioned, which is correct for a centred caption.
- Expect mistakes on shop names and local slang. The captions are added as normal editable text overlays, so Sam can fix them.

GPU: not needed. If added later: NVIDIA + CUDA 12 + cuDNN 9, `device="cuda"`, `compute_type="float16"`.

---

## 6. Music licensing (short, not legal advice)

- **Personal** use of platform music libraries is different from **business** use. Sam's videos promote his booking website, so they are commercial.
- **Instagram/Facebook:** the licensed music library is for personal, non-commercial posts; some business accounts cannot use it. Meta's Sound Collection is royalty-free and allowed for commercial posts. Business posts with commercial songs can be muted or blocked.
- **TikTok:** business accounts only get the Commercial Music Library (CML), and CML sounds are licensed for use **inside TikTok only**. Posting the same file on Instagram or YouTube needs separate rights.
- **YouTube:** the Audio Library is copyright-safe; Content ID will claim commercial songs in the uploaded MP4 and can mute or monetise it.
- **Practical advice for Sam:** use songs he has a licence for, royalty-free tracks (Meta Sound Collection, YouTube Audio Library, paid libraries), or music the salon owns. Keep proof of the licence. For a paid Hindi/Pakistani song, buy a sync licence from the rights holder.
- The app is a tool. It cannot license music, and it should not strip audio to dodge Content ID.

The in-app Help already says to use music he has the right to use. Keep that text.

---

## 7. Legal and ethical limits (unchanged)

The app will not add and will not pretend to have:

- automatic downloading of videos or images from other salons' social media pages;
- watermark, logo or burned-in text removal from other people's footage.

Only clearly labelled **manual** tools exist for Sam's own footage: **Crop edges (manual)** and **Cover an area (manual)**. They cut the frame or put a solid box over an area, and they change the picture for everyone, not just on one platform.

---

## 8. What changed in the app because of this research

| Finding | Change |
| --- | --- |
| Qt's FFmpeg backend plays our MP4s; draft render is fast enough | Preview now caches a draft by project fingerprint, shows "out of date", renders atomically, and can preview from the playhead. Fallback to the system player |
| Text shaping breaks with `drawtext`; ffmpeg builds vary | Captions are drawn with Qt to PNG and overlaid (already done in v1, confirmed by this research) |
| PyInstaller misses Qt multimedia plugins and data paths | New `SpaPromoEditor.spec`, post-build checks, `_MEIPASS` aware `paths.py`, bundled ffmpeg |
| Setup needs to fail clearly | `SETUP_WINDOWS.bat` checks Python version, PySide6 import and ffmpeg execution, and prints the exact next step |
| Rule parser is reliable and testable; model overkill | Parser rewritten to a plan/apply design with more instructions and an Explain step |
| faster-whisper `base`/`small` int8 is usable on CPU | Optional auto-caption module, off by default, with cancel, model choice and clear download note |
| GPL ffmpeg builds need licence care | `licenses/` folder and README notes; app still calls ffmpeg as a separate program |

---

## Sources

- Qt Multimedia overview and FFmpeg backend: <https://doc.qt.io/qt-6/qtmultimedia-index.html>
- Qt for Python multimedia: <https://doc.qt.io/qtforpython-6/PySide6/QtMultimedia>
- FFmpeg xfade documentation and offset rule: <https://trac.ffmpeg.org/wiki/Xfade>
- FFmpeg concat filter requirements: <https://ffmpeg.org/ffmpeg-filters.html#concat>
- xfade chaining formula and audio drift: <https://dev.to/aivideogt/ffmpeg-xfade-measured-a-wrong-offset-silently-dropped-a-whole-clip-and-audio-ended-up-1-second-4k49>
- acrossfade reference: <https://ffmpeg.org/ffmpeg-filters.html#acrossfade>
- drawtext requirements and shaping: <https://ffmpeg.org/ffmpeg-filters.html#drawtext>
- Devanagari shaping bug: <https://trac.ffmpeg.org/ticket/9200>, <https://harfbuzz/harfbuzz/issues/1654>
- Nirmala UI is `Nirmala.ttc` on Windows 11: <https://github.com/kajisho5/ffmpeg-skill/issues/339>
- PyInstaller Qt multimedia hook: <https://github.com/pyinstaller/pyinstaller/blob/develop/PyInstaller/hooks/hook-PySide6.QtMultimedia.py>
- Qt multimedia plugin + FFmpeg DLL deployment failure: <https://github.com/Euro-Office/DesktopEditors/issues/280>
- FFmpeg licence and compliance checklist: <https://ffmpeg.org/legal.html>
- gyan.dev builds are GPLv3: <https://www.gyan.dev/ffmpeg/builds>
- faster-whisper speed table: <https://github.com/SYSTRAN/faster-whisper>
- faster-whisper CPU measurements: <https://aivideoeditingflows.com/tests/faster-whisper-captions>
- TikTok commercial music: <https://support.tiktok.com/en/business-and-creator/creator-and-business-accounts/commercial-use-of-music-on-tiktok>
- Instagram licensed music: <https://help.instagram.com/402084904469945>
- Facebook music guidelines: <https://www.facebook.com/legal/music_guidelines>
- YouTube Audio Library: <https://support.google.com/youtube/answer/3376882>
- Electron vs Tauri size/memory: <https://gethopp.app/blog/tauri-vs-electron>, <https://betterstack.com/community/guides/scaling-nodejs/tauri-vs-electron-vs-deno-vs-electrobun>
- Proxy-based preview design example: <https://github.com/Shawn-0101/FrameDeck>
