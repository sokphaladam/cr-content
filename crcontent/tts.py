"""Voiceover with per-word timings for captions: free Microsoft Edge TTS, or Gemini TTS (Google AI Studio, voices
named "en-US-<Name>-Gemini"), which sounds more human but reports no timings, so its audio is force-aligned."""
import asyncio
import base64
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import aiohttp
import requests
import edge_tts

TICKS_PER_SEC = 10_000_000  # Edge TTS offsets are in 100ns units
# Edge TTS is a free service that throttles bursts: a request now and then comes back empty (NoAudioReceived) or
# stalls mid-stream, mostly when several scenes are voiced at once. Such failures pass on a retry.
ATTEMPTS = 6  # a long script (50+ lines) hit 4 failures in a row on one line with the multilingual voices
ATTEMPT_TIMEOUT_SEC = 45


@dataclass
class Word:
    text: str
    start: float  # seconds, relative to the start of its audio file
    end: float
    glue: bool = False  # written together with the next word (Khmer has no spaces): captions put no space after it


KHMER_MARKS = "។៕ៗ!?,.)"  # a token of these goes with the word before it


def khmer_words(phrase: str) -> list[str]:
    """One space-free Khmer phrase as its words (punctuation kept on the word before it); [phrase] without
    khmer-nltk."""
    try:
        from khmernltk import word_tokenize

        found = word_tokenize(phrase)
    except ImportError:  # not installed, or (it loads its model on first use) numpy isn't: the app without its AI add-on
        return [phrase]
    toks: list[str] = []
    for t in found:
        if not t.strip():
            continue
        # punctuation goes with the word before it; សត្វ ("animal") + a word is one name (សត្វល្អិត insect,
        # សត្វស្លាប bird), which the tokenizer splits
        if toks and (all(c in KHMER_MARKS for c in t) or toks[-1] == "សត្វ"):
            toks[-1] += t
        else:
            toks.append(t)
    return toks or [phrase]


def split_khmer(words: list[Word]) -> list[Word]:
    """Khmer timings come per space-separated phrase (a whole clause): each phrase split into its words (khmer-nltk),
    the phrase's time shared out by length, so captions can show a few words at a time. Unchanged without the
    package; a word that is already one word stays as it is."""
    from .align import _weighted

    out: list[Word] = []
    for w in words:
        toks = khmer_words(w.text)
        if len(toks) < 2:
            out.append(w)
            continue
        parts = _weighted(toks, w.start, w.end)
        for p in parts[:-1]:
            p.glue = True
        parts[-1].glue = w.glue
        out += parts
    return out


async def _synthesize(text: str, voice: str, out_path: Path, rate: str) -> list[Word]:
    communicate = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary", receive_timeout=20)
    words: list[Word] = []
    with open(out_path, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / TICKS_PER_SEC
                words.append(Word(chunk["text"], start, start + chunk["duration"] / TICKS_PER_SEC))
    if not words:
        raise RuntimeError(f"TTS returned no word timings for voice {voice}")
    return words


GEMINI_TTS = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# Sami: 3.8 TTS; Tari, Algieba: the channels' Khmer narrators (the user's AI Studio pick, 2026-12-19)
GEMINI_VOICES = ("Kore", "Puck", "Charon", "Aoede", "Fenrir", "Leda", "Orus", "Zephyr", "Sami", "Tari", "Algieba")
# Delivery goes in the part's speechMetadata.style, as AI Studio sends it (its "Get code", 2026-12-19): notes written
# into the text itself were read aloud (English) or made Khmer voices say the line twice
GEMINI_STYLE = ("Style: A native speaker telling a friend something interesting: natural, warm, conversational rhythm, "
                "never robotic or monotonous.")
GEMINI_TRANSCRIPT = "## Transcript:\n{text}"


def gemini_style(voice: str) -> str:
    """The delivery a voice is asked for: its channel's narrator style when it's a channel's narrator, else the
    general one."""
    from .profiles import PROFILES

    for p in PROFILES.values():
        if p.voice_style and voice in (p.voice, p.voice_km):
            return p.voice_style
    return GEMINI_STYLE


def is_voice(voice: str) -> bool:
    return bool(voice) and ("Neural" in voice or voice.endswith(("-Gemini", "-Audio8")))


def _audio8(text: str, voice: str, out_path: Path, rate: str) -> list[Word]:
    """A recorded voice cloned by Audio8 (audio8.py), at the Edge-style rate, with its words aligned like Gemini's."""
    from . import audio8

    wav = out_path.with_suffix(".a8.wav")
    try:
        audio8.speak(text, voice, wav)
        tempo = 1 + int(rate.strip("%") or 0) / 100
        subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav), "-af",
                        f"atempo={tempo:.3f}", "-ac", "1", "-f", "mp3", "-b:a", "128k", str(out_path)], check=True)
    finally:
        wav.unlink(missing_ok=True)
    return _timed(out_path, text, voice)


