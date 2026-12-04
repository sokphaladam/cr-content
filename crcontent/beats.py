"""Beat detection and beat-synced shot planning for music videos."""
from dataclasses import dataclass

from .config import FPS
from .lyrics import SongScript

MIN_SHOT_SEC = 1.2


@dataclass
class Shot:
    section: int
    start: float  # seconds; frame-aligned so concatenated clips stay in sync with the song
    end: float

    @property
    def length(self) -> float:
        return self.end - self.start


def beat_times(audio, bpm: int, total: float, log=print) -> tuple[list[float], str]:
    """Beat positions in seconds, and the method used ('librosa' or 'grid' from the song's bpm)."""
    try:
        import librosa

        y, sr = librosa.load(str(audio), sr=22050, mono=True)
        _, beats = librosa.beat.beat_track(y=y, sr=sr, start_bpm=float(bpm or 120), units="time")
        if len(beats) >= 4:
            return [float(b) for b in beats], "librosa"
    except ImportError:
        log("      librosa isn't installed, so cuts follow the song's bpm (Settings → AI features → Install AI add-on)")
    except Exception as e:
        log(f"      ! beat detection failed ({e.__class__.__name__}); cuts follow the song's bpm")
    step = 60 / max(bpm or 120, 40)
    return [i * step for i in range(int(total / step) + 1)], "grid"


def _snap(t: float, beats: list[float], window: float) -> float:
    near = min(beats, key=lambda b: abs(b - t), default=t)
    return near if abs(near - t) <= window else t


PACE_FACTOR = {"slow": 2.0, "normal": 1.0, "fast": 0.5}  # x the beats between cuts


def plan_shots(song: SongScript, spans: list[tuple[float, float]], beats: list[float], total: float,
               paces: list[str] | None = None) -> list[Shot]:
    """Cut on section boundaries plus every few beats inside them: every 4 beats in a chorus/hook, 8 elsewhere.
    `paces`: per section "slow" (half as many cuts), "normal" or "fast" (twice as many), from a directed idea."""
    beat = 60 / max(song.bpm or 120, 40)
    cuts = {0.0, total}
    for i, (start, end) in enumerate(spans):
        name = song.sections[i].name.lower()
        pace = paces[i] if paces and i < len(paces) else "normal"
        every = beat * (4 if ("chorus" in name or "hook" in name or "drop" in name) else 8) * PACE_FACTOR.get(pace, 1.0)
        every = max(MIN_SHOT_SEC * (1.0 if pace == "fast" else 1.5), min(10.0 if pace == "slow" else 6.0, every))
        cuts.add(_snap(start, beats, beat / 2))
        t = start + every
        while t < end - every / 2:
            cuts.add(_snap(t, beats, beat / 2))
            t += every

    # frame-align, drop cuts that would leave a too-short shot
    frames = sorted({round(min(max(c, 0.0), total) * FPS) for c in cuts})
    kept = [frames[0]]
    for f in frames[1:]:
        if (f - kept[-1]) / FPS >= MIN_SHOT_SEC:
            kept.append(f)
    end_frame = round(total * FPS)
    if kept[-1] != end_frame:
        if len(kept) > 1 and (end_frame - kept[-1]) / FPS < MIN_SHOT_SEC:
            kept[-1] = end_frame
        else:
            kept.append(end_frame)

    shots = []
    for a, b in zip(kept, kept[1:]):
        mid = (a + b) / 2 / FPS
        section = next((i for i, (s, e) in enumerate(spans) if s <= mid < e), len(spans) - 1)
        shots.append(Shot(section, a / FPS, b / FPS))
    return shots


# ---------- a background track's beat, for Shorts (pacing.snap_to_beats) ----------
# The re-framing cuts inside a scene land on the music's beats, so the edit feels cut to the track. librosa (the AI
# add-on) when it's installed; otherwise a small onset-envelope tempo estimate in plain Python (the installed app
# doesn't bundle librosa or numpy). A track with no clear pulse (ambient pads) gets no beats, and nothing snaps.
BEAT_HOP = 0.01          # seconds per onset frame (plain-Python estimate)
BEAT_RATE = 8000         # samples a second it decodes at
BEAT_SECONDS = 180       # of the track analysed (a Short loops a track this long at most a few times)
BPM_RANGE = (70, 180)
MIN_PULSE = 1.35         # the tempo's autocorrelation over the average: weaker = no clear beat
BEATS_VERSION = 1


