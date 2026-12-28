"""Rule 1: the hook beat (0-2 s) shows the animal in motion. Candidate clips are scored and the best one wins, with
the 2 s of it to show.

Each clip is sampled (SAMPLE_FPS) and, between samples, tracked corners fit the camera's move (pan, zoom: a
similarity transform, RANSAC), and dense optical flow measures how far everything else travels besides it: the
subject's own motion, as a distance (fine detail like fur can't fake it). So:
- a slow zoom or pan: the camera moves, nothing in the frame does -> rejected, unless the planned shot asks for one
- static: neither moves -> rejected
- dark (fades, night shots) or soft -> rejected
Every window of the beat's length is scored (own motion, sharpness, exposure; never across a cut or in the first
fade-in). The best window then goes to Gemini with the planned shot (match.py), and judged() applies what it saw:
the wrong animal, no movement, a logo or an intro rejects it. Clips that fail are listed with the reason.
"""
import json
import math
import re
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from ..highlights.visual import sharpness
from ..render import duration

SAMPLE_FPS = 8
SAMPLE_W = 480
SCAN_SECONDS = 20.0      # how much of a clip is scanned for its best window
SKIP_START = 0.4         # stock clips often fade in from black
CUT_JUMP = 38.0          # a mean grey-level change this big between samples is a cut, not motion
OWN_MOTION_MIN = 1.5     # % of the width the animal travels per sample, besides the camera: under it it's still
OWN_MOTION_FULL = 4.0    # ... from here on, full marks for motion
CAMERA_MOVE = 0.001      # camera travel (fraction of the width per sample) that counts as a pan or zoom
DARK = 0.16              # mean brightness under this: too dark for the first frame people see
SOFT = 0.35              # sharpness under this: blurred
CAMERA_SHOT = re.compile(r"\b(zoom|pan|push[- ]?in|dolly|track(ing)?|tilt|crane|drift)", re.I)  # a shot that's the camera's move



@dataclass
class Sample:
    t: float
    bright: float
    sharp: float
    own: float = 0.0       # the subject's motion: % of the width it travels, besides the camera's move
    camera: float = 0.0    # the camera's move: fraction of the width travelled (pan + zoom)
    cut: bool = False


@dataclass
class Scan:
    file: str
    seconds: float
    start: float = 0.0         # the best window
    own: float = 0.0
    camera: float = 0.0
    sharp: float = 0.0
    bright: float = 0.0
    score: float = 0.0
    reject: str = ""           # why the clip can't open the Short ("" = it can)
    camera_shot: bool = False  # the planned shot is a zoom or pan: the animal needn't move
    check: dict = field(default_factory=dict)  # Gemini's look at the window

    def to_json(self) -> dict:
        return {k: round(v, 3) if isinstance(v, float) else v for k, v in asdict(self).items()}


