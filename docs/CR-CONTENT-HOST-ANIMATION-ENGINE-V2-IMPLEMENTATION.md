# CR Content — Host Animation Engine V2

**Document type:** Technical implementation specification  
**Target repository:** `sokphaladam/cr-content`  
**Target branch:** `main`  
**Suggested repository path:** `docs/CR-CONTENT-HOST-ANIMATION-ENGINE-V2-IMPLEMENTATION.md`  
**Scope:** Short-form talking-host animation (9:16)  
**Status:** Implementation plan — no source code changes are included in this document  
**Prepared:** 2026-12-24

---

## 1. Executive summary

CR Content already has a working 2D talking-character system. It is not a blank-slate feature and should not be replaced with a new avatar service or a second renderer.

The existing system uses Rhubarb Lip Sync to identify mouth shapes, then uses NumPy, OpenCV and Pillow to animate the existing character artwork. It supports mouth movement, blinking, expressions, head motion, eye direction and rigged wing gestures. The resulting frames are streamed into FFmpeg and composited over the video.

**V2 should make the existing host look more natural, give the creator meaningful controls, and provide an animation preview before final export.** It should preserve the existing Jackdaw and Raven characters, saved projects, Shorts renderer, captions, graphics, audio mix and final-render quality workflow.

### Recommended priorities

1. Improve mouth-shape timing and transitions.
2. Replace mostly random gesture selection with narration-aware performance cues.
3. Separate head, gaze, gesture and idle-motion controls.
4. Add a practical preview workflow that shows the actual animated character before final rendering.
5. Improve runtime diagnostics, caching and tests.

Do not begin with a new 3D engine, a paid image-to-video API, or a full character-authoring application. Those are separate product directions and are not required to improve the current host.

---

## 2. Repository baseline confirmed

The following observations were checked against the repository's `main` branch while preparing this specification.

| Area | Existing file | Current responsibility |
|---|---|---|
| Host settings model | `crcontent/script.py` | Defines `Host`, `HostPlace`, character, position, visibility, end-card behavior, energy and layer order. |
| Host animation engine | `crcontent/host/__init__.py` | Runs Rhubarb, reads mouth cues, builds expressions and movement, draws character frames and streams them to FFmpeg. |
| Jackdaw asset preparation | `crcontent/host/jackdaw/build.py` | Builds the Jackdaw's body, face, mouth and wing layers from its source artwork. |
| Raven asset preparation | `crcontent/host/raven/build.py` | Builds the Raven's beak, face, wing and character layers. |
| Jackdaw rig | `crcontent/host/jackdaw/rig.json` | Defines neck, face and wing pivots. |
| Raven rig | `crcontent/host/raven/rig.json` | Defines neck, face and wing pivots, including reduced wing reach. |
| Host settings UI | `frontend/components/HostPanel.tsx` | Adds/removes a host, chooses Jackdaw or Raven, controls visibility, position/size, movement energy and end-card behavior. |
| Preview host placeholder | `frontend/components/HostPanel.tsx` | `HostItem` shows the character's still image and supports drag/resize; it does not animate the character. |
| Live preview integration | `frontend/components/LivePreview.tsx` | Displays the host still using `HostItem`. |
| Frontend data model | `frontend/lib/api.ts` | Defines the TypeScript `Host`, `HostPlace`, defaults and character positions. |
| Render integration | `crcontent/pipeline.py` | Adds the host to vertical Shorts after scene composition and timeline graphics, before final audio/music export. |
| Host tests | `tests/test_host.py` | Covers old-project compatibility, host visibility windows, Rhubarb installation, overlay placement, expressions and character rig assets. |
| Optional AI add-on | `crcontent/addons.py` | Provides optional heavy AI dependencies and currently gates host rendering when its required runtime is unavailable. |

### 2.1 Existing render flow

The current Short pipeline is approximately:

```text
Script / scenes
      │
      ├── Per-scene voiceover and word timings
      ├── Scene video and B-roll composition
      ├── Join scene clips into joined.mp4
      ├── Build captions and timeline graphics
      ├── Draw the talking host when Host is enabled and output is 9:16
      ├── Mix music, voice and sound effects
      └── Export final video
```

