"""tutorial.py: finds where a screen recording changes and marks it."""
import cv2
import numpy as np

from crcontent import graphic_templates as gt, tutorial
from crcontent.script import Scene, VideoScript


def _recording(path, seconds=6, fps=10):
    """A 1280x720 'screen': a small button lights up at 1 s, a wide toolbar row changes at 4 s."""
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (1280, 720))
    for n in range(seconds * fps):
        t = n / fps
        img = np.full((720, 1280, 3), 235, np.uint8)
        if t >= 1:
            cv2.rectangle(img, (600, 340), (680, 380), (40, 90, 220), -1)   # small button, centre (640, 360)
        if t >= 4:
            cv2.rectangle(img, (200, 100), (1080, 150), (30, 30, 30), -1)   # wide row
        out.write(img)
    out.release()


def test_find_steps_and_marks(tmp_path, monkeypatch):
    video = tmp_path / "rec.mp4"
    _recording(video)
    steps, size = tutorial.find_steps(video)
    assert size == (1280, 720)
    marks = tutorial.pick_marks(steps)
    assert [round(m["t"]) for m in marks] == [1, 4]
    assert abs(marks[0]["x"] - 0.5) < 0.03 and abs(marks[0]["y"] - 0.5) < 0.04

    monkeypatch.setattr(tutorial, "ROOT", tmp_path)
    script = VideoScript(title="t", caption="", hashtags=[], scenes=[Scene(narration="Click the button.", visual_query="x", media="rec.mp4", layout="fit")])
    plan = tutorial.propose(script, [6.0], "tutorial_marker")
    clips = [d["clip"] for d in plan["decisions"]]
    assert [c["template"] for c in clips] == ["TutZoom", "TutMark"]   # tiny button zoomed, wide row boxed
    assert clips[1]["props"]["shape"] == "box" and clips[1]["props"]["look"] == "marker"
    assert clips[0]["props"]["label"] == "Step 1" and 0.6 < clips[0]["start"] < 1
    assert all(not gt.validate(c["template"], c["props"])[1] for c in clips)


def test_to_frame_fill_crops_the_sides():
    # a 16:9 clip filling a 9:16 frame keeps only its middle: a detail at the far left is cut off
    assert tutorial.to_frame(0.05, 0.5, 0.05, 0.05, (1920, 1080), (1080, 1920), "fill") is None
    x, y, *_ = tutorial.to_frame(0.5, 0.5, 0.1, 0.1, (1920, 1080), (1080, 1920), "fit")
    assert (x, y) == (0.5, 0.5)


def test_landscape_uploads_make_a_16_9_short(tmp_path, monkeypatch):
    from crcontent import pipeline

    (tmp_path / "uploads").mkdir()
    _recording(tmp_path / "uploads" / "rec.mp4", seconds=1)
    cv2.imwrite(str(tmp_path / "uploads" / "tall.jpg"), np.zeros((1920, 1080, 3), np.uint8))
    monkeypatch.setattr(pipeline, "ROOT", tmp_path)
    scene = lambda m: Scene(narration="x", visual_query="x", media=m)  # noqa: E731
    make = lambda *m: VideoScript(title="t", caption="", hashtags=[], scenes=[scene(x) for x in m])  # noqa: E731
    assert pipeline.script_aspect(make("uploads/rec.mp4", "cache/pexels/a.mp4")) == "16:9"
    assert pipeline.script_aspect(make("uploads/rec.mp4", "uploads/tall.jpg")) == "9:16"  # a tie stays a Short
    assert pipeline.script_aspect(make("cache/pexels/a.mp4")) == "9:16"
    # one landscape upload among stock scenes stays a Short (it's fitted into the tall frame)
    assert pipeline.script_aspect(make("cache/a.jpg", "cache/b.jpg", "cache/c.mp4", "cache/d.mp4", "uploads/rec.mp4")) == "9:16"
    assert pipeline.script_aspect(make("uploads/rec.mp4", "uploads/rec.mp4", "cache/c.mp4")) == "16:9"  # 2 of 3
    history = make("uploads/rec.mp4", "uploads/rec.mp4").model_copy(update={"channel": "hidden_history_files"})
    assert pipeline.script_aspect(history) == "9:16"  # a channel's Short stays vertical


def test_captions_lay_out_on_a_wide_frame():
    from crcontent import captions
    from crcontent.config import LANGS

    with captions.frame((1920, 1080)):
        wide = captions.build_ass([(0, 2, [], "Click Save")], LANGS["en"])
    assert "PlayResX: 1920" in wide and "PlayResY: 1080" in wide
    assert "PlayResY: 1920" in captions.build_ass([(0, 2, [], "Click Save")], LANGS["en"])  # back to 9:16 after
