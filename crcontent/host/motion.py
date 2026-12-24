"""How the host moves: a value per video frame for its head, body and wings, where it looks and when it blinks. The same
voice, events, seed and settings always give the same movement."""
import random

from .analysis import FPS
from .performance import beats, heard

GESTURES = {"point": (6, 118), "open": (88, 92), "small": (24, 30), "left": (105, 10)}  # left, right wing in degrees
LEAD = 5         # frames a gesture starts before its word, so it has arrived when the word is said
EVERY = 1.4      # seconds from one gesture to the next, at least, when gesture_frequency is 1
REST = 10        # frames the wings get to come down before the next gesture
# as far as a part may go, in degrees (turn and nod: px the face slides); a rig.json's "limits" can say otherwise
LIMITS = {"tilt": 12, "turn": 20, "nod": 16, "sway": 4, "left": 140, "right": 140}
# 1 = how the host has always moved
NORMAL = {"head_motion": 1.0, "gaze_motion": 1.0, "gesture_intensity": 1.0, "gesture_frequency": 1.0, "idle_motion": 1.0,
          "blink_rate": 1.0}
PRESETS = {
    "calm": {"head_motion": 0.6, "gaze_motion": 0.6, "gesture_intensity": 0.6, "gesture_frequency": 0.6, "idle_motion": 0.6,
             "blink_rate": 1.0},
    "natural": NORMAL,
    "expressive": {"head_motion": 1.4, "gaze_motion": 1.3, "gesture_intensity": 1.3, "gesture_frequency": 1.5,
                   "idle_motion": 1.2, "blink_rate": 1.0},
}


def settings(energy: float = 1, performance=None) -> dict[str, float]:
    """The six movement settings. `performance`: script.HostPerformance, its preset with what the creator changed. Without
    one (every older video), `energy` as it always worked: how far everything moves, 0 = no glances either."""
    if performance is None:
        return {**NORMAL, "head_motion": energy, "gesture_intensity": energy, "idle_motion": energy,
                "gaze_motion": 1.0 if energy else 0.0}
    own = {k: v for k in NORMAL if (v := getattr(performance, k)) is not None}
    return {**PRESETS[performance.preset], **own}


def ease(steps, sigma: float):
    """Turns sudden jumps into smooth moves (they start a little before the word, as people's do)."""
    import cv2
    import numpy as np

    return cv2.GaussianBlur(np.float32(steps)[None], (0, 0), sigma, borderType=cv2.BORDER_REPLICATE)[0]


def blink_frames(total: int, seed, rate: float = 1) -> dict[int, str]:
    """{frame: face} for every blink: half shut, shut, shut, half shut."""
    rng, out, f = random.Random(seed), {}, 0
    while rate > 0:
        f += max(8, int(rng.uniform(2.0, 4.5) / rate * FPS))
        if f >= total:
            break
        out.update(zip(range(f, f + 4), ("blink_half", "blink", "blink", "blink_half")))
    return out


def gestures(events: list[dict], moods: list[str], calm, frequency: float, arm: str, rng) -> list[tuple[int, int, str, dict]]:
    """The wing gestures: (first frame, end frame, GESTURES key, its event). Reveals and surprises come first, then the
    script's emphasised words, then the voice's loudest moments; never two closer than the frequency allows."""
    total, picked = len(moods), []
    if frequency <= 0:
        return []
    rank = {"reveal": 0, "surprise": 0, "emphasis": 1}
    found = sorted((rank[e["type"]] + (e["source"] == "voice"), round(e["at"] * FPS), i)
                   for i, e in enumerate(events) if e["type"] in rank)
    for _, f, i in found:
        # serious or quiet: only what the script marks gets a gesture
        if not 0 <= f < total or (events[i]["source"] == "voice" and calm[f] < 1):
            continue
        if all(abs(f - other) >= EVERY / frequency * FPS for other, _ in picked):
            picked.append((f, i))
    picked.sort()
    out, last = [], ""
    for (f, i), after in zip(picked, [*(f for f, _ in picked[1:]), total + LEAD + REST]):
        kind = events[i]["type"]
        choices = {"both": ["point", "open", "small", "left"], "right": ["point", "open", "small"], "left": ["left", "open", "small"]}[arm]
        if moods[f] == "serious":
            choices = ["small"]
        elif kind == "reveal":  # at the picture
            choices = ["left" if arm == "left" else "point"]
        elif kind == "surprise":
            choices = ["open"]
        last = rng.choice([c for c in choices if c != last] or choices)
        start = max(0, f - LEAD)
        out.append((start, min(f + int(rng.uniform(1.0, 1.7) * FPS), after - LEAD - REST, total), last, events[i]))
    return out


