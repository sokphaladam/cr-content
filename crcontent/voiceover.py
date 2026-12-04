"""Draft voiceovers: each scene's narration is synthesized once, cached by (voice, rate, text) with its word timings,
so the transcript editor plays exactly the audio the render uses. Pauses cut in the editor are removed at render time;
until the creator edits a scene's pauses, its dead air and over-long pauses are cut automatically (auto_cuts).
"""
import hashlib
import json
import os
import re
import subprocess
from array import array
from pathlib import Path

from . import emoji
from .config import CACHE_DIR
from .render import duration, run
from .tts import Word, synthesize

VOICE_CACHE = CACHE_DIR / "voiceover"


def voice_key(text: str, voice: str, rate: str) -> str:
    return hashlib.sha1(f"{voice}|{rate}|{spoken(text)}".encode("utf-8")).hexdigest()[:20]


def spoken(text: str) -> str:
    """What the voice reads: the narration without its emoji (they'd be read out as "face with tears of joy")."""
    if not emoji.EMOJI.search(text):  # unchanged, so voiceovers cached before emoji keep their key (and cuts)
        return text.strip()
    return emoji.strip(text) or text.strip()


def with_emoji(text: str, words: list[Word]) -> list[Word]:
    """The spoken `words` with the narration's emoji put back, each after the word it follows (before the first word
    when it opens the line), so the captions show them."""
    found = list(emoji.EMOJI.finditer(text))
    if not found or not words:
        return words
    ends, cursor = [], 0  # where each word ends in `text`
    for w in words:
        at = text.find(w.text, cursor)
        cursor = at + len(w.text) if at >= 0 else cursor
        ends.append(cursor if at >= 0 else -1)
    out = [Word(w.text, w.start, w.end) for w in words]
    for m in found:
        before = [i for i, end in enumerate(ends) if 0 <= end <= m.start()]
        if not before:
            out[0].text = f"{m.group()} {out[0].text}"
        else:
            k = before[-1]
            out[k].text += m.group() if ends[k] == m.start() else f" {m.group()}"
            ends[k] = m.end()  # a run of emoji stays together
    return out


def keyword(text: str) -> str:
    """A word as the keyword list stores it: lowercase, without punctuation or symbols around it (Khmer vowel signs
    are kept, unlike a \\w match)."""
    from .pacing import _edge

    return _edge(text).lower()


def scene_voice(text: str, voice: str, rate: str) -> tuple[Path, list[Word]]:
    """The cached voiceover of `text` (synthesized on first use) and its word timings."""
    key = voice_key(text, voice, rate)
    mp3, words_file = VOICE_CACHE / f"{key}.mp3", VOICE_CACHE / f"{key}.json"
    if mp3.exists() and words_file.exists():
        return mp3, [Word(**w) for w in json.loads(words_file.read_text(encoding="utf-8"))]
    VOICE_CACHE.mkdir(parents=True, exist_ok=True)
    tmp = mp3.with_suffix(".part")
    try:
        words = synthesize(spoken(text), voice, tmp, rate=rate)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(mp3)
    words_file.write_text(json.dumps([w.__dict__ for w in words]), encoding="utf-8")
    return mp3, words


def transcript(text: str, voice: str, rate: str) -> dict:
    """What the editor shows for one scene: the audio's key and length, and each word with its time and where it
    sits in `text` (character offsets, so deleting a word can edit the narration)."""
    mp3, words = scene_voice(text, voice, rate)
    out, cursor = [], 0
    for w, shown in zip(words, with_emoji(text, words)):
        at = text.find(w.text, cursor)
        span = [at, at + len(w.text)] if at >= 0 else None
        if span:
            cursor = span[1]
        out.append({"text": w.text, "start": round(w.start, 3), "end": round(w.end, 3), "at": span,
                    "caption": shown.text})
    return {"key": voice_key(text, voice, rate), "duration": round(duration(mp3), 3), "words": out,
            "auto_cuts": auto_cuts(mp3, words)}  # used until the creator edits this voiceover's pauses


def _merged(cuts: list[tuple[float, float]], length: float) -> list[tuple[float, float]]:
    spans = sorted((max(0.0, a), min(length, b)) for a, b in cuts if b - a > 0.01)
    merged: list[tuple[float, float]] = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        elif b > a:
            merged.append((a, b))
    return merged


def apply_cuts(mp3: Path, words: list[Word], cuts: list[tuple[float, float]], out: Path) -> tuple[Path, list[Word]]:
    """The voiceover with the `cuts` (seconds) removed, written to `out` (.wav), and the word timings moved to match.
    Words that fall inside a cut are dropped. Without cuts, the original file and words."""
    spans = _merged(cuts, duration(mp3))
    if not spans:
        return mp3, words
    keep = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in spans)
    run(["ffmpeg", "-y", "-hide_banner", "-i", str(mp3), "-af", f"aselect='not({keep})',asetpts=N/SR/TB",
         str(out)])

    def shift(t: float) -> float:
        return t - sum(min(b, t) - a for a, b in spans if a < t)

    moved = [Word(w.text, shift(w.start), shift(w.end)) for w in words
             if not any(a <= (w.start + w.end) / 2 < b for a, b in spans)]
    return out, moved


