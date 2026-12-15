"""Per-scene cut styles (Scene.transition): the plan sets them, the render draws them without changing the length."""
import shutil
import subprocess

import pytest

from crcontent import director_plan, pipeline, plan_render
from crcontent.director_plan import Footage
from crcontent.script import Scene


def test_plan_whip_and_dip_become_cut_styles(monkeypatch, tmp_path):
    monkeypatch.setattr(plan_render, "ROOT", tmp_path)
    narr = ["One.", "Two.", "Three."]
    p = director_plan.from_scenes("T", "short", "en", "cinematic_wildlife", [{"narration": n} for n in narr])
    for k, s in enumerate(p.shots):
        f = tmp_path / f"{k}.mp4"
        f.write_bytes(b"x")
        p.shots[k] = s.model_copy(update={"footage": Footage(source="pexels", kind="video", file=str(f))})
    p.scenes[0].transition_out, p.scenes[1].transition_out = "whip", "dip_to_black"
    out, _ = plan_render.short_scenes(p, [{"narration": n, "media": ""} for n in narr])
    assert "transition" not in out[0] and out[1]["transition"] == "blur" and out[2]["transition"] == "dip"
    # the creator's own choice is kept
    out, _ = plan_render.short_scenes(p, [{"narration": n, "media": "", "transition": "flash"} for n in narr])
    assert out[1]["transition"] == "flash"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_styled_cuts_keep_length_and_audio(tmp_path):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=108x192:rate=30:duration=2",
                    "-f", "lavfi", "-i", "sine=duration=2", "-c:v", "libx264", "-c:a", "aac", "-shortest",
                    str(tmp_path / "joined.mp4")], check=True)
    before = (tmp_path / "joined.mp4").read_bytes()
    scenes = [Scene(narration="a", visual_query="x"), Scene(narration="b", visual_query="x", transition="dip")]
    pipeline._transitions(tmp_path, scenes, [1.0, 1.0], log=lambda *_: None)
    after = tmp_path / "joined.mp4"
    assert after.read_bytes() != before
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration", "-of", "csv=p=0",
                            str(after)], capture_output=True, text=True, check=True).stdout
    assert "audio" in probe
    # the dip: the frame right on the cut is near black
    luma = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1.0", "-i", str(after), "-frames:v", "1", "-vf",
                           "signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-", "-f", "null", "-"],
                          capture_output=True, text=True).stdout
    assert float(luma.split("YAVG=")[1].split()[0]) < 40
    # hard cuts only: the file isn't touched
    plain = [Scene(narration="a", visual_query="x"), Scene(narration="b", visual_query="x", transition="cut")]
    stamp = after.stat().st_mtime_ns
    pipeline._transitions(tmp_path, plain, [1.0, 1.0])
    assert after.stat().st_mtime_ns == stamp


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_zoom_and_shake_cuts_keep_frames(tmp_path):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=108x192:rate=30:duration=3",
                    "-f", "lavfi", "-i", "sine=duration=3", "-c:v", "libx264", "-c:a", "aac", "-shortest",
                    str(tmp_path / "joined.mp4")], check=True)
    scenes = [Scene(narration=n, visual_query="x", transition=t)
              for n, t in (("a", ""), ("b", "zoom"), ("c", "shake"), ("d", "grid"), ("e", "zoom"))]  # two zooms: their labels differ
    pipeline._transitions(tmp_path, scenes, [0.6] * 5, log=lambda *_: None)
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                            "stream=width,height,nb_frames", "-of", "csv=p=0", str(tmp_path / "joined.mp4")],
                           capture_output=True, text=True, check=True).stdout.strip()
    assert probe == "108,192,90"
