import subprocess

from crcontent import media_engine as me

ENCODERS = """Encoders:
 V..... = Video
 ------
 V....D libx264              libx264 H.264 / AVC / MPEG-4 AVC / MPEG-4 part 10 (codec h264)
 V....D h264_nvenc           NVIDIA NVENC H.264 encoder (codec h264)
 A....D aac                  AAC (Advanced Audio Coding)
"""
FILTERS = """Filters:
  T.. = Timeline support
  ... ass               V->V       Render ASS subtitles onto input video using the libass library.
  TSC scale_cuda        V->V       GPU accelerated video resizer
"""


def test_listings_are_parsed():
    assert me.parse_list(ENCODERS) == {"libx264", "h264_nvenc", "aac"}
    assert {"ass", "scale_cuda"} <= me.parse_list(FILTERS)
    assert me.parse_hwaccels("Hardware acceleration methods:\ncuda\nd3d11va\n\n") == {"cuda", "d3d11va"}


def _fake(results):
    """A stand-in for media_engine._run: the first key found in the command picks the result."""
    def run(cmd, timeout=me.TIMEOUT):
        line = " ".join(map(str, cmd))
        for key, (code, out, err) in results.items():
            if key in line:
                return None if code is None else subprocess.CompletedProcess(cmd, code, out, err)
        return subprocess.CompletedProcess(cmd, 0, "", "")
    return run


def test_no_ffmpeg_means_nothing_is_claimed(monkeypatch):
    monkeypatch.setattr(me.shutil, "which", lambda name: None)
    f = me.ffmpeg()
    assert f["path"] is None and f["nvenc_h264"] == "unsupported" and f["libass"] == "unavailable"
    assert me.gpu()["state"] == "unknown"
    assert set(me.metrics().values()) == {None}


def test_a_listed_encoder_the_driver_refuses_is_unavailable(monkeypatch):
    monkeypatch.setattr(me.shutil, "which", lambda name: name)
    monkeypatch.setattr(me, "_run", _fake({
        "-encoders": (0, ENCODERS, ""), "-filters": (0, FILTERS, ""), "-decoders": (0, "", ""),
        "-hwaccels": (0, "Hardware acceleration methods:\n", ""),
        "h264_nvenc": (1, "", "Cannot load nvcuda.dll\n"),
    }))
    f = me.ffmpeg()
    assert f["nvenc_h264"] == "unavailable" and "nvcuda" in f["errors"]["nvenc_h264"]
    assert f["nvenc_hevc"] == "unsupported" and f["nvdec"] == "unsupported" and f["cuda_hwaccel"] == "unsupported"
    assert f["libass"] == "available" and f["path_kind"] == "system"


def test_a_hung_test_is_an_error_not_a_pass(monkeypatch):
    monkeypatch.setattr(me.shutil, "which", lambda name: name)
    monkeypatch.setattr(me, "_run", _fake({"-encoders": (0, ENCODERS, ""), "h264_nvenc": (None, "", "")}))
    assert me.ffmpeg()["nvenc_h264"] == "error"


def test_nvidia_smi_is_read_and_its_failures_reported(monkeypatch):
    monkeypatch.setattr(me.shutil, "which", lambda name: name)
    monkeypatch.setattr(me, "_run", _fake({"--query-gpu=name": (0, "NVIDIA GeForce RTX 3060, 12288, 621.24\n", "")}))
    g = me.gpu()
    assert g == {"vendor": "NVIDIA", "name": "NVIDIA GeForce RTX 3060", "dedicated_memory_bytes": 12288 * 1024 ** 2,
                 "driver_version": "621.24", "state": "available"}
    monkeypatch.setattr(me, "_run", _fake({"--query-gpu=name": (9, "", "NVIDIA-SMI has failed\n")}))
    assert me.gpu()["state"] == "error"
    monkeypatch.setattr(me, "_run", _fake({"--query-gpu=utilization": (0, "40, 2048, 12288, [N/A], 5\n", "")}))
    m = me.metrics()
    assert m["gpu_utilization"] == 40 and m["encoder_utilization"] is None and m["memory_used_bytes"] == 2048 * 1024 ** 2


def test_status_is_kept_until_refreshed(monkeypatch):
    calls = []
    monkeypatch.setattr(me, "check", lambda: calls.append(1) or {"n": len(calls)})
    monkeypatch.setattr(me, "_status", None)
    assert me.status() == me.status() == {"n": 1}
    assert me.status(refresh=True) == {"n": 2}


def test_the_installers_own_ffmpeg_counts_as_bundled(monkeypatch):
    import sys
    monkeypatch.setattr(sys, "executable", r"C:\Program Files\Shorts Studio\engine\shorts-engine.exe")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert me._bundled("\\\\?\\C:\\Program Files\\Shorts Studio\\ffmpeg\\ffmpeg.EXE")  # the path as Windows hands it over
    assert not me._bundled(r"C:\ffmpeg\bin\ffmpeg.exe")
    assert me._bundled(r"D:\cr-content\src-tauri\ffmpeg-dist\ffmpeg.exe")
    monkeypatch.setattr(sys, "frozen", False)
    assert not me._bundled(r"C:\Program Files\Shorts Studio\ffmpeg\ffmpeg.exe")  # a dev run uses PATH's FFmpeg
