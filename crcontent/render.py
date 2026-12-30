"""FFmpeg rendering: per-scene clips -> concatenated video -> captions + music burned in."""
import functools
import json
import math
import random
import subprocess
import threading
from pathlib import Path

from .config import FPS, HEIGHT, WIDTH
from .visuals import IMAGE_EXTS

GRADIENT_PALETTES = [
    ("0x1e3c72", "0x2a5298", "0x6a11cb"),
    ("0x0f2027", "0x203a43", "0x2c5364"),
    ("0x42275a", "0x734b6d", "0xb24592"),
    ("0x134e5e", "0x71b280", "0x0b3d2e"),
    ("0x232526", "0x414345", "0x8e0e00"),
]


# a scene's FFmpeg run is given this long before it counts as stalled: ~5 s of work for 7 s of 1080p normally,
# so even a slow CPU-only machine is far inside it
SCENE_TIMEOUT = 90.0
SCENE_TIMEOUT_PER_SECOND = 10.0
# an encode that reports progress is stalled after this long without a word (its silent last step, moving the index to
# the front of a big file on a slow disk, takes a minute or two)
PROGRESS_TIMEOUT = 300.0


def run(cmd: list[str], cwd: Path | None = None, timeout: float | None = None) -> None:
    """Run FFmpeg; RuntimeError when it fails. `timeout` (seconds): kill a run that takes longer and try once more,
    then fail. FFmpeg 8.1 has been seen to freeze for good just before finishing a scene (no CPU, file never closed);
    without a limit the job would show as rendering forever."""
    # stdin=DEVNULL: ffmpeg reads stdin for key commands; it must never touch ours (the desktop app's keep-alive pipe)
    for attempt in (1, 2):
        try:
            proc = subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=timeout)
            break
        except subprocess.TimeoutExpired:  # subprocess.run has killed it
            print(f"  ! ffmpeg stalled for {timeout:.0f}s on {Path(cmd[-1]).name}"
                  + ("; trying again" if attempt == 1 else ""), flush=True)
            cmd = _on_cpu(cmd) or cmd  # a GPU that hung once tends to hang again
    else:
        raise RuntimeError(f"ffmpeg stalled twice ({timeout:.0f}s each) making {Path(cmd[-1]).name}. "
                           "Try the render again.")
    if proc.returncode != 0:
        if (cpu := _on_cpu(cmd)) is not None:  # the GPU encoder refused (busy, driver): the same file on the CPU
            return run(cpu, cwd, timeout)
        raise RuntimeError(f"ffmpeg failed ({proc.returncode}):\n{' '.join(cmd)}\n{proc.stderr[-2000:]}")


X264_INTERMEDIATE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "10"]
# about crf 10's quality, 4x faster on an RTX 3060 (measured on stock clips at 1920x1080)
NVENC_INTERMEDIATE = ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "constqp", "-qp", "12"]


def intermediate() -> list[str]:
    """Encoder arguments for a near-lossless intermediate (encoded once more by finalize): the NVIDIA GPU's encoder
    when FFmpeg can use one, else x264."""
    return list(NVENC_INTERMEDIATE if nvenc_available() and gpu_ok() else X264_INTERMEDIATE)


def _on_cpu(cmd: list[str]) -> list[str] | None:
    """`cmd` with its GPU decode dropped and its GPU intermediate encode swapped for x264; None when it has neither."""
    out, i = [], 0
    while i < len(cmd):
        if cmd[i:i + 2] == ["-hwaccel", "cuda"]:
            i += 2
            continue
        out.append(cmd[i])
        i += 1
    n = len(NVENC_INTERMEDIATE)
    at = next((i for i in range(len(out) - n + 1) if out[i:i + n] == NVENC_INTERMEDIATE), None)
    if at is not None:
        out = [*out[:at], *X264_INTERMEDIATE, *out[at + n:]]
    return None if out == cmd else out


# NVDEC only pays above 1080p: measured on an RTX 3060, a 4K or 1440p H.264 scene renders 20-30% faster (fill) or
# 6-9% (fit: the blur dominates), a 1080p one no faster. Frames come back to the CPU filters and are bit-identical.
NVDEC_ABOVE = 1080
_nvdec: bool | None = None


def decode_args(media: Path) -> list[str]:
    """`-hwaccel cuda` for a big 8-bit 4:2:0 H.264/HEVC clip when NVDEC works here, else nothing (CPU decode)."""
    global _nvdec
    if _nvdec is None:
        from . import media_engine
        _nvdec = media_engine.status()["ffmpeg"].get("cuda_hwaccel") == "available"
    if not _nvdec or not gpu_ok():
        return []
    try:
        codec, pix, w, h = _video_format(str(media), media.stat().st_mtime_ns)
    except Exception:
        return []
    return ["-hwaccel", "cuda"] if codec in ("h264", "hevc") and pix in ("yuv420p", "yuvj420p") and min(w, h) > NVDEC_ABOVE else []


