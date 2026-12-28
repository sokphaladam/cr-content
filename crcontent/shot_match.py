"""Shot matching: stock clips from different cameras cut together as one film.

Each clip is measured where its shot starts (brightness, contrast, colour cast) and nudged part of the way toward the
middle of the video's own clips, before the project's look is applied. Small, clamped steps: a night dive stays dark
and a reef stays blue; only the jump between one clip and the next gets smaller. FFmpeg and plain Python, no AI."""
import math
import statistics
import subprocess
from dataclasses import dataclass
from pathlib import Path

SIDE = 48            # frames are measured this small
SECONDS, RATE = 3.0, 2  # how much of the shot is looked at, frames a second
PULL = 0.6           # how far toward the video's middle a clip's brightness and contrast go
CAST_PULL = 0.4      # ... its colour cast
GAMMA = (0.8, 1.25)
CONTRAST = (0.92, 1.12)
CHANNEL = (0.95, 1.05)
DARK = 0.07          # a shot this dark is meant to be: it is never lifted much
DARK_GAMMA = 1.08


@dataclass
class Stats:
    mean: float      # mean brightness, 0..1
    spread: float    # brightness of the 90th percentile minus the 10th
    red: float       # red and blue against green: the colour cast
    blue: float


def measure(path: Path, start: float = 0.0, photo: bool = False, aspect: float = 0.0) -> Stats | None:
    """The shot's Stats, None when the file can't be read. `aspect` (width / height): only the middle part a frame of
    that shape shows is measured, not the sides the crop throws away."""
    seek = [] if photo or start <= 0 else ["-ss", f"{start:.2f}"]
    pick = "" if photo else f"fps={RATE},"
    if aspect:
        pick += f"crop='min(iw,ih*{aspect:.4f})':'min(ih,iw/{aspect:.4f})',"
    try:
        raw = subprocess.run(["ffmpeg", "-v", "error", *seek, "-i", str(path), *([] if photo else ["-t", str(SECONDS)]),
                              "-an", "-vf", f"{pick}scale={SIDE}:{SIDE}:flags=area", *(["-frames:v", "1"] if photo else []),
                              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    if len(raw) < SIDE * SIDE * 3:
        return None
    r, g, b = raw[0::3], raw[1::3], raw[2::3]
    luma = sorted(0.2126 * x + 0.7152 * y + 0.0722 * z for x, y, z in zip(r, g, b))
    n = len(luma)
    green = max(sum(g) / n, 1.0)
    return Stats(sum(luma) / n / 255, (luma[int(n * 0.9)] - luma[int(n * 0.1)]) / 255,
                 max(sum(r) / n, 1.0) / green, max(sum(b) / n, 1.0) / green)


def _clamp(v: float, limits: tuple[float, float]) -> float:
    return min(max(v, limits[0]), limits[1])


def filters(stats: list[Stats | None]) -> list[str]:
    """One FFmpeg filter per shot ("" = leave it): toward the median of all of them. Fewer than two measured shots
    have nothing to match."""
    known = [s for s in stats if s]
    if len(known) < 2:
        return [""] * len(stats)
    mid = Stats(*(statistics.median(getattr(s, k) for s in known) for k in ("mean", "spread", "red", "blue")))
    out = []
    for s in stats:
        if s is None or not 0.02 < s.mean < 0.98:
            out.append("")
            continue
        goal = _clamp(s.mean + PULL * (mid.mean - s.mean), (0.03, 0.97))
        gamma = _clamp(math.log(s.mean) / math.log(goal), GAMMA)  # eq raises to 1 / gamma
        if s.mean < DARK:
            gamma = min(gamma, DARK_GAMMA)
        contrast = _clamp(1 + PULL * (mid.spread / max(s.spread, 0.05) - 1), CONTRAST)
        red = _clamp((mid.red / s.red) ** CAST_PULL, CHANNEL)
        blue = _clamp((mid.blue / s.blue) ** CAST_PULL, CHANNEL)
        steps = []
        if abs(red - 1) > 0.008 or abs(blue - 1) > 0.008:
            steps.append(f"colorchannelmixer=rr={red:.3f}:bb={blue:.3f}")
        if abs(gamma - 1) > 0.02 or abs(contrast - 1) > 0.02:
            steps.append(f"eq=gamma={gamma:.3f}:contrast={contrast:.3f}")
        out.append(",".join([*steps, "format=yuv420p"]) if steps else "")
    return out


def match(shots: list[tuple[Path | None, float, bool]], aspect: float = 0.0) -> list[str]:
    """filters() for (file, start second, is a photo) shots; a missing file is left alone."""
    return filters([measure(p, at, photo, aspect) if p else None for p, at, photo in shots])
