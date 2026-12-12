# cr-content — NVIDIA GPU Acceleration & Smooth Editing Implementation

> **Status:** Implementation specification  
> **Target:** Windows desktop, local PC, Tauri 2 + WebView2 + Python/FastAPI  
> **Primary test GPU:** NVIDIA GeForce RTX 3060 12 GB  
> **Primary objective:** Smooth timeline editing and real-time preview. Export acceleration is important, but secondary.  
> **Approach:** Extend the existing editor and media pipeline. Do not replace the timeline, rewrite the app, or introduce a second editing system.

---

## 1. Executive summary

The repository already has a useful desktop and rendering foundation:

- Tauri starts a local Python engine and supplies the bundled FFmpeg directory on the engine's `PATH`.
- The Next.js/React UI calls the local FastAPI engine.
- `LivePreview.tsx` renders footage with HTML `<video>` elements and React/CSS overlays.
- `TimelinePlayer` in `frontend/lib/timelinePlayer.ts` uses an audio clock and `requestAnimationFrame`; it reports playhead position at roughly 20 Hz to avoid excessive React redraws.
- `Timeline.tsx` loads filmstrips and waveforms through a cache hook; waveform components are memoized.
- `crcontent/render.py` already has an H.264 NVENC intermediate encoder, a runtime NVENC test, and an x264 fallback for that intermediate path. Final export can select `h264_nvenc` or `libx264`.
- `scripts/fetch_ffmpeg.py` bundles FFmpeg for Windows and checks for the libass `ass` filter, but does not currently validate NVENC/NVDEC capabilities.

The main gap is **interactive media playback and decoding**, not the absence of an NVENC export option. NVENC is an encoder; enabling it does not automatically accelerate HTML video playback, scrubbing, or CSS composition.

Build a **local media-engine layer** that adds capability detection, proxy generation, preview scheduling, bounded caching, and diagnostics while preserving the current React editor and final FFmpeg rendering path.

### Non-goals for the first release

- No custom CUDA video editor.
- No rewrite of `Timeline.tsx` or `LivePreview.tsx`.
- No mandatory CUDA Toolkit installation.
- No TensorRT dependency for ordinary editing.
- No forced GPU mode when the driver or WebView2 cannot provide it.
- No change to the existing project/draft/timeline data format unless a concrete requirement proves necessary.
- No GPU-only application: CPU fallback remains supported.

---

## 2. Repository audit: current code and implications

This audit is based on the repository's default-branch files inspected while preparing this document. Re-check the current file before implementation because the branch can change.

| Existing file | Observed responsibility / behavior | Implementation implication |
|---|---|---|
| `src-tauri/src/main.rs` | Starts the Python engine, sets its working directory and PATH; release builds prepend bundled `resources/ffmpeg`. | Extend existing engine startup/environment only if required. Do not create a second backend process without a demonstrated need. |
| `src-tauri/tauri.conf.json` | Tauri 2 desktop configuration; static frontend output and NSIS target. | Keep current desktop packaging. Validate WebView2 behavior on Windows rather than assuming every machine exposes the same GPU path. |
| `src-tauri/tauri.bundle.json` | Bundles `engine-dist`, `ffmpeg-dist`, and `remotion-dist`. | Preserve the current bundle layout. Add dependencies only after checking licensing, size, platform support, and installer impact. |
| `crcontent/web.py` | FastAPI application, local API, job pool; `renderer = JobPool(max_workers=1)`. | Add a GPU/diagnostics router and a separate bounded proxy queue. Do not let proxy generation monopolize the existing one-worker final-render queue. |
| `crcontent/render.py` | Scene rendering, intermediate encoding, final mux/caption/audio export. Defines `NVENC_INTERMEDIATE`, `nvenc_available()`, `intermediate()`, and final `h264_nvenc` selection. | Reuse and improve this capability logic. Distinguish encoder availability from decode, filter, and preview capabilities. |
| `scripts/fetch_ffmpeg.py` | Downloads Windows Gyan FFmpeg Essentials, checks SHA-256 and libass; reuses existing binaries. | Extend build validation to report hardware encoder/decoder/filter capabilities. Do not fail the entire installer merely because a particular PC has no usable NVIDIA driver. |
| `frontend/components/LivePreview.tsx` | Uses HTML video elements in a `Media` component; updates playback rate/currentTime and play/pause from React effects; CSS/DOM draws overlays and transforms. | Keep this component as the UI. Move clocking, media readiness, source switching, seek coalescing, and performance telemetry into focused hooks/controllers. |
| `frontend/lib/timelinePlayer.ts` | Plain `TimelinePlayer` class; audio is the clock for voice scenes; animation-frame loop reports playhead at most about 20 times/sec. | Preserve the audio-master timing model. Add a separate preview frame scheduler; do not make React state the 60 FPS clock. |
| `frontend/components/Timeline.tsx` | Timeline lanes, drag/edit interactions, filmstrip/waveform cache; waveform rendering is memoized. | Avoid broad timeline rewrite. Profile large timelines and reduce redundant media requests/renders only where measurements show a bottleneck. |
| `frontend/lib/useDraftTimeline.ts` | Builds the playable draft timeline from scenes and cuts. | Treat this as the existing timeline model; the media engine consumes derived playback instructions, not a parallel timeline schema. |
| `frontend/lib/api.ts` | Typed frontend client for the local Python engine. | Add typed GPU status and proxy APIs here, following existing API conventions. |
| `package.json` / `frontend/package.json` | Build scripts package the engine, FFmpeg, Remotion and frontend. | Add no native frontend module unless necessary; keep Windows build reproducible. |

### Specific current-code observations