def curves(volume, moods: list[str], events: list[dict], seed, how: dict[str, float], arm: str = "both", limits=None):
    """How a person explaining something would move: ({part: a value per frame}, where it looks per frame). `events`:
    performance.events() of the script, or none: then it follows the voice alone."""
    import numpy as np

    rng, total = random.Random(seed), len(volume)
    events = [*events, *heard(volume)]
    m = {k: np.zeros(total, np.float32) for k in ("tilt", "turn", "nod", "left", "right")}
    mood = np.array(moods)
    calm = np.where(mood == "serious", 0.5, 1.0)  # how much of its movement each frame keeps
    parts, gaze, side = beats(volume), [""] * total, 1
    usual = np.median([volume[a:b].mean() for a, b, _ in parts]) if parts else 0
    for start, end, first in parts:
        side = -side if rng.random() < 0.7 else side
        m["tilt"][start:end] = side * rng.uniform(2, 5)
        m["turn"][start:end] = side * rng.uniform(3, 11)
        m["nod"][start:end] = rng.uniform(-4, 4)
        if volume[start:end].mean() < usual / 2:  # said quietly
            calm[start:end] = np.minimum(calm[start:end], 0.6)
        # look away while starting a thought, then back at the viewer
        away, glance, chance = min(end, start + int(rng.uniform(0.5, 0.9) * FPS)), rng.choice(("_left", "_right", "_up")), rng.random()
        if chance < how["gaze_motion"] * (1 if first else 0.4):
            gaze[start:away] = [glance] * (away - start)

    def span(e: dict, before: int = 0, after: float | None = None) -> slice:
        a = max(0, round(e["at"] * FPS) - before)
        return slice(a, max(a, min(total, round((e["end"] if after is None else e["at"] + after) * FPS))))

    made = gestures(events, moods, calm, how["gesture_frequency"], arm, rng)
    for start, hold, name, _ in made:
        left, right = GESTURES[name]
        m["left"][start:hold], m["right"][start:hold] = left * rng.uniform(0.9, 1.1), right * rng.uniform(0.9, 1.1)
    winged = {round(e["at"] * FPS) for *_, e in made}
    for e in events:
        at = span(e)
        if e["type"] in ("question", "serious"):  # straight at the viewer
            gaze[at] = [""] * (at.stop - at.start)
        elif e["type"] == "phrase_start":  # the head comes up as if taking a breath
            m["nod"][span(e, 8, 0)] = -3
        elif e["type"] == "emphasis" and e["source"] == "script" and round(e["at"] * FPS) not in winged:
            m["nod"][span(e, 2, 0.25)] += 6
    for e in events:
        if e["type"] == "reveal" and how["gaze_motion"]:  # a look at the picture (the side its pointing wing is on)
            at = span(e, 6, 0.6)
            gaze[at] = [{"left": "_left", "right": "_right"}.get(arm, "_up")] * (at.stop - at.start)

    calm, t = ease(calm, 5), np.arange(total) / FPS
    stress = (ease(volume, 1.5) - ease(volume, 12)) * calm  # above 0 on stressed syllables
    tilt = ease(m["tilt"] * np.where(mood == "curious", 1.5, 1), 5) * calm
    face = ease(np.where(mood == "surprised", -5, np.where(mood == "serious", 4, 0)), 4)
    head, wings, idle = how["head_motion"], how["gesture_intensity"], how["idle_motion"]
    out = {"tilt": tilt * head + 0.8 * np.sin(t * 1.3) * idle,
           "turn": ease(m["turn"], 5) * calm * head + 1.5 * np.sin(t * 0.9 + 1) * idle,
           "nod": (ease(m["nod"], 4) * calm + face + 16 * stress) * head,
           "sway": 0.12 * ease(tilt, 9) * head + 0.7 * np.sin(t * 1.05) * idle}
    for wing in ("left", "right"):
        up = ease(m[wing], 4) * calm
        out[wing] = (up + stress * (14 + 0.35 * up)) * wings + 1.5 * np.sin(t * 1.9 + (wing == "left")) * idle
    limits = {**LIMITS, **(limits or {})}
    return {k: np.float32(np.clip(v, -limits[k], limits[k])) for k, v in out.items()}, gaze
