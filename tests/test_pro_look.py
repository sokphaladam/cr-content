"""Clips open on their action, cutaways too; a clean edit matches colour, cuts silently and doesn't flash."""
import dataclasses
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from crcontent import pacing, quality_preview as qp, render, shot_footage, shot_match
from crcontent.director_plan import Footage
from crcontent.script import BRoll, Scene, VideoScript
from crcontent.shorts import hook


def ff(*args):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)], check=True)


def moving_from(path, second, length=8):
    """A textured still picture over which a block starts moving at `second`."""
    x = f"if(lt(t,{second}),100,100+mod((t-{second})*500,700))"
    ff("-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=0.04", "-frames:v", "1", path.with_suffix(".png"))
    ff("-loop", "1", "-t", length, "-r", "30", "-i", path.with_suffix(".png"), "-f", "lavfi", "-i", f"color=red:s=400x400:r=30:d={length}",
       "-filter_complex", f"[0:v]eq=saturation=0.2:contrast=0.7[a];[a][1:v]overlay=x='{x}':y=800", "-pix_fmt", "yuv420p", path)
    return path


@pytest.fixture(scope="module")
def clips(tmp_path_factory):
    d = tmp_path_factory.mktemp("pro")
    return {"late": moving_from(d / "late.mp4", 5), "early": moving_from(d / "early.mp4", 0), "still": moving_from(d / "still.mp4", 99)}


def test_a_clip_starts_just_before_its_action(clips, monkeypatch):
    assert 4.0 <= hook.best_start(clips["late"], 2.0) <= 5.1
    assert hook.best_start(clips["early"], 2.0) == 0
    assert hook.best_start(clips["still"], 2.0) == 0
    monkeypatch.setattr(hook, "windows", lambda *a, **k: pytest.fail("scanned again"))
    assert 4.0 <= hook.best_start(clips["late"], 2.0) <= 5.1  # kept beside the clip


def test_a_blurred_or_dark_stretch_is_not_the_action(clips, monkeypatch, tmp_path):
    import shutil

    clip = Path(shutil.copy(clips["late"], tmp_path / "x.mp4"))
    good = hook.windows(clip, 1.0, 8.0)
    for worse in ({"sharp": 0.0}, {"bright": 0.02}):
        clip.with_suffix(".action.json").unlink(missing_ok=True)
        monkeypatch.setattr(hook, "windows", lambda *a, _w=worse, **k: [dataclasses.replace(s, **_w) for s in good])
        assert hook.best_start(clip, 2.0) == 0


def test_a_missing_or_broken_clip_starts_at_zero(tmp_path):
    (tmp_path / "bad.mp4").write_bytes(b"not a video")
    assert hook.best_start(tmp_path / "bad.mp4", 2) == hook.best_start(tmp_path / "none.mp4", 2) == 0


def test_only_unchecked_clips_are_moved(clips):
    def shot(**kw):
        s = SimpleNamespace(duration_seconds=2.0, footage=Footage(**{"source": "reference", "kind": "video", "file": str(clips["late"]), **kw}))
        shot_footage.open_on_action(s)
        return s.footage.action_start

    assert shot() >= 4.0
    assert shot(action_start=1.0) == 1.0   # a check already found the moment
    assert shot(source="own") is None      # your own file is yours to cut
    assert shot(kind="photo") is None


def frame(video, at):
    return subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(video), "-frames:v", "1", "-vf", "scale=1:1:flags=area",
                           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout


def test_a_cutaway_plays_from_its_start(tmp_path):
    clip, base, out = tmp_path / "c.mp4", tmp_path / "b.mp4", tmp_path / "o.mp4"
    ff("-f", "lavfi", "-i", "color=red:s=270x480:d=5:r=30", "-f", "lavfi", "-i", "color=blue:s=270x480:d=3:r=30",
       "-filter_complex", "[0][1]concat", "-pix_fmt", "yuv420p", clip)
    ff("-f", "lavfi", "-i", "color=gray:s=270x480:d=4:r=30", "-pix_fmt", "yuv420p", base)
    for start, red in ((0, True), (5.5, False)):
        render.render_scene(base, None, 3, out, size=(270, 480), broll=[(clip, 1.0, 1.5, 0, 1, start, "")])
        r, _, b = frame(out, 1.8)
        assert (r > b) is red
    assert BRoll(media="x").start == 0  # an old draft


WORDS = [SimpleNamespace(text=t, start=s) for t, s in (("It", 0.2), ("strikes", 2.5), ("fast", 5.0))]