1. The `Media` component in `LivePreview.tsx` sets `currentTime` when the difference exceeds approximately 0.35 seconds during playback and 0.05 seconds while paused. It starts/stops the HTML video based on React props. This is simple and useful, but React effect timing and repeated seeks can create visible stalls when many media elements are mounted.
2. `TimelinePlayer` reports playhead changes at most every 50 ms. Its own comment explicitly avoids 60 FPS React redraws on long videos. Preserve this behavior; preview frame presentation should not require 60 FPS React renders.
3. The current preview can mount more than one video element for layouts such as split and fit, and can include B-roll and other visual layers. Resource use must be bounded; do not eagerly preload every clip in a long project.
4. The render pipeline's `intermediate()` can choose `h264_nvenc` after a runtime test. `nvenc_available()` checks H.264 encoding by encoding a small lavfi test frame and caches the result. This is useful, but it does not test NVDEC, CUDA filter support, WebView2 GPU status, or actual source codec compatibility.
5. `run()` has a fallback that replaces the exact NVENC intermediate argument list with x264 when that specific encode fails. Keep fallback behavior explicit and extend it carefully; do not assume all NVENC failures in every export path are currently covered.
6. `finalize()` uses an NVENC final encoder when `encoder == "nvenc"`, otherwise x264. Its filter graph includes subtitle burn-in, optional scaling/fade, and audio mixing. These filters may require CPU frames or memory transfers; do not claim the entire graph is GPU-resident merely because NVENC performs the final encode.
7. The Windows FFmpeg bundle is selected by Tauri through PATH. The FFmpeg binary's compiled features and the installed NVIDIA driver both matter. A driver update cannot add an encoder that was not compiled into the bundled FFmpeg, and a different FFmpeg build may have different GPL/licensing implications.
8. The application also has a separate Remotion/headless-Chrome motion graphics runtime. Keep it separate from interactive preview optimization. Profile it independently before changing its Chrome flags or rendering strategy.

---

## 3. Architecture

### 3.1 High-level design

Keep the existing application layers and add a focused local media subsystem:

```text
Tauri desktop shell (Windows)
  ├─ WebView2: Next.js / React editor
  │    ├─ Timeline.tsx (existing timeline UI and editing state)
  │    ├─ LivePreview.tsx (existing preview UI)
  │    └─ frontend/lib/media-engine/
  │         ├─ preview-controller.ts
  │         ├─ playback-scheduler.ts
  │         ├─ media-session.ts
  │         ├─ proxy-client.ts
  │         ├─ preview-cache.ts
  │         ├─ gpu-capabilities.ts
  │         └─ performance-metrics.ts
  │
  └─ Local Python / FastAPI engine (existing process)
       ├─ existing project, timeline, and render routes
       ├─ crcontent/media_engine/
       │    ├─ capabilities.py
       │    ├─ ffmpeg_probe.py
       │    ├─ proxy.py
       │    ├─ jobs.py
       │    └─ diagnostics.py
       ├─ existing render.py (NVENC/export integration)
       └─ bundled FFmpeg + ffprobe
```

### 3.2 Responsibilities

**Frontend / WebView2**

- Play active preview media using HTML video and browser hardware decoding where WebView2/Windows/driver/codec support it.
- Keep React out of the frame-by-frame hot path.
- Draw supported preview overlays/effects with browser GPU compositing/WebGL2.
- Select original or proxy media without changing the user's source file.
- Expose browser capability information and preview metrics.

**Python media engine**

- Probe files and codecs with the existing FFprobe binary.
- Detect FFmpeg build capabilities and test actual runtime hardware encode/decode operations.
- Generate proxies, thumbnails, and derived media in the existing cache area.
- Manage background jobs, cancellation, cache cleanup, and diagnostics.
- Keep final export on the existing FFmpeg render pipeline.

**NVIDIA hardware**

- NVDEC: decode supported media in FFmpeg background jobs when the tested path supports it.
- NVENC: encode proxies/intermediates/final exports when the tested path supports it.
- CUDA: only use for operations implemented and validated on CUDA. It is not a general switch that accelerates every FFmpeg filter or browser effect.
- WebGL2/WebGPU: browser graphics APIs for preview compositing; these are not CUDA APIs.

### 3.3 Keep a single source of truth for the edit

The current draft/timeline model remains authoritative. The media engine receives a derived playback plan containing active source, source in-point, playback rate, active overlays, and timeline time. It must not maintain an independently editable timeline.

---

## 4. Phase 0 — Baseline profiling and safeguards

Before implementing acceleration, capture a baseline on the target Windows PC.

### 4.1 Record environment

Collect, without exposing sensitive paths or environment variables:

- Windows edition/build.
- NVIDIA GPU name and dedicated memory.
- NVIDIA driver version.
- Tauri and WebView2 runtime versions.
- FFmpeg and FFprobe versions and binary paths.
- FFmpeg encoders, decoders, hardware acceleration methods, and filters.
- Browser WebGL2 availability and renderer string where safely available.
- Project preview dimensions, frame rate, source codecs, and number of simultaneously active video elements.

Do not log API keys, `.env` contents, account data, or full private user media paths to telemetry.

### 4.2 Baseline test project

Create a repeatable test draft with:
- One 1080p H.264 clip.
- One 4K H.264 clip.
- One high-bitrate or long-GOP clip if available.
- Split layout / fit layout.
- Two or more concurrent visual layers.
- Captions and graphic overlays.
- B-roll and transitions.
- A long timeline with enough scenes to expose scaling issues.

Measure:
- Playback FPS and dropped/stalled frames.
- Seek-to-first-frame latency (p50/p95).
- Time to switch clips.
- Number of active video elements.
- CPU usage, GPU 3D/video-decode/video-encode usage, and dedicated/shared GPU memory.
- UI responsiveness while proxy generation runs.

Record actual numbers before choosing optimization thresholds.

---

## 5. Phase 1 — GPU and media capability detection

### 5.1 Add backend package

Create:

```text
crcontent/media_engine/
  __init__.py
  capabilities.py
  ffmpeg_probe.py
  diagnostics.py
```

Use lazy detection with a short-lived cache and an explicit refresh action. Detection must never block application startup for a long period.

### 5.2 Detection layers

1. **GPU hardware/driver:** Use NVML through the maintained `nvidia-ml-py` package, imported optionally. If unavailable, return an unknown status rather than crashing.
2. **FFmpeg binary:** Resolve the exact executable used by the engine (the same PATH resolution as current Tauri startup). Run `-version`, `-encoders`, `-decoders`, `-hwaccels`, and `-filters`.
3. **NVENC:** Check that `h264_nvenc` exists, then run a short real encode test. Optionally test `hevc_nvenc` separately.
4. **NVDEC:** Check the relevant decoder and hardware-acceleration options, then run a short decode test on a known compatible sample. Report source/codec limitations separately.
5. **WebView2/browser:** From the frontend, test WebGL2 creation and basic rendering. Report WebCodecs support only if the required APIs exist; do not infer NVIDIA hardware decode from WebCodecs API presence.
6. **CUDA filters:** Report individual FFmpeg CUDA filters only if present in the selected FFmpeg build and validated. Do not treat CUDA Toolkit installation as a prerequisite for NVENC.

### 5.3 Capability response contract

Add typed response models. Example shape (all booleans/statuses must be measured at runtime):