def _timed(out_path: Path, text: str, voice: str) -> list[Word]:
    """Word timings for a voice that reports none (Gemini, Audio8): the words aligned to its audio."""
    from .align import _align
    from .render import duration

    if voice.startswith("km-"):  # Whisper mis-times Khmer without failing (2026-12-21: "300" 0.05 s, "ម៉ែត្រ" 2.5 s)
        return khmer_paused(text, out_path)
    try:
        words = _align(out_path, [(0, " ".join(text.split()))], voice.split("-")[0], {})[0].words
        # a failed align piles the words at the end or starts them late (Gemini Khmer: 6 s behind); TTS speaks at once
        if words and words[0].start <= 1.0 and (len(words) < 2 or words[-1].start > words[0].start):
            if not piled(words):
                return words
            raise ValueError("the words piled up at one moment")  # spread instead (no retake: the audio is fine)
        raise ValueError("the words aligned late or to one moment")
    except Exception as e:  # Whisper missing or alignment failed: spread the words over the audio
        if "aligned late" in str(e) and voice.endswith("-Gemini") and voice.startswith("en-"):
            # English aligns reliably, so a late first word is speech before the line (its notes read aloud):
            # a RuntimeError, synthesize() asks again
            raise RuntimeError("Gemini TTS said something before the line: asking again") from e
        print(f"  ! voice alignment failed ({type(e).__name__}); caption times are estimated from the pauses")
        return paused(text.split(), out_path, duration(out_path))


def piled(words: list["Word"]) -> bool:
    """Whether alignment gave up partway: a run of words crammed into a few frames (Khmer after an English name:
    "Osaka City" timed, the 10 words after it all in the last 0.04 s, so the captions never showed them)."""
    return len(words) >= 4 and sum(w.end - w.start < 0.05 for w in words) * 4 > len(words)


def silences(audio: Path, db: int = -35, min_sec: float = 0.15) -> list[tuple[float, float]]:
    """The quiet stretches in `audio` (seconds), as ffmpeg's silencedetect finds them."""
    import re

    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", "-i", str(audio), "-af",
                          f"silencedetect=n={db}dB:d={min_sec}", "-f", "null", "-"],
                         capture_output=True, text=True, errors="replace").stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    return list(zip(starts, ends))


def paused(tokens: list[str], audio: Path, total: float) -> list[Word]:
    """Word times when alignment failed (Whisper can't align Khmer): spread by length, then each pause in the audio
    is pinned to the word break nearest it, so the gap shows up (the transcript's pause chips, captions that wait)."""
    from .align import _weighted

    quiet = silences(audio)
    head = quiet[0][1] if quiet and quiet[0][0] <= 0.05 else 0.1  # speech starts after any leading silence
    tail = quiet[-1][0] if quiet and quiet[-1][1] >= total - 0.05 else max(total - 0.1, head + 0.2)
    words = _weighted(tokens, head, tail)
    if len(words) < 2:
        return words
    # anchors: word break k (after word k) -> the pause (a, b); each break takes at most one pause
    anchors: dict[int, tuple[float, float]] = {}
    for a, b in (q for q in quiet if head < q[0] and q[1] < tail):
        k = min((k for k in range(len(words) - 1) if k not in anchors), key=lambda k: abs(words[k].end - (a + b) / 2),
                default=None)
        if k is not None:
            anchors[k] = (a, b)
    # re-spread each run of words between pinned breaks over its own speech
    out, first, start = [], 0, head
    for k in sorted(anchors) + [len(words) - 1]:
        end = anchors[k][0] if k in anchors else tail
        out += _weighted(tokens[first:k + 1], start, end)
        first, start = k + 1, anchors[k][1] if k in anchors else end
    return out


def khmer_paused(text: str, audio: Path) -> list[Word]:
    """Khmer word times from the audio's pauses, timed per word (not per space-separated phrase) so a pause inside
    a long phrase is pinned too; words of one phrase are glued."""
    from .render import duration

    toks, glue = [], []
    for phrase in text.split():
        ws = khmer_words(phrase)
        toks += ws
        glue += [True] * (len(ws) - 1) + [False]
    words = paused(toks, audio, duration(audio))
    for w, g in zip(words, glue):
        w.glue = g
    return words


def says_the_line(out_path: Path, text: str) -> bool:
    """Whether an English take says its line: Whisper's transcript has at least 80% of the line's words, in order,
    and no more than 35% extra (gemini-3.8 has cut a line short with its delivery notes, and made one up). Both are
    normalized first: "nineteen hundred and twenty-eight metres" is heard as "1928 meters". True when Whisper can't run (nothing to check with)."""
    import difflib

    try:
        from whisper.normalizers import EnglishTextNormalizer

        from .align import _load_model

        normal = EnglishTextNormalizer()
        words = lambda t: normal(t).split()  # noqa: E731
        heard = words(" ".join(s.text for s in _load_model().transcribe(str(out_path), language="en", verbose=None).segments))
    except Exception as e:  # Whisper missing or broken: the length check still runs
        print(f"  ! couldn't check the take against its line ({type(e).__name__})")
        return True
    want = words(text)
    found = sum(b.size for b in difflib.SequenceMatcher(None, want, heard, autojunk=False).get_matching_blocks())
    return not want or (found >= 0.8 * len(want) and len(heard) <= 1.35 * len(want) + 1)


