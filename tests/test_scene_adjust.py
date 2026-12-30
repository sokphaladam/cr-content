"""A scene's own filter, colour sliders and clip fixes (Scene.look / adjust / stabilize / smooth)."""
import shutil
import subprocess

import pytest

from crcontent import render, styles
from crcontent.longform import editor, video
from crcontent.script import Scene

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


def test_sliders_are_clamped_and_zero_ones_left_out():
    assert styles.clean_adjust({"contrast": 900, "fade": -5, "warmth": 0, "nope": 3}) == {"contrast": 100}
    assert styles.adjust_filter({}) == styles.adjust_filter(None) == styles.adjust_filter({"warmth": 0}) == ""


def test_an_older_draft_still_loads():
    s = Scene(narration="a", visual_query="x")
    assert (s.look, s.adjust, s.stabilize, s.smooth) == ("", {}, False, False)


def test_a_long_video_keeps_the_scene_settings(tmp_path, monkeypatch):
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"x")
    chosen = {"source": "pexels", "file": str(clip), "start": 0}
    key = video.clip_key(chosen, 4, (1920, 1080), "")
    edited = editor._footage(chosen, {"look": "noir", "adjust": {"warmth": 20, "fade": 0}, "stabilize": True, "smooth": False}, 4)
    assert {k: edited.get(k) for k in editor.ENHANCE} == {"look": "noir", "adjust": {"warmth": 20}, "stabilize": True, "smooth": None, "background": None}
    assert video.clip_key(edited, 4, (1920, 1080), "") != key
    seen = {}
    monkeypatch.setattr(video, "render_scene", lambda *a, **k: seen.update(k))
    monkeypatch.setattr(video, "aspect", lambda p: 1.78)
    video.scene_clip(edited, 4, tmp_path / "o.mp4", (1920, 1080), look="film")
    assert seen["look"] == "noir" and seen["adjust"] == {"warmth": 20} and seen["stabilize"] is True
    # taken off again: the clip kept from before is used
    assert video.clip_key(editor._footage(edited, {}, 4), 4, (1920, 1080), "") == key


def _stat(path, name):
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf",
                          f"signalstats,metadata=print:key=lavfi.signalstats.{name}:file=-", "-f", "null", "-"],
                         capture_output=True, text=True, check=True).stdout
    return [float(line.split("=")[1]) for line in out.splitlines() if name in line]


@needs_ffmpeg
def test_every_slider_and_fix_renders(tmp_path):
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30:duration=1.5",
                    "-pix_fmt", "yuv420p", str(src)], check=True)

    def draw(name, **kw):
        out = tmp_path / f"{name}.mp4"
        render.render_scene(src, None, 1.0, out, size=(180, 320), track=False, **kw)
        return out

    plain = draw("plain")
    assert _stat(draw("dark", adjust={"brightness": -60}), "YAVG")[0] < _stat(plain, "YAVG")[0] - 15
    assert _stat(draw("grey", adjust={"saturation": -100}), "SATAVG")[0] < 3
    assert _stat(draw("warm", adjust={"warmth": 80}), "VAVG")[0] > _stat(plain, "VAVG")[0]
    # everything at once, in each layout; the length holds
    every = {k: 40 for k in styles.ADJUST}
    for layout in ("fill", "fit", "split"):
        out = draw(layout, layout=layout, footage2=src, look="teal", adjust=every, stabilize=True, smooth=True, speed=0.5)
        assert len(_stat(out, "YAVG")) == 30


@needs_ffmpeg
def test_smooth_draws_the_frames_between(tmp_path):
    src = tmp_path / "src.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=180x320:rate=30:duration=1.5",
                    "-pix_fmt", "yuv420p", str(src)], check=True)

    def repeats(smooth):
        out = tmp_path / f"{smooth}.mp4"
        render.render_scene(src, None, 1.0, out, size=(180, 320), track=False, speed=0.5, smooth=smooth)
        return sum(d < 0.05 for d in _stat(out, "YDIF")[1:])

    assert repeats(False) > 8 > repeats(True)
