"""Media benchmark: the GPU paths against the CPU ones, on this PC, with the FFmpeg the engine runs.

    .venv\\Scripts\\python scripts/bench_media.py [--clip some_4k.mp4] [--runs 2]

Times the capability check, one scene render (render_scene's real FFmpeg graph) with CPU and NVDEC decoding, a
preview proxy both ways, and a final encode on NVENC and x264. Without --clip it makes a 20 s 4K test clip, so runs on
different PCs compare. Writes nothing outside a temp folder. Results so far: docs/CR-CONTENT-NVIDIA-GPU-ACCELERATION-
IMPLEMENTATION.md section 14.
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from crcontent import media_engine, render  # noqa: E402


def timed(fn, runs: int) -> str:
    """Best and worst seconds of `runs` calls ("-" when it fails)."""
    times = []
    for _ in range(runs):
        t = time.perf_counter()
        try:
            fn()
        except Exception as e:  # a path this PC can't take
            return f"failed: {str(e).splitlines()[0][:80]}"
        times.append(time.perf_counter() - t)
    return f"{min(times):.2f}s" + (f" (worst {max(times):.2f}s)" if runs > 1 else "")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--clip", type=Path, help="a video to use (default: a generated 20 s 4K clip)")
    ap.add_argument("--runs", type=int, default=2)
    args = ap.parse_args()
    work = Path(tempfile.mkdtemp(prefix="bench-"))
    try:
        t = time.perf_counter()
        st = media_engine.status(refresh=True)
        ff, gpu = st["ffmpeg"], st["gpu"]
        print(f"GPU {gpu['name'] or 'none'} (driver {gpu['driver_version']}); {ff['version']} [{ff['path_kind']}]")
        print(f"capability check {time.perf_counter() - t:.2f}s: NVENC {ff['nvenc_h264']}, CUDA decode {ff['cuda_hwaccel']}, "
              f"libass {ff['libass']}")
        clip = args.clip
        if not clip:
            clip = work / "clip4k.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=3840x2160:r=30:d=20", "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(clip)], check=True)
        w, h = render._size(clip)
        print(f"clip {clip.name}: {w}x{h}, {render.duration(clip):.1f}s\n")

        nvdec, nvenc = render.decode_args(clip), render.nvenc_available()
        for label, gpu_decode in (("scene render, CPU decode", False), ("scene render, NVDEC", True)):
            if gpu_decode and not nvdec:
                print(f"{label:30} skipped (NVDEC not used for this clip here)")
                continue
            render._nvdec = gpu_decode  # nvdec non-empty above means the real check passed
            print(f"{label:30} {timed(lambda: render.render_scene(clip, None, 8.0, work / 'scene.mp4', track=False), args.runs)}")
        render._nvdec = None  # back to the real check

        scale = "scale=-2:720:flags=bilinear,format=yuv420p" if w >= h else "scale=720:-2:flags=bilinear,format=yuv420p"
        enc = ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", "25", "-b:v", "0"] if nvenc else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "25"]
        for label, hw in (("720p proxy, CPU decode", []), ("720p proxy, NVDEC", nvdec)):
            if label.endswith("NVDEC") and not hw:
                continue
            cmd = ["ffmpeg", "-v", "error", "-y", *hw, "-i", str(clip), "-vf", scale, "-an", *enc, "-g", "15", str(work / "proxy.mp4")]
            print(f"{label:30} {timed(lambda: subprocess.run(cmd, check=True), args.runs)}")

        (work / "none.ass").write_text("[Script Info]\nScriptType: v4.00+\n\n[Events]\nFormat: Layer, Start, End, Style, Text\n",
                                       encoding="utf-8")
        (work / "fonts").mkdir(exist_ok=True)
        shutil.copy(work / "scene.mp4", work / "picture.mp4")
        for label, encoder in (("final encode, x264", "x264"), ("final encode, NVENC", "nvenc")):
            if encoder == "nvenc" and not nvenc:
                print(f"{label:30} skipped (no working NVENC)")
                continue
            print(f"{label:30} {timed(lambda: render.finalize(work, 'picture.mp4', 'none.ass', work / 'final.mp4', None, encoder=encoder), args.runs)}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