@functools.lru_cache(maxsize=256)
def _video_format(path: str, _mtime: int) -> tuple[str, str, int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=codec_name,pix_fmt,width,height", "-of", "json", path],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True).stdout
    st = json.loads(out)["streams"][0]
    return st["codec_name"], st.get("pix_fmt", ""), int(st["width"]), int(st["height"])


def run_progress(cmd: list[str], seconds: float, progress, cwd: Path | None = None) -> None:
    """run(), calling `progress` with 0..1 as FFmpeg gets through `seconds` of output (read from -progress)."""
    import tempfile

    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen([cmd[0], "-progress", "pipe:1", "-nostats", *cmd[1:]], cwd=cwd,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err, text=True,
                                encoding="utf-8", errors="replace")
        stalled = threading.Event()

        def kill() -> None:
            stalled.set()
            proc.kill()

        def watch() -> threading.Timer:
            timer = threading.Timer(PROGRESS_TIMEOUT, kill)
            timer.daemon = True
            timer.start()
            return timer

        timer = watch()
        try:
            for line in proc.stdout:
                timer.cancel()
                timer = watch()
                key, _, value = line.strip().partition("=")
                if key in ("out_time_us", "out_time_ms") and value.isdigit() and seconds > 0:
                    progress(min(int(value) / 1e6 / seconds, 1.0))  # both are microseconds (FFmpeg's naming)
            code = proc.wait()
        except BaseException:  # the job was stopped (or progress failed): don't leave FFmpeg encoding on its own
            proc.kill()
            proc.wait()
            raise
        finally:
            timer.cancel()
        if stalled.is_set():
            raise RuntimeError(f"ffmpeg stalled ({PROGRESS_TIMEOUT:.0f}s without progress) making {Path(cmd[-1]).name}. "
                               "Try the render again.")
        if code != 0:
            err.seek(0)
            raise RuntimeError(f"ffmpeg failed ({code}):\n{' '.join(cmd)}\n"
                               f"{err.read().decode('utf-8', 'replace')[-2000:]}")


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True,
    ).stdout
    return float(json.loads(out)["format"]["duration"])


# a still's short side is cut to this: enough to cover a 2x 1080p frame without upscaling
STILL_MAX = 4096


def _real_still(photo: Path) -> Path:
    """`photo`, or a copy of it ffmpeg can open quickly: a PNG when its name lies about its format (an AVIF or HEIC
    saved as .jpg: ffmpeg opens those as a video container, which has no -framerate), a smaller JPEG when it is
    huge."""
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "format=format_name:stream=width,height", "-of", "json", str(photo)],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
    info = json.loads(probe.stdout or "{}")
    fmt = info.get("format", {}).get("format_name", "")
    stream = (info.get("streams") or [{}])[0]
    big = min(stream.get("width", 0), stream.get("height", 0)) > STILL_MAX
    if not big and (not fmt or fmt == "image2" or fmt.endswith("_pipe")):
        return photo
    copy = photo.with_name(f"{photo.stem}.still.{'jpg' if big else 'png'}")
    if not copy.exists():
        shrink = ["-vf", f"scale='if(lt(iw,ih),{STILL_MAX},-2)':'if(lt(iw,ih),-2,{STILL_MAX})':flags=lanczos",
                  "-q:v", "2"] if big else []
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(photo), *shrink, "-frames:v", "1", str(copy)],
                       stdin=subprocess.DEVNULL, capture_output=True, check=True)
    return copy


# after a still is scaled: hold that one frame. (-loop 1 on the input decoded and scaled the photo again for every
# frame: two 20 MP scans made a scene slow enough to count as stalled.)
HOLD = f",loop=loop=-1:size=1:start=0,setpts=N/{FPS}/TB"


def _hold(media: Path | None) -> str:
    return HOLD if media and media.suffix.lower() in IMAGE_EXTS else ""


def _media_input(media: Path | None, length: float, start: float, size: tuple[int, int]) -> list[str]:
    """ffmpeg input args for a scene's clip (looped from `start`), photo (one frame: the filter chain
    adds _hold) or, with no media, a slowly moving gradient."""
    W, H = size
    if media and media.suffix.lower() in IMAGE_EXTS:
        return ["-framerate", str(FPS), "-i", str(_real_still(media))]
    if media:
        return [*decode_args(media), "-stream_loop", "-1", *(["-ss", f"{start:.3f}"] if start > 0 else []), "-i", str(media)]
    c0, c1, c2 = random.choice(GRADIENT_PALETTES)
    return ["-f", "lavfi", "-i", f"gradients=s={W}x{H}:r={FPS}:c0={c0}:c1={c1}:c2={c2}:n=3:speed=0.015"]


CUT_ZOOMS = [1.0, 1.18, 1.08, 1.25, 1.12]  # the framings a clip punches between at its cuts (like fx.FRAMINGS)
CLEAN_ZOOMS = [1.0, 1.08, 1.0, 1.1, 1.04]   # ... in a clean edit: a second camera, not a punch (and it stays sharp)
CRISP = "unsharp=5:5:0.45:5:5:0"            # a clean edit's enlarged clips (a 16:9 stock clip cropped to 9:16) get their edges back
ENLARGED = 1.15                             # from this much enlargement
# the scenes' grade without a look (like fx.CLEAN_GRADE): no darkening, a little contrast and colour (eq works in YUV:
# no round trip to RGB for video clips)
CLEAN_GRADE = "eq=contrast=1.04:saturation=1.08"


