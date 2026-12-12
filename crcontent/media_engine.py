"""What this PC's GPU and FFmpeg can really do (docs/CR-CONTENT-NVIDIA-GPU-ACCELERATION-IMPLEMENTATION.md, M1).

Every "available" is a test that ran: NVENC encodes a frame, NVDEC decodes a clip. The GPU itself comes from
nvidia-smi (installed with every NVIDIA driver), so no extra Python package is needed; on a PC without one the GPU is
"unknown" and the CPU paths carry on. Checked on first use (never at startup), kept until Check again."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import threading
from datetime import datetime
from pathlib import Path

SCHEMA = 1
TIMEOUT = 20  # seconds per test: a hung driver must not hang the panel
# the states the panel shows: available = a real test passed; unsupported = not in this FFmpeg build;
# unavailable = in the build but the test failed (no NVIDIA GPU or driver); error = the test itself broke
_lock = threading.Lock()
_status: dict | None = None


def _run(cmd: list[str], timeout: float = TIMEOUT) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None


def parse_list(text: str) -> set[str]:
    """Names from an FFmpeg listing (-encoders, -decoders, -filters): lines of "<flags> <name> <description>" after
    the legend, which ends at a line of dashes (encoders/decoders) or starts with the flags' key (filters)."""
    body = text.split("------", 1)[1] if "------" in text else text
    out = set()
    for line in body.splitlines():
        parts = line.split()
        if len(parts) >= 2 and set(parts[0]) <= set("VASDFTXIBC.|-=>NS") and "=" not in parts[0]:
            out.add(parts[1])
    return out


