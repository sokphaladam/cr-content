"""What the host hears: the voice as a wav, its mouth shapes from Rhubarb Lip Sync (cached), and its loudness."""
import hashlib
import json
import os
import subprocess
import wave
from pathlib import Path

from .. import config

FPS = 30
MOUTHS = "ABCDEFX"
VERSION = 1  # raise it when listen() makes other cues from the same voice: older cached ones are then left alone


def _run(cmd) -> str:
    done = subprocess.run([str(c) for c in cmd], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode:
        raise RuntimeError(f"{Path(str(cmd[0])).name} failed: {done.stderr.strip()[-600:]}")
    return done.stdout


def clean(cues, seconds: float) -> list[dict]:
    """Cues in order, inside the sound, without overlaps or unknown shapes. A gap means the mouth rests."""
    found = []
    for cue in cues if isinstance(cues, list) else []:
        try:
            start, end, value = float(cue["start"]), float(cue["end"]), cue["value"]
        except (KeyError, TypeError, ValueError):
            continue
        if value in tuple(MOUTHS) and start < end:  # NaN fails this too
            found.append((max(start, 0.0), min(end, seconds), value))
    out: list[dict] = []
    for start, end, value in sorted(found):
        start = max(start, out[-1]["end"]) if out else start
        if start < end:
            out.append({"start": round(start, 3), "end": round(end, 3), "value": value})
    return out


def listen(audio: Path, tmp: Path, program: Path, recognizer: str = "phonetic", log=print,
           about: dict | None = None) -> tuple[Path, list[dict], int]:
    """(the voice as a wav, its mouth shapes, its length in frames: the nearest whole one). The same voice always gets
    the same shapes. When Rhubarb can't read it, the mouth follows the loudness instead (only roughly right). `about` gets what was
    heard and how: audio, recognizer, program, lip_sync ("new", "cached" or "loudness") and cue_end."""
    about = {} if about is None else about
    wav = tmp / "voice.wav"
    _run(["ffmpeg", "-y", "-v", "error", "-i", audio, "-vn", "-ac", 1, "-ar", 48000, "-c:a", "pcm_s16le", wav])
    with wave.open(str(wav)) as w:
        rate, samples = w.getframerate(), w.getnframes()
        digest = hashlib.sha256(w.readframes(samples)).hexdigest()
    seconds = samples / rate
    total = max(1, round(seconds * FPS))
    about.update(audio=digest, recognizer=recognizer, sound_seconds=round(seconds, 3))
    try:
        made_from = {"audio": digest, "seconds": round(seconds, 3), "rate": rate, "fps": FPS, "recognizer": recognizer,
                     "program": _run([program, "--version"]).strip(), "version": VERSION}
        about["program"] = made_from["program"]
        key = hashlib.sha256(json.dumps(made_from, sort_keys=True).encode()).hexdigest()[:32]
        saved = config.ROOT / "cache" / "host" / f"{key}.json"
        try:
            if cues := clean(json.loads(saved.read_text("utf-8"))["cues"], seconds):
                about.update(lip_sync="cached", cue_end=cues[-1]["end"])
                return wav, cues, total
        except (OSError, ValueError, KeyError, TypeError):  # not there, or damaged: listen again
            pass
        # one thread: on several, Rhubarb gives the same voice slightly different shapes each time
        _run([program, "-q", "-r", recognizer, "-f", "json", "--extendedShapes", "X", "--threads", 1,
              "-o", tmp / "mouth.json", wav])
        cues = clean(json.loads((tmp / "mouth.json").read_text("utf-8")).get("mouthCues"), seconds)
        if not cues:
            raise RuntimeError("it found no mouth shapes")
    except (RuntimeError, OSError, ValueError) as e:
        log(f"      ! the lip-sync program couldn't read this voice ({str(e)[:200]}): the host's mouth only follows its loudness")
        about["lip_sync"] = "loudness"
        return wav, by_loudness(levels(wav, total)), total
    about.update(lip_sync="new", cue_end=cues[-1]["end"])
    try:
        saved.parent.mkdir(parents=True, exist_ok=True)
        part = saved.with_suffix(f".{os.getpid()}.tmp")
        part.write_text(json.dumps({**made_from, "cues": cues}), "utf-8")
        part.replace(saved)
    except OSError:  # a full or read-only disk: it's only listened to again next time
        pass
    return wav, cues, total


def levels(wav: Path, frames: int):
    """How loud each video frame is (RMS, 0..1)."""
    import numpy as np

    with wave.open(str(wav)) as w:
        step = w.getframerate() / FPS
        samples = np.frombuffer(w.readframes(w.getnframes()), np.int16) / 32768
    chunks = (samples[int(i * step):int((i + 1) * step)] for i in range(frames))
    return np.array([np.sqrt(np.mean(c ** 2)) if len(c) else 0.0 for c in chunks])


def loudness(wav: Path, frames: int):
    """One smoothed 0..1 value per video frame."""
    import numpy as np

    rms = levels(wav, frames)
    if frames >= 7:
        rms = np.convolve(rms, np.ones(7) / 7, mode="same")
    return rms / rms.max() if rms.max() > 0 else rms


def by_loudness(level) -> list[dict]:
    """Rough mouth shapes, one per 3 frames: the louder, the wider."""
    top, out = max(level.max(), 1e-9), []
    for f in range(0, len(level), 3):
        loud = level[f:f + 3].mean() / top
        value = "X" if loud < 0.04 else "B" if loud < 0.25 else "C" if loud < 0.6 else "D"
        out.append({"start": f / FPS, "end": min(f + 3, len(level)) / FPS, "value": value})
    return out
