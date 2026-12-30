import os
from pathlib import Path

# FFmpeg from scripts/fetch_ffmpeg.py, when it's been downloaded, before the system's: Homebrew's has no libass, so it
# can't draw captions. (The installed app puts its own first in src-tauri/src/main.rs.)
_ffmpeg = Path(__file__).resolve().parent.parent / "src-tauri" / "ffmpeg-dist"
if any(_ffmpeg.glob("ffmpeg*")):
    os.environ["PATH"] = f"{_ffmpeg}{os.pathsep}{os.environ.get('PATH', '')}"