# a take that runs this much past its line's last word says more than the line: gemini-3.8 has read lines twice and
# read its delivery notes aloud ("...casually telling a friend something interesting, natural and warm")
EXTRA_SPEECH_SEC = 1.5


def khmer_too_long(text: str, seconds: float) -> bool:
    """A Khmer take longer than its line can be: Whisper can't check Khmer, so length is the only tell. Khmer runs
    6-12 s per 100 characters; Gemini takes that read the line twice ran 18-24 (2026-12-19 jumping spider draft)."""
    return seconds > 0.14 * len(text.strip()) + 1.5


def _gemini(text: str, voice: str, out_path: Path, rate: str, plain: bool = False) -> list[Word]:
    """plain: the line alone, no delivery notes (nothing extra to read aloud), for when a take said more."""
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise ValueError("Gemini voices need GEMINI_API_KEY (add it in Settings).")
    model = os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
    pcm, reason = None, ""
    # a line that gives no audio with a style (years, big numbers did with the old notes) is asked once without one
    for style in [""] if plain else [gemini_style(voice), ""]:
        part = {"text": GEMINI_TRANSCRIPT.format(text=text), **({"speechMetadata": {"style": style}} if style else {})}
        r = requests.post(GEMINI_TTS.format(model=model), headers={"x-goog-api-key": key}, timeout=120, json={
            "contents": [{"role": "user", "parts": [part]}],
            "generationConfig": {"temperature": 1, "responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice.split("-")[2]}}}}})
        if r.status_code != 200:  # 429 when the free tier's per-minute limit is hit: synthesize() retries
            raise RuntimeError(f"Gemini TTS failed ({r.status_code}): {r.text[:300]}")
        try:
            pcm = base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
            break
        except (KeyError, IndexError, TypeError, ValueError):  # 200 with no audio: try without the style
            reason = ((r.json().get("candidates") or [{}])[0].get("finishReason", "?") if r.content else "empty")
    if pcm is None:  # a RuntimeError: synthesize() retries
        raise RuntimeError(f"Gemini TTS returned no audio for this line (finishReason {reason})")
    tempo = 1 + int(rate.strip("%") or 0) / 100  # Edge-style "+5%" as a tempo change
    # 2.5 models send raw 24 kHz PCM; gemini-3.8 sends a whole WAV, whose header/trailing chunks played as PCM = noise
    raw = [] if pcm[:4] == b"RIFF" else ["-f", "s16le", "-ar", "24000", "-ac", "1"]
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *raw,
                    "-i", "-", "-af", f"atempo={tempo:.3f}", "-f", "mp3", "-b:a", "128k", str(out_path)],
                   input=pcm, check=True)
    from .render import duration

    if voice.startswith("km-") and khmer_too_long(text, duration(out_path)):  # a RuntimeError: synthesize() asks again
        raise RuntimeError(f"Gemini TTS took {duration(out_path):.1f} s for a {len(text)}-character Khmer line "
                           "(said it twice?): asking again")
    words = _timed(out_path, text, voice)
    extra = duration(out_path) - (words[-1].end if words else 0)
    if extra > EXTRA_SPEECH_SEC:  # a RuntimeError: synthesize() asks again
        raise RuntimeError(f"Gemini TTS said more than the line ({extra:.1f} s past its last word): asking again")
    if voice.startswith("en-") and not says_the_line(out_path, text):  # Whisper only checks English reliably
        raise RuntimeError("Gemini TTS didn't say the line as written (words missing, added or made up): asking again")
    return words


def synthesize(text: str, voice: str, out_path: Path, rate: str = "+0%") -> list[Word]:
    """Write an mp3 to out_path and return the spoken words with timings."""
    if voice.endswith("-Audio8"):
        return _audio8(text, voice, out_path, rate)  # local: a failure won't go away on a retry
    gemini = voice.endswith("-Gemini")
    for attempt in range(1, ATTEMPTS + 1):
        try:
            if gemini:
                return _gemini(text, voice, out_path, rate, plain=attempt > 2)  # bad twice with a style: try without
            return asyncio.run(asyncio.wait_for(_synthesize(text, voice, out_path, rate), ATTEMPT_TIMEOUT_SEC))
        except (edge_tts.exceptions.EdgeTTSException, aiohttp.ClientError, RuntimeError, OSError, asyncio.TimeoutError):
            if attempt == ATTEMPTS:
                raise
            time.sleep(attempt * (8 if gemini else 3))  # Gemini's free tier limits requests per minute


def list_voices(prefix: str = "") -> list[str]:
    voices = asyncio.run(edge_tts.list_voices())
    return sorted(v["ShortName"] for v in voices if v["ShortName"].startswith(prefix))
