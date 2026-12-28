# Spa Promo Editor

A simple Windows video editor for short promo videos of massage salons, spa centres and similar places.
It works offline. Import your own videos and photos, make a vertical or square video, add your own
song, and export an MP4 for Reels, Shorts, TikTok or Facebook.

Made with Python, PySide6 (the window library) and ffmpeg (the video engine).
The technical reasons behind the design are in [RESEARCH_video_editor.md](RESEARCH_video_editor.md).

![The app](docs/app-screenshot.png)

---

## Ready-to-run download (no setup)

If you got `SpaPromoEditor-Windows.zip` (or downloaded it from the
[Actions page](https://github.com/acsamsungmobile-droid/1000-AI-collection-tools/actions)):

1. Save the zip to your computer.
2. Right-click it and choose **Extract All**.
3. Open the new folder.
4. Double-click **SpaPromoEditor.exe**. The editor opens.

No Python, no setup, no downloads. Windows may show a blue "Windows protected
your PC" screen the first time: click **More info**, then **Run anyway**. The app
is not code-signed, so Windows warns once.

If you only have the source folder, use the setup below.

## What you need (Windows 10 or 11)

- Python 3.10 or newer (3.12 is best)
- Internet for the one-time setup only (Python packages, ffmpeg and the caption model)
- After setup, the app runs fully offline

## Setup (one time)

1. Install Python from <https://www.python.org/downloads/windows/>.
   In the installer, tick **Add python.exe to PATH**.
2. Open this folder and double-click **SETUP_WINDOWS.bat**.
   It checks Python, makes a private Python folder (`.venv`), installs PySide6, checks that the
   video player works, and downloads ffmpeg into the `ffmpeg` folder.
   Every step tells you what to do if it fails.
3. Wait for "Setup finished."

Optional: double-click **SETUP_CAPTIONS.bat** to add auto captions from speech.
It installs the free `faster-whisper` package (about 120 MB). A graphics card is not needed.

## Start the app

Double-click **START_EDITOR.bat**.

To see error messages, run it from a command window instead:

```
.venv\Scripts\python.exe app.py
```

## Make an installer (optional)

1. Run **build_windows.bat**. It does everything:
   - installs PyInstaller and builds `dist\SpaPromoEditor` from `SpaPromoEditor.spec`;
   - checks the program, ffmpeg, fonts and Qt video plugin;
   - runs `SpaPromoEditor.exe --selftest` (it must print `SELFTEST OK`);
   - finds Inno Setup, or installs it with `winget` if it is missing;
   - compiles `installer\SpaPromoEditor.iss` into `installer\Output\SpaPromoEditor-Setup.exe`.
2. If Inno Setup cannot be installed, the script says so and the program folder is still ready.
   Install Inno Setup from <https://jrsoftware.org/isdl.php> and run `build_windows.bat` again.
3. Test the installer on a clean Windows computer. That computer does not need Python.

Expected sizes: program folder about 250–350 MB (most of it is Qt and ffmpeg);
installer about 80–120 MB with LZMA2 compression.

---

## How to use the app (short version)

1. **File > New project**.
2. Left side: **Import files…**, click a file, then **Add to timeline**.
   For photos: **Make slideshow from photos…**, choose photos, seconds per photo and motion, then **Add clips**.
3. **Promo templates…** (left side) applies a ready-made style: shape, photo timing, transitions,
   look, fades and music levels. Pick one after you add clips. Or do the steps by hand:
   drag clips to change the order. Click a clip, then on the right **Clip** tab set
   **In**, **Out**, **Speed**, **Sound**, **Transition**.
   Use the **Playhead** slider and **Split at playhead** to cut. Remove parts with **Delete clip** or
   **Use playhead as In / Out**.
   In the **trim bar** under the clip list, drag the orange ends of the selected clip to trim it.
   Drag the white line to move the playhead.
4. **Effects** tab: click an effect, move the sliders, click **Apply to clip** or **Apply to all clips**.
5. **Music** tab: **Add music file…**, then set **Start**, **Volume**, **Fade in**, **Fade out**, **Loop**.
6. **AI edit** tab: type a sentence. Click **Explain what I will do** to see the plan, then **Apply AI edit**.
7. **Export** tab: choose the shape, quality, frame rate and save folder. Click **Export MP4**.
   A green bar shows the progress. **Stop** cancels at any time.
8. **File > Save project** stores the edit as `.spaedit`. Open it again with **File > Open project**.

The same steps are inside the app: **Help > Step-by-step help**, with a "Start here"
panel of buttons that open each step.

---

## Features

### Preview (this is how you see your edit)
- **Preview this edit** makes a small draft video (540 px wide, 24 fps) with ffmpeg and plays it
  in the window with Qt Multimedia.
- The draft is cached by a project fingerprint. A second preview of an unchanged edit plays at
  once. After any edit the panel says **"Preview is out of date"**.
- **From playhead** renders a draft that starts at the playhead. Useful in a long edit.
- **Open in player** opens the draft MP4 in the Windows video player, in case the built-in player
  cannot show a format.
- Drafts are written to `preview.part.mp4` and renamed only when finished, so the player never
  opens a half-written file.
- **Preview this clip** renders the selected clip with its effects.

### Media
- Import video and image files from your computer. Files stay on your computer.
- Media list with thumbnails and lengths.

### Timeline
- Reorder clips by drag and drop, or with **Move up / Move down**.
- Trim with **In** and **Out** (video), or set the **Photo clip length**.
- **Trim bar** under the clip list: drag the orange left end (video) or right end of the selected clip.
  Drag the white line to move the playhead. One undo step for each drag.
- **Split at playhead**, **Use playhead as In / Out**, **Delete clip**.
- All clips are joined on export. Transitions are set per clip.

### Promo templates (one click)
Pick **Promo templates…** on the left. The app changes the shape, the photo and video timing,
the transition, the look, the fades and the music levels:

| Template | Shape | Length | Photos | Videos | Transition | Look |
| --- | --- | --- | --- | --- | --- | --- |
| Spa reel | 1080x1920 | 30 s | 3.0 s | cut to 4.0 s | crossfade 0.6 s | Warm grade |
| Quick promo | 1080x1920 | 15 s | 2.5 s | cut to 3.0 s | crossfade 0.4 s | Vivid |
| Calm spa story | 1080x1920 | 40 s | 4.5 s | cut to 5.0 s | fade to black 0.8 s | Rose glow |
| Square offer post | 1080x1080 | 20 s | 2.8 s | cut to 3.5 s | crossfade 0.5 s | Golden hour |

If the clips are longer than the target, the template cuts from the end. If they are shorter,
the video stays at the real length. Music gets a loop, a set volume and fades. **Ctrl+Z** undoes it.

### Effect library (clickable, with sliders and preview)
| Group | Effects |
| --- | --- |
| Colour | Brightness, Contrast, Saturation |
| Look presets | Warm grade, Cool grade, Cinematic, Vintage, Vivid, Black and white, Rose glow, Golden hour, Ocean fresh, Soft matte, High contrast, Soft vignette, Film grain |
| Focus | Blur, Sharpen |
| Motion | Zoom in, Zoom out, Pan right, Pan left (images and video), Mirror flip |
| Fades | Fade in, Fade out |
| Text | Text caption (English, Hindi and Urdu; the app has its own fonts; 6 text styles) |
| Transitions | Crossfade, Fade to black, Fade to white, Slide left/right/up/down, Wipe left/right/up, Circle open/close, Smooth left/right |
| Manual cleanup | Crop edges (manual), Cover an area (manual) |

**Manual cleanup tools** are only for your own footage. They crop the frame or put a solid box over
an area. They do not remove watermarks, logos or text burned into someone else's video.

Text styles: **Classic** (white words, soft dark box), **Outline only** (no box), **Gold**,
**Rose**, **Mint**, and **Big bold**. Choose the style in the Text caption dialog.
Text captions are drawn with Qt into a transparent PNG and placed over the video with ffmpeg.
This gives correct Hindi joining and correct Urdu shaping, and works with every ffmpeg build.
(ffmpeg's `drawtext` filter is often missing from Windows builds and mis-renders Devanagari.)

### Background music
- One or more audio files (MP3, M4A, WAV, AAC, OGG, FLAC, WMA).
- Per song: start time, volume, fade in, fade out, loop.
- **Find music in my folder**: pick a mood (relaxing, party, Punjabi/Hindi, love, devotional, energetic),
  choose a folder with your own songs, and pick from the list. The app reads file names only. It never downloads music.
- Mixed with the original clip sound. **Sound from this clip** in the Clip tab controls the original audio.

### Export
- MP4 with H.264 video and AAC audio, `faststart` for social media.
- **Brand outro**: pick your own company video. It plays once at the end of every export and preview.
- **Frame overlay**: pick a PNG with a clear middle. It lies over the whole video like a photo frame.
  Use a frame image with the same shape as the export.
- Shapes: Vertical 9:16 (1080x1920), Landscape 1080p, Landscape 720p, Square 1:1, Vertical 720p.
- Quality: High (CRF 20), Balanced (CRF 23), Small file (CRF 28, faster).
- 24, 30 or 60 fps. Progress bar with percent and a **Stop** button.
- After export the video plays in the app.

### AI edit (offline rule parser, with a plan)
Type a sentence. The parser reads it on your computer with typed rules. No internet, no model download.
It shows a **plan first** ("I will…"), and changes nothing until you click **Apply**.

Examples:
- `make it 30 seconds, add a fade`
- `cut the first 3 seconds` / `cut the last 2 seconds`
- `make each photo 3 seconds`
- `put my song at the start, music volume 40%` / `start the song at 5 seconds`
- `keep only the first 3 clips`, `reverse the order`, `remove the last clip`
- `make it vertical for reels` / `square` / `landscape`
- `use slow motion`, `faster`, `1.5x`
- `warm look`, `cinematic`, `vintage`, `black and white`, `brighter`, `sharpen`, `blur`
- `add text 'Book now' at the end` (Hindi text works too)
- `crossfade between all clips`, `fade to black between clips`, `add a 2 second fade`
- `zoom`, `pan`, `mute the original`, `remove the music`
- `trim all videos to 4 seconds`, `mirror the clip`
- `golden hour look`, `rose look`, `ocean look`, `soft matte look`, `high contrast`, `cool look`
- `add text 'Relax' as outline text`, `add text 'Book now' in gold at the end` (gold, rose/pink, mint/green, big bold)
- `slide left between clips`, `fade to white between clips`, `wipe right between clips`
- `remove all effects`, `remove all text`
- `use the spa reel template` (also `quick`, `calm` or `square`/`offer`)

After applying, the panel lists each change in simple words and notes anything it could not do.
**Edit > Undo** (Ctrl+Z) reverses it.

**Custom AI API (optional):** open **AI edit > Set up a custom API…**. Pick a service in
**Choose a service** and the app fills the address and the model name (Ollama, LM Studio,
OpenRouter, Groq, OpenAI). Add your key if the service needs one, click **Test connection**,
then click **Save**. The test runs in the background, so the window never freezes. A wrong
key, a wrong model name, a busy free tier and a timeout each get their own clear message.
The API is used only when the local parser cannot read a sentence. Its answer is checked
by the local rules, so it can only pick supported edits. The app works fully without it.
The key stays on this computer. Nothing else is sent. The full steps are in
**CUSTOM_AI_SETUP.md** (also in **AI edit > Custom API setup guide…**).

### Auto captions from speech (optional, CPU)
- Double-click **SETUP_CAPTIONS.bat** one time. Then open **AI edit**, scroll down.
- Select a video clip, choose **Base** (fast) or **Small** (better), language Auto / English / Hindi / Urdu.
- Click **Make captions for the selected clip**. **Stop** cancels.
- The first run downloads the model (about 145 MB for Base, 480 MB for Small). After that it works offline.
- Speed on a normal CPU: Base is about 7–15x faster than real time on a desktop; Small is about
  2.5–5x faster. A busy laptop may need 30–35 s for each minute of speech with Small.
- A GPU is not needed. GPU only helps the large models.
- Captions are added as normal text overlays, so you can edit the words in the Clip tab.

### Projects
- **File > Save project** writes a `.spaedit` file (JSON) with clips, effects, music and export shape.
- **File > Open project** loads it. If a media file moved, the app tells you which one.

---

## Music rights (short note)

These videos promote a business, so they are commercial posts.
- Instagram/Facebook's licensed music library is for personal, non-commercial posts.
  Meta's **Sound Collection** is royalty-free and allowed for business posts.
- TikTok business accounts only get the **Commercial Music Library**, and those sounds are licensed
  for inside TikTok only. The same MP4 on Instagram needs separate rights.
- YouTube's **Audio Library** is copyright-safe; Content ID can claim commercial songs in your upload.
- Use songs you have a licence for, or royalty-free music. Keep proof of the licence.
- The app is a tool. It cannot license music.

## Not included (on purpose)

- **Automatic fetching or downloading of videos or images from other salons' social media pages.**
  The app only uses files you import from your computer.
- **Removing watermarks, logos or text burned into someone else's video.**
  The only cleanup tools are the clearly labelled manual ones: **Crop edges (manual)** and
  **Cover an area (manual)**. Use them only on your own footage.

## Licences

See `licenses/README.txt` and `licenses/` for details.
Short version: ffmpeg is called as a separate program (the gyan.dev Windows build is GPLv3),
PySide6/Qt is LGPL and stays replaceable, the bundled DejaVu and Noto fonts are free licences.
If you give the app to other people, keep the licence notes with it.

---

## Folder layout

```
spa-video-editor/
  app.py                       start the app
  START_EDITOR.bat             one-click start on Windows
  SETUP_WINDOWS.bat            one-time setup on Windows
  SETUP_CAPTIONS.bat           optional speech-to-text setup
  build_windows.bat            PyInstaller build with checks
  SpaPromoEditor.spec          PyInstaller spec (Qt, ffmpeg, fonts, licences)
  installer/                   optional Inno Setup installer script
  requirements.txt
  README.md
  RESEARCH_video_editor.md     research notes: stack, ffmpeg graphs, packaging, AI, music rights
  FEATURES_ROADMAP.md          next features, free AI options, resource rules
  CODE_REVIEW.md               review notes for version 1.3
  assets/                      fonts for captions (do not delete)
  licenses/                    licence texts
  docs/app-screenshot.png
  video_editor/
    model.py                   project data and .spaedit files
    effects.py                 effect library
    ffmpeg_utils.py            export and preview renderer
    preview.py                 draft caching, fingerprint, preview from playhead
    timeline.py                trim bar layout and drag-trim math
    templates.py               one-click promo templates
    music_library.py           find music in your own folders by mood
    custom_ai.py               optional OpenAI-compatible API for sentence reading
    textrender.py              captions drawn to transparent PNG with Qt
    captions.py                optional faster-whisper speech to text
    ai.py                      plan/apply rule parser
    dialogs.py                 slideshow, template, text and help dialogs
    main_window.py             the window
  tests/
    run_tests.py               export, AI, preview, captions and build-file checks
    test_launch.py             window launch and panel checks
```

## For developers: run the tests

```bat
rem Windows
.venv\Scripts\python.exe tests\run_tests.py
.venv\Scripts\python.exe tests\test_launch.py
```

```bash
# Linux headless (needs Qt system libraries)
QT_QPA_PLATFORM=offscreen .venv/bin/python tests/run_tests.py
QT_QPA_PLATFORM=offscreen .venv/bin/python tests/test_launch.py
```

The export test makes its own clips with ffmpeg, renders MP4 files with effects, captions,
transitions and music, checks them with ffprobe, plays a draft with Qt Multimedia, and tests the
AI plan, preview fingerprinting, caption formatting, drag-trim math, the promo templates, the new
effects, outro and frame rendering, the music folder search, the custom API (with a local test
server) and the Windows build files (217 checks).

More ideas and a free-AI overview are in [FEATURES_ROADMAP.md](FEATURES_ROADMAP.md).
Review notes are in [CODE_REVIEW.md](CODE_REVIEW.md).

The app also has a self-check for packaged builds:

```bat
dist\SpaPromoEditor\SpaPromoEditor.exe --selftest
```

It prints whether ffmpeg, the Qt video plugin and the fonts were found inside the build.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| "Python was not found" in setup | Install Python 3.12 and tick "Add python.exe to PATH", then run SETUP_WINDOWS.bat again. |
| PySide6 install fails | Check internet and proxy, then run SETUP_WINDOWS.bat again. |
| ffmpeg download fails | Download ffmpeg from gyan.dev by hand and put `ffmpeg.exe` and `ffprobe.exe` into the `ffmpeg` folder. |
| Preview window is black | Click **Preview this edit**, then **Play / Pause**. If it still fails, click **Open in player**. |
| "Preview is out of date" stays | Click **Preview this edit**; the app renders a new draft. |
| Auto captions button is grey | Run SETUP_CAPTIONS.bat, then open the app again. |
| Hindi text shows boxes | Keep the `assets` folder next to the app. Run SETUP_WINDOWS.bat again if it is damaged. |
| Export fails | Read the error box; click **Show Details** for the ffmpeg text. Often a file was moved. |
| Long export time | Use 720p and "Small file" for a quick test. Close other heavy programs. |