def test_a_clean_edit_has_no_forced_hit_no_flash_and_no_unasked_sound():
    scene = Scene(narration="x", visual_query="q")
    hits, _, heard, look = pacing.scene_edit(WORDS, scene, 7, "", True, False, False)
    assert hits[0] <= pacing.HOOK_BY and heard == hits and look == ""  # the punchy edit is as it was
    hits, cuts, heard, look = pacing.scene_edit(WORDS, scene, 7, "clean", True, False, False)
    assert hits == [2.5, 5.0] and heard == [] and pacing.hit_style(look)["flash"] == pacing.hit_style(look)["shake"] == 0
    marked = Scene(narration="x", visual_query="q", impacts=["strikes"], hit_style="flash")
    assert pacing.scene_edit(WORDS, marked, 7, "clean", True, False, False)[2:] == ([2.5], "flash")  # what you ask for is kept


def test_shots_are_pulled_together_but_not_flattened(tmp_path):
    shots = []
    for name, vf in (("ok", "null"), ("warm", "colorchannelmixer=rr=1.3:bb=0.7"), ("dim", "eq=gamma=0.6"), ("ok2", "null")):
        p = tmp_path / f"{name}.mp4"
        ff("-f", "lavfi", "-i", "testsrc2=s=320x240:d=2:r=10", "-vf", f"eq=saturation=0.35:contrast=0.6,format=gbrp,{vf},format=yuv420p", p)
        shots.append((p, 0.0, False))
    before = [shot_match.measure(p) for p, *_ in shots]
    vfs = shot_match.match(shots)
    after = []
    for (p, *_), vf in zip(shots, vfs):
        out = p.with_name(f"{p.stem}-m.mp4")
        ff("-i", p, "-vf", vf or "null", out)
        after.append(shot_match.measure(out))
    gap = lambda s, k: max(getattr(x, k) for x in s) - min(getattr(x, k) for x in s)  # noqa: E731
    assert gap(after, "mean") < gap(before, "mean") and gap(after, "red") < gap(before, "red")
    assert after[2].mean < after[0].mean  # the dim shot is still the dimmer one
    assert shot_match.match(shots[:1]) == [""] and shot_match.match([(None, 0, False), shots[0]]) == ["", ""]


def test_a_night_shot_stays_dark():
    S = shot_match.Stats
    vf = shot_match.filters([S(0.05, 0.1, 1, 1), S(0.5, 0.5, 1, 1), S(0.5, 0.5, 1, 1)])[0]
    assert float(vf.split("gamma=")[1].split(":")[0]) <= shot_match.DARK_GAMMA


def short(first, lengths, full=True, channel=""):
    s = VideoScript(title="T", caption="", hashtags=[], channel=channel,
                    scenes=[Scene(narration="The block waits here.", visual_query="block", **first), Scene(narration="Then it goes away.", visual_query="q")])
    return s, qp.inspect_short(s, "en", "none", lengths, full)


def found(rep, detector):
    return next(c for c in rep["checks"] if c["detector"] == detector)


def test_over_thirty_seconds_is_a_warning():
    assert found(short({}, [14, 15])[1], "timing.total")["status"] == "pass"
    late = found(short({}, [15, 20])[1], "timing.total")
    assert late["status"] == "warning" and "5.0 s over" in late["description"] and "13 words" in late["recommendation"]
    assert found(short({}, [100, 100])[1], "timing.total")["status"] == "fail"


def test_a_motionless_opening_is_found_and_fixed(clips, monkeypatch):
    monkeypatch.setattr(qp, "ROOT", clips["late"].parent)
    s, rep = short({"media": "late.mp4"}, [2, 3])
    c = found(rep, "motion.opening")
    assert c["status"] == "warning" and c["severity"] == "medium" and c["fix"]["scene"]["media_start"] >= 4
    s.scenes[0].media_start = c["fix"]["scene"]["media_start"]
    assert found(qp.inspect_short(s, "en", "none", [2, 3], True), "motion.opening")["status"] == "pass"
    assert found(short({"media": "still.mp4"}, [2, 3])[1], "motion.opening")["status"] == "warning"
    assert found(short({"media": "late.png"}, [2, 3], channel="hidden_history_files")[1], "motion.opening")["severity"] == "low"
    assert found(short({"media": "late.mp4"}, [2, 3], full=False)[1], "motion.opening")["status"] == "not_checked"


def test_a_long_videos_parts_keep_their_starts_through_the_editor(tmp_path):
    from crcontent.longform import editor, video

    a, b = tmp_path / "a.mp4", tmp_path / "b.mp4"
    a.write_bytes(b"a"), b.write_bytes(b"b")
    chosen = {"source": "x", "file": str(a), "parts": [str(a), str(b)], "weights": [1, 1], "starts": [2.0, 5.0]}
    assert editor._start(chosen) == 2.0 and editor._broll(chosen, 8)[0]["start"] == 5.0
    assert video.clip_key(chosen, 8, (1920, 1080), "") != video.clip_key({**chosen, "starts": [2.0, 6.0]}, 8, (1920, 1080), "")
