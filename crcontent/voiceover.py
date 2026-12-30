"""Draft voiceovers: each scene's narration is synthesized once, cached by (voice, rate, text) with its word timings,
so the transcript editor plays exactly the audio the render uses. Pauses cut in the editor are removed at render time.
"""
import hashlib
import json
import os
import subprocess
import threading
from array import array
from pathlib import Path

from . import emoji
from .config import CACHE_DIR
from .render import duration, run
from dataclasses import replace

from .tts import EXTRA_SPEECH_SEC, Word, khmer_too_long, split_khmer, silences, synthesize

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
    out = [replace(w) for w in words]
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


def _phrases(words: list[Word]) -> list[Word]:
    """Split Khmer words joined back into the phrases they came from (each run of glued words)."""
    out: list[Word] = []
    for w in words:
        if out and out[-1].glue:
            out[-1] = Word(out[-1].text + w.text, out[-1].start, w.end, w.glue)
        else:
            out.append(replace(w))
    return out


def scene_voice(text: str, voice: str, rate: str, fresh: bool = False) -> tuple[Path, list[Word]]:
    """The cached voiceover of `text` (synthesized on first use) and its word timings. fresh: a new take in place of
    the cached one, which is kept if making it fails."""
    key = voice_key(text, voice, rate)
    mp3, words_file = VOICE_CACHE / f"{key}.mp3", VOICE_CACHE / f"{key}.json"
    if not fresh and mp3.exists() and words_file.exists():
        words = [Word(**w) for w in json.loads(words_file.read_text(encoding="utf-8"))]
        # a Gemini take kept before tts checked them that says more than its line (read twice, its notes read
        # aloud) is made again
        bad = voice.endswith("-Gemini") and words and (
            duration(mp3) - words[-1].end > EXTRA_SPEECH_SEC
            or (voice.startswith("km-") and khmer_too_long(spoken(text), duration(mp3))))
        if not bad:
            from .tts import khmer_paused, paused, piled

            if voice.startswith("km-") and voice.endswith(("-Gemini", "-Audio8")):
                # timed by older rules (Whisper, or pauses per phrase only): re-timed from the audio, free
                timed = khmer_paused(spoken(text), mp3)
                if [(w.text, w.start, w.end) for w in timed] != [(w.text, w.start, w.end) for w in words]:
                    words = timed
                    words_file.write_text(json.dumps([w.__dict__ for w in words]), encoding="utf-8")
            # timed before tts.paused: estimated back to back from 0.1 s (no pauses); re-timed from the audio, free
            if len(words) > 1 and not any(w.glue for w in words) and words[0].start == 0.1 and all(a.end == b.start for a, b in zip(words, words[1:])):
                words = paused([w.text for w in words], mp3, duration(mp3))
                words_file.write_text(json.dumps([w.__dict__ for w in words]), encoding="utf-8")
            elif piled(words):  # alignment gave up partway (tts.piled): spread over the audio's pauses, free
                words = paused(spoken(text).split(), mp3, duration(mp3))
                words = split_khmer(words) if voice.startswith("km-") else words
                words_file.write_text(json.dumps([w.__dict__ for w in words]), encoding="utf-8")
            if voice.startswith("km-"):  # split again from the phrases: kept before the split, or by older rules
                split = split_khmer(_phrases(words))
                if [w.text for w in split] != [w.text for w in words]:
                    words = split
                    words_file.write_text(json.dumps([w.__dict__ for w in words]), encoding="utf-8")
            return mp3, words
    VOICE_CACHE.mkdir(parents=True, exist_ok=True)
    # one temp file per caller: two requests remaking the same line at once (a rejected Gemini take is remade on every
    # read) shared ".part" and one ffprobed it while the other overwrote or moved it
    tmp = mp3.with_name(f"{key}.{os.getpid()}-{threading.get_ident()}.part")
    try:
        words = synthesize(spoken(text), voice, tmp, rate=rate)
        if voice.startswith("km-"):
            words = split_khmer(words)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(mp3)
    mp3.with_suffix(".peaks.json").unlink(missing_ok=True)  # the old take's waveform
    words_file.write_text(json.dumps([w.__dict__ for w in words]), encoding="utf-8")
    return mp3, words


def transcript(text: str, voice: str, rate: str, fresh: bool = False) -> dict:
    """What the editor shows for one scene: the audio's key, take (changes when it's voiced again) and length, and each word with its time and where it
    sits in `text` (character offsets, so deleting a word can edit the narration)."""
    mp3, words = scene_voice(text, voice, rate, fresh)
    return {"key": voice_key(text, voice, rate), "take": mp3.stat().st_mtime_ns // 1_000_000, "duration": round(duration(mp3), 3), "words": word_spans(text, words),
            "pauses": pause_cuts(mp3, words)}


def word_spans(text: str, words: list[Word]) -> list[dict]:
    """Each word with its time and where it sits in `text` (character offsets; None when it isn't found)."""
    out, cursor = [], 0
    for w, shown in zip(words, with_emoji(text, words)):
        at = text.find(w.text, cursor)
        span = [at, at + len(w.text)] if at >= 0 else None
        if span:
            cursor = span[1]
        out.append({"text": w.text, "start": round(w.start, 3), "end": round(w.end, 3), "at": span,
                    "caption": shown.text, **({"glue": True} if w.glue else {})})
    return out


def _merged(cuts: list[tuple[float, float]], length: float) -> list[tuple[float, float]]:
    spans = sorted((max(0.0, a), min(length, b)) for a, b in cuts if b - a > 0.01)
    merged: list[tuple[float, float]] = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        elif b > a:
            merged.append((a, b))
    return merged


MIN_PAUSE = 0.3  # seconds: a pause at least this long is cut
KEEP_PAUSE = 0.12  # ...down to this, so the words don't run together (Transcript.tsx cuts by hand to the same)


def pause_cuts(mp3: Path, words: list[Word]) -> list[tuple[float, float]]:
    """The long pauses in a voiceover as cuts (seconds), found in the audio itself. One that a word is timed inside
    stays: cutting it would drop that word from the captions."""
    found = [(round(a + KEEP_PAUSE / 2, 3), round(b - KEEP_PAUSE / 2, 3)) for a, b in silences(mp3, min_sec=MIN_PAUSE)]
    return [(a, b) for a, b in found if not any(a <= (w.start + w.end) / 2 < b for w in words)]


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

    moved = [replace(w, start=shift(w.start), end=shift(w.end)) for w in words
             if not any(a <= (w.start + w.end) / 2 < b for a, b in spans)]
    return out, moved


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
