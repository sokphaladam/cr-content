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
GEMINI_VOICES = ("Kore", "Puck", "Charon", "Aoede", "Fenrir", "Leda", "Orus", "Zephyr", "Sami")  # Sami: 3.8 TTS
# Gemini TTS takes its delivery from plain words in front of the text
GEMINI_STYLE = "Read this aloud like a native speaker casually telling a friend something interesting, natural and warm:"
# ...but some lines (years, big numbers: "failed once in 1274") get a no-audio reply (finishReason OTHER) to that
# almost every time; a one-line "Say ...:" prompt reads them. Tried when the first one gives no audio
GEMINI_FALLBACK = "Say in a natural, warm storytelling voice:"
# gemini-3.8-flash-tts speaks a bare preamble aloud (and refuses systemInstruction); labelled notes it treats as direction
GEMINI_PROMPT = "### DIRECTOR NOTES (do not read aloud)\n{style}\n\n### TRANSCRIPT\n{text}"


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
    from .align import _align, _weighted
    from .render import duration

    try:
        words = _align(out_path, [(0, " ".join(text.split()))], voice.split("-")[0], {})[0].words
        # a failed align piles the words at the end or starts them late (Gemini Khmer: 6 s behind); TTS speaks at once
        if words and words[0].start <= 1.0 and (len(words) < 2 or words[-1].start > words[0].start):
            return words
        raise ValueError("the words aligned late or to one moment")
    except Exception as e:  # Whisper missing or alignment failed: spread the words over the audio
        print(f"  ! voice alignment failed ({type(e).__name__}); caption times are estimated")
        return _weighted(text.split(), 0.1, max(duration(out_path) - 0.1, 0.2))


def says_the_line(out_path: Path, text: str) -> bool:
    """Whether an English take says its line: Whisper's transcript has at least 80% of the line's words, in order,
    and no more than 35% extra (gemini-3.8 has cut a line short with its delivery notes, and made one up). Lenient
    enough for "3" heard for "three" and US spellings. True when Whisper can't run (nothing to check with)."""
    import difflib
    import re

    words = lambda t: re.sub(r"[^a-z0-9' ]+", " ", t.lower()).split()  # noqa: E731
    try:
        from .align import _load_model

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


def _gemini(text: str, voice: str, out_path: Path, rate: str, plain: bool = False) -> list[Word]:
    """plain: the line alone, no delivery notes (nothing extra to read aloud), for when a take said more."""
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise ValueError("Gemini voices need GEMINI_API_KEY (add it in Settings).")
    model = os.getenv("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
    pcm, reason = None, ""
    for prompt in [text] if plain else [GEMINI_PROMPT.format(style=style, text=text) for style in (GEMINI_STYLE, GEMINI_FALLBACK)]:
        r = requests.post(GEMINI_TTS.format(model=model), headers={"x-goog-api-key": key}, timeout=120, json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice.split("-")[2]}}}}})
        if r.status_code != 200:  # 429 when the free tier's per-minute limit is hit: synthesize() retries
            raise RuntimeError(f"Gemini TTS failed ({r.status_code}): {r.text[:300]}")
        try:
            pcm = base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
            break
        except (KeyError, IndexError, TypeError, ValueError):  # 200 with no audio: try the other prompt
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
                return _gemini(text, voice, out_path, rate, plain=attempt > 2)  # notes read aloud twice: drop them
            return asyncio.run(asyncio.wait_for(_synthesize(text, voice, out_path, rate), ATTEMPT_TIMEOUT_SEC))
        except (edge_tts.exceptions.EdgeTTSException, aiohttp.ClientError, RuntimeError, OSError, asyncio.TimeoutError):
            if attempt == ATTEMPTS:
                raise
            time.sleep(attempt * (8 if gemini else 3))  # Gemini's free tier limits requests per minute


def list_voices(prefix: str = "") -> list[str]:
    voices = asyncio.run(edge_tts.list_voices())
    return sorted(v["ShortName"] for v in voices if v["ShortName"].startswith(prefix))