def parse_hwaccels(text: str) -> set[str]:
    """`ffmpeg -hwaccels`: a title line, then one method per line."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return set(lines[1:]) if lines and lines[0].lower().startswith("hardware") else set(lines)


def _tested(listed: bool, cmd: list[str]) -> tuple[str, str]:
    """(state, error) for a feature FFmpeg lists: run `cmd` to prove it works."""
    if not listed:
        return "unsupported", ""
    proc = _run(cmd)
    if proc is None:
        return "error", "the test timed out or FFmpeg didn't start"
    if proc.returncode == 0:
        return "available", ""
    lines = proc.stderr.strip().splitlines()
    return "unavailable", (lines[-1][:300] if lines else f"exit {proc.returncode}")


def gpu() -> dict:
    """The NVIDIA GPU from nvidia-smi, else state unknown (no NVIDIA driver, or another vendor's GPU)."""
    none = {"vendor": None, "name": None, "dedicated_memory_bytes": None, "driver_version": None}
    smi = shutil.which("nvidia-smi")
    if not smi:
        return {**none, "state": "unknown", "error": "nvidia-smi not found (no NVIDIA driver)"}
    proc = _run([smi, "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"], 10)
    if proc is None or proc.returncode != 0 or not proc.stdout.strip():
        return {**none, "state": "error", "error": (proc.stderr.strip()[:300] if proc else "nvidia-smi timed out")}
    name, mem, driver = [p.strip() for p in proc.stdout.strip().splitlines()[0].split(",")][:3]
    return {"vendor": "NVIDIA", "name": name, "dedicated_memory_bytes": int(float(mem)) * 1024 * 1024,
            "driver_version": driver, "state": "available"}


def metrics() -> dict:
    """Live GPU use (for the panel while it's open); every value None when nvidia-smi can't say."""
    out = {"gpu_utilization": None, "memory_used_bytes": None, "memory_total_bytes": None, "encoder_utilization": None,
           "decoder_utilization": None}
    smi = shutil.which("nvidia-smi")
    proc = smi and _run([smi, "--query-gpu=utilization.gpu,memory.used,memory.total,utilization.encoder,utilization.decoder",
                         "--format=csv,noheader,nounits"], 5)
    if not proc or proc.returncode != 0 or not proc.stdout.strip():
        return out
    vals = [p.strip() for p in proc.stdout.strip().splitlines()[0].split(",")]

    def num(v: str):
        try:
            return float(v)
        except ValueError:  # "[N/A]" on some cards
            return None
    util, used, total, enc, dec = (num(v) for v in (vals + [""] * 5)[:5])
    return {"gpu_utilization": util, "memory_used_bytes": used and int(used * 1024 * 1024),
            "memory_total_bytes": total and int(total * 1024 * 1024), "encoder_utilization": enc,
            "decoder_utilization": dec}


MIN_FREE_VRAM = 1 << 30  # a GPU job needs about this much free video memory (NVENC/NVDEC sessions + frames)
_room: tuple[float, bool] = (0.0, True)


def gpu_roomy() -> bool:
    """Whether the GPU has MIN_FREE_VRAM free now (asked at most every 5 s). True when nvidia-smi can't say: a GPU
    job that then fails still falls back to the CPU."""
    import time
    global _room
    if time.monotonic() - _room[0] > 5:
        m = metrics()
        used, total = m["memory_used_bytes"], m["memory_total_bytes"]
        _room = (time.monotonic(), used is None or not total or total - used >= MIN_FREE_VRAM)
    return _room[1]


def _bundled(exe: str) -> bool:
    """Whether `exe` is the app's own FFmpeg: <resources>/ffmpeg beside the frozen engine's <resources>/engine (the
    installer's layout, main.rs engine_path), or scripts/fetch_ffmpeg.py's src-tauri/ffmpeg-dist."""
    import os
    import sys

    def norm(p) -> Path:
        return Path(os.path.normcase(str(p).removeprefix("\\\\?\\")))
    ff = norm(exe)
    if "ffmpeg-dist" in ff.parts:
        return True
    return bool(getattr(sys, "frozen", False)) and ff.parent.name == "ffmpeg" and ff.parent.parent == norm(sys.executable).parent.parent


def ffmpeg() -> dict:
    """The FFmpeg the engine runs (first on PATH: the app's bundled one in a release) and what it really does."""
    exe = shutil.which("ffmpeg")
    if not exe:
        return {"path": None, "path_kind": None, "version": None, "libass": "unavailable", "nvenc_h264": "unsupported",
                "nvenc_hevc": "unsupported", "nvdec": "unsupported", "cuda_hwaccel": "unsupported",
                "errors": {"ffmpeg": "FFmpeg isn't installed or isn't on PATH"}}
    lists = {k: (_run([exe, "-hide_banner", f"-{k}"]) or None) for k in ("encoders", "decoders", "filters", "hwaccels")}
    text = {k: (p.stdout if p and p.returncode == 0 else "") for k, p in lists.items()}
    encoders, decoders, filters = (parse_list(text[k]) for k in ("encoders", "decoders", "filters"))
    hwaccels = parse_hwaccels(text["hwaccels"])
    version = (_run([exe, "-version"], 10) or subprocess.CompletedProcess([], 1, "", "")).stdout.split("\n")[0]
    frame = [exe, "-v", "error", "-f", "lavfi", "-i", "color=black:s=256x256:d=0.1", "-frames:v", "1"]
    errors = {}
    states = {"libass": "available" if "ass" in filters else "unavailable"}
    for key, codec in (("nvenc_h264", "h264_nvenc"), ("nvenc_hevc", "hevc_nvenc")):
        states[key], errors[key] = _tested(codec in encoders, [*frame, "-c:v", codec, "-f", "null", "-"])
    with tempfile.TemporaryDirectory() as tmp:  # a known-good H.264 sample to decode
        sample = Path(tmp) / "sample.mp4"
        made = _run([exe, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:d=1:r=30", "-c:v", "libx264",
                     "-pix_fmt", "yuv420p", str(sample)])
        if not made or made.returncode != 0:
            states["nvdec"], errors["nvdec"] = "error", "couldn't make the test clip"
            states["cuda_hwaccel"], errors["cuda_hwaccel"] = "error", "couldn't make the test clip"
        else:
            # h264_cuvid is NVDEC itself and fails loudly; -hwaccel cuda keeps frames on the GPU (no quiet CPU
            # fallback with -hwaccel_output_format cuda)
            states["nvdec"], errors["nvdec"] = _tested("h264_cuvid" in decoders,
                                                       [exe, "-v", "error", "-c:v", "h264_cuvid", "-i", str(sample), "-f", "null", "-"])
            states["cuda_hwaccel"], errors["cuda_hwaccel"] = _tested(
                "cuda" in hwaccels, [exe, "-v", "error", "-hwaccel", "cuda", "-hwaccel_output_format", "cuda", "-i", str(sample),
                                     "-f", "null", "-"])
    bundled = _bundled(exe)
    return {"path": exe, "path_kind": "bundled" if bundled else "system", "version": version or None, **states,
            "errors": {k: v for k, v in errors.items() if v}}


def check() -> dict:
    """Run every test now."""
    return {"schema_version": SCHEMA, "checked_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "gpu": gpu(), "ffmpeg": ffmpeg(), "fallback": {"software_decode": True, "software_encode": True}}


def status(refresh: bool = False) -> dict:
    """The last check (run on first use), or a new one with refresh."""
    global _status
    with _lock:  # two panels asking at once run the tests once
        if _status is None or refresh:
            _status = check()
        return _status
