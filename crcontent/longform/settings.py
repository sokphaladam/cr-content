"""Script to Video settings: voice engine, footage sources, render options, kept in <data folder>/longform.json.

The file is written with the defaults the first time it's needed; edit it to switch the voice engine, footage sources
or render options. Keys missing from it fall back to the defaults below, so older files keep working when new
settings are added. Relative folders are inside the data folder.
"""
import copy
import json
from pathlib import Path

from ..config import ROOT

PATH = ROOT / "longform.json"

DEFAULTS: dict = {
    "voice": {
        # edge (free Microsoft voices), elevenlabs (ELEVENLABS_API_KEY), or files: your own recordings,
        # media/<script>/scene-XX.wav (or .mp3 / .m4a / .flac), matched by scene number
        "engine": "edge",
        "edge": {"en": "en-US-AndrewMultilingualNeural", "km": "km-KH-PisethNeural", "rate": "+0%"},
        "elevenlabs": {"voice_id": "JBFqnCBsd6RMkjVDRZzb", "model": "eleven_multilingual_v2",
                       # lower stability + some style = livelier, less monotone read
                       "voice_settings": {"stability": 0.4, "similarity_boost": 0.75, "style": 0.3,
                                          "use_speaker_boost": True}},
    },
    "timing": {"pad_seconds": 0.4},  # silence after each scene's voiceover
    "footage": {
        "media_dir": "media",        # your own clips and photos: <media_dir>/<script>/scene-XX.*
        # stock libraries searched in this order (keys from PEXELS_API_KEY / PIXABAY_API_KEY / UNSPLASH_ACCESS_KEY;
        # Mixkit needs none); commons = freely
        # licensed Wikimedia photos, which get rare species right where stock sites show "a black bird"
        "sources": ["pexels", "pixabay", "mixkit", "unsplash", "commons"],
        # the libraries for the other kinds of scene (footage.py): one species (iNaturalist: research-grade wildlife
        # photos), and history, people, artworks, events and space (Internet Archive film and newsreels, NASA,
        # Wikimedia Commons, The Met), all public domain or freely licensed; graphics are drawn by the app
        "by_kind": {
            "species": ["pexels", "pixabay", "mixkit", "unsplash", "inaturalist", "commons"],
            "archival": ["archive", "nasa", "commons", "met"],
        },
        "alternatives": 4,           # matches kept per scene for the storyboard to swap between
        "check_subject": True,       # Gemini looks at each pick and flags footage that doesn't show the named animal
        # Director Plan footage (shot_footage.py, visual intelligence plan): measure each download before the paid
        # check (FFprobe/FFmpeg; broken or very blurry files dropped), and search your footage library first
        "technical_check": True,
        "library": True,
    },
    "render": {
        "width": 1920, "height": 1080, "fps": 30,
        "crossfade": 0.4,            # seconds of dissolve between scenes
        # one colour grade over every scene, so clips from different libraries look like one film: natural,
        # cinematic, film, moody, vibrant, mono (styles.LOOKS)
        "look": "natural",
        "encoder": "auto",           # auto (NVENC when the GPU has it) | nvenc | cpu
        "captions": False,           # burn the voiceover in as captions (captions.srt is always written)
        "title_card_seconds": 2.5,   # how long a "#N BIRD NAME" card stays up
        "lower_third_seconds": 4.0,  # how long other on-screen text stays up
        # the end card's layout per channel (package.py): what the last 15 s leave room for in YouTube's end screen,
        # {"wildlife_facts": "two" | "one" | "subscribe", ...}; unset = two videos and a subscribe button
        "end_cards": {},
    },
    "music": {
        "dir": "assets/music/own",   # tracks you own the rights to (mp3 / wav / m4a / flac); empty folder = no music
        "volume": 0.25,              # around the default level under the voice (it's ducked while the voice speaks)
    },
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load() -> dict:
    """The settings: the user's file over the defaults (the file is created with the defaults if missing)."""
    if not PATH.exists():
        PATH.write_text(json.dumps(DEFAULTS, indent=2), encoding="utf-8")
        return copy.deepcopy(DEFAULTS)
    try:
        return _merge(DEFAULTS, json.loads(PATH.read_text(encoding="utf-8")))
    except (ValueError, OSError) as e:
        print(f"  ! {PATH.name} couldn't be read ({e}); using the defaults")
        return copy.deepcopy(DEFAULTS)


def save_end_card(channel: str, layout: str) -> None:
    """Set one channel's end card layout (render.end_cards) in longform.json, keeping everything else in the file."""
    load()  # creates the file with the defaults if it's missing
    data = json.loads(PATH.read_text(encoding="utf-8"))
    data.setdefault("render", {}).setdefault("end_cards", {})[channel] = layout
    PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def save_encoder(choice: str) -> None:
    """Set render.encoder (auto | cpu) in longform.json: every render's GPU use (render.gpu_ok), not only long videos."""
    load()
    data = json.loads(PATH.read_text(encoding="utf-8"))
    data.setdefault("render", {})["encoder"] = choice
    PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


CHOICE = "choice.json"  # in a long video's folder: its own {voice, rate, music}, over these settings


def save_choice(job: Path, voice: str = "", rate: str = "", music: str = "") -> None:
    (Path(job) / CHOICE).write_text(json.dumps({"voice": voice, "rate": rate, "music": music}), encoding="utf-8")


def for_job(job: Path) -> dict:
    """The settings with this video's own narrator, speed and music (choice.json, from the Create Video form) over
    them. A video made before that, or with nothing chosen, uses the settings as they are."""
    cfg = load()
    try:
        choice = json.loads((Path(job) / CHOICE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return cfg
    if choice.get("voice"):  # an Edge voice; your own recordings still win over it (as in Shorts Mode)
        if cfg["voice"]["engine"] == "elevenlabs":
            cfg["voice"]["engine"] = "edge"
        cfg["voice"]["edge"][choice["voice"].split("-")[0]] = choice["voice"]
    if choice.get("rate"):
        cfg["voice"]["edge"]["rate"] = choice["rate"]
    if choice.get("music"):
        cfg["music"]["track"] = choice["music"]  # "none", or a track in assets/music
    return cfg


def folder(value: str) -> Path:
    """A folder setting: absolute, or relative to the data folder."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path