The host is drawn after timeline graphics. Captions can be composited under the host when `host.front` is enabled. When the host renderer fails, the pipeline logs a warning and continues without the host rather than failing the entire Short.

**Preserve this behavior.** An optional host must never make an otherwise valid Short impossible to render.

### 2.2 Existing animation capabilities

The current animation engine already has:

- Rhubarb Lip Sync mouth cues with the seven shapes `A`, `B`, `C`, `D`, `E`, `F` and `X`.
- Smoothed per-frame audio loudness.
- Automatic blinking.
- Phrase-level movement segments.
- Head tilt, turn, nod and sway.
- Eye direction and facial-expression variants.
- Wing gestures when a character has a valid `rig.json` and the associated image layers.
- Script-driven expression categories: curious, surprised and serious.
- A deterministic random seed passed into the animation routine.
- Frame streaming in small batches rather than retaining an entire video in memory.
- FFmpeg encoding with a CPU fallback when the selected GPU encoder fails.

The current `Host` model is backward-compatible with scripts that do not contain a host. Keep that guarantee.

---

## 3. Problems V2 should solve

### 3.1 Mouth animation can feel mechanical

The renderer selects Rhubarb mouth shapes at each frame and blends the previous and current shape when a cue changes. This is a useful foundation, but a simple transition does not guarantee natural articulation.

V2 should improve timing, closure, transition smoothing and the handling of short speech sounds. It must not invent mouth movement during silence or allow the animation to drift from the voiceover.

### 3.2 Gestures are not consistently tied to meaning

The current `performance()` routine divides detected speech into phrase-like segments and chooses gestures with random variation. This creates movement, but a wing gesture may not correspond to the most important word or idea.

V2 should use the word timings and script cues that CR Content already has. Gestures should be placed on meaningful emphasis, not simply on arbitrary points in a speaking segment.

### 3.3 The creator cannot inspect the actual animation in the editor

`HostItem` currently displays a still character image. The finished render animates the host, but the editor does not let the creator judge the real mouth movement, expressions or gestures before rendering.

V2 needs a preview generated by the same animation code used for final output. Do not build a second preview-only animation implementation that gradually diverges from the final renderer.

### 3.4 The movement control is too broad

The current `energy` value changes several movement outputs together. The Host panel exposes Calm, Normal and Lively, but creators cannot independently tune the head, eyes, gestures, idle motion and blinking.

V2 should offer a few useful high-level presets first, then expose a small number of separate controls. Avoid overwhelming the Host panel with dozens of sliders.

### 3.5 Host runtime dependencies are coupled to the heavy AI add-on

`host.overlay()` checks `addons.needed()` and displays an AI add-on warning from the Host panel. The host renderer itself needs image and numeric processing libraries, while the shared AI add-on also installs much heavier AI packages.

Audit the actual frozen-app dependency state before changing it. Where practical, separate the lightweight host runtime dependencies from the optional generative-AI runtime so a creator does not need a multi-gigabyte AI installation just to animate a Jackdaw or Raven.

The lightweight host runtime should explicitly check for the libraries it uses (including NumPy, OpenCV and Pillow) and the Rhubarb executable. Do not assume one installed package guarantees the others are available.

### 3.6 Existing tests prove functionality, not performance quality

The existing tests cover structural behavior and output placement. Add deterministic tests for cue timing, transition behavior, motion controls, preview parity, cancellation and performance. Also add a small human-review checklist because visual naturalness cannot be established by unit tests alone.

---

## 4. Product goals and non-goals

### Goals

- Make Jackdaw and Raven speech look more natural.
- Keep the mouth synchronized with the actual voiceover.
- Make expression and gesture timing meaningful and repeatable.
- Give creators direct but understandable movement controls.
- Show an actual animated preview before final export.
- Keep rendering local-first and avoid mandatory paid generation APIs.
- Preserve existing Shorts projects and all current host settings.
- Keep optional host failures isolated from normal video rendering.
- Make the system work for both English and Khmer voiceovers, with language-specific limitations made visible rather than hidden.
- Use the existing FFmpeg pipeline and existing character artwork/rigs.