```json
{
  "schema_version": 1,
  "checked_at": "ISO-8601 timestamp",
  "gpu": {
    "vendor": "NVIDIA",
    "name": "GeForce RTX 3060",
    "dedicated_memory_bytes": 0,
    "driver_version": "detected-or-null",
    "status": "available"
  },
  "ffmpeg": {
    "version": "detected",
    "path_kind": "bundled-or-system",
    "libass": "available",
    "nvenc_h264": "available",
    "nvenc_hevc": "available-or-unsupported",
    "nvdec": "available-or-unsupported",
    "cuda_hwaccel": "available-or-unsupported"
  },
  "preview": {
    "webgl2": "available",
    "webcodecs": "available-or-unsupported",
    "hardware_video_decode": "unknown"
  },
  "fallback": {
    "software_decode": true,
    "software_encode": true
  }
}
```

Use explicit states such as `available`, `unavailable`, `unsupported`, `error`, and `unknown`. Never report a capability as available merely because the GPU model theoretically supports it.

### 5.4 API endpoints

Add a router (for example `crcontent/media_engine/router.py`) and register it from `crcontent/web.py`:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/gpu/status` | Cached GPU/driver status |
| POST | `/api/gpu/refresh` | Run capability checks again |
| GET | `/api/gpu/metrics` | Current utilization and memory metrics where NVML supports them |
| GET | `/api/media/diagnostics` | FFmpeg/WebView2/media capability report |

Metrics polling should be opt-in while the performance panel is visible (e.g. 1–2 second interval), not a permanent high-frequency background poll. If NVML is missing, return partial metrics gracefully.

---

## 6. Phase 2 — Smooth preview and playback scheduling

This is the highest-priority editing improvement.

### 6.1 Preserve current timing model

Keep `TimelinePlayer` as the audio/timeline clock. Do not update React at 60 FPS. The preview engine should subscribe to the current timeline position and update media elements imperatively through refs.

Suggested frontend files:

```text
frontend/lib/media-engine/
  types.ts
  preview-controller.ts
  playback-scheduler.ts
  media-session.ts
  source-selector.ts
  performance-metrics.ts
```

### 6.2 Replace effect-driven repeated seeking with controlled media sessions

The current `Media` component's behavior should be migrated incrementally:

- Keep a stable video element for the active source where possible.
- Use `requestVideoFrameCallback` when supported to observe presented frames.
- Use `requestAnimationFrame` only for UI/playhead animation that genuinely needs it.
- Use a single master timeline clock; don't let multiple independent video elements drift.
- On normal playback, let the media element advance naturally. Do not repeatedly assign `currentTime` every React update.
- On scrub/seek, coalesce pointer movement to the latest requested time and issue at most one seek per animation frame.
- Wait for `seeked` / `loadeddata` / `canplay` appropriately; expose a seeking indicator instead of repeatedly seeking while a previous seek is in flight.
- On clip change, pause the outgoing element, release listeners, update the source, and only start the new source after readiness.
- For multiple simultaneous clips (split, fit background/foreground, B-roll), explicitly manage a small active set. Do not preload all timeline media.
- Avoid `preload="auto"` for every media element in a long timeline. Use metadata or controlled preload for inactive elements; warm only the next likely clip.
- Preserve audio behavior and existing project semantics.

### 6.3 Preview scheduling behavior

The preview controller should receive a normalized playback instruction:
- timeline time;
- active clip ID and media URL;
- source in-point;
- playback rate;
- active layout (fill/fit/split);
- active secondary clip(s);
- play/pause state;
- preview resolution scale.

During playback:
1. TimelinePlayer/audio remains master.
2. Media elements play continuously at the requested playback rate.
3. Small drift is corrected gently; large drift triggers a controlled seek.
4. Overlay animation is computed from current media/timeline time without forcing the entire editor tree to re-render.
5. Report metrics at a low rate (e.g. 2–4 times/sec), separate from frame presentation.

During scrubbing:
1. Pause media audio and, if needed, video.
2. Coalesce drag events.
3. Seek active source(s) only.
4. Render the latest available frame.
5. If decode is slow, keep the last good frame and show a subtle loading state; do not blank the preview.

### 6.4 Avoid expensive React updates

- Keep frame clock and HTML media refs in the preview controller, not React state.
- React state should update only for meaningful UI state: playing, seeking, active clip, error, selected preview quality.
- Memoize stable overlay/layer subtrees.
- Do not rebuild large arrays or effect trees on every playhead tick.
- Keep timeline editing state separate from preview frame state.

### 6.5 WebView2 checks

Do not add Chromium flags that disable GPU acceleration. Do not force a software renderer as a default. Add diagnostics that can identify a disabled/failed WebView2 GPU path. Verify on actual Windows machines with the installed WebView2 runtime and NVIDIA driver.

---

## 7. Phase 3 — Proxy media system

Proxy editing is the most reliable way to make high-resolution, multi-layer timelines responsive.

### 7.1 User experience

Add an editor setting:
- Proxy mode: `Off`, `Auto`, `Prefer proxies`.
- Proxy resolution: `540p`, `720p`, `1080p` (default policy may choose 720p for 4K sources).
- Proxy status per asset: `Not created`, `Queued`, `Generating`, `Ready`, `Failed`.
- Button to regenerate or delete a proxy.
- A clear indicator when preview uses a proxy; final export always uses original source media.

Suggested default:
- 4K and above: 720p proxy.
- 1080p: 720p proxy if playback drops frames or user enables Auto.
- 720p and below: use original unless performance measurements show a need.
- Still images: generate a correctly oriented, bounded-size preview derivative; preserve original for export.

### 7.2 Proxy identity and invalidation

Use a deterministic cache key based on:
- canonical source identity/path;
- file size and modification time (or a content hash when practical);
- proxy profile/version;
- output dimensions;
- codec/pixel format settings.

Write proxy to a temporary file, validate with FFprobe, then atomically rename to the final cache key. Never overwrite the source. If source metadata changes, invalidate the proxy.

Store metadata in a small JSON sidecar in the existing cache directory. Keep generated proxies out of the user's uploads/source folder.

### 7.3 Proxy encoding

Use FFmpeg with a tested encoder selection:
- Prefer NVENC H.264 when runtime test succeeds and the source/profile is supported.
- Otherwise use x264 with a fast preset.
- Keep proxy generation low priority and limit concurrency (start with one job; tune from profiling).
- Do not use `-hwaccel_output_format cuda` blindly if the filter chain requires CPU frames. A hardware decode → software scale → hardware encode path can introduce expensive transfers; benchmark the complete pipeline.
- For a robust first version, software decode/scale with NVENC encode is acceptable if it performs better than CPU encoding and does not affect playback. Add NVDEC only after end-to-end validation.

Example command template (build arguments safely; do not concatenate untrusted paths into a shell string):

```bash
ffmpeg -y -hide_banner -i INPUT \
  -vf "scale=-2:720:flags=fast_bilinear,fps=30,format=yuv420p" \
  -an -c:v h264_nvenc -preset p4 -rc vbr -cq 25 -b:v 0 \
  -movflags +faststart OUTPUT.part.mp4
