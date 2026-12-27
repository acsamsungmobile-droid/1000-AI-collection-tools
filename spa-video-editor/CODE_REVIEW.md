# Code review notes (version 1.3)

A focused review of the code in `video_editor/` before the 1.3 release.

## Fixed in this pass

1. **Trim bar undo** (`main_window.py`): a mouse press made an undo snapshot even when
   the mouse did not move. Now one snapshot is made on the first real move of a drag.
   Empty drags no longer fill the undo list.
2. **Template cut** (`templates.py`): the end cut loop could remove every clip if the
   target was shorter than the clips. The loop now never removes the last clip.
3. **AI looks** (`ai.py`): the look loop stopped after the first match, so
   "mirror the clip and add a golden hour look" only added the golden hour look.
   Now every requested look is added once.
4. **Unused variable** (`ai.py`): removed the unused `fade_match` in music fade parsing.
5. **Offscreen close dialog** (`tests/test_launch.py`): the trim test made the project
   dirty, so closing the window opened the "Save your project?" dialog and the test
   waited forever. The test now clears the dirty flag before it closes.
6. **Clip preview extras** (`main_window.py`): "Preview this clip" no longer adds the
   brand outro or the frame overlay to a single clip preview.

## Checked and left as is

- **ffmpeg runs as its own process** with a `Stop` path that terminates it, and the
  temporary caption folder is always removed in `finally`.
- **The custom API key** is saved in the user data folder with user-only permissions
  on POSIX. On Windows the file sits in `%LOCALAPPDATA%\SpaPromoEditor`. It is never
  written to projects, `.spaedit` files or logs.
- **The custom API cannot exceed the local parser**: its answer is always parsed by
  the local rules, so it can only pick from supported edits.
- **Music search** reads file names only. No audio is opened, and no song is downloaded.
- **Preview drafts** are small (540 px) and cached by fingerprint.
- **Whisper threads** are capped at `min(8, cpu_count // 2)` and the model runs on
  CPU int8, so a normal laptop stays usable.

## Known limits (not bugs)

- Previews are stored in the temp folder and are replaced on the next preview. There
  is no "clear cache" button yet (listed in `FEATURES_ROADMAP.md`).
- Only one render runs at a time; `_check_ready` blocks a second one.
- The frame overlay is stretched to the output size. A frame image with the same
  shape as the export gives the best result.
- A missing outro or frame file is reported in `missing_files()` when a project opens.

## Tests

`tests/run_tests.py` covers exports, effects, captions, preview, templates, trim math,
outro and frame rendering, the music folder search, the custom API (with a local test
server), the AI parser and the Windows build files. `tests/test_launch.py` opens the
window and drives the trim bar, the template dialog and the AI explain step.
