# Host Animation Engine V2: baseline and progress

Plan: [CR-CONTENT-HOST-ANIMATION-ENGINE-V2-IMPLEMENTATION.md](CR-CONTENT-HOST-ANIMATION-ENGINE-V2-IMPLEMENTATION.md).
Milestones 0 to 5 are done 2026-12-24 (2 and 3 await the creator's look at the samples). The spec has no further milestones.

## Baseline (Milestone 0)

i5-10400, RTX 3060, Windows 11, Python 3.11.9. 20 s of voice, 1080x1920, 600 frames at 30 fps, default place and energy.

| Sample | Rhubarb | Load layers | Draw frames | Whole overlay | Peak Python memory |
|---|---:|---:|---:|---:|---:|
| Jackdaw, English | 3.0 s | 1.3 s | 42.5 s | 51.2 s | 1.52 GB |
| Raven, English | 4.2 s | 1.4 s | 49.4 s | 53.9 s | 1.52 GB |
| Jackdaw, Khmer (the channel's voice) | 3.3 s | 1.3 s | 45.2 s | 53.0 s | 1.52 GB |
| Raven, English, PC otherwise idle | 3.2 s | 1.3 s | 37.9 s | 46.8 s | 1.52 GB |

The first three ran while other work used the PC: compare later runs with the last row. Drawing the frames in Python is
over 80% of the time; Rhubarb about 7%. Memory leaves out FFmpeg's.

The renders and mouth cues are in `avatar-lipsync/out/baseline-v2` (not in git). To make one again, with the first six
scenes' takes of a video (shark: Jackdaw English, lost scripts: Raven, km-video of 2026-12-24: Khmer):

    .venv\Scripts\python scripts/bench_host.py avatar-lipsync/out/<name> scene-01.mp3 ... scene-06.mp3 [--character raven]

**Rhubarb's cues are not repeatable as we run it.** On several threads the same voice gives slightly different mouths
(4 of 600 frames between two runs); with `--threads 1` five runs out of five were the same. Drawing is exactly
repeatable. Milestone 2 fixed it with one thread, which is no slower.

## Runtime (Milestone 1)

- The installed engine lacks only NumPy and Rhubarb: it bundles OpenCV and Pillow. NumPy stays out of the bundle, where
  it would shadow the AI add-on's copy.
- `crcontent/host/runtime.py` checks the libraries, art, rig and Rhubarb, and installs what's missing from the Host tab
  (12.6 MB and 87 MB) into `<data folder>/addons/host` and `tools/rhubarb`. With the AI add-on installed, nothing more is needed.
- Tested on a real PyInstaller build with an empty data folder and no AI add-on: refused with a clear message,
  installed over the API, drew the raven.

## Lip-sync (Milestone 2)

- `crcontent/host/analysis.py`: Rhubarb on one thread, its cues checked, and cached in `<data folder>/cache/host` by the
  sound, recognizer, Rhubarb version and our own `VERSION`. A voice heard before takes 0.1 s instead of 2 to 3 s.
- `crcontent/host/visemes.py`: the mouth rests in every pause of 5 frames or more, shapes under 50 ms go (never the
  shut lips of m, b, p), and a change is a 45 ms blend placed by the cue's exact time. Each frame is worked out from its
  own time, so nothing drifts. The frame count is the sound's length at 30 fps, to the nearest frame; the overlay
  leaves out the last 3, as before.
- When Rhubarb fails on a voice, the mouth follows its loudness and the render log says it's only approximate.

| 20 s sample | Quiet frames | Mouth open in them, before | After | 1-frame shapes, before | After |
|---|---:|---:|---:|---:|---:|
| Jackdaw, English | 67 | 39 | 35 | 5 | 2 |
| Raven, English | 112 | 64 | 37 | 5 | 3 |
| Jackdaw, Khmer | 167 | 91 | 48 | 4 | 1 |

What's still open is the stops inside words, and a frame at each edge of a pause. The fast English take has few real
pauses, so it changes least. Raven, PC otherwise idle: drawing 35.4 s (was 37.9), whole overlay 39.6 s (was 46.8).

**English and Khmer.** Both use Rhubarb's `phonetic` recognizer, which knows no words. Against loudness, the only thing
measured, Khmer fits as well as English; whether the shapes are the right ones is for the eye, and the Host tab says
so for Khmer drafts. Rhubarb's English one (`pocketSphinx`) fit about the same and took 6 to 7 times as long: not used.

Samples: `avatar-lipsync/out/m2`, with `*-before-after.mp4` side by side (before on the left).

## Expressions and movement (Milestone 3)

- `crcontent/host/performance.py`: `events()` turns the script's words, marked hits and caption keywords into moments with a
  time, a source and a reason: question, surprise, reveal (the first surprise after a question), serious, hook, emphasis.
  `heard()` adds what the voice alone gives: phrase starts and ends, silence, the loudest moment of each beat. The render
  log lists the script's moments ("host reacts to: ...").
- `crcontent/host/motion.py`: gestures land on those moments (reveals and surprises first, then marked words, then the
  loudest moments), at least 1.4 s apart, and come back to rest. Serious and quiet parts move less; questions and serious
  lines look straight at the viewer; a reveal glances at the picture.
- `rig.json` has `limits` per character: past about 150 degrees the Jackdaw's wing crosses its face, and past about 130 the
  Raven's right wing looks detached.
- `Host.performance` (a preset and six settings, 0 to 2, 1 = as before) and `Host.lip_sync.transition_ms` are saved in the
  script and kept in range. Without `performance`, the old `energy` works as it did. No controls for the six yet
  (Milestone 5); `lip_sync.mode` was left out, as there is only one mode. Director Plan data isn't used.

| 20 s sample, voice only | Gesture to nearest loudest moment, before | After | Wings up, before | After |
|---|---:|---:|---:|---:|
| Jackdaw, English | up to 1.5 s | up to 0.3 s | 69% | 64% |
| Raven, English | up to 1.2 s | up to 0.3 s | 67% | 58% |
| Jackdaw, Khmer | up to 1.3 s | up to 0.3 s | 69% | 52% |

Samples: `avatar-lipsync/out/m3/*-before-after.mp4`, three real Shorts' voices (before on the left).

## Animated preview (Milestone 4)

- Host tab, **Preview animation**: 5 s from the playhead, 540x960, as an MP4 with the voice, captions, headline and graphics.
  Cancel, Preview again, and a notice when the draft changed since (`frontend/lib/useHostPreview.ts`).
- `crcontent/host/preview.py` calls the render's own code: `overlay(part=...)` works out the whole video's movement and draws
  only those seconds. `voice_scenes`, `write_captions` and `host_events` were moved out of `make_video` so both use them.
- Left out, and said so under the video: scene effects, 3D camera moves on stills, cut styles, music and sound effects.
- `POST /api/host/preview`, then the usual `/api/jobs/<id>` and `/cancel`. It has its own queue, so it doesn't wait behind a
  render. It never makes a voiceover (that can cost money): without one it says to press Play first.
- Cached in `<data folder>/cache/host` by script, voice takes, footage, character art, part and version; "Free up space"
  clears it. A stopped or failed one leaves no video behind.
- Measured: 20 to 27 s the first time (longer when a graphic was never drawn before), nothing when unchanged; cancelling
  while it draws takes 0.5 s. Against a full render of the same Short, the bird's corner matches best with no frame shift.

Samples: `avatar-lipsync/out/m4` (three previews, and `jackdaw-en-full-render.mp4`, the whole Short with Milestones 2 and 3).

## Polish (Milestone 5)

- Host tab, **Movement**: Calm, Natural, Expressive, and under "Fine-tune the movement" six sliders (0 to 200%) with a
  way back to the preset (`frontend/lib/hostMotion.ts`; a test keeps its numbers equal to `motion.py`'s). An older
  project shows its `energy` as the nearest preset, "(changed)", and moves as before until a control is touched.
- Before rendering, the Check tab says whether the host can be drawn, whether its head is in the picture (a warning
  under 70%) and whether the preview is current, outdated or not made. A host on a 16:9 video is a warning.
- After rendering, the Quality check says whether the host is in the video, or why not, whether the length changed, and
  whether the mouth came from this voice, only followed its loudness, or runs past its end.
- The render writes `host` in `meta.json`: character, art version, renderer version, voice hash, Rhubarb version and
  recognizer, lip-sync new/cached/loudness, frames, fps, drawing time, NVENC or CPU, warnings, or the skip reason.
- Speed, 120 frames: 60 to 52 ms a frame at full size (at most 1 of 255 levels different), 29 ms for a bird half the
  picture wide, which is now drawn on a smaller canvas. More drawing threads hardly helped, so they stay as they were.
- Checked with a real 11 s render (host drawn) and one with the host made unavailable (reported as left out).

Samples: `avatar-lipsync/out/m5` (the three presets side by side, and a render).

Look for, when watching a sample: mouth closed in pauses; wings landing on the stressed words; no wing crossing the
face or coming loose; blinks not in step with the words; captions readable over the bird; nothing jumps at a cut.

## Not checked

- macOS: only choosing the right download is tested, with made-up file names.
- The NSIS installer wasn't rebuilt or installed; the engine inside it was built and run.
- The samples were looked at as single frames, not judged for how natural the speech looks.