# Automatic speech tightening ("cut aggressively"): the dead air a TTS file opens and ends on, and pauses inside a line
# longer than a breath, found in the audio itself. They're the scene's cuts until the creator edits its pauses in the
# transcript (Scene.cuts_key set), so the editor, the live preview and the render all play the same tightened voice.
# CRCONTENT_AUTO_TIGHTEN=0 turns it off.
AUTO_TIGHTEN = os.getenv("CRCONTENT_AUTO_TIGHTEN", "1") != "0"
SILENCE_DB = -45     # quieter than this counts as silence (TTS speech sits around -20 dB)
LEAD_KEEP = 0.04     # silence kept before the first word...
TAIL_KEEP = 0.06     # ...and after the last (the scene's breath, pacing.scene_pad, follows it)
MAX_PAUSE = 0.42     # a pause inside the line longer than this...
PAUSE_KEEP = 0.28    # ...is shortened to this: a breath, not a gap
MIN_CUT = 0.03       # shorter stretches aren't worth a cut
EDGE = 0.12          # silence this close to the file's start or end counts as at it
MOSTLY_SILENT = 0.7  # a file this silent is a quiet recording, not dead air: nothing is cut
AUTO_VERSION = 2     # bump when the rules change: cached results are worked out again


def silences(audio: Path, length: float, db: float = SILENCE_DB) -> list[tuple[float, float]]:
    """Stretches (seconds) quieter than `db` for at least 50 ms, from FFmpeg's silencedetect."""
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(audio), "-af",
                          f"silencedetect=n={db}dB:d=0.05", "-f", "null", "-"],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
    spans, start = [], None
    for line in out.stderr.splitlines():
        if (m := re.search(r"silence_start: (-?[\d.]+)", line)):
            start = max(float(m.group(1)), 0.0)
        elif (m := re.search(r"silence_end: ([\d.]+)", line)) and start is not None:
            spans.append((start, min(float(m.group(1)), length)))
            start = None
    if start is not None:  # silent to the end: no silence_end line
        spans.append((start, length))
    return spans


def tighten_cuts(spans: list[tuple[float, float]], length: float, words: list[Word] = ()) -> list[list[float]]:
    """The cuts that tighten a voiceover with these silences: the dead air before the first word and after the last
    down to LEAD_KEEP / TAIL_KEEP, and pauses over MAX_PAUSE down to PAUSE_KEEP. A cut never takes a word with it (one
    with its middle inside is dropped), and a mostly silent file gets none."""
    if length <= 0 or sum(b - a for a, b in spans) > MOSTLY_SILENT * length:
        return []
    mids = [(w.start + w.end) / 2 for w in words]
    cuts = []
    for a, b in spans:
        if a <= EDGE:                    # opening dead air
            cut = (0.0, b - LEAD_KEEP)
        elif b >= length - EDGE:         # the silence the file ends on (an mp3's last frame can read a bit short)
            cut = (a + TAIL_KEEP, length)
        elif b - a > MAX_PAUSE:          # a long pause mid-line
            cut = (a + PAUSE_KEEP / 2, b - PAUSE_KEEP / 2)
        else:
            continue
        if cut[1] - cut[0] >= MIN_CUT and not any(cut[0] <= m < cut[1] for m in mids):
            cuts.append([round(cut[0], 3), round(cut[1], 3)])
    return cuts


def auto_cuts(mp3: Path, words: list[Word] = ()) -> list[list[float]]:
    """tighten_cuts() for a cached voiceover, worked out once and kept next to it ([] when AUTO_TIGHTEN is off or
    FFmpeg can't read it)."""
    if not AUTO_TIGHTEN:
        return []
    cached = mp3.with_suffix(".auto.json")
    try:
        data = json.loads(cached.read_text(encoding="utf-8"))
        if data.get("v") == AUTO_VERSION:
            return data["cuts"]
    except (OSError, ValueError, KeyError, AttributeError):
        pass
    try:
        length = duration(mp3)
        cuts = tighten_cuts(silences(mp3, length), length, words)
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    try:
        cached.write_text(json.dumps({"v": AUTO_VERSION, "cuts": cuts}), encoding="utf-8")
    except OSError:
        pass  # a read-only folder: worked out again next time
    return cuts


def scene_cuts(scene, mp3: Path, words: list[Word], key: str) -> list:
    """The stretches of a scene's voiceover the render cuts: the creator's own pause edits when they were made on
    this voiceover (cuts_key), else the automatic tightening."""
    return list(scene.cuts) if scene.cuts_key == key else auto_cuts(mp3, words)


PEAKS_PER_SEC = 50


def peaks(mp3: Path) -> dict:
    """Loudness of a voiceover, PEAKS_PER_SEC values per second scaled to 0-1, cached next to it."""
    cached = mp3.with_suffix(".peaks.json")
    if cached.exists():
        return json.loads(cached.read_text(encoding="utf-8"))
    rate = 8000
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp3), "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"],
                         stdin=subprocess.DEVNULL, capture_output=True, check=True).stdout
    samples = array("h", raw[: len(raw) // 2 * 2])
    step = rate // PEAKS_PER_SEC
    values = [max((abs(v) for v in samples[i:i + step]), default=0) for i in range(0, len(samples), step)]
    top = max(values, default=0) or 1
    out = {"rate": PEAKS_PER_SEC, "peaks": [round(v / top, 3) for v in values]}
    try:
        cached.write_text(json.dumps(out), encoding="utf-8")
    except OSError:
        pass  # a read-only folder (the desktop app's bundled sounds): measured again next time
    return out
