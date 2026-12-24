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


def test_a_failed_gpu_decode_runs_again_decoded_on_the_cpu():
    cmd = ["ffmpeg", "-hwaccel", "cuda", "-stream_loop", "-1", "-i", "a.mp4", *render.NVENC_INTERMEDIATE, "out.mp4"]
    assert render._on_cpu(cmd) == ["ffmpeg", "-stream_loop", "-1", "-i", "a.mp4", *render.X264_INTERMEDIATE, "out.mp4"]
    assert render._on_cpu(["ffmpeg", "-hwaccel", "cuda", "-i", "a.mp4", "out.mp4"]) == ["ffmpeg", "-i", "a.mp4", "out.mp4"]


def test_only_big_h264_and_hevc_clips_are_decoded_on_the_gpu(monkeypatch, tmp_path):
    clip = tmp_path / "a.mp4"
    clip.write_bytes(b"x")
    fmt = {}
    monkeypatch.setattr(render, "_video_format", lambda path, mtime: fmt["v"])
    monkeypatch.setattr(render, "_nvdec", True)
    for v, gpu in [(("h264", "yuv420p", 3840, 2160), True), (("hevc", "yuv420p", 2160, 3840), True),
                   (("h264", "yuv420p", 2560, 1440), True), (("h264", "yuv420p", 1920, 1080), False),  # 1080p: no faster
                   (("hevc", "yuv420p10le", 3840, 2160), False), (("prores", "yuv422p10le", 3840, 2160), False)]:
        fmt["v"] = v
        assert render.decode_args(clip) == (["-hwaccel", "cuda"] if gpu else []), v
    monkeypatch.setattr(render, "_nvdec", False)  # no working NVDEC here
    fmt["v"] = ("h264", "yuv420p", 3840, 2160)
    assert render.decode_args(clip) == []


def test_the_cpu_setting_keeps_every_render_step_off_the_gpu(monkeypatch, tmp_path):
    from crcontent import media_engine
    monkeypatch.setattr(render, "_nvenc", True)
    monkeypatch.setattr(render, "_nvdec", True)
    monkeypatch.setattr(media_engine, "gpu_roomy", lambda: True)
    monkeypatch.setattr(render, "_video_format", lambda path, mtime: ("h264", "yuv420p", 3840, 2160))
    clip = tmp_path / "a.mp4"
    clip.write_bytes(b"x")
    monkeypatch.setattr(render, "_gpu_setting", lambda: "auto")
    assert (render.export_encoder(), render.intermediate(), render.decode_args(clip)) == ("nvenc", render.NVENC_INTERMEDIATE, ["-hwaccel", "cuda"])
    monkeypatch.setattr(render, "_gpu_setting", lambda: "cpu")
    assert (render.export_encoder(), render.intermediate(), render.decode_args(clip)) == ("x264", render.X264_INTERMEDIATE, [])
    assert render.export_encoder("auto") == "nvenc"  # highlights pass their own setting
    monkeypatch.setattr(render, "_gpu_setting", lambda: "auto")
    monkeypatch.setattr(media_engine, "gpu_roomy", lambda: False)  # video memory nearly full: this job on the CPU
    assert (render.export_encoder(), render.decode_args(clip)) == ("x264", [])


def test_a_failed_gpu_export_is_encoded_again_on_the_cpu(monkeypatch, tmp_path):
    calls, lines = [], []

    def finalize(*a, encoder, **kw):
        calls.append(encoder)
        if encoder == "nvenc":
            raise RuntimeError("ffmpeg failed (1):\nOpenEncodeSessionEx failed: out of memory")
    monkeypatch.setattr(render, "finalize", finalize)
    monkeypatch.setattr(render, "export_encoder", lambda choice=None: "nvenc")
    assert render.export(tmp_path, "v.mp4", "c.ass", tmp_path / "o.mp4", None, lines.append) == "x264"
    assert calls == ["nvenc", "x264"] and "NVENC failed" in lines[0]


def test_the_gpu_counts_as_full_with_under_a_gigabyte_free(monkeypatch):
    from crcontent import media_engine
    free = {}
    monkeypatch.setattr(media_engine, "metrics", lambda: {"memory_used_bytes": 12 * 2**30 - free["v"], "memory_total_bytes": 12 * 2**30})
    for v, roomy in ((3 * 2**30, True), (2**29, False)):
        free["v"] = v
        monkeypatch.setattr(media_engine, "_room", (0.0, True))
        assert media_engine.gpu_roomy() is roomy
    monkeypatch.setattr(media_engine, "metrics", lambda: {"memory_used_bytes": None, "memory_total_bytes": None})
    monkeypatch.setattr(media_engine, "_room", (0.0, False))
    assert media_engine.gpu_roomy() is True  # nvidia-smi can't say: try, and fall back if it fails


def test_photos_are_decoded_once_and_still_fill_the_scene(tmp_path):
    import subprocess

    photo, clip = tmp_path / "a.jpg", tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x480", "-frames:v", "1", str(photo)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:r=30:d=1", str(clip)], check=True)
    assert "-loop" not in render._media_input(photo, 2.0, 0.0, (320, 180))
    for k, kw in enumerate([{}, {"layout": "fit"}, {"layout": "split", "footage2": photo},
                            {"layout": "split", "footage2": clip}, {"broll": [(photo, 0.5, 2.0), (clip, 1.0, 0.5)]}]):
        out = tmp_path / f"{k}.mp4"
        render.render_scene(photo, None, 2.0, out, size=(320, 180), **kw)
        frames = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                                 "stream=nb_read_frames", "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout
        assert int(frames.strip().strip(",")) == 60, kw


def test_a_stalled_gpu_run_is_tried_again_on_the_cpu(monkeypatch):
    import subprocess

    calls = []

    def fake(cmd, **kw):
        calls.append(cmd)
        if "h264_nvenc" in cmd:
            raise subprocess.TimeoutExpired(cmd, kw["timeout"])
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(render.subprocess, "run", fake)
    render.run(["ffmpeg", "-i", "a.mp4", *render.NVENC_INTERMEDIATE, "out.mp4"], timeout=1)
    assert len(calls) == 2 and "libx264" in calls[1]


def test_an_encode_that_goes_silent_is_killed(monkeypatch):
    import sys

    import pytest

    real = render.subprocess.Popen
    monkeypatch.setattr(render, "PROGRESS_TIMEOUT", 0.5)
    monkeypatch.setattr(render.subprocess, "Popen",
                        lambda cmd, **kw: real([sys.executable, "-c", "import time; time.sleep(30)"], **kw))
    with pytest.raises(RuntimeError, match="stalled"):
        render.run_progress(["ffmpeg", "out.mp4"], 5, lambda f: None)


def test_a_join_has_a_time_limit(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(video, "run", lambda cmd, cwd=None, timeout=None: seen.update(timeout=timeout))
    video._dissolve(["a.mp4", "b.mp4"], [0.0, 80.0], 0.4, tmp_path, "out.mp4")
    assert seen["timeout"] and seen["timeout"] >= 120
