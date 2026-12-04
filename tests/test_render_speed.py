"""Faster renders: intermediates on the GPU (with a CPU retry), and long-video scene clips kept between renders."""
import time

from crcontent import render
from crcontent.longform import video


def test_a_refused_gpu_encode_runs_again_on_the_cpu(monkeypatch):
    calls = []

    class Proc:
        def __init__(self, code):
            self.returncode, self.stderr = code, "OpenEncodeSessionEx failed"

    monkeypatch.setattr(render.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or Proc(1 if "h264_nvenc" in cmd else 0))
    render.run(["ffmpeg", "-i", "a.mp4", *render.NVENC_INTERMEDIATE, "-pix_fmt", "yuv420p", "out.mp4"])
    assert calls[1] == ["ffmpeg", "-i", "a.mp4", *render.X264_INTERMEDIATE, "-pix_fmt", "yuv420p", "out.mp4"]
    assert render._on_cpu(["ffmpeg", "-c:v", "libx264", "out.mp4"]) is None  # nothing to swap: the error stands


def test_a_scene_clip_is_kept_until_what_it_shows_changes(tmp_path):
    clip = tmp_path / "a.mp4"
    clip.write_bytes(b"one")
    chosen = {"source": "pixabay", "kind": "video", "file": str(clip)}
    key = video.clip_key(chosen, 8.0, (1920, 1080), "")
    assert video.clip_key(dict(chosen, check=9, picked=True), 8.0, (1920, 1080), "") == key  # a score never redraws
    assert video.clip_key(chosen, 8.0, (1920, 1080), "") == key
    assert video.clip_key(chosen, 8.5, (1920, 1080), "") != key  # a longer scene
    assert video.clip_key(chosen, 8.0, (1920, 1080), "warm") != key  # another look
    assert video.clip_key(dict(chosen, parts=[str(clip), str(clip)]), 8.0, (1920, 1080), "") != key  # cut in two
    time.sleep(0.01)
    clip.write_bytes(b"a new file under the same name")
    assert video.clip_key(chosen, 8.0, (1920, 1080), "") != key


def test_a_huge_photo_is_shrunk_once_before_it_is_looped(tmp_path):
    import subprocess

    big = tmp_path / "scan.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=5000x4200", "-frames:v", "1", str(big)],
                   check=True)
    small = render._real_still(big)
    assert small.name == "scan.still.jpg"
    size = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0",
                           str(small)], capture_output=True, text=True).stdout.strip()
    assert size.split(",")[1] == str(render.STILL_MAX)  # the short side, the long one in proportion
    normal = tmp_path / "frame.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=1080x1920", "-frames:v", "1", str(normal)],
                   check=True)
    assert render._real_still(normal) == normal
