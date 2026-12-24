"""From Rhubarb's mouth shapes to the mouth of every video frame: at rest in silence, no flicker, short blends."""
from .analysis import FPS

QUIET = 0.04      # of the voice's loud parts: below it nobody hears speech
PAUSE = 5         # frames of quiet that make a pause; shorter ones are the stops inside words (t, k, p)
SHORTEST = 0.05   # seconds: a shorter shape only flickers. Not A, the shut lips of m, b and p: those must be seen
TRANSITION = 0.045  # seconds a change of shape takes; longer makes quick consonants look late


def pauses(level) -> list[tuple[float, float]]:
    """(start, end) in seconds of each time the mouth rests; it opens a frame before the sound, as people's do."""
    import numpy as np

    loud = level[level > 0.05 * level.max()]
    quiet = level < QUIET * np.percentile(loud, 90) if len(loud) else np.ones(len(level), bool)
    edges = np.flatnonzero(np.diff(np.concatenate(([0], quiet.astype(np.int8), [0]))))
    total = len(level)
    return [((a + 1 if a else 0) / FPS, (b - 1 if b < total else total) / FPS)
            for a, b in zip(edges[::2].tolist(), edges[1::2].tolist()) if b - a >= PAUSE]


def steady(cues: list[dict], rests: list[tuple[float, float]], seconds: float) -> list[tuple[float, float, str]]:
    """The shapes end to end over the whole sound, resting in `rests` and between cues, without the flickers."""
    pieces = [(a, b, "X") for a, b in rests]
    for cue in cues:
        at = cue["start"]
        for a, b in rests:
            if b > at and a < cue["end"]:
                pieces.append((at, a, cue["value"]))
                at = b
        pieces.append((at, cue["end"], cue["value"]))
    out: list[tuple[float, float, str]] = []
    at = 0.0
    for a, b, value in sorted(p for p in pieces if p[1] - p[0] > 1e-6) + [(seconds, seconds, "")]:
        for start, end, shape in ((at, a, "X"), (a, b, value)):
            if end - start <= 1e-6:
                continue
            if out and (shape == out[-1][2] or (end - start < SHORTEST and shape != "A")):
                out[-1] = (out[-1][0], end, out[-1][2])
            else:
                out.append((start, end, shape))
        at = max(at, b)
    return out


def mouths(cues: list[dict], level, transition: float = TRANSITION) -> list[dict[str, float]]:
    """For every frame, its mouth shapes and how much of each (one, or two while the mouth changes; they add up to 1)."""
    total = len(level)
    shapes, out, k = steady(cues, pauses(level), total / FPS), [], 0
    half = max(transition, 1e-3) / 2
    for f in range(total):
        a, b = f / FPS - half, f / FPS + half  # each shape counts for its share of this time
        while k < len(shapes) - 1 and shapes[k][1] <= a:
            k += 1
        share: dict[str, float] = {}
        for start, end, shape in shapes[k:]:
            if start >= b:
                break
            share[shape] = share.get(shape, 0) + max(min(end, b) - max(start, a), 0)
        top = sorted(share.items(), key=lambda s: (-s[1], s[0]))[:2]
        whole = sum(s for _, s in top)
        out.append({shape: s / whole for shape, s in top if s > 0.02 * whole})
    return out
