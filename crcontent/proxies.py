"""Preview proxies (docs/CR-CONTENT-NVIDIA-GPU-ACCELERATION-IMPLEMENTATION.md, M3): a small copy of a big clip or
photo for the editor's preview only. The render and every saved draft keep pointing at the original; a proxy is a
file in cache/proxies that can be deleted at any time.

A video proxy is SIZE px on its short side (540, 720 or 1080), with a keyframe every 15 frames (half a second at
30 fps), so the preview decodes it lightly and a scrub lands fast. A photo proxy is a JPEG of the same short side,
turned the way the camera meant (EXIF). Made one at a time on their own queue (never the render's), NVENC when a
test frame encodes, else x264. Named by the source's path, size and modification time and the profile, so an edited
source gets a new one."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import CACHE_DIR

DIR = CACHE_DIR / "proxies"
PROFILE = "v3-g15"
SIZES = (540, 720, 1080)
DEFAULT_SIZE = 720
AUTO_ABOVE = 1080        # Auto: only sources bigger than 1080p (4K and the like) get a proxy
MIN_FREE = 2 * 1024 ** 3   # bytes left on the cache's drive before a proxy is made
LIMIT = 20 * 1024 ** 3     # proxies over this are deleted, least recently used first
PHOTO_EXTS = (".jpg", ".jpeg", ".png", ".webp")
EXTS = (".mp4", ".jpg")

_queue = ThreadPoolExecutor(max_workers=1, thread_name_prefix="proxy")
_lock = threading.Lock()
_jobs: dict[str, dict] = {}  # key -> {state, progress, error, proc, cancel}


def _photo(path: Path) -> bool:
    return path.suffix.lower() in PHOTO_EXTS


def _probe(path: Path) -> dict:
    """{width, height, duration} as shown (a phone clip or photo stored sideways comes back upright)."""
    if _photo(path):
        from PIL import Image
        with Image.open(path) as im:  # reads the header only
            w, h = im.size
            if im.getexif().get(0x0112, 1) in (5, 6, 7, 8):  # EXIF orientation: stored turned a quarter
                w, h = h, w
        return {"width": w, "height": h, "duration": 0.0}
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:stream_side_data=rotation:format=duration", "-of", "json", str(path)],
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip()[-300:] or "ffprobe couldn't read it")
    data = json.loads(out.stdout)
    s = data["streams"][0]
    w, h = int(s["width"]), int(s["height"])
    if any(abs(int(d.get("rotation", 0))) == 90 for d in s.get("side_data_list", [])):
        w, h = h, w
    return {"width": w, "height": h, "duration": float(data["format"].get("duration") or 0)}


def key(src: Path, size: int = DEFAULT_SIZE) -> str:
    st = src.stat()
    return hashlib.sha1(f"{src.resolve()}|{st.st_size}|{st.st_mtime_ns}|{PROFILE}|{size}".encode()).hexdigest()[:24]


def needed(info: dict, mode: str, size: int = DEFAULT_SIZE) -> bool:
    """Whether a source this size gets a `size` proxy in `mode` (off | auto | prefer)."""
    short = min(info["width"], info["height"])
    return mode != "off" and short > (size if mode == "prefer" else max(AUTO_ABOVE, size))


def _paths(k: str, photo: bool) -> tuple[Path, Path, Path]:
    ext = ".jpg" if photo else ".mp4"
    return DIR / f"{k}{ext}", DIR / f"{k}.json", DIR / f"{k}.part{ext}"


def status(src: Path, size: int = DEFAULT_SIZE) -> dict:
    """{state: none | queued | generating | ready | failed, key, ...}."""
    k = key(src, size)
    out, meta, _ = _paths(k, _photo(src))
    with _lock:
        job = _jobs.get(k)
        if job and job["state"] in ("queued", "generating", "failed"):
            return {"key": k, "state": job["state"], "progress": job.get("progress", 0), "error": job.get("error", "")}
    if out.exists() and meta.exists():
        os.utime(meta)  # used: last to go when the cache is trimmed
        return {"key": k, "state": "ready", "progress": 1, "file": out.name,
                **json.loads(meta.read_text(encoding="utf-8"))}
    return {"key": k, "state": "none", "progress": 0}


def request(src: Path, mode: str, size: int = DEFAULT_SIZE) -> dict:
    """The proxy's status, queuing it first when the mode wants one and there isn't one yet; state original when
    this source is previewed as it is."""
    if mode == "off" or size not in SIZES:
        return {"state": "original"}
    info = _probe(src)
    if not needed(info, mode, size):
        return {"state": "original"}
    st = status(src, size)
    if st["state"] in ("none", "failed"):
        k = st["key"]
        with _lock:
            _jobs[k] = {"state": "queued", "progress": 0, "cancel": False}
        _queue.submit(_make, src, k, info, size)
        st = {"key": k, "state": "queued", "progress": 0}
    return st


def _encoder() -> list[str]:
    from .render import gpu_ok, nvenc_available
    if nvenc_available() and gpu_ok():
        return ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", "25", "-b:v", "0"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "25"]


def _make_photo(src: Path, part: Path, size: int) -> dict:
    from PIL import Image, ImageOps
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        s = size / min(im.size)
        im = im.resize((max(round(im.width * s), 1), max(round(im.height * s), 1)), Image.LANCZOS)
        im.save(part, "JPEG", quality=88)
        return {"width": im.width, "height": im.height, "duration": 0.0}


def _make_video(src: Path, part: Path, info: dict, size: int, job: dict, gpu_decode: bool = True) -> dict | None:
    portrait = info["height"] > info["width"]
    scale = f"scale={size}:-2" if portrait else f"scale=-2:{size}"
    # source timestamps kept (no fps filter): the preview's times match the original's, variable frame rate too
    from .render import decode_args
    hw = decode_args(src) if gpu_decode else []
    cmd = ["ffmpeg", "-y", "-hide_banner", "-nostdin", "-v", "error", "-progress", "pipe:1", *hw, "-i", str(src),
           "-vf", f"{scale}:flags=bilinear,format=yuv420p", "-an", *_encoder(), "-fps_mode", "passthrough",
           "-g", "15", "-movflags", "+faststart", str(part)]
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace",
                            creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    job["proc"] = proc
    for line in proc.stdout:
        if line.startswith("out_time_us=") and info["duration"]:
            try:
                job["progress"] = min(int(line.split("=")[1]) / 1e6 / info["duration"], 0.99)
            except ValueError:
                pass
    err = proc.stderr.read()
    if proc.wait() != 0:
        if job["cancel"]:
            return None
        if hw:  # NVDEC refused this clip: once more, decoded on the CPU
            return _make_video(src, part, info, size, job, gpu_decode=False)
        raise RuntimeError(err.strip()[-300:] or f"FFmpeg exit {proc.returncode}")
    got = _probe(part)
    if abs(got["duration"] - info["duration"]) > 0.5:
        raise RuntimeError(f"The proxy came out {got['duration']:.1f} s long, not {info['duration']:.1f} s.")
    return got


def _make(src: Path, k: str, info: dict, size: int) -> None:
    photo = _photo(src)
    out, meta, part = _paths(k, photo)
    job = _jobs[k]
    try:
        if job["cancel"]:
            return
        DIR.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(DIR).free < MIN_FREE:
            raise RuntimeError("Less than 2 GB free on the cache's drive.")
        job["state"] = "generating"
        got = _make_photo(src, part, size) if photo else _make_video(src, part, info, size, job)
        if got is None:
            return
        if min(got["width"], got["height"]) != size:  # a cut-short or unreadable proxy is never marked ready
            raise RuntimeError(f"The proxy came out {got['width']}x{got['height']}.")
        os.replace(part, out)
        meta.write_text(json.dumps({"source": str(src), "width": got["width"], "height": got["height"], "size": size,
                                    "profile": PROFILE, "made": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                    "bytes": out.stat().st_size}), encoding="utf-8")
        with _lock:
            _jobs.pop(k, None)
        trim()
    except Exception as e:  # noqa: BLE001 - shown as the proxy's error; the preview keeps the original
        with _lock:
            _jobs[k] = {"state": "failed", "progress": 0, "error": str(e)[:300], "cancel": False}
    finally:
        part.unlink(missing_ok=True)
        if job.get("cancel"):
            with _lock:
                _jobs.pop(k, None)


def _cancel(k: str) -> None:
    with _lock:
        job = _jobs.get(k)
    if job:
        job["cancel"] = True
        if job.get("proc"):
            job["proc"].kill()
        with _lock:
            if job["state"] in ("queued", "failed"):
                _jobs.pop(k, None)


def cancel(src: Path) -> None:
    for size in SIZES:
        _cancel(key(src, size))


def delete(src: Path) -> int:
    """Delete this source's proxies at every size (never the source); returns how many files went."""
    gone = 0
    for size in SIZES:
        k = key(src, size)
        _cancel(k)
        for p in _paths(k, _photo(src)):
            if p.exists():
                p.unlink()
                gone += 1
    return gone