```

This is an example profile, not a universal command. Preserve the source frame rate unless the proxy profile explicitly chooses a lower frame rate and all timeline timing remains correct. If NVENC is unavailable, retry with `libx264 -preset veryfast -crf 25`. Verify duration, dimensions, frame rate, and that the proxy opens before marking it ready.

### 7.4 Proxy job isolation

Do not submit proxies to the existing `renderer = JobPool(max_workers=1)` if that would block final renders. Add a separate bounded media-preparation executor/queue with:
- low concurrency;
- cancellation;
- progress;
- priority (active project / near-playhead assets first);
- per-job logs;
- disk-space checks;
- cleanup of abandoned temporary files.

Do not run unlimited FFmpeg jobs; all of them compete for GPU encoder sessions, disk bandwidth, CPU, and memory.

### 7.5 API proposal

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/media/proxies` | Queue proxy creation for asset(s) |
| GET | `/api/media/proxies/{asset_id}` | Read status and proxy metadata |
| POST | `/api/media/proxies/{asset_id}/cancel` | Cancel a queued/running proxy |
| DELETE | `/api/media/proxies/{asset_id}` | Delete derived proxy only |
| POST | `/api/media/cache/cleanup` | Remove eligible derived cache data |

Use existing job response conventions where possible. Validate all paths against allowed media roots; never accept arbitrary filesystem paths from the frontend without the same path-safety checks used elsewhere in the app.

---

## 8. Phase 4 — Preview compositing and GPU effects

### 8.1 Incremental strategy

Do not replace the existing CSS/DOM preview wholesale. Introduce a compositor only for effects that benefit from a shared GPU rendering path and can be matched in final export.

Start with:
1. Transform (scale, position, rotation).
2. Crop.
3. Opacity and alpha blending.
4. Crossfade.
5. Brightness, contrast, saturation.
6. Blur (only after profiling; multi-pass blur can be expensive).
7. Image/text/graphic overlays where the existing renderer can provide equivalent output.

WebGL2 is the conservative first target. WebGPU may be explored later behind capability detection and a fallback. Neither WebGL2 nor WebGPU is CUDA.

### 8.2 Effect parity contract

Define a renderer-neutral effect schema only when implementing the first shared effect. Example:

```ts
type PreviewEffect =
  | { type: "transform"; scale: number; x: number; y: number; rotation: number }
  | { type: "opacity"; value: number }
  | { type: "color"; brightness: number; contrast: number; saturation: number }
  | { type: "blur"; radius: number };
```

The preview compositor and FFmpeg export translator must consume the same semantic parameters. Add screenshot/frame comparison tests to prevent preview/export mismatch.

Do not promise exact pixel parity for every browser color-management path. Define acceptable tolerances and test representative SDR Rec.709 footage.

### 8.3 GPU/CPU transfer rules

- Avoid uploading the same decoded frame as a new texture repeatedly.
- Reuse textures and frame buffers where safe.
- Dispose textures, frame objects, and WebGL resources on source change/unmount.
- Keep texture dimensions within device limits.
- Handle WebGL context loss and rebuild resources.
- Avoid CPU readback (`readPixels`) in the normal playback loop.
- Use `requestVideoFrameCallback` or a controlled frame pump to update video textures.
- Avoid copying full-resolution frames through JavaScript typed arrays.

### 8.4 Keep Remotion separate

The current Remotion runtime is built and packaged separately using headless Chrome. Do not change its rendering model as part of the interactive preview milestone. Profile its GPU usage and export speed independently after the editor preview is stable.

---

## 9. Phase 5 — FFmpeg NVDEC/NVENC improvements

### 9.1 Capability separation

Replace the conceptual single "NVIDIA available" state with independent results:

- `nvenc_h264_available`
- `nvenc_hevc_available`
- `nvdec_h264_available` (only if tested)
- `nvdec_hevc_available` (only if tested)
- `cuda_hwaccel_available`
- `cuda_filters_available[]`
- `libass_available`

Keep `nvenc_available()` as a compatibility wrapper if other modules import it, but implement it using the new capability service.

### 9.2 Improve FFmpeg build checks

In `scripts/fetch_ffmpeg.py`:
- Keep the current Windows SHA-256 verification and libass requirement.
- Print a capability report for encoders, decoders, hwaccels, and relevant filters.
- Verify `h264_nvenc` is listed before attempting a runtime encode test.
- Do not fail the entire Windows build if NVENC is not available on the build runner; the release may be installed on a non-NVIDIA PC. Runtime capability detection decides whether to use it.
- Ensure the chosen Windows FFmpeg distribution is legally compatible with the app's distribution model. Review FFmpeg build licensing and included libraries before changing distributions.
- Keep macOS behavior unchanged; this project targets NVIDIA acceleration on Windows, not NVIDIA on macOS.

### 9.3 Runtime encoder selection and fallback

- Test the actual encoder with a short generated frame at application start or first use; cache the result for the process lifetime.
- Final export should select NVENC only when the chosen output profile is compatible and the runtime test passes.
- If NVENC fails during a render, retry once with the CPU encoder only when the failure is attributable to the encoder path and the job is safe to restart.
- Preserve the last good output; continue using temporary `.part` output and atomic replacement.
- Record the fallback reason in the job log and UI.
- Do not retry indefinitely or silently switch after arbitrary filter/IO errors.
- Keep the current quality intent: near-lossless scene intermediates and a final quality-based encode. Benchmark settings rather than assuming a preset is always faster/better.

### 9.4 NVDEC and filters

NVDEC is most useful when decode remains on GPU through compatible filters and output. The current render graph uses CPU-oriented FFmpeg filters such as scaling, zoompan, overlay, subtitles/ASS, and format conversion in various paths. Adding `-hwaccel cuda` alone may cause extra transfers or fail for unsupported codecs.

Implement NVDEC as an opt-in tested path per media graph:
1. Probe source codec, pixel format, bit depth, and dimensions.
2. Check the relevant hardware decoder.
3. Build a compatible decode/filter/encode graph.
4. Measure total wall time and CPU/GPU transfer cost.
5. Fall back to software decoding if the graph fails or is slower.

Do not globally add `-hwaccel cuda -hwaccel_output_format cuda` to every existing FFmpeg command.