### Non-goals for this milestone

- Replacing the 2D character system with a 3D engine.
- Generating a new character image on every render.
- Requiring a cloud avatar service or paid API.
- Building a complete character drawing or rigging editor.
- Adding talking hosts to long-form videos in this milestone. The current Host UI is intentionally hidden for long videos; keep that scope unless a separate product decision expands it.
- Replacing the existing scene, timeline, caption, music or final-render pipeline.
- Claiming that GPU encoding automatically accelerates Rhubarb recognition or Python/OpenCV frame generation.

---

## 5. Target V2 architecture

Keep `crcontent/host/__init__.py` as the stable public entry point initially, but move new responsibilities into focused internal modules as the implementation grows.

```text
crcontent/host/
├── __init__.py          # Public API and backward-compatible overlay() entry point
├── analysis.py          # Audio preparation, Rhubarb invocation and cue normalization
├── visemes.py           # Mouth-shape transitions, smoothing and frame sampling
├── performance.py       # Time-coded expressions, gaze and gesture planning
├── motion.py            # Per-frame head, face and wing transforms
├── character.py         # Layer loading, rig validation and frame composition
├── preview.py           # Low-resolution preview rendering and cache handling
├── runtime.py           # Dependency/Rhubarb checks and actionable diagnostics
├── jackdaw/             # Existing art layers, build.py and rig.json
└── raven/               # Existing art layers, build.py and rig.json
```

This is a proposed internal organization, not a requirement to split every function before the first improvement. Refactor incrementally and keep the current `from crcontent import host` integration working.

### 5.1 Processing stages

1. **Resolve voice source** — use the exact voiceover timing/audio already used by the video pipeline. Preserve the current pre-final-mix ordering so the recognizer is not analyzing the final music and sound-effect mix.
2. **Analyze speech** — run Rhubarb once for the voice asset and normalize its cue format.
3. **Build performance cues** — combine time-coded words, punctuation, marked impacts and optional Director metadata into a small list of expression/emphasis events.
4. **Build motion curves** — calculate smooth, deterministic curves for head, gaze, wing gestures and idle movement.
5. **Compose character frames** — render the existing art layers using the same renderer for preview and final export.
6. **Composite** — stream the RGBA character over the existing video through FFmpeg, preserving current placement, visibility windows, caption layer order and end-card behavior.
7. **Inspect** — record timing, runtime, frame count, dependency and rendering warnings for the editor/quality report.

### 5.2 One canonical animation implementation

Final render and preview must share:

- Character layer loading and rig validation.
- Mouth cue normalization and transition logic.
- Expression selection.
- Motion-curve generation.
- Character frame composition.
- Host placement and visibility rules.

Preview may use a smaller output resolution and shorter sample duration, but it must not use different animation rules.

---

## 6. Milestone 0 — Baseline and protection

**Goal:** Establish a measurable baseline before changing the animation.

### Tasks

- Run the current test suite and record the baseline result.
- Render one short English test with Jackdaw.
- Render one short English test with Raven.
- Render one Khmer test with the actual configured Khmer voice.
- Save representative audio, mouth-cue JSON, output video and render logs as local test fixtures or documented manual test assets, respecting repository size conventions.
- Record current render time, output frame count, output duration and peak memory for a known 20–30 second test.
- Confirm old scripts with no `host` field still load and render unchanged.
- Confirm that a missing host dependency logs a clear warning and does not stop an ordinary Short.

### Acceptance criteria

- Existing tests pass before implementation begins.
- The baseline renders can be reproduced.
- The current Jackdaw and Raven source assets and rigs are preserved.
- No existing project file is rewritten as part of the baseline task.

---

## 7. Milestone 1 — Host runtime and diagnostics

**Goal:** Make the host runtime independently detectable and installable without depending unnecessarily on the full AI add-on.

### Backend changes

Inspect `crcontent/addons.py`, the PyInstaller build configuration and the actual installed-app contents. Then:

- Add `crcontent/host/runtime.py` with `status()`, `check()` and actionable error reporting.
- Explicitly detect the libraries needed by the host renderer: NumPy, OpenCV (`cv2`) and Pillow.
- Detect the Rhubarb executable and verify that it can be launched.
- Distinguish these states: ready, missing Python runtime, missing Rhubarb, unsupported platform, invalid character assets, invalid rig and runtime failure.
- Where supported by the app's installer architecture, create a lightweight optional host-runtime install path separate from the heavy generative-AI add-on.
- Keep the current AI add-on path working during migration. Do not remove dependencies that scene-art, Whisper, music or other features still require.
- Keep package versions pinned and tested for the bundled Python version.
- Do not silently download or install an executable during a render without reporting the action to the creator.

### Frontend changes

Update `HostPanel.tsx` to show a specific status:

- Host runtime ready.
- Install host runtime.
- Install/update Rhubarb.
- Character asset/rig problem.
- Unsupported platform.

Do not tell the user to install the full AI add-on when only the host runtime is missing, once the separate runtime is implemented.

### Acceptance criteria

- Host runtime status is independent of unrelated AI features.
- The editor explains exactly what is missing.
- Existing environments with the current AI add-on continue to work.
- Normal video rendering remains available when the host runtime is absent.
- The app installer includes or can install the correct host dependencies on supported platforms.

---

## 8. Milestone 2 — Better speech and mouth synchronization

**Goal:** Make the mouth animation smoother and more faithful to the actual voice.

### 8.1 Audio analysis and cache

Refactor the current `listen()` functionality into `analysis.py` while preserving its output contract during migration.

- Normalize voice audio to mono, 48 kHz PCM as the current system does.
- Run Rhubarb against the isolated narration/voice track, not the final mixed soundtrack.
- Cache analysis by a stable hash of the exact audio bytes plus recognizer settings and analysis-version number.
- Invalidate the cache when the voice take, voiceover content, recognizer version or analysis settings change.
- Store analysis metadata such as audio hash, duration, sample rate, frame rate, recognizer and tool version.
- Validate cue ordering, negative times, overlapping cues, missing values and cues extending past the audio duration.
- Ensure the final animation uses the same source audio and time origin as the video.

### 8.2 Viseme transition improvements

Create `visemes.py` to convert discrete Rhubarb shapes into stable frame-level mouth poses.

- Keep the existing seven mouth assets as the supported baseline.
- Add configurable transition windows around cue boundaries.
- Use short, controlled blends rather than arbitrary one-frame changes.
- Avoid opening the mouth during silence.
- Avoid a mouth that remains open after speech ends.
- Preserve the closed/rest pose between phrases.
- Prevent frame flicker when consecutive cues alternate rapidly.
- Keep all transitions deterministic for identical audio, settings and seed.
- Keep the renderer frame-accurate at the project's 30 FPS host rate.

Do not simply apply a large smoothing window to every cue. Excessive smoothing makes fast consonants and short syllables visibly late. Use small defaults and tune them against actual samples.

### 8.3 English and Khmer validation

Rhubarb output quality must be measured against the actual English and Khmer voices used by CR Content.

- Keep the recognizer configurable behind a small analysis interface.
- Add language-aware configuration only where a real, tested recognizer behavior requires it.
- Do not assume that an English-oriented phonetic recognizer provides equally accurate mouth cues for Khmer.
- When the recognizer is uncertain or unsupported for a language, show a warning and use a documented fallback rather than claiming accurate phoneme alignment.
- A fallback may use the existing audio-energy signal for broad open/closed mouth movement, but it must be labelled as approximate rather than phoneme-accurate.

### Acceptance criteria

- The frame count matches the audio duration at 30 FPS within the renderer's documented final-frame rounding rule.
- Cue times are monotonically ordered and clamped/validated.
- Repeated renders with the same audio and settings produce the same mouth sequence.
- Silence produces a stable rest mouth pose.
- No cumulative timing drift occurs after seeking, previewing or rendering.
- English and Khmer sample renders are manually reviewed and their limitations are documented.

---

## 9. Milestone 3 — Narration-aware expressions and performance

**Goal:** Make the character respond to what is being said, not merely to the presence of sound.

### 9.1 Time-coded performance events

Create `performance.py` to produce a normalized event list. Events should use seconds from the video's start and include a source/reason.

Suggested event types:

| Event | Intended behavior |
|---|---|
| `question` | Curious expression, slight head tilt and direct gaze. |
| `emphasis` | Small nod or restrained wing gesture at the marked word. |
| `surprise` | Brief surprised expression and slightly stronger reaction. |
| `serious` | Reduce gestures, use a more stable gaze and controlled head movement. |
| `reveal` | Look toward the focal area or gesture once at the payoff. |
| `idle` | Very subtle breathing/sway while not speaking. |
| `phrase_start` | Small anticipatory movement before a new phrase. |
| `phrase_end` | Relax the pose and allow a natural pause. |

The first version should be deterministic and rule-based. Reuse existing data:

- `Word` start/end timestamps.
- `Scene.impacts` and detected pacing impacts.
- Sentence punctuation and question marks.
- Existing `host.expressions()` categories.
- Optional Director Plan metadata only when it is present and validated.

Do not add a mandatory LLM request to render a host. If semantic AI cues are added later, make them optional cached metadata and keep a deterministic fallback.

### 9.2 Motion curves

Move the current `performance()` logic into `motion.py` and separate its channels:

- Head tilt.
- Head turn.
- Head nod.
- Body sway.
- Eye/gaze direction.
- Left wing.
- Right wing.
- Blink timing.
- Idle movement.

Use ease-in/ease-out curves and bounded ranges. Avoid sudden changes in position or rotation. Gestures should have a clear start, hold and return to rest.

### 9.3 Character-specific behavior

Jackdaw and Raven have different art and rig proportions. Their animation must not be treated as interchangeable.

- Keep pivots, face deformation regions and wing reach in the character's rig data.
- Validate all rig fields before rendering.
- Clamp motion to character-specific safe ranges.
- Preserve the Raven's intentionally reduced wing reach.
- Avoid moving layers beyond their cutout boundaries or exposing transparent seams.
- Keep a no-rig fallback for any future simple character that only supports mouth/head movement.

### 9.4 Motion profiles and backwards compatibility

Add an optional nested settings object to `Host`, rather than abruptly removing `energy`.

Proposed shape (final field names may be adjusted to match repository conventions):

```json
{
  "performance": {
    "preset": "natural",
    "head_motion": 0.65,
    "gaze_motion": 0.55,
    "gesture_intensity": 0.5,
    "gesture_frequency": 0.45,
    "idle_motion": 0.2,
    "blink_rate": 0.5
  },
  "lip_sync": {
    "mode": "auto",
    "transition_ms": 45
  }
}
```

Requirements:

- All new fields are optional and have safe defaults.
- Old `energy` values continue to work.
- Add a single migration/normalization function that maps old energy to the V2 defaults when no explicit V2 performance settings exist.
- Clamp values on the backend; never trust UI slider values.
- Save the new settings in the existing draft/script JSON rather than introducing a second host-settings store.

### Acceptance criteria

- Each performance event is time-coded and includes a source/reason for debugging.
- Gestures land near their intended emphasis event and return smoothly to a resting pose.
- Serious and quiet sections reduce unnecessary movement.
- The same script, words, audio, seed and settings produce the same performance.
- Old projects keep their prior host behavior as closely as practical.
- Jackdaw and Raven both pass visual rig checks.

---

## 10. Milestone 4 — Animated host preview

**Goal:** Let creators see the real animated character before committing to a final render.

### 10.1 Preview workflow

Add a clear **Preview animation** action to the existing Host panel.

Initial MVP behavior:

1. Use the selected draft's current voiceover and current host settings.
2. Render a short sample (default 4–6 seconds) around the playhead or the selected scene.
3. Render at a lower preview resolution, while keeping the same animation rules as final output.
4. Composite the host with the corresponding video section so position, scale, caption order and background contrast can be judged.
5. Return a preview video and a status/error result.
6. Cache the preview against audio hash, host settings, character/rig version, renderer version and sample range.
7. Invalidate the preview when any of those inputs change.

A preview should be cancellable. It must not block autosaving or normal editing.

### 10.2 API design

Inspect the existing route and job conventions in `crcontent/web.py` before implementation. Add a focused host-preview operation using the repository's existing job/progress and local-file security patterns.