def focus_sharpness(gray: np.ndarray, rows: int = 6, cols: int = 4) -> float:
    """0..1 like highlights' sharpness(), but of the sharpest quarter of the frame: wildlife footage keeps the animal
    in focus over a blurred background, which drags the whole frame's score down."""
    h, w = gray.shape
    tiles = [sharpness(gray[r * h // rows:(r + 1) * h // rows, c * w // cols:(c + 1) * w // cols])
             for r in range(rows) for c in range(cols)]
    top = sorted(tiles)[-max(1, len(tiles) // 4):]
    return float(np.mean(top))


def _samples(path: Path, seconds: float, start: float = 0.0) -> list[tuple[float, np.ndarray]]:
    """(time, grey frame SAMPLE_W wide) for `seconds` of the clip from `start`."""
    import cv2

    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "json", str(path)], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True).stdout
    stream = json.loads(probe)["streams"][0]   # json, not csv: some clips print width and height on separate lines
    w, h = int(stream["width"]), int(stream["height"])
    out_h = round(SAMPLE_W * h / w / 2) * 2
    cmd = ["ffmpeg", "-v", "error", *(["-ss", f"{start:.2f}"] if start > 0 else []), "-i", str(path),
           "-t", f"{seconds:.2f}", "-an",
           "-vf", f"fps={SAMPLE_FPS},scale={SAMPLE_W}:{out_h}:flags=area", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    raw = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True).stdout
    n = SAMPLE_W * out_h * 3
    return [((k + 0.5) / SAMPLE_FPS, cv2.cvtColor(np.frombuffer(raw[k * n:(k + 1) * n], np.uint8)
                                                  .reshape(out_h, SAMPLE_W, 3), cv2.COLOR_BGR2GRAY))
            for k in range(len(raw) // n)]


FLOW_W = 240  # dense flow is measured on frames this wide (fast, and fine detail like fur can't fake motion)


def motion(prev: np.ndarray, cur: np.ndarray) -> tuple[float, float, bool]:
    """(own motion, camera move, cut) between two grey frames. The camera's move (pan, zoom) is fitted from tracked
    corners; own motion is how far the frame's parts travel besides it: dense optical flow minus the camera's flow,
    its 95th percentile (the moving animal, not the still background), in % of the frame width. A distance, not a
    change in brightness: a still close-up of fur changes many pixels by a hair's shift, but goes nowhere."""
    import cv2

    raw = float(np.abs(cur.astype(np.int16) - prev.astype(np.int16)).mean())
    if raw > CUT_JUMP:
        return 0.0, 0.0, True
    h, w = prev.shape
    camera, m = 0.0, None
    p0 = cv2.goodFeaturesToTrack(prev, maxCorners=300, qualityLevel=0.01, minDistance=7)
    if p0 is not None and len(p0) >= 12:
        p1, ok, _ = cv2.calcOpticalFlowPyrLK(prev, cur, p0, None, winSize=(21, 21), maxLevel=3)
        good = ok.ravel() == 1
        if good.sum() >= 12:
            m, _ = cv2.estimateAffinePartial2D(p0[good], p1[good], method=cv2.RANSAC, ransacReprojThreshold=2.0)
            if m is not None:
                scale = math.hypot(m[0, 0], m[1, 0])
                camera = (math.hypot(m[0, 2] + (scale - 1) * w / 2, m[1, 2] + (scale - 1) * h / 2)
                          + abs(scale - 1) * w / 2) / w
    fh = round(FLOW_W * h / w)
    a, b = (cv2.resize(f, (FLOW_W, fh), interpolation=cv2.INTER_AREA) for f in (prev, cur))
    flow = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    if m is not None:  # the camera's own flow at every point, in the small frame's pixels
        ys, xs = np.mgrid[0:fh, 0:FLOW_W].astype(np.float32)
        k = w / FLOW_W
        flow[..., 0] -= (m[0, 0] - 1) * xs + m[0, 1] * ys + m[0, 2] / k
        flow[..., 1] -= m[1, 0] * xs + (m[1, 1] - 1) * ys + m[1, 2] / k
    bx, by = FLOW_W // 10, fh // 10
    travel = np.hypot(flow[..., 0], flow[..., 1])[by:fh - by, bx:FLOW_W - bx]
    own = float(np.percentile(travel, 95)) / FLOW_W * 100
    return own, camera, False


def has_camera_move(path: Path, start: float, seconds: float) -> bool:
    """Whether the camera already pans or zooms in these `seconds` of a clip (render adds a slow push-in when not)."""
    frames = _samples(path, min(seconds, 2.0), start)
    if len(frames) < 3:
        return True  # can't tell: leave the clip as it is
    moves = [motion(a[1], b[1])[1] for a, b in zip(frames, frames[1:])]
    return float(np.mean(moves)) > CAMERA_MOVE


def windows(path: Path, beat: float, total: float, most: float = SCAN_SECONDS) -> list[Scan] | None:
    """Every window of `beat` seconds in the clip's first `most` seconds, scored, in order (none across a cut or in
    the first fade-in). None when the clip can't be read."""
    frames = _samples(path, min(total, most))
    if len(frames) < 3:
        return None
    samples = []
    for k, (t, gray) in enumerate(frames):
        s = Sample(t, float(gray.mean() / 255), focus_sharpness(gray))
        if k:
            s.own, s.camera, s.cut = motion(frames[k - 1][1], gray)
        samples.append(s)
    per = SAMPLE_FPS
    span = max(2, round(beat * per))
    out = []
    for i in range(1, max(2, len(samples) - span + 1)):
        win = samples[i:i + span]
        if not win or win[0].t < SKIP_START and total > beat + SKIP_START or any(s.cut for s in win[1:]):
            continue
        own = float(np.mean([s.own for s in win]))
        camera = float(np.mean([s.camera for s in win]))
        sharp = float(np.mean([s.sharp for s in win]))
        bright = float(np.mean([s.bright for s in win]))
        exposure = max(0.0, 1 - abs(bright - 0.5) / 0.45)
        score = 0.5 * min(own / OWN_MOTION_FULL, 1) + 0.3 * sharp + 0.2 * exposure
        out.append(Scan(str(path), total, round(max(win[0].t - 0.5 / per, 0), 3), own, camera, sharp, bright, score))
    return out


def scan(path: Path, beat: float, shot: str = "") -> Scan:
    """The clip's best window of `beat` seconds, or why none will do (`shot`: the planned shot, for CAMERA_SHOT)."""
    total = duration(path)
    found = windows(path, beat, total)
    if found is None:
        return Scan(str(path), total, reject="couldn't read the clip")
    if not found:
        return Scan(str(path), total, reject="no stretch without a cut")
    best = max(found, key=lambda s: s.score)
    best.camera_shot = bool(CAMERA_SHOT.search(shot))
    best.reject = _reject(best)
    return best


def _reject(s: Scan) -> str:
    """Why a clip's window can't open the Short ("" = it can): too dark, no motion of its own, or soft."""
    if s.bright < DARK:
        return f"too dark (brightness {s.bright:.2f})"
    if s.own < OWN_MOTION_MIN and not s.camera_shot:
        return "slow zoom or pan: only the camera moves" if s.camera > CAMERA_MOVE else "static: nothing moves"
    if s.sharp < SOFT:
        return f"soft or blurred (sharpness {s.sharp:.2f})"
    return ""


def scan_window(path: Path, start: float, beat: float, shot: str = "") -> Scan:
    """The hook rules for the `beat` seconds of a clip from `start` (a window picked by hand, not the best one)."""
    total = duration(path)
    frames = _samples(path, beat + 1 / SAMPLE_FPS, start)
    if len(frames) < 3:
        return Scan(str(path), total, start, reject="couldn't read that stretch of the clip")
    samples = []
    for k, (t, gray) in enumerate(frames):
        s = Sample(t, float(gray.mean() / 255), focus_sharpness(gray))
        if k:
            s.own, s.camera, s.cut = motion(frames[k - 1][1], gray)
        samples.append(s)
    win = samples[1:]
    out = Scan(str(path), total, start, float(np.mean([s.own for s in win])), float(np.mean([s.camera for s in win])),
               float(np.mean([s.sharp for s in win])), float(np.mean([s.bright for s in samples])),
               camera_shot=bool(CAMERA_SHOT.search(shot)))
    out.reject = "a cut inside this stretch" if any(s.cut for s in win) else _reject(out)
    return out


ACTION_VERSION = 4       # bump when best_start decides differently, so kept answers are worked out again
ACTION_SECONDS = 60.0    # how much of a clip best_start looks through
ACTION_WINDOW = 1.0      # the windows it compares: a longer one would open on a second of nothing before the action
ACTION_BEGUN = 0.5       # the action has begun in the first window with this share of the liveliest one's motion
ACTION_OWN = 0.4         # that window's own motion must reach this...
ACTION_GAIN = 1.5        # ... and beat the clip's opening by this much, or the clip starts at 0 as it always did
ACTION_SHARP = 0.7       # ... and keep at least this share of the opening's sharpness: a blurred lens in motion isn't action
LIVELY_GAIN = 2.0        # ... by this much when the opening already moves: a good start isn't traded for a little more


def best_start(path: Path, seconds: float) -> float:
    """Where a clip should start so a cut of `seconds` opens on its action: as the liveliest stretch begins (its peak
    is often a blur, or an animal already out of frame), when that is clearly livelier than the clip's opening; else 0. The answer is kept beside the clip.
    It finds movement, not meaning: the editor's start handle still decides. Never raises (no OpenCV, a clip that
    can't be read: 0)."""
    path = Path(path)
    window = ACTION_WINDOW
    try:
        st = path.stat()
        note = path.with_suffix(".action.json")
        key = f"{st.st_size}-{st.st_mtime_ns}-{seconds:.1f}-v{ACTION_VERSION}"
        try:
            kept = json.loads(note.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            kept = {}
        if isinstance(kept.get(key), (int, float)):
            return float(kept[key])
        start, total = 0.0, duration(path)
        if total > window + 1:
            opening = scan_window(path, 0.0, window)
            clear = [s for s in windows(path, window, total, ACTION_SECONDS) or []
                     if s.bright >= DARK and s.sharp >= ACTION_SHARP * opening.sharp]
            peak = max((s.own for s in clear), default=0.0)
            begun = next((s for s in clear if s.own >= ACTION_BEGUN * peak), None)
            # a small animal moves few pixels, so _reject's "static" verdict doesn't count here: only the comparison does
            gain = LIVELY_GAIN if opening.own >= ACTION_OWN else ACTION_GAIN
            if begun and begun.own >= ACTION_OWN and begun.own >= gain * opening.own:
                start = min(begun.start, max(total - seconds, 0.0))
        start = round(start, 2)
        try:
            note.write_text(json.dumps({**kept, key: start}), encoding="utf-8")
        except OSError:
            pass  # a read-only folder: worked out again next time
        return start
    except Exception:  # OpenCV isn't installed, or the clip can't be read
        return 0.0


def judged(s: Scan, check: dict) -> Scan:
    """`s` with Gemini's look at its window applied (match.check): the wrong animal, one that doesn't move, a logo or
    an intro rejects it. (How well it shows the planned shot is its match score, weighed by the picker.)"""
    s.check = check
    if s.reject:
        return s
    if not check.get("animal", True):
        s.reject = f"not the right animal ({check.get('seen', '')})"
    elif check.get("logo_or_text"):
        s.reject = "logo, watermark or text in the shot"
    elif check.get("intro_or_title"):
        s.reject = "an intro, title card or fade"
    elif check.get("in_motion") is False and not s.camera_shot:
        s.reject = f"the animal doesn't move in the frames Gemini saw ({check.get('seen', '')})"
    return s