def _pace_filter(W: int, H: int, impacts: list[float], cuts: list[float], hit_style: str = "",
                 aim: tuple[float, float] = (0.5, 0.5), zooms: list[float] = CUT_ZOOMS) -> str:
    """Filter for a scene's pacing (pacing.impacts / pacing.cuts): at each cut the shot punches in or out to the next
    framing; on each hit it zooms in hard, shakes and flashes white for a few frames, as `hit_style` sets
    (pacing.HIT_STYLES: a video clip gets its zoom, shake and flash; the colour split and ring are photos only).
    `aim`: where the subject is in the frame (x, y fractions): the punches zoom toward it, like face tracking
    (zoompan keeps the window inside the picture). "null" without either."""
    from .pacing import hit_style as _hit_style

    hs = _hit_style(hit_style)
    impacts = [b for b in impacts if b >= 0]
    cuts = [c for c in cuts if c > 0]
    if not impacts and not cuts:
        return "null"
    T = f"(in/{FPS})"  # zoompan counts input frames; eq has the time itself (t)

    def hits(time: str) -> str:
        return "+".join(f"if(gte({time},{b:.3f}),exp(-({time}-{b:.3f})*7),0)" for b in impacts) or "0"

    strike = hits(T)
    n = "+".join(f"gte({T},{c:.3f})" for c in cuts) or "0"
    framing = "1"
    for k in range(len(zooms) - 1, 0, -1):
        framing = f"if(eq(mod({n},{len(zooms)}),{k}),{zooms[k]},{framing})"
    z = f"({framing})*(1+{hs['zoom']}*({strike}))"  # firm, not wild (like fx.render_shot's impacts)
    x = f"iw*{aim[0]:.3f}-iw/zoom/2+iw/zoom*{0.015 * hs['shake']:.4f}*({strike})*sin({T}*91)"
    y = f"ih*{aim[1]:.3f}-ih/zoom/2+ih/zoom*{0.012 * hs['shake']:.4f}*({strike})*sin({T}*73)"
    flash = f"{0.85 * hs['flash'] / 0.92:.3f}*pow({hits('t')},4)" if impacts and hs["flash"] else "0"
    return (f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={W}x{H}:fps={FPS},"
            f"eq=brightness='{flash}':eval=frame,setsar=1,format=yuv420p")


def _aim(src: tuple[int, int], size: tuple[int, int], focus: tuple[float, float]) -> tuple[float, float]:
    """Where `focus` (fractions of the source picture) lands in the frame after _cover's scale and crop."""
    s = max(size[0] / src[0], size[1] / src[1])
    out = []
    for n, f, frame in ((src[0] * s, focus[0], size[0]), (src[1] * s, focus[1], size[1])):
        crop = min(max(n * f - frame / 2, 0), n - frame)
        out.append(round((n * f - crop) / frame, 3))
    return out[0], out[1]


def _enlarged(clip: Path, size: tuple[int, int]) -> float:
    """How many times a clip is enlarged to cover the frame (1 when it can't be read)."""
    try:
        w, h = _size(clip)
        return max(size[0] / w, size[1] / h)
    except (subprocess.CalledProcessError, KeyError, IndexError, ZeroDivisionError):
        return 1.0


def _cover(W: int, H: int, focus: tuple[float, float] | None = None) -> str:
    """Scale to cover W x H and crop to it: centred, or around `focus` (x, y as fractions of the picture) and kept
    inside it."""
    crop = f"crop={W}:{H}"
    if focus and isinstance(focus[0], (tuple, list)):  # a tracked path [(t, x, y)]: the crop follows it
        from .eye_track import expr
        focus = (expr(focus, 1), expr(focus, 2))
    if focus:
        x, y = (f"{v:.3f}" if isinstance(v, float) else f"({v})" for v in focus)
        crop += (f":x='min(max(iw*{x}-ow/2,0),iw-ow)'"
                 f":y='min(max(ih*{y}-oh/2,0),ih-oh)'")
    return f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,{crop},setsar=1,fps={FPS},format=yuv420p"