def _decode(path, seconds: float = BEAT_SECONDS):
    import subprocess
    from array import array

    raw = subprocess.run(["ffmpeg", "-v", "error", "-t", str(seconds), "-i", str(path), "-ac", "1", "-ar",
                          str(BEAT_RATE), "-f", "s16le", "-"], stdin=subprocess.DEVNULL, capture_output=True,
                         check=True).stdout
    return array("h", raw[: len(raw) // 2 * 2])


def estimate_beats(samples, rate: int = BEAT_RATE) -> list[float]:
    """Beat times (seconds) from mono 16-bit samples: an onset envelope (rises in loudness), its strongest repeat
    between BPM_RANGE as the tempo, and the grid offset that lands on the most onsets. [] without a clear pulse."""
    import math
    from operator import mul

    hop = max(int(rate * BEAT_HOP), 1)
    energy = [math.log10(1 + sum(map(mul, chunk, chunk)) / hop)
              for chunk in (samples[k:k + hop] for k in range(0, len(samples) - hop + 1, hop))]
    onset = [max(b - a, 0.0) for a, b in zip(energy, energy[1:])]
    if len(onset) < 4 / BEAT_HOP or not any(onset):
        return []
    lo, hi = round(60 / BPM_RANGE[1] / BEAT_HOP), round(60 / BPM_RANGE[0] / BEAT_HOP)
    acf = {lag: sum(map(mul, onset[lag:], onset[:-lag])) / (len(onset) - lag) for lag in range(lo, hi + 1)}
    mean = sum(acf.values()) / len(acf)
    # prefer tempos near 120 bpm (a lag and its double both repeat; the musical one is usually the quicker)
    weight = lambda lag: math.exp(-0.5 * (math.log2(60 / (lag * BEAT_HOP) / 120) / 0.9) ** 2)  # noqa: E731
    lag = max(acf, key=lambda k: acf[k] * weight(k))
    if mean <= 0 or acf[lag] / mean < MIN_PULSE:
        return []
    # a fractional period (parabola through the peak and its neighbours) keeps a long grid from drifting
    period = float(lag)
    if lo < lag < hi:
        a, b, c = acf[lag - 1], acf[lag], acf[lag + 1]
        if a - 2 * b + c < 0:
            period += 0.5 * (a - c) / (a - 2 * b + c)
    phase = max(range(lag), key=lambda p: sum(onset[round(p + n * period)]
                                                for n in range(int((len(onset) - 1 - p) / period) + 1)))
    # refine: each beat's strongest onset within a few frames of the grid, and a straight line fitted through them
    count = int((len(onset) - 1 - phase) / period) + 1
    found = []
    for n in range(count):
        guess = round(phase + n * period)
        window = range(max(guess - 3, 0), min(guess + 4, len(onset)))
        best = max(window, key=lambda k: onset[k])
        if onset[best] > 0:
            found.append((n, best))
    if len(found) >= 4:
        mn = sum(n for n, _ in found) / len(found)
        mk = sum(k for _, k in found) / len(found)
        var = sum((n - mn) ** 2 for n, _ in found)
        if var > 0:
            slope = sum((n - mn) * (k - mk) for n, k in found) / var
            if abs(slope - period) < 0.1 * period:
                period, phase = slope, mk - slope * mn
    while phase - period >= 0:
        phase -= period
    while phase < 0:
        phase += period
    count = int((len(onset) - 1 - phase) / period) + 1
    return [round((phase + n * period + 1) * BEAT_HOP, 3) for n in range(count)]  # +1: onset[k] is frame k+1's rise


def track_beats(path, log=print) -> tuple[list[float], float]:
    """(beat times in seconds, the track's length) of a music file, cached by file. ([], 0) when it can't be read."""
    import hashlib
    import json
    from pathlib import Path

    from .config import CACHE_DIR
    from .render import duration

    path = Path(path)
    try:
        st = path.stat()
    except OSError:
        return [], 0.0
    key = hashlib.sha1(f"{path.resolve()}|{st.st_size}|{st.st_mtime}|{BEATS_VERSION}".encode()).hexdigest()[:20]
    cached = CACHE_DIR / "beats" / f"{key}.json"
    try:
        data = json.loads(cached.read_text(encoding="utf-8"))
        return data["beats"], data["length"]
    except (OSError, ValueError, KeyError):
        pass
    try:
        length = duration(path)
        try:
            import librosa

            y, sr = librosa.load(str(path), sr=22050, mono=True, duration=BEAT_SECONDS)
            _, found = librosa.beat.beat_track(y=y, sr=sr, units="time")
            beats, method = [round(float(b), 3) for b in found], "librosa"
        except ImportError:
            beats, method = estimate_beats(_decode(path)), "estimate"
    except Exception as e:
        log(f"      ! couldn't find the music's beat ({type(e).__name__}); cuts keep their own timing")
        return [], 0.0
    if beats:
        span = min(length, BEAT_SECONDS)
        beats = [b for b in beats if b < span]
        # the analysed part repeats only when the whole track was analysed (a longer one loops from its start anyway)
        length = length if length <= BEAT_SECONDS else 0.0
    log(f"      music beat ({method}): " + (f"{len(beats)} beats, ~{60 * (len(beats) - 1) / (beats[-1] - beats[0]):.0f} bpm"
                                           if len(beats) > 1 else "no clear pulse, cuts keep their own timing"))
    try:
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps({"beats": beats, "length": length}), encoding="utf-8")
    except OSError:
        pass
    return beats, length


def beats_between(beats: list[float], length: float, start: float, end: float) -> list[float]:
    """The beats of a looping track (it restarts every `length` seconds; 0 = it doesn't loop) that fall between
    `start` and `end` seconds of the video, as seconds from `start`."""
    if not beats:
        return []
    out, k = [], int(start // length) if length > 0 else 0
    while True:
        offset = k * length
        if offset > end or (length <= 0 and k):
            break
        out += [round(offset + b - start, 3) for b in beats if start <= offset + b < end]
        if length <= 0:
            break
        k += 1
    return out