---

## 10. Phase 6 — Settings and performance diagnostics UI

Add a **Settings → Performance** section using the existing settings UI patterns.

### 10.1 Display

- GPU name and dedicated memory.
- Driver version.
- FFmpeg version and binary source (bundled/system).
- NVENC/NVDEC test status.
- WebView2/WebGL2 status.
- Preview mode (original/proxy).
- Current preview resolution.
- GPU utilization and dedicated memory (when available).
- CPU usage if available through a reliable local source.
- Active media decoders / proxy jobs.
- Last capability check time and diagnostic export.

### 10.2 Controls

- Hardware-accelerated preview: Auto / On / Off (On must still gracefully fall back if unavailable).
- Hardware decoding: Auto / On / Off (only if the browser/backend exposes a controllable path; otherwise show detected status rather than a fake toggle).
- Export encoder: Auto / NVIDIA NVENC / CPU (disable unavailable choices).
- Proxy mode: Off / Auto / Prefer proxies.
- Proxy resolution.
- Preview quality: ¼ / ½ / Full.
- Cache limit and clear cache.
- Diagnostics refresh.

Persist user preferences using the existing application settings mechanism. Do not create a second unrelated settings store.

### 10.3 Honest status labels

Use separate statuses:
- **Detected:** GPU exists.
- **Test passed:** a real operation succeeded.
- **Browser-managed:** WebView2 decides hardware decoding.
- **Unavailable:** unsupported or failed test.
- **Fallback active:** software path is currently in use.

Do not show "NVDEC ON" if the app cannot verify the active browser decoder.

---

## 11. Phase 7 — Resource management and stability

### 11.1 GPU memory

The RTX 3060 has 12 GB of dedicated VRAM, but the application must not assume all 12 GB are free. Windows desktop composition, WebView2, other apps, driver allocations, and other GPU workloads use memory too.

- Query total and free memory when supported.
- Use a configurable conservative media-engine budget; initial default should be a soft budget, not a hard reservation.
- Track texture/proxy/decode allocations where the app owns them.
- On memory pressure: reduce preview resolution, evict inactive cache entries, release inactive decoder sessions, then fall back to proxies/software as needed.
- Never terminate other applications or alter global driver settings.

### 11.2 Cache limits

- Use LRU eviction for decoded/composited preview cache.
- Keep proxy cache separately from short-lived frame cache.
- Do not cache full-resolution decoded frames without a strict byte budget.
- Expose cache size and cleanup controls.
- Never delete source uploads, original media, project files, or final exports during cache cleanup.

### 11.3 Concurrency

Start with:
- one active preview decode session per visible source;
- a small, explicit cap for simultaneous preview videos (based on layout);
- one proxy generation job at a time;
- existing final-render queue remains isolated;
- metrics polling only while the panel is visible.

Tune these limits with tests on the actual RTX 3060 PC.

---

## 12. API and TypeScript contracts

Add types in `frontend/lib/api.ts` (or a dedicated imported types module) for:

- `GpuStatus`
- `GpuMetrics`
- `MediaDiagnostics`
- `ProxyRequest`
- `ProxyJob`
- `ProxyMetadata`

Follow the existing typed API client style. API errors should use existing error handling/toast patterns. All endpoints remain local-only and should be subject to the same CORS and path validation as the rest of the engine.

Example frontend shape:

```ts
export type CapabilityState =
  | "available"
  | "unavailable"
  | "unsupported"
  | "error"
  | "unknown";

export interface GpuStatus {
  checked_at: string;
  gpu: {
    vendor: string | null;
    name: string | null;
    dedicated_memory_bytes: number | null;
    driver_version: string | null;
    state: CapabilityState;
  };
  ffmpeg: {
    version: string | null;
    nvenc_h264: CapabilityState;
    nvenc_hevc: CapabilityState;
    nvdec: CapabilityState;
    cuda_hwaccel: CapabilityState;
    libass: CapabilityState;
  };
  preview: {
    webgl2: CapabilityState;
    webcodecs: CapabilityState;
    hardware_decode: "browser_managed" | "unknown" | "unavailable";
  };
}
```

Do not duplicate the backend schema manually in multiple files; add contract tests or a generated schema approach if the existing project uses one.

---

## 13. Testing and acceptance criteria

All performance goals are measured targets, not promises. Record baseline and compare on the same source media, same project, same driver, same power mode, and same background workload.

### 13.1 Unit tests

- Capability parsing when FFmpeg lists/does not list encoders and decoders.
- NVENC test success/failure and cache invalidation.
- NVDEC unsupported codec / driver error handling.
- Proxy cache-key invalidation when source changes.
- Atomic proxy output and corrupt/incomplete proxy rejection.
- Job cancellation and concurrency limits.
- Cache LRU and byte-budget eviction.
- Path validation and cleanup safety.
- CPU fallback selection and log messages.

### 13.2 Integration tests

- App starts when NVIDIA GPU is absent.
- App starts when NVML is not installed.
- App starts when NVENC is listed but driver initialization fails.
- Proxy generation with NVENC and CPU fallback.
- Source switching during playback.
- Rapid scrubbing without a queue of stale seeks.
- Split and fit layouts with bounded active video elements.
- Proxy playback then original-source final export.
- Final export with captions/ASS and audio mix.
- Cancelled jobs clean up temporary files.
- Long session does not leak media elements, listeners, WebGL textures, or decoder resources.

### 13.3 Performance acceptance targets

Use these as initial targets for the RTX 3060 12 GB system; adjust only after recording real baseline data.

| Scenario | Initial acceptance target |
|---|---|
| 1080p H.264 proxy playback, single layer | Sustained 30 FPS at 30 FPS source |
| 4K source using 720p proxy | Sustained 30 FPS at 30 FPS source |
| Scrubbing | No stale seek backlog; p95 seek-to-preview target under 250 ms on local SSD for proxy media |
| UI interaction | Timeline drag/trim remains responsive while proxy job runs |
| Multi-layer preview | At least two simultaneous video layers at proxy resolution without sustained UI freeze |
| Long timeline | No progressive slowdown caused by mounting/preloading every asset |
| Memory | Stable memory over a 30-minute playback/edit session; bounded cache and cleanup |
| Export | NVENC used only after a successful runtime test; CPU fallback produces a valid file |
| Non-NVIDIA PC | All editing and export remain usable through supported software paths |

A 30 FPS preview target does not imply the editor UI must re-render at 30/60 FPS. The media element/compositor presents frames independently; React handles interaction and controls.

### 13.4 Manual test matrix