Suggested API contract (adapt names to existing route conventions):

```text
POST /api/host/preview
  request: draft/project identifier, sample start, sample duration, preview resolution
  response: job identifier and queued/running status

GET /api/host/preview/{job_id}
  response: job status, progress, preview URL/path, warnings and errors

POST /api/host/preview/{job_id}/cancel
  response: cancellation status
```

Do not expose arbitrary absolute file paths from the client. Resolve all project/audio/video assets from the selected draft inside the engine's known storage roots.

### 10.3 Preview technology decision

For the first working version, prefer a low-resolution **composited MP4 sample** containing the video section and the animated host. This avoids depending on transparent-video support in every browser/Tauri WebView configuration.

A later improvement may render a transparent WebM overlay if its alpha behavior is proven in the supported Chrome and Windows WebView2 runtimes. Keep that as an optional optimization, not a blocker for the preview MVP.

### 10.4 Frontend changes

Update `frontend/components/HostPanel.tsx`:

- Add Preview animation, Cancel and Preview again states.
- Show queued/running/ready/failed states.
- Display the actual sample video when ready.
- Show the reason when preview is unavailable (runtime missing, no voiceover, invalid rig, render failed).
- Keep existing drag-and-resize positioning controls.

Update `frontend/components/LivePreview.tsx` only as needed to coordinate the selected host/sample with the existing preview clock. Do not add a second continuously running video element per scene or force 60 FPS React state updates.

### Acceptance criteria

- A creator can preview a Jackdaw or Raven speaking the selected voiceover before final rendering.
- The preview uses the same frame-generation and performance code as final export.
- The preview reflects the current character, position, size and motion settings.
- Changing voice or host settings invalidates stale preview output.
- Preview failure does not affect the draft or final render path.
- The preview job can be cancelled safely.

---

## 11. Milestone 5 — Timeline, quality and production polish

**Goal:** Make host animation predictable and inspectable as part of the production workflow.

### Timeline/editor

- Keep current host visibility modes (`all` and `ends`) and end-card behavior (`sign`, `stay`, `hide`).
- Keep placement and size controlled through the existing preview drag handles.
- Add a concise motion preset control: Calm, Natural and Expressive.
- Add separate advanced controls for head, gaze, gestures and idle motion only after presets work well.
- Show an indicator when host preview is outdated.
- Do not add a new independent track model solely for host settings. Host is currently a project-level overlay; preserve that model unless per-scene host changes are specifically required.

### Quality inspector

Extend existing host-related diagnostics rather than creating a second quality inspector.

Possible checks:

- Host requested but runtime is missing.
- Character assets or rig are incomplete.
- Voiceover analysis is missing or stale.
- Mouth cues exceed audio duration or are malformed.
- Output frame count/duration differs from expected timing.
- Host preview is out of date.
- Host was skipped during final render, with the reason recorded.
- Character extends beyond safe frame bounds (warning only; partial off-screen placement may be intentional).

Report each check as Pass, Warning, Fail or Not checked, with evidence. Do not claim that a character looks natural based solely on automated metrics.

### Render diagnostics

Record:

- Character name and character asset/rig version.
- Audio hash and voiceover take identity.
- Rhubarb version and recognizer configuration.
- Host renderer version.
- Output FPS and frame count.
- Analysis/cache hit or miss.
- Host frame-generation duration.
- FFmpeg encoder used (NVENC or CPU fallback).
- Any host warnings or skip reason.

---

## 12. NVIDIA/GPU performance guidance

The current host renderer is not fully GPU accelerated just because the final MP4 is encoded with NVENC.

Current distinctions:

- **Rhubarb:** external speech-analysis executable; treat as CPU work unless a verified alternative is introduced.
- **NumPy/OpenCV character-frame generation:** currently performs Python-side image and geometric processing. Profile this independently.
- **FFmpeg output encoding:** can use the existing NVENC path and CPU fallback.

Recommended order:

1. Cache Rhubarb results so unchanged voiceovers are not analyzed again.
2. Reuse loaded character layers instead of repeatedly decoding PNGs.
3. Generate frames in bounded batches and preserve the existing streaming behavior.
4. Profile the actual per-frame cost before adding acceleration.
5. Keep NVENC/CPU fallback behavior intact.
6. Only add CUDA/OpenCV acceleration if the installed OpenCV build actually exposes and passes the required CUDA operations on supported GPUs.

Do not make CUDA a requirement for host animation. The Jackdaw and Raven must remain usable on a CPU-only machine, with clear performance expectations.

---

## 13. Exact files likely to change

| File | Expected change |
|---|---|
| `crcontent/host/__init__.py` | Preserve public `overlay()` API; delegate analysis, motion, character composition and preview work to focused modules. |
| `crcontent/host/analysis.py` | New: audio preparation, Rhubarb execution, cue validation and cache. |
| `crcontent/host/visemes.py` | New: mouth-pose sampling, transitions and silence/rest handling. |
| `crcontent/host/performance.py` | New: narration-aware, time-coded expressions and gestures. |
| `crcontent/host/motion.py` | New: motion curves and bounded per-frame transforms. |
| `crcontent/host/character.py` | New: character layer loading, rig validation and frame composition. |
| `crcontent/host/preview.py` | New: short low-resolution preview generation and cache. |
| `crcontent/host/runtime.py` | New: host dependency/Rhubarb status and diagnostics. |
| `crcontent/script.py` | Add optional V2 host settings and validation while preserving old `Host` data. |
| `crcontent/pipeline.py` | Preserve the current host-render location/order; pass explicit voice source/settings if needed and record host diagnostics. |
| `crcontent/web.py` | Add preview/status/cancel routes using existing job and file-security patterns. |
| `frontend/lib/api.ts` | Extend `Host` types and add preview/status API types and methods. |
| `frontend/components/HostPanel.tsx` | Add runtime status, motion presets/controls and preview workflow. |
| `frontend/components/LivePreview.tsx` | Integrate preview results without introducing expensive continuous React updates. |
| `crcontent/addons.py` | Coordinate with a lightweight host runtime only after confirming installer/dependency requirements; preserve the full AI add-on. |
| `tests/test_host.py` | Extend existing backward-compatibility, expression, rig and overlay tests. |
| `tests/test_host_analysis.py` | New: cue parsing, cache invalidation and audio timing tests. |
| `tests/test_host_performance.py` | New: deterministic events, motion bounds and transition tests. |
| `tests/test_host_preview.py` | New: preview generation, cache, cancellation and stale-preview tests. |

Before implementation, re-open these files on the active branch. This list is based on the inspected `main` branch and must be reconciled with any subsequent code changes.

---

## 14. Testing strategy

### Unit tests

- Old `VideoScript` files with no host remain valid.
- Old `Host` objects containing only existing fields remain valid.
- New settings are clamped and validated.
- Old `energy` values map to stable V2 defaults.
- Rhubarb cue order and value validation works.
- Mouth shapes stay in the supported set.
- Silence maps to the rest pose.
- Cue transitions are deterministic.
- Motion curves stay within rig-specific limits.
- Event timing is stable at 30 FPS.
- Cache keys change when audio, recognizer or renderer version changes.

### Render/integration tests

- Jackdaw and Raven render over a synthetic vertical video.
- Host visibility windows and end-card placement remain correct.
- Host layering relative to captions and graphics remains correct.
- The rendered video keeps the original video duration and audio stream.
- Missing host runtime causes a warning/skip, not a failed Short.
- Failed or cancelled previews leave no corrupt active preview.
- NVENC failure correctly falls back to CPU.
- Existing no-host rendering remains unchanged.

### Manual visual review

Review at least:

- English fast narration.
- English calm narration.
- Khmer narration using the actual channel voice.
- Questions, emphasized words and large numbers.
- Serious narration with restrained movement.
- Silence and pauses between phrases.
- Jackdaw and Raven at their default and custom positions.
- Host in front of captions and host behind captions.
- End-card land/stay/hide behavior.

Review at native output size and normal playback speed, not only frame-by-frame or at reduced preview resolution.

### Performance measurements

For the same fixed 20–30 second sample, record:

- Rhubarb analysis time (cache miss and cache hit).
- Character layer load time.
- Frame-generation time.
- FFmpeg compositing/encoding time.
- Total final-render time.
- Peak memory.

Do not set an arbitrary performance target before the baseline is measured. Set a target after the first profiling pass and record the tested hardware/software configuration.

---

## 15. Definition of done

Host Animation Engine V2 is ready when:

- Existing no-host and host-enabled projects still load.
- Existing Jackdaw and Raven artwork/rigs remain valid.
- Mouth motion is stable and synchronized to the selected narration audio.
- English and Khmer behavior has been tested and limitations are visible.
- Expressions and gestures are time-coded, deterministic and meaningfully linked to narration cues.
- Creators can adjust motion without editing JSON.
- Creators can preview the real animation before final export.
- Preview and final render use the same animation implementation.
- Host runtime failures do not break ordinary Short rendering.
- The render logs and quality report explain whether the host was included or skipped.
- Existing caption, graphics, music, sound-effect and NVENC/CPU fallback workflows continue to work.
- Relevant tests pass and the manual visual review checklist is complete.
- A sample output, changed-files summary, test summary and known limitations are included with the implementation.

---

## 16. Recommended implementation order

| Order | Milestone | Deliverable |
|---:|---|---|
| 0 | Baseline | Fixed reference renders, test baseline and performance measurements. |
| 1 | Runtime | Independent dependency detection, clear diagnostics and optional lightweight runtime path. |
| 2 | Lip-sync | Normalized/cached Rhubarb cues and smoother mouth transitions. |
| 3 | Performance | Deterministic narration-aware expressions, gaze, head and wing gestures. |
| 4 | Preview | Short, composited animated preview using the canonical renderer. |
| 5 | Polish | UI controls, quality diagnostics, caching and performance work. |

Complete and validate each milestone independently. Do not combine all changes into one large rewrite.

---

## 17. Implementation instructions for the coding agent

Use the following instructions when handing this specification to Claude Code, Codex or another coding agent:

> Work directly in `sokphaladam/cr-content` on the active branch. First re-inspect the current implementation and compare it with `docs/CR-CONTENT-HOST-ANIMATION-ENGINE-V2-IMPLEMENTATION.md`. Implement Milestone 0 and Milestone 1 only. Do not start Milestone 2 until the baseline and runtime changes pass tests.
>
> Preserve the current public `crcontent.host.overlay()` interface unless a compatibility adapter is supplied. Preserve existing `Host` fields and all old project JSON. Keep Jackdaw and Raven assets/rigs, the Short rendering order, captions, timeline graphics, music mix, FFmpeg encoder selection and CPU fallback working. Do not add a required cloud service or a new renderer.
>
> Before changing dependency installation, inspect the real PyInstaller build and frozen-app import behavior. Separate the host runtime from the heavy AI add-on only if the result is installable and tested on the supported platforms. Keep normal video rendering functional when the host runtime is absent.
>
> Add tests with each change. Run the relevant Python and frontend checks. Render a representative sample and inspect it. Finish with a summary of files changed, commands/tests run, sample output location, measured render performance, and any known limitations. Do not claim a feature is complete if it has only been documented or mocked.

---

## 18. Related repository references

- [Repository README](https://github.com/sokphaladam/cr-content/blob/main/README.md)
- [Host animation engine](https://github.com/sokphaladam/cr-content/blob/main/crcontent/host/__init__.py)
- [Host data model](https://github.com/sokphaladam/cr-content/blob/main/crcontent/script.py)
- [Host panel](https://github.com/sokphaladam/cr-content/blob/main/frontend/components/HostPanel.tsx)
- [Live preview](https://github.com/sokphaladam/cr-content/blob/main/frontend/components/LivePreview.tsx)
- [Frontend API types](https://github.com/sokphaladam/cr-content/blob/main/frontend/lib/api.ts)
- [Short pipeline integration](https://github.com/sokphaladam/cr-content/blob/main/crcontent/pipeline.py)
- [Existing host tests](https://github.com/sokphaladam/cr-content/blob/main/tests/test_host.py)
- [Optional AI add-on implementation](https://github.com/sokphaladam/cr-content/blob/main/crcontent/addons.py)

