"""Audio8 TTS voices (github.com/Edge0-AI/Audio8_TTS): your own recordings, cloned.

Audio8 has no preset voices: each voice is a short recording of yours plus its exact transcript (ROOT/audio8/voices).
It runs in its own Python env (ROOT/audio8/.venv, with its repo in ROOT/audio8/repo), never inside the app's, as a
child process per scene. A voice id looks like "en-US-<Name>-Audio8", so the voice pickers group and name it like
the others. English only in this app (Audio8 has no Khmer).
"""
import json
import os
import re
import subprocess
import threading
from pathlib import Path

from .config import ROOT

HOME = ROOT / "audio8"
VOICES_DIR = HOME / "voices"
MODEL = os.getenv("AUDIO8_MODEL", "Edge0/Audio8-TTS-Realistic-Air")
MAX_CHARS = 150  # Audio8's guide: longer inputs lose quality
REF_SECONDS = (3.0, 30.0)  # a reference recording this long
SUFFIX = "-Audio8"
_lock = threading.Lock()  # one at a time: each call loads the model onto the GPU


def python() -> Path:
    return HOME / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def available() -> bool:
    return python().is_file() and (HOME / "repo" / "audio8_tts_infer.py").is_file()


def is_audio8(voice: str) -> bool:
    return voice.endswith(SUFFIX)


def voice_id(name: str) -> str:
    """ "My narrator" -> "en-US-MyNarrator-Audio8" (letters and digits only, so it splits like the others)."""
    slug = "".join(w[:1].upper() + w[1:] for w in re.findall(r"[A-Za-z0-9]+", name))[:32]
    if not slug:
        raise ValueError("Give the voice a name with letters in it.")
    return f"en-US-{slug}{SUFFIX}"


def _info(voice: str) -> Path:
    return VOICES_DIR / f"{voice}.json"


def voices() -> list[dict]:
    """Every recorded voice: {id, name, transcript, channel, seconds}."""
    out = []
    for f in sorted(VOICES_DIR.glob(f"*{SUFFIX}.json")) if VOICES_DIR.is_dir() else []:
        try:
            info = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (VOICES_DIR / f"{f.stem}.wav").is_file():
            out.append({"id": f.stem, **info})
    return out


def channel_voices() -> dict[str, str]:
    """channel profile id -> the recorded voice marked as that channel's (the newest one, if several)."""
    return {v["channel"]: v["id"] for v in sorted(voices(), key=lambda v: v.get("added", "")) if v.get("channel")}


def split(text: str, most: int = MAX_CHARS) -> list[str]:
    """`text` in parts of at most `most` characters, broken after sentences (else commas, else spaces)."""
    parts: list[str] = []
    for sentence in re.split(r"(?<=[.!?…])\s+", " ".join(text.split())):
        while len(sentence) > most:
            cut = max(sentence.rfind(", ", 0, most), sentence.rfind(" ", 0, most))
            cut = cut if cut > 0 else most
            parts.append(sentence[:cut + (1 if sentence[cut:cut + 1] == "," else 0)].strip())
            sentence = sentence[cut + 1:].strip()
        if parts and len(parts[-1]) + 1 + len(sentence) <= most:
            parts[-1] = f"{parts[-1]} {sentence}"
        elif sentence:
            parts.append(sentence)
    return parts


def speak(text: str, voice: str, out_wav: Path, timeout: float = 600) -> Path:
    """`text` read in `voice` (a recorded voice id) into `out_wav`. RuntimeError when Audio8 isn't installed, the
    voice is gone, or it fails."""
    if not available():
        raise RuntimeError("Audio8 isn't installed (see scripts/install_audio8.ps1).")
    ref = VOICES_DIR / f"{voice}.wav"
    if not ref.is_file() or not _info(voice).is_file():
        raise RuntimeError(f"The Audio8 voice {voice} has no recording any more. Add it again in Settings → Voices.")
    transcript = json.loads(_info(voice).read_text(encoding="utf-8"))["transcript"]
    work = out_wav.parent / f"{out_wav.stem}.audio8"
    work.mkdir(parents=True, exist_ok=True)
    parts = split(text)
    manifest = work / "in.jsonl"
    manifest.write_text("".join(json.dumps({"id": f"p{i:02d}", "text": t, "reference_audio": str(ref),
                                            "reference_text": transcript}, ensure_ascii=False) + "\n"
                                for i, t in enumerate(parts)), encoding="utf-8")
    env = {**os.environ, "HF_HOME": str(HOME / "hf"), "PYTHONIOENCODING": "utf-8"}
    with _lock:
        r = subprocess.run([str(python()), "audio8_tts_infer.py", "--model", MODEL, "--input-jsonl", str(manifest),
                            "--output-dir", str(work), "--overwrite"],
                           cwd=HOME / "repo", env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
    wavs = [work / f"p{i:02d}.wav" for i in range(len(parts))]
    if r.returncode != 0 or not all(w.is_file() for w in wavs):
        raise RuntimeError(f"Audio8 failed: {(r.stderr or r.stdout).strip()[-300:]}")
    listing = work / "parts.txt"
    listing.write_text("".join(f"file '{w.name}'\n" for w in wavs), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", listing.name, "-c", "copy",
                    str(out_wav.resolve())], cwd=work, check=True)
    for f in work.iterdir():
        f.unlink(missing_ok=True)
    work.rmdir()
    return out_wav