Test at minimum:
1. RTX 3060, current NVIDIA driver, bundled FFmpeg.
2. RTX 3060 with NVENC test intentionally failing (simulate or test fallback).
3. Windows machine without NVIDIA GPU.
4. WebView2 GPU disabled/unavailable in a controlled test environment.
5. H.264 8-bit footage.
6. HEVC footage if available.
7. High-resolution/high-bitrate footage.
8. Footage with variable frame rate.
9. Mixed frame rates and aspect ratios.
10. Long timeline with many clips, captions, graphic overlays and audio lanes.

---

## 14. Implementation task breakdown for Claude Code / Codex

Implement in small reviewable PRs/commits. Before each change, inspect the current file and tests; do not blindly apply this plan if the code has moved.

### M0 — Baseline and repository map
- [x] Re-read the current `LivePreview.tsx`, `TimelinePlayer`, `Timeline.tsx`, `render.py`, `web.py`, `api.ts`, and Tauri startup (done per milestone, before each change).
- [x] Repeatable benchmarks (added 2026-12-10, after M1–M6, so the "before" numbers are the per-milestone ones below):
  - `scripts/bench_media.py [--clip X] [--runs N]`: capability check, scene render CPU vs NVDEC, 720p proxy both
    ways, final encode x264 vs NVENC; makes a 20 s 4K test clip when no clip is given. RTX 3060, system FFmpeg
    8.1.2: check 1.5 s; real 4K 50p clip: scene 5.15 → 3.74 s, proxy 9.6 → 6.8 s, final 18.3 → 4.0 s (synthetic
    clip: 2.75 → 2.51, 4.1 → 4.2, 5.6 → 3.0 s; it decodes too easily to show NVDEC's gain).
  - `scripts/bench_preview.mjs <port> "<draft>" <starts…>`: in the running editor over CDP (WebView2 via
    `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=…`, or a browser): GPU renderer, fps, script time,
    dropped frames, playhead advance, seeks per 61-step scrub.
- [x] Settings persistence: preview prefs in localStorage (`appearance.ts`), render prefs in `longform.json`
  (`longform/settings.py`); job status through the existing job log/progress (`progress_reporter`).
- [x] No behaviour changes in M0: n/a in hindsight (the baseline came per milestone).

### M1 — Capability diagnostics (done 2026-12-10)
- [x] Add capability detection: **one module, `crcontent/media_engine.py`** (about 150 lines; split into a package when M3 adds proxies).
- [x] GPU/driver/VRAM/usage: **read from `nvidia-smi`** (ships with every NVIDIA driver) instead of adding the `nvidia-ml-py` dependency; no driver gives state `unknown`.
- [x] API routes for status, refresh, metrics and diagnostics: added in `crcontent/web.py` like the other routes (no separate router).
- [x] Extend `frontend/lib/api.ts` types and calls (`GpuStatus`, `GpuMetrics`, `CapabilityState`).
- [x] Read-only Settings → Performance section: each feature labelled Detected / Test passed / Unavailable / Not in this FFmpeg / Test failed / Browser-managed; WebGL2 is tested with a real draw; metrics poll every 2 s only while the section is on screen; Copy report and Check again.
- [x] Unit tests (`tests/test_media_engine.py`): no FFmpeg, no nvidia-smi, encoder listed but the driver refuses it, hung test, nvidia-smi failure, cached status.
- Measured on the RTX 3060 dev PC (system FFmpeg 8.1.2): the full check takes 1.2 s; NVENC H.264/HEVC, NVDEC (h264_cuvid), CUDA hwaccel and libass all pass. Not yet checked with the bundled release FFmpeg.
- M0's benchmark project and baseline numbers are still to do: interactive smoothness needs measuring in the running app.

### M2 — Preview scheduling (done 2026-12-10)
- [x] Sync logic: **one module, `frontend/lib/mediaSync.ts`** (`planSync` + `useMediaSync`), not a `media-engine/` folder.
- [x] `TimelinePlayer` is unchanged and still the clock.
- [x] `Media` keeps one `<video>` per layer and switches source in place (no `key={src}` remount); the outgoing clip is paused on switch; a new clip starts at the playhead on `loadedmetadata` and plays on `canplay`.
- [x] Seeks: playing, drift under 0.08 s is left alone, up to 0.5 s is eased with ±10% speed, above that one seek; paused/scrubbing, one seek at a time and on `seeked` one more to the latest playhead (positions in between dropped). A seek slower than 250 ms shows a small spinner over the last frame.
- [x] `preload="auto"` kept for the preview's 1–3 elements. Revisited 2026-12-10 in WebView2: the scene list's
  thumbnails *were* a long list of live videos (72 `<video>` on a 70-scene draft, most fully buffered): with them the
  preview dropped to 29–37 fps (trace: `Layerize` 1.9 s of 5 s), hidden 48–52 fps. Now `lib/videoStill.ts` grabs each
  thumbnail's frame off-screen (4 at a time, cached) and shows a picture: 3 videos left on the page.
- [x] Active elements already bounded by layout (fill 1, fit 2, split 2, +1 B-roll).
- [x] Metrics: seeks, average/slow seeks, skipped stale seeks, eased drifts, frames/dropped, shown in Settings → Performance and in Copy report. Settings → Performance also flags a software WebGL renderer (SwiftShader / Basic Render) as the WebView2 GPU path being off (section 6.5). Tests: `frontend/lib/mediaSync.test.ts`.
- [x] Checked in the browser dev app (Chrome, RTX 3060) on the "Crows Can Count" Short: a 61-step scripted drag issued 15 seeks (never overlapping; 108 ms average, 613 ms worst) and ended settled on the last position; 6 s of playback: 1 seek (the clip change), 0 dropped frames, the start-up lead of ~0.1 s eased out by speed within 0.6 s. Not yet checked in the Tauri/WebView2 build.
- `requestVideoFrameCallback` not used: nothing needs per-frame timing yet.

### M3 — Proxy pipeline (done 2026-12-10)
- [x] `crcontent/proxies.py`: key = sha1(resolved path | size | mtime_ns | profile); `cache/proxies/<key>.mp4` + `<key>.json` sidecar.
- [x] Own one-worker queue (`ThreadPoolExecutor(max_workers=1)`), separate from the render's `JobPool`; FFmpeg at below-normal priority.
- [x] Profile `v2-720-g15`: 720 px short side, source frame rate kept, no audio, `-g 15` (NVENC ignored `-force_key_frames`: one keyframe per 8 s; `-g` gives one per 0.5 s), NVENC `-cq 25` after `nvenc_available()`, else x264 veryfast crf 25. Written to `.part.mp4`, checked with ffprobe (duration within 0.5 s, 720 short side), then renamed.
- [x] API: `POST /api/media/proxies` {path, mode} (status, queued when wanted), `POST /api/media/proxies/cancel`, `DELETE /api/media/proxies?path=`, `GET /api/media/cache`, `POST /api/media/cache/cleanup`. The path is a query/body field (library paths have slashes), checked by the same `_media_file` as the other routes.
- [x] Preview only: `frontend/lib/useProxy.ts` swaps the `<video>` source to a ready proxy; a "Proxy" / "Proxy NN%" badge shows it. Drafts and renders never see the proxy path (checked: no draft mentions it).
- [x] Cleanup: least recently used proxies past 20 GB are deleted after each new one; crash leftovers (`.part.mp4`) too; no proxy is made with under 2 GB free. Settings → Performance: Off / Auto / Prefer, copies made, Delete copies.
- Modes: Auto = short side over 1080 px (4K); Prefer = over 720 px. Default Auto.
- Measured (dev PC, RTX 3060, Chrome): a 25 s 4K clip → 720p proxy in 9.2 s, 274 MB → 22 MB. Same 61-step scrub on the "Crows" Short (1080p clips), three passes each: originals 66–88 ms per seek, 17–22 seeks landed; proxies 61 / 32 / 3 ms, 47–56 seeks landed.
- Follow-up (2026-12-10): proxy size 540p / 720p / 1080p (Settings → Performance; part of the key, profile `v3-g15`); photos get an upright (EXIF) JPEG copy at the same short side; clicking the preview's Proxy badge gives "Make the copy again" and "Play the original for this clip" (kept in localStorage); the next scene's clip gets its copy made ahead; `-fps_mode passthrough` keeps a variable-frame-rate source's frame times exactly (tested: every timestamp within 2 ms). Bundled release FFmpeg (`src-tauri/ffmpeg-dist`, 9.0.2 essentials) passes every M1 check and makes the 4K proxy.
- Still open: the measurements in the Tauri/WebView2 window (needs the dev app restarted with `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=…`).

### M4 — Preview compositor (profiled 2026-12-10: no WebGL needed yet)
- [x] Profile the existing CSS compositor before adding WebGL. Measured in Chrome and Edge (`next dev`) with rAF frame
  timing, `long-animation-frame` attribution and `getVideoPlaybackQuality`:
  - 28 s Short (Lycurgus, photos + clips + B-roll + 4 live graphics): 59 fps, p95 16.8 ms, style/layout/paint 2 ms in
    28 s, 8 of 964 video frames dropped. The CSS compositor is not a bottleneck.
  - 6:31 long video (Crows, 70 scenes): **4–17 fps**, ~6.7 s of script per 8 s played. The cause was React, not the
    compositor: the playhead lived in `useDraftTimeline` state at the page, so every ~50 ms tick redrew the whole
    editor (Timeline ~1 s, SceneBin ~0.5 s, Storyboard per 6 s). Hiding panels did not help.
- [x] Fixed the measured bottleneck (React, not GPU): the playhead now lives in a small store (`PlayheadStore` in
  `useDraftTimeline.ts`); `timeline.now`/`pos` are getters for handlers, and only what draws it subscribes
  (`usePlayhead`: LiveFrame, LiveControls, Transcript, the timeline's clock / playhead line / split button;
  `usePlayheadScene`: the playing-scene highlight and the effect picker). Long video after: **52–55 fps**, ~0.5 s script
  per 8 s, at the opening, middle and end screen.
- [x] Implement WebGL2 only for the first measurable bottleneck. None measured (also checked in WebView2 and the
  release build, 2026-12-10: after the thumbnail fix the main thread is script / paint / layout, no GPU or compositor
  stall; 49–60 fps with 0–1 dropped video frames): revisit only if a profile shows
  style/layout/paint or dropped video frames as the cost (e.g. many stacked blurred fit layouts, or 4K without proxies).
- [x] n/a until WebGL is built: transforms/crop/opacity/crossfade/colour first, DOM/CSS fallback, effect parity
  tests against FFmpeg, context-loss handling (the conditions for that work, kept for when a profile asks for it).

### M5 — FFmpeg hardware paths (done 2026-12-10)
- [x] `render.nvenc_available()` keeps its name and cache but now reads M1's check (`media_engine.status()`), so the
  render, proxies, highlights and Settings agree on one test.
- [x] `fetch_ffmpeg.py` prints encoders / decoders / hwaccels / filters (NVENC, CUVID, cuda, ass, scale_cuda,
  overlay_cuda); still fails only without libass, warns (never fails) on Windows without h264_nvenc. Bundled 9.0.2
  essentials: everything present.
- [x] NVDEC, measured first on the real `render_scene` graph (RTX 3060, 8 s scenes, two runs each):
  4K 50p fill 5.0 → 3.8–4.3 s, 4K 60p fill 5.0–5.5 → 3.4–4.2 s, 1440p fill 2.5–2.8 → 1.9 s; fit (blur-bound) 6–9%
  faster; **1080p fill no faster** (1.31–1.56 vs 1.39–1.43 s). 4K → 720p proxy 10.9 → 7.9–8.2 s. Decoded frames are
  bit-identical to CPU decoding (framemd5). So `render.decode_args()` adds `-hwaccel cuda` (frames back to the CPU
  filters; no `-hwaccel_output_format cuda`) only for 8-bit 4:2:0 H.264/HEVC clips with a short side over 1080 px,
  after M1's cuda test passed. Used by every scene/B-roll video input and by proxies.
- [x] Fallback: `run()` retries a failed command once without `-hwaccel cuda` and with x264 for an NVENC
  intermediate (`_on_cpu`); a proxy retries once decoded on the CPU. The final encode's NVENC → x264 retry with a log
  line was already in the Shorts, long-video and highlights paths; `.part` output + atomic rename unchanged.
- [x] Captions / Khmer shaping / audio mix / BT.709 tags: `finalize()` is unchanged (decode only affects scene
  intermediates, whose frames are bit-identical). Full backend suite passes (741).
- [x] Release build (2026-12-10, `npm run build`, 272 MB NSIS installer; the built app run from `target\release`, not
  installed): its frozen engine runs the bundled FFmpeg 9.0.2 and reports NVENC / CUDA decode / libass available on
  the RTX 3060. Found: Settings labelled that FFmpeg "installed on this computer" (the installed layout is
  `<resources>\ffmpeg`, not `ffmpeg-dist`); fixed in `media_engine._bundled` (tested; the next build shows it).
  Not done: running the installer itself.
- Not done, on purpose: the intermediate's retry isn't written to the job log (it never was); 10-bit HEVC stays on
  the CPU (it would need p010 handling in the filters).

### M6 — Stabilization and settings (done 2026-12-10)
- [x] Settings → Performance: proxy mode (Off / Auto / Prefer) and preview copy size (540p / 720p / 1080p, standing in
  for "preview quality ¼ / ½ / full") from M3; new **Render on: Auto / CPU only**. It is the existing
  `render.encoder` in `longform.json` (no second settings store; older `nvenc` reads as Auto), now read by every
  render through `render.gpu_ok()`: final encode, scene intermediates, NVDEC and proxies. A separate "hardware
  decoding" toggle was left out: one switch covers the GPU, and the preview's decoding is browser-managed.
- [x] One final-encode path, `render.export()`: the setting + NVENC test + room check, and the NVENC → x264 retry with a
  log line. The Shorts editor render, music videos and campaign clips used to encode the final video on the CPU
  only; they now follow the setting too (the three hand-written retries in long video / doc-Shorts / highlights
  became calls to it).
- [x] Metrics panel and report: from M1/M2 (In use now, preview playback, Copy report). Copy is the export (a file
  download is unreliable in WebView2).
- [x] VRAM: `media_engine.gpu_roomy()` (nvidia-smi, re-read at most every 5 s): a GPU job starting with under 1 GB
  free runs on the CPU instead; unknown counts as room (a failure still falls back). Cache pressure: proxies' LRU at
  20 GB and the 2 GB free-disk floor (M3).
- [x] README: "NVIDIA graphics cards (Windows)" under Desktop app.
- [x] Matrix, measured on the Lycurgus Short (28 s, 4 live graphics, captions): final encode Auto (NVENC) 49 s vs
  CPU 76 s; both 1080×1920 H.264 BT.709 + AAC, same length, SSIM 0.991 between them (NVENC's file 76 MB vs 51 MB,
  under the 30 Mbps cap). Full backend suite 744 passed; frontend tsc/eslint clean.
- [x] WebView2 measured (dev app and release build, below in section 15), benchmarks in M0. Also found and fixed on
  the way: the timeline's filmstrip/waveform cache (`Timeline.tsx useCache`) re-asked every missing item whenever one
  arrived, cancelling those in flight: a 70-scene draft sent 9,480 filmstrip and 1,107 waveform requests (~130 per
  clip) and kept the engine too busy to serve the voiceover, so play did nothing for minutes. Now each is asked once
  (141 / 70).

---

## 15. Definition of done

The first production-ready NVIDIA acceleration release is complete when:

Checked 2026-12-10 on the RTX 3060 PC:

- [x] Starts normally with and without a usable NVIDIA GPU: the RTX 3060 (dev and release); no GPU simulated with
  `CUDA_VISIBLE_DEVICES=-1`: every check "unavailable", intermediates/decode/final on x264, a valid video out. Not
  tried on a physical non-NVIDIA PC.
- [x] Capabilities reported accurately: real test frames (M1); WebView2 renderer read in the app: "ANGLE (NVIDIA
  GeForce RTX 3060 … Direct3D11)"; bundled-FFmpeg label fixed (M5).