def render_scene(footage: Path | None, voice: Path | None, length: float, out: Path, start: float = 0.0,
                 size: tuple[int, int] = (WIDTH, HEIGHT), look: str = "", drift: int = 0, layout: str = "fill",
                 footage2: Path | None = None, broll: list[tuple[Path, float, float]] = (),
                 bright: bool = False, impacts: list[float] = (), cuts: list[float] = (),
                 focus: tuple[float, float] | None = None, push: bool = False, speed: float = 1.0,
                 hit_style: str = "", enter: tuple[float, float] | None = None, match: str = "", clean: bool = False,
                 track: bool = True, adjust: dict | None = None, stabilize: bool = False,
                 smooth: bool = False) -> tuple[float, float] | None:
    """One scene: background cropped to `size` (9:16 by default) and looped/trimmed to the narration length.

    voice=None renders a silent track (music videos add the song in finalize); `start` skips into a video
    clip, so one clip can fill several shots without repeating the same frames. `look`: a colour grade from
    styles.LOOKS (music videos), so clips from different sources look like one film. `drift`: 1 or -1 slowly
    pans a video clip right or left across the shot, like a camera move; 0 keeps it still.
    `layout`: fill (cropped to the frame), fit (the whole clip over a blurred copy of itself) or split (`footage`
    on top, `footage2` below). `broll`: (clip or photo, at, seconds) cutaways that cover the frame for a while.
    `focus`: where the subject is in a video clip (x, y as fractions), so a fill crop keeps it in the frame instead
    of cutting it off-centre. `push`: a video clip gets a slow push-in (for one with no camera move of its own).
    `track`: False keeps a fill crop still on `focus`.
    `enter`: where the viewer's eye was at the end of the shot before (fractions of the frame): a tracked fill clip
    opens with its subject there (eye trace). Returns where a tracked clip's subject ends on screen, else None.
    `speed`: a video clip plays this many times faster (2 = twice as fast, 0.5 = slow motion): a beat that shows a
    stretch of the clip longer or shorter than the voice (trimmed with a start and an end) fits its length.
    `match`: a filter that brings the clip's colour toward the video's other clips (shot_match), before the look.
    `clean`: a clean edit (VideoScript.motion): gentle re-framing, enlarged clips sharpened, no pumped-up opening.
    `adjust`: the scene's colour sliders (styles.ADJUST), after the look. `stabilize` takes the shake out of a video
    clip; `smooth` draws in-between frames for a slowed one. Both leave a split layout and the cutaways alone.
    """
    from .styles import adjust_filter

    W, H = size
    photo = bool(footage and footage.suffix.lower() in IMAGE_EXTS)
    exit_at = None
    if footage and not photo and layout == "fill" and not drift and track:
        from . import eye_track  # the crop follows the subject, and opens where the last shot left the eye
        try:
            src = _size(footage)
        except (subprocess.CalledProcessError, KeyError, IndexError):  # unreadable: the crop stays still
            src = (W, H)
        room = abs(src[0] / src[1] - W / H) > 0.02 * W / H  # same shape (16:9 into 16:9): nothing to move
        if room and (path := eye_track.track(footage, start, length, speed, focus)):
            focus, exit_at = eye_track.framing(path, src, size, enter)
    fit = _cover(W, H, focus)
    if drift:
        # 6% bigger than the frame, then the crop window glides from one side to the other over the shot
        frames = max(round(length * FPS), 1)
        x = f"(iw-ow)*n/{frames}" if drift > 0 else f"(iw-ow)*(1-n/{frames})"
        fit = (f"scale={round(W * 1.06) // 2 * 2}:{round(H * 1.06) // 2 * 2}:force_original_aspect_ratio=increase,"
               f"fps={FPS},crop={W}:{H}:x='{x}':y='(ih-oh)/2',setsar=1,format=yuv420p")
    if clean:
        from .styles import look_filter
        # the opening shot looks like the rest of the video, a touch brighter: a feed is watched on a phone
        grade = (look_filter(look) if look else CLEAN_GRADE) + (",eq=brightness=0.02" if bright else "")
    elif look and not (bright and look == "natural"):  # Natural keeps the opening shot's lift below
        from .styles import look_filter
        grade = look_filter(look)
    elif bright:
        # the opening shot is what people see in the feed for under a second: lift it instead of darkening it
        # (the hook and captions have their own box and outline, so they stay readable)
        grade = "eq=brightness=0.03:contrast=1.06:saturation=1.25"
    else:
        # clean: no darkening (it lifted nothing but haze and crushed nothing either); captions carry their own
        # outline and box, so they read on bright frames anyway
        grade = CLEAN_GRADE
    grade += adjust_filter(adjust)
    def finish(clip: Path | None, matched: str) -> str:
        """A clip's own grade: matched to the others, the look, then crisp when it had to be enlarged."""
        steps = [matched, grade]
        if clean and clip and clip.suffix.lower() not in IMAGE_EXTS and _enlarged(clip, size) >= ENLARGED:
            steps.append(CRISP)
        return ",".join(s for s in steps if s)

    base_grade = finish(footage, match) if layout != "split" else grade
    video = bool(footage and not photo)
    smooth = smooth and video and speed < 0.99 and layout != "split"
    retime = "deshake=rx=32:ry=32:edge=mirror," if video and stabilize else ""
    if video and abs(speed - 1.0) > 0.01:
        retime += f"setpts=PTS/{speed:.4f},"
    if smooth:
        # no bigger than the frame needs first: drawing 4K in-betweens takes several times as long
        retime += f"scale={W}:{H}:force_original_aspect_ratio=increase:force_divisible_by=2,minterpolate=fps={FPS}:mi_mode=mci,"
    inputs = _media_input(footage, length, start, size)
    if layout == "split":
        inputs += _media_input(footage2, length, 0.0, size)
        half = H // 2 // 2 * 2
        vf = f"[0:v]{_cover(W, half)}{_hold(footage)}[top];[1:v]{_cover(W, H - half)}{_hold(footage2)}[bot];[top][bot]vstack,{grade}[base]"
    elif layout == "fit" and footage:
        vf = (f"[0:v]{retime}fps={FPS},split[a][b];[a]{_cover(W, H)},boxblur=24:2,eq=brightness=-0.18[bg];"
              f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease,setsar=1[fg];"
              f"[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p{_hold(footage)},{base_grade}[base]")
    elif photo:
        # still photo: slow, gentle "Ken Burns" push-in so the scene doesn't look frozen (8%: a camera move, not a
        # zoom effect). Lanczos up to 2x first, so zoompan's crop window always shrinks rather than magnifies
        frames = round(length * FPS)
        vf = (f"[0:v]scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase:flags=lanczos,"
              f"crop={W * 2}:{H * 2}{HOLD},"
              f"zoompan=z='min(1+{0.08 / max(frames, 1):.6f}*on,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              # RGB to YUV with the BT.709 matrix (FFmpeg's default is BT.601; finalize tags the video BT.709)
              f":d=1:s={W}x{H}:fps={FPS},setsar=1,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,{base_grade}[base]")
    elif footage and push:
        # a clip whose camera never moves: the same slow push-in a photo gets, from a 2x cover so it stays sharp
        frames = round(length * FPS)
        vf = (f"[0:v]{retime}{_cover(W * 2, H * 2, focus)},"
              f"zoompan=z='min(1+{0.06 / max(frames, 1):.6f}*on,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":d=1:s={W}x{H}:fps={FPS},setsar=1,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,{base_grade}[base]")
    elif footage:
        vf = f"[0:v]{retime}{fit},{base_grade}[base]"
    else:
        vf = f"[0:v]{fit}[base]"

    # cutaways: each one timed to start `at` seconds in and laid over the frame while it lasts
    current = "base"
    for k, (clip, at, seconds, *more) in enumerate(broll):
        # (clip, at, seconds[, dissolve seconds[, speed[, start second in the clip[, its shot_match filter]]]])
        fade = min(float(more[0]), seconds / 2) if more and more[0] else 0.0
        pace = float(more[1]) if len(more) > 1 and more[1] else 1.0
        slow = f"setpts=PTS/{pace:.4f}," if abs(pace - 1.0) > 0.01 and clip.suffix.lower() not in IMAGE_EXTS else ""
        dissolve = f",format=yuva420p,fade=t=in:st={at:.3f}:d={fade:.3f}:alpha=1" if fade > 0 else ""
        n_inputs = sum(1 for a in inputs if a == "-i")
        inputs += _media_input(clip, seconds, float(more[2]) if len(more) > 2 else 0.0, size)
        own_grade = finish(clip, more[3] if len(more) > 3 else "")
        vf += (f";[{n_inputs}:v]{slow}{_cover(W, H)}{_hold(clip)},trim=duration={seconds:.3f},setpts=PTS-STARTPTS+{at:.3f}/TB,{own_grade}{dissolve}[b{k}];"
               f"[{current}][b{k}]overlay=enable='between(t,{at:.3f},{at + seconds:.3f})':eof_action=pass[o{k}]")
        current = f"o{k}"
    aim = (0.5, 0.5)
    if exit_at and not push:
        aim = exit_at  # the tracked crop keeps the subject about here
    elif focus and footage and layout == "fill" and not drift and not push and (impacts or cuts):
        aim = _aim(_size(footage), (W, H), focus)
    vf += f";[{current}]{_pace_filter(W, H, impacts, cuts, hit_style, aim, CLEAN_ZOOMS if clean else CUT_ZOOMS)}[v]"

    audio_index = sum(1 for a in inputs if a == "-i")
    audio_in = ["-i", str(voice)] if voice else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    run(["ffmpeg", "-y", "-hide_banner", *inputs, *audio_in,
         "-filter_complex", f"{vf};[{audio_index}:a]aresample=44100,apad[a]",
         "-map", "[v]", "-map", "[a]", "-t", f"{length:.3f}",
         # near-lossless: an intermediate, encoded once more in finalize(); crf 20 here + the final encode was two
         # generations of loss
         *intermediate(),
         "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
         str(out)], timeout=SCENE_TIMEOUT + SCENE_TIMEOUT_PER_SECOND * length * (20 if smooth else 1))  # in-betweens are slow to draw
    return exit_at


def concat(clips: list[Path], workdir: Path, out_name: str) -> Path:
    listing = workdir / "concat.txt"
    listing.write_text("".join(f"file '{c.name}'\n" for c in clips), encoding="utf-8")
    run(["ffmpeg", "-y", "-hide_banner", "-f", "concat", "-safe", "0", "-i", listing.name,
         "-c", "copy", out_name], cwd=workdir)
    return workdir / out_name


# the final video's bitrate ceiling: only there to stop a pathological frame (static, confetti) from ballooning the
# file. Without film grain a clean picture sits far below it at crf 16; the platforms re-encode the upload anyway,
# and the better the upload, the better what they make of it (YouTube's VP9 at 1440p from a 2560x1440 upload)
MAX_RATE, BUF_SIZE = "30M", "60M"
_nvenc: bool | None = None


def nvenc_available() -> bool:
    """Whether FFmpeg can encode H.264 on an NVIDIA GPU here (has h264_nvenc, and a driver that takes a test frame)."""
    global _nvenc
    if _nvenc is None:  # the capability check's own test frame (media_engine), run once per engine
        from . import media_engine
        _nvenc = media_engine.status()["ffmpeg"].get("nvenc_h264") == "available"
    return _nvenc

def _gpu_setting() -> str:
    """The render setting (longform.json render.encoder): auto (the GPU when it works) | nvenc | cpu."""
    from .longform import settings
    return str(settings.load()["render"].get("encoder", "auto")).lower()


def gpu_ok(choice: str | None = None) -> bool:
    """Whether a render may use the NVIDIA GPU now: not set to CPU only, and the GPU has room (media_engine)."""
    from . import media_engine
    return (choice or _gpu_setting()).lower() not in ("cpu", "x264") and media_engine.gpu_roomy()


def export_encoder(choice: str | None = None) -> str:
    """The final encode's encoder: "nvenc" when the setting allows the GPU (`choice` overrides it, e.g. highlights'
    own setting), its test frame passed and it has room; else "x264"."""
    return "nvenc" if gpu_ok(choice) and nvenc_available() else "x264"


def export(workdir: Path, video_name: str, ass_name: str, out: Path, music: Path | None, log=print,
           choice: str | None = None, **kw) -> str:
    """finalize() on export_encoder(); a failed NVENC encode runs once more on the CPU (logged). The encoder used."""
    enc = export_encoder(choice)
    try:
        finalize(workdir, video_name, ass_name, out, music, encoder=enc, **kw)
    except RuntimeError as e:
        if enc != "nvenc":
            raise
        log(f"      ! NVENC failed ({str(e).splitlines()[0][:100]}); encoding on the CPU")
        enc = "x264"
        finalize(workdir, video_name, ass_name, out, music, encoder=enc, **kw)
    return enc


# Loudness. Shorts and Reels play back to back at about -14 LUFS; a quieter video sounds weak next to them (the
# platforms turn loud videos down, but never quiet ones up). The voice is set to VOICE_LUFS first and the music
# MUSIC_BELOW dB under it (then ducked further while the voice speaks), so the voice always stays on top; the
# finished mix is then brought to TARGET_LUFS with its peaks held under TRUE_PEAK.
TARGET_LUFS = -14.0
TRUE_PEAK = -1.0  # dBTP
VOICE_LUFS = -16.0
MUSIC_BELOW = 13.0  # dB under the voice


def loudness(path: Path, stream: str = "a:0") -> float:
    """Integrated loudness (LUFS) of a file's audio; -70 for silence or no audio."""
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", f"0:{stream}?",
                           "-af", "loudnorm=print_format=json", "-f", "null", "-"],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = proc.stderr[proc.stderr.rfind("{"):]
    try:
        value = float(json.loads(tail[:tail.find("}") + 1])["input_i"])
    except (ValueError, KeyError):
        return -70.0
    return value if value > -70 else -70.0


