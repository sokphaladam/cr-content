"""A thumbnail looked at the way the feed shows it: small, next to other ocean videos.

Checks what moved click-through rate on the wildlife channel (2.6% on "How Sea Creatures Cheat Death..."):
- the words: three or fewer, and they add to the title rather than repeat it
- the picture: not mostly blue-green (every ocean thumbnail is), a warm accent, enough contrast, not busy
and saves <name>-160.png, the cover at 160 px wide, to judge it at phone size. Plain ffmpeg + Python, no keys.

    python make.py --thumb-check thumbnail.jpg --title "My upload title" --thumb-text "NEVER DIES"
"""
import subprocess
from pathlib import Path

from .longform.retention import Finding, promise_words

W, H = 160, 90
SEA_MAX = 0.6        # share of pixels that are ocean blue-green
WARM_MIN = 0.03      # share of strong warm pixels (orange, red, yellow, pink) that catches the eye
CONTRAST_MIN = 45.0  # luma standard deviation
BUSY_MAX = 30.0      # mean neighbour difference at 160 px: above it the picture reads as clutter


def _pixels(image: Path, preview: Path | None = None) -> bytes:
    vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    if preview is not None:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(image), "-vf", vf, "-frames:v", "1", str(preview)],
                       stdin=subprocess.DEVNULL, check=True)
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(image), "-vf", vf, "-frames:v", "1",
                           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                          stdin=subprocess.DEVNULL, capture_output=True, check=True).stdout


def measure(px: bytes) -> dict:
    n = len(px) // 3
    r, g, b = px[0::3], px[1::3], px[2::3]
    luma = [(299 * r[i] + 587 * g[i] + 114 * b[i]) / 1000 for i in range(n)]
    mean = sum(luma) / n
    contrast = (sum((y - mean) ** 2 for y in luma) / n) ** 0.5
    sea = sum(1 for i in range(n) if b[i] > r[i] + 25 and g[i] > r[i] and luma[i] > 25) / n
    warm = sum(1 for i in range(n) if r[i] > 150 and r[i] > b[i] + 50 and (r[i] > g[i] + 40 or g[i] > 140)) / n
    pink = sum(1 for i in range(n) if r[i] > 170 and b[i] > 120 and g[i] < r[i] - 60) / n
    busy = sum(abs(luma[i] - luma[i + 1]) + abs(luma[i] - luma[i + W])
               for i in range(n - W) if (i + 1) % W) / (2 * n)
    return {"brightness": mean, "contrast": contrast, "sea": sea, "warm": warm + pink, "busy": busy}


def penalty(found: list[Finding]) -> int:
    """Lower is better: a bad finding counts 2, a warning 1. Used to pick the best of several drawn covers."""
    return sum({"bad": 2, "warn": 1}.get(f.level, 0) for f in found)


def check(image: Path, title: str = "", text: str = "", preview: bool = True) -> tuple[list[Finding], dict]:
    image = Path(image)
    out = image.with_name(f"{image.stem}-160.png") if preview else None
    m = measure(_pixels(image, out))
    m["preview"] = str(out) if out else ""
    f: list[Finding] = []
    words = text.split()
    if words:
        if len(words) > 5:
            f.append(Finding("bad", "words", f"{len(words)} words on the cover.", "Three or fewer, huge."))
        elif len(words) > 3:
            f.append(Finding("warn", "words", f"{len(words)} words on the cover.", "Three or fewer read at phone size."))
        tw, ti = set(promise_words(text)), set(promise_words(title))
        if tw and ti and len(tw & ti) / len(tw) >= 0.6:
            f.append(Finding("warn", "words", f"\"{text}\" repeats the title.",
                             "Let the cover add what the title doesn't: a number, a twist or a question."))
    if m["sea"] > SEA_MAX:
        f.append(Finding("warn", "colour", f"{m['sea']:.0%} of the cover is ocean blue-green: it blends in beside "
                         "other ocean videos.", "Use a dark or plain background, or a warm-coloured subject."))
    if m["warm"] < WARM_MIN:
        f.append(Finding("warn", "colour", "No warm accent (orange, red, yellow, pink).",
                         "Add one: yellow text, a red arrow, an orange or pink animal."))
    if m["contrast"] < CONTRAST_MIN:
        f.append(Finding("warn", "contrast", f"Low contrast ({m['contrast']:.0f}).",
                         "Darken the background or brighten the subject so it pops at small size."))
    if m["busy"] > BUSY_MAX:
        f.append(Finding("warn", "clutter", "The picture is busy at feed size.",
                         "One subject filling half the frame on a calm background."))
    if not any(x.level != "ok" for x in f):
        f.append(Finding("ok", "cover", "Reads well at feed size."))
    return f, m
