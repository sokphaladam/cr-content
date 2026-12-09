import cv2
import numpy as np

from crcontent import eye_track as et


def _clip(path, seconds=3.0, fps=30):
    """A 640x360 clip: a textured square crossing from left (x 0.2) to right (x 0.8)."""
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (640, 360))
    rng = np.random.default_rng(1)
    square = rng.integers(0, 255, (60, 60, 3), dtype=np.uint8)
    n = int(seconds * fps)
    for k in range(n):
        frame = np.full((360, 640, 3), 40, np.uint8)
        cx = int(640 * (0.2 + 0.6 * k / (n - 1)))
        frame[150:210, cx - 30:cx + 30] = square
        out.write(frame)
    out.release()


def test_the_track_follows_a_moving_subject(tmp_path):
    clip = tmp_path / "move.mp4"
    _clip(clip)
    path = et.track(clip, 0.0, 2.9, anchor=(0.2, 0.5))
    assert path[0][1] == 0.2
    assert path[-1][1] > 0.7 and abs(path[-1][2] - 0.5) < 0.1
    assert all(b[1] >= a[1] for a, b in zip(path, path[1:]))


def test_a_cut_opens_where_the_eye_was_then_settles_on_the_subject():
    points = [(0.0, 0.5, 0.5), (0.5, 0.5, 0.5), (1.0, 0.5, 0.5)]
    # 16:9 source into 9:16: plenty of room across
    crops, end = et.framing(points, (1920, 1080), (1080, 1920), enter=(0.3, 0.5))
    s = 1920 / 1080
    on_screen = (1920 * s * 0.5 - (crops[0][1] * 1920 * s - 540)) / 1080
    assert abs(on_screen - 0.3) < 0.01          # first frame: the subject where the last shot left the eye
    assert end == (0.5, 0.5)                    # settled: centred
    crops, _ = et.framing([(0.0, 0.02, 0.5)], (1920, 1080), (1080, 1920))
    assert crops[0][1] == 1080 / (1920 * s) / 2  # kept inside the picture


def test_the_crop_expression_runs_through_the_points():
    assert et.expr([(0.0, 0.2, 0.0), (1.0, 0.6, 0.0)], 1) == "if(lt(t,1.000),0.2000+0.4000*(t-0.000)/1.000,0.6000)"
    assert et.expr([(0.0, 0.2, 0.7)], 2) == "0.7000"