def _gain(measured: float, target: float, most: float = 24.0) -> float:
    """dB to move `measured` LUFS to `target`, at most `most` dB up (silence is left alone)."""
    return 0.0 if measured <= -69 else min(target - measured, most)


MUSIC_DROP = 0.3     # seconds the music falls away before a cut...
MUSIC_DROP_TO = 0.1  # ...to this share of its level (-20 dB), then slams back on the cut


def music_drop_filter(cuts) -> str:
    """An ffmpeg audio filter that drops the music to near silence for MUSIC_DROP s before each of `cuts` (seconds)
    and brings it back hard on the cut: the gap a whoosh fills and the cut's hit lands in. "" for no cuts."""
    terms = [f"(1-{1 - MUSIC_DROP_TO}*min(clip((t-{c - MUSIC_DROP:.3f})/0.04,0,1),clip(({c:.3f}-t)/0.01,0,1)))"
             for c in sorted(cuts) if c >= MUSIC_DROP]
    # small frames: the volume is evaluated per frame, so the 10-40 ms ramps need ~3 ms steps to stay click-free
    return f"asetnsamples=n=128,volume='{'*'.join(terms)}':eval=frame" if terms else ""


def _mix_audio(workdir: Path, video_name: str, music: Path | None, music_volume: float,
               soundtrack: Path | None, effects: list[tuple], voice_gain: float = 1.0, music_duck: float = 1.0,
               music_drops=()) -> str:
    """Mix the voice (the video's own audio), ducked music and sound effects, or a music video's song, into a WAV
    at TARGET_LUFS. Returns its name in workdir."""
    raw, final = "mix_raw.wav", "mix.wav"
    stereo = "aresample=44100,aformat=channel_layouts=stereo"
    cmd = ["ffmpeg", "-y", "-hide_banner"]
    clips: list[int] = []
    if soundtrack:
        cmd += ["-i", str(soundtrack.resolve()), "-filter_complex", f"[0:a]{stereo}[a]"]
    else:
        voice_db = _gain(loudness(workdir / video_name), VOICE_LUFS) + (20 * math.log10(voice_gain) if voice_gain > 0 else -120)
        cmd += ["-i", video_name]
        clips = [k for k, e in enumerate(effects) if len(e) > 3 and e[3]]  # timeline clips (timeline.sound_events)
        duckers = [k for k in clips if effects[k][3].get("duck")]       # ...that dip the music while they play
        duck_music = music is not None and music_duck > 0
        # the voice, and copies of it as the key that ducks the music and keeps timeline sounds under the voice
        keys = (["[mkey]"] if duck_music else []) + (["[vkey]"] if clips else [])
        split = f",asplit={1 + len(keys)}[voice]{''.join(keys)}" if keys else "[voice]"
        parts = [f"[0:a]{stereo},volume={voice_db:.2f}dB{split}"]
        mixed = ["[voice]"]
        if music:
            # music_volume (0.25 by default, as before) nudges the level around MUSIC_BELOW
            music_db = _gain(loudness(music), VOICE_LUFS - MUSIC_BELOW) + 20 * math.log10(max(music_volume, 0.01) / 0.25)
            cmd += ["-stream_loop", "-1", "-i", str(music.resolve())]
            drop = music_drop_filter(music_drops)
            parts.append(f"[1:a]{stereo},volume={music_db:.2f}dB{',' + drop if drop else ''}[bg]")
            mixed.append("[duck]" if duck_music else "[bg]")
        for k, (path, at, vol, *rest) in enumerate(effects):
            idx = (2 if music else 1) + k  # inputs: 0 the video, 1 the music (if any), then the effects
            cmd += ["-i", str(path.resolve())]
            ms = max(round(at * 1000), 0)
            cut = ""
            if rest and (o := rest[0]):
                # a timeline clip: its trimmed part of the sound, faded in and out; never less than 5 ms each way, so a
                # sound cut mid-wave starts and stops without a click
                fi, fo = max(o["fade_in"], 0.005), max(o["fade_out"], 0.005)
                cut = (f"atrim=start={o['in']:.3f}:duration={o['dur']:.3f},asetpts=PTS-STARTPTS,"
                       f"afade=t=in:d={fi:.3f},afade=t=out:st={max(o['dur'] - fo, 0):.3f}:d={fo:.3f},")
            # effects sit at voice level, a little under it (vol 1 = the hook's hit)
            out = f"[fx{k}][dk{k}]" if k in duckers and duck_music else f"[fx{k}]"
            parts.append(f"[{idx}:a]{stereo},{cut}adelay={ms}|{ms},volume={vol * 0.55:.3f}" + (f",asplit=2{out}" if "dk" in out else out))
            if k not in clips:
                mixed.append(f"[fx{k}]")
        if clips:
            # the voice comes first: timeline sounds dip a little (at most ~6 dB) while it speaks
            bus = "".join(f"[fx{k}]" for k in clips)
            parts.append(f"{bus}amix=inputs={len(clips)}:normalize=0[clipbus]" if len(clips) > 1 else f"{bus}anull[clipbus]")
            parts.append("[clipbus][vkey]sidechaincompress=threshold=0.05:ratio=3:attack=10:release=250[clipduck]")
            mixed.append("[clipduck]")
        if duck_music:
            # the music dips under the voice (and under timeline sounds marked to duck it); music_duck 1 = ratio 6
            key = "[mkey]" + "".join(f"[dk{k}]" for k in duckers)
            if duckers:
                parts.append(f"{key}amix=inputs={1 + len(duckers)}:normalize=0[mkeys]")
                key = "[mkeys]"
            parts.append(f"[bg]{key}sidechaincompress=threshold=0.03:ratio={1 + 5 * music_duck:.2f}:attack=15:release=350[duck]")
        if len(mixed) > 1:
            parts.append(f"{''.join(mixed)}amix=inputs={len(mixed)}:duration=first:normalize=0[a]")
        else:
            parts[0] = parts[0].replace("[voice]", "[a]")
        cmd += ["-filter_complex", ";".join(parts)]
    run([*cmd, "-map", "[a]", "-c:a", "pcm_s16le", raw], cwd=workdir)
    # the finished mix to TARGET_LUFS, its peaks limited (the gain is measured, so it's exact rather than pumping)
    gain = _gain(loudness(workdir / raw), TARGET_LUFS)
    # timeline sounds' sharp attacks overshoot between samples once AAC-encoded (measured -0.9 dBTP against the
    # limit's -1.0): 0.5 dB more headroom for those mixes only; other Shorts and music videos are limited as before
    limit = 10 ** ((TRUE_PEAK - (0.5 if clips else 0)) / 20)
    run(["ffmpeg", "-y", "-hide_banner", "-i", raw, "-af",
         f"volume={gain:.2f}dB,alimiter=limit={limit:.4f}:attack=5:release=60:level=false",
         "-c:a", "pcm_s16le", final], cwd=workdir)
    (workdir / raw).unlink(missing_ok=True)
    return final