- [x] No freeze while proxies are made: 4K → 1080p proxy during playback, 43 fps (47 without), 0 dropped frames.
- [x] High-resolution sources through proxies (M3: 4K → 720p, badge, scrub 61 → 3 ms seeks).
- [x] No stale seeks: one seek at a time, latest position on `seeked` (M2); WebView2 dev 48 seeks / 61 moves at
  117–135 ms, release 37 seeks at 73 ms, never overlapping.
- [x] Clock in sync: the voice is the clock; the playhead advanced 7.2–7.7 s per 8 s played (the rest is the start).
- [x] Responsive with multi-layer layouts: release build, 70-scene long video 49–60 fps, Short 59 fps; dev build
  47–54 fps (was 4–17 fps before M4, 29–37 before the thumbnail fix).
- [x] Exports use original media (drafts never hold a proxy path, M3).
- [x] NVENC only after a real runtime test (media_engine's test frame, read by `nvenc_available`).
- [x] CPU fallback reliable and visible: per-step retry, logged final-encode fallback, Settings labels and Render on.
- [x] Regression tests: backend suite 744+ passed, frontend 32; `finalize()` unchanged by the GPU work except the
  encoder choice (NVENC vs x264 SSIM 0.991 on a real Short).
- [x] Cleanup: proxies LRU / `.part` / cancel (M3), one `<video>` per layer and released thumbnail decoders,
  GPU jobs gated on free video memory, engines and processes end with the app.
- [x] Measured and documented here (sections 14 and 15) and re-runnable with the two bench scripts.

---

## 16. Engineering references

Use official documentation and validate API/version details during implementation:

- Tauri 2: https://v2.tauri.app/
- Microsoft WebView2: https://learn.microsoft.com/en-us/microsoft-edge/webview2/
- WebView2 process model: https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/process-model
- WebCodecs API: https://developer.mozilla.org/en-US/docs/Web/API/WebCodecs_API
- WebGL2: https://developer.mozilla.org/en-US/docs/Web/API/WebGL2RenderingContext
- FFmpeg documentation: https://ffmpeg.org/ffmpeg.html
- FFmpeg hardware acceleration: https://ffmpeg.org/ffmpeg.html#Hardware-acceleration
- NVIDIA Video Codec SDK: https://developer.nvidia.com/video-codec-sdk
- NVIDIA NVML / Management Library: https://developer.nvidia.com/management-library-nvml

---

## 17. Final instruction to the implementation agent

**Do not start by changing the export encoder. Start by measuring and fixing the interactive preview path.**

Inspect the latest repository code and map every current preview/media call path before editing. Reuse the current Tauri-launched Python engine, FastAPI API client, draft timeline model, `TimelinePlayer`, FFmpeg binary resolution, render queue, and settings persistence. Implement M1 first, then M2, then proxies. Do not implement WebGL effects or NVDEC globally until profiling demonstrates a specific benefit.

For every milestone:
1. Explain the existing behavior found in the current code.
2. List the files to be changed and why.
3. Implement the smallest complete vertical slice.
4. Add automated tests and run relevant existing tests/lint/build.
5. Report exact commands and results; do not claim tests passed unless they were run.
6. Preserve CPU fallback and existing video output quality.
7. Update this document when implementation decisions change.

**Success means the editor feels smooth while editing on the RTX 3060—not merely that FFmpeg reports an NVENC encoder.**