def _done() -> list[Path]:
    return [f for ext in EXTS for f in (DIR.glob(f"*{ext}") if DIR.exists() else []) if ".part." not in f.name]


def usage() -> dict:
    done = _done()
    return {"count": len(done), "bytes": sum(f.stat().st_size for f in done), "limit": LIMIT,
            "busy": sum(1 for j in _jobs.values() if j["state"] in ("queued", "generating"))}


def trim(limit: int = LIMIT) -> int:
    """Delete the least recently used proxies until they fit in `limit` bytes; returns how many went. Only files in
    cache/proxies: never a source, upload, draft or video."""
    if not DIR.exists():
        return 0
    busy = {k for k, j in _jobs.items() if j["state"] in ("queued", "generating")}
    total, gone = 0, 0
    for _, meta in sorted(((m.stat().st_mtime, m) for m in DIR.glob("*.json")), reverse=True):
        k = meta.stem
        files = [DIR / f"{k}{ext}" for ext in EXTS if (DIR / f"{k}{ext}").exists()]
        size = sum(f.stat().st_size for f in files)
        if total + size > limit and k not in busy:
            for f in (*files, meta):
                f.unlink(missing_ok=True)
            gone += 1
        else:
            total += size
    for part in DIR.glob("*.part.*"):  # left by a crash: no job is writing it
        if part.name.split(".part.")[0] not in busy:
            part.unlink(missing_ok=True)
    return gone