def _with_emoji(workdir: Path, ass_name: str) -> str:
    """The subtitles to burn: `ass_name` with its emoji drawn in colour (emoji.emojify_ass), as a copy next to it."""
    from .emoji import emojify_ass

    ass = (workdir / ass_name).read_text(encoding="utf-8")
    drawn = emojify_ass(ass, workdir / "fonts")
    if drawn == ass:
        return ass_name
    name = f"{Path(ass_name).stem}.emoji.ass"
    (workdir / name).write_text(drawn, encoding="utf-8")
    return name


def _size(path: Path) -> tuple[int, int]:
    """(width, height) of a video's picture."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                          "-of", "json", str(path)], stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True).stdout
    stream = json.loads(out)["streams"][0]
    return int(stream["width"]), int(stream["height"])


def finalize(workdir: Path, video_name: str, ass_name: str, out: Path,
             music: Path | None, music_volume: float = 0.25, soundtrack: Path | None = None,
             fade_out: float = 0.0, effects: list[tuple] = (), progress=None,
             animation: bool = False, out_size: tuple[int, int] | None = None, encoder: str = "x264",
             voice_gain: float = 1.0, music_duck: float = 1.0, music_drops=()) -> None:
    """Burn captions, mix the audio (voice, ducked music, sound effects) at -14 LUFS, and write a web-optimized mp4.

    soundtrack replaces the video's own audio entirely (a music video's song); music is then ignored.
    fade_out: seconds the picture fades to black at the end (a music video's outro).
    effects: (sound file, start second, volume) sound effects (sfx.impact_track), optionally with a 4th item
    {in, dur, fade_in, fade_out} for a timeline clip (timeline.sound_events).
    voice_gain: the voice lane's volume (0 = muted) before the mix is brought to TARGET_LUFS.
    music_duck: how far the music dips under the voice, 0 (not at all) to 1 (the default, ratio 6).
    music_drops: cut times (seconds) the music drops out just before and slams back on (music_drop_filter).
    progress: called with 0..1 during the final encode (minutes for a full song).
    animation: tune the encoder for drawn pictures (flat colour, hard lines: anime, cartoons).
    out_size: (width, height) to upload at, when it differs from the video's: the picture is scaled first (Lanczos)
    and the captions drawn after, at the output size, so the text stays sharp (16:9 music videos go up at 2560x1440,
    which gets YouTube's better VP9 encode even for a 1080p source).
    encoder: "x264" (CPU) or "nvenc" (an NVIDIA GPU; see nvenc_available).
    Runs inside workdir with relative names so the subtitles filter avoids Windows drive-letter escaping.
    """
    # complex (HarfBuzz) shaping is required for Khmer subscripts/vowel reordering; "auto" picks simple
    vf = f"ass={_with_emoji(workdir, ass_name)}:fontsdir=fonts:shaping=complex"
    if out_size and tuple(out_size) != _size(workdir / video_name):
        vf = f"scale={out_size[0]}:{out_size[1]}:flags=lanczos,setsar=1,{vf}"
    if fade_out > 0:
        length = duration(workdir / video_name)
        vf += f",fade=t=out:st={max(length - fade_out, 0):.3f}:d={fade_out:.3f}"
    # tag the frames BT.709 (the encoder's -colorspace options alone don't reach frames that went through filters)
    vf += ",setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv"
    mix = _mix_audio(workdir, video_name, music, music_volume, soundtrack, list(effects), voice_gain, music_duck,
                     music_drops)
    cmd =["ffmpeg", "-y", "-hide_banner", "-i", video_name, "-i", mix,
           "-filter_complex", f"[0:v]{vf}[v]", "-map", "[v]", "-map", "1:a"]
    # the one encode that matters (the shots are near-lossless intermediates): quality-based at crf 16, slow preset,
    # aq-mode 3 (keeps dark gradients from banding), keyframes every 2 s, BT.709 tags (what the shots are converted
    # to, and how players show HD). Capped only against pathological frames (MAX_RATE)
    if encoder == "nvenc":  # the GPU's encoder (much faster); constant-quality VBR at about crf 16's quality
        cmd += ["-c:v", "h264_nvenc", "-preset", "p7", "-tune", "hq", "-rc", "vbr", "-cq", "17", "-b:v", "0",
                "-spatial-aq", "1", "-temporal-aq", "1", "-bf", "3", "-b_ref_mode", "middle", "-rc-lookahead", "32",
                "-profile:v", "high", "-g", str(FPS * 2), "-maxrate", MAX_RATE, "-bufsize", BUF_SIZE]
    else:
        cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "16", *(["-tune", "animation"] if animation else []),
                "-aq-mode", "3", "-g", str(FPS * 2), "-bf", "2", "-maxrate", MAX_RATE, "-bufsize", BUF_SIZE]
    cmd += ["-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-color_range", "tv",
            "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", "-shortest"]
    # encode beside the video and swap it in only when done: a failed encode never destroys the last good video
    tmp = out.resolve().with_name(f"{out.stem}.part{out.suffix}")
    try:
        if progress:
            run_progress([*cmd, str(tmp)], duration(workdir / video_name), progress, cwd=workdir)
        else:
            run([*cmd, str(tmp)], cwd=workdir)
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)


def thumbnail(video: Path, at: float, out: Path, workdir: Path, ass_name: str | None = None,
              size: tuple[int, int] = (WIDTH, HEIGHT), image: Path | None = None) -> None:
    """One frame of `video` (or the photo `image`) as a JPEG cover, graded, with the headline from `ass_name`
    (in workdir) on top.

    Runs inside workdir with relative names, like finalize(), so the ass filter avoids drive-letter escaping.
    """
    # a little punchier than the video itself (covers are seen tiny in a feed): +6% contrast, +15% colour (more turns
    # drawn art garish), a light contrast-adaptive sharpen (crisp without unsharp's halos), all on the picture only,
    # before the headline, so the letters' edges stay clean. The headline's own feathered gradient (captions.
    # build_thumbnail_ass) darkens behind the words, so the picture isn't dimmed all over; a faint vignette frames it
    W, H = size
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},setsar=1,"
          f"eq=contrast=1.06:saturation=1.15,cas=0.4")
    if ass_name:
        vf += f",vignette=angle=PI/6,ass={_with_emoji(workdir, ass_name)}:fontsdir=fonts:shaping=complex"
    source = ["-i", str(image.resolve())] if image else ["-ss", f"{at:.2f}", "-i", str(video.resolve())]
    # full-colour JPEG (4:4:4: no chroma smear on the red/yellow letters' edges) at high quality; YouTube takes
    # covers up to 2 MB, so a busy picture steps the quality down until it fits
    for q in (2, 3, 5, 8):
        run(["ffmpeg", "-y", "-hide_banner", *source, "-frames:v", "1", "-vf", vf, "-pix_fmt", "yuvj444p",
             "-q:v", str(q), str(out.resolve())], cwd=workdir)
        if out.stat().st_size < 1_950_000:
            break
