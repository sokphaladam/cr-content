"""Background removal (Scene.background). The network is faked: a bright square is the subject."""
import shutil
import subprocess

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
from crcontent import cutout, render  # noqa: E402
from crcontent.longform import editor, video  # noqa: E402

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


@pytest.fixture(autouse=True)
def fake(tmp_path, monkeypatch):
    monkeypatch.setattr(cutout, "ROOT", tmp_path)
    monkeypatch.setattr(cutout, "DIR", tmp_path / "cutout")
    calls = []

    def mask(bgr, log=print):
        calls.append(bgr.shape)
        return (cv2.resize(bgr, (320, 320), interpolation=cv2.INTER_AREA).min(axis=2) > 200).astype(np.float32)

    monkeypatch.setattr(cutout, "_mask", mask)
    return calls


def _clip(path, x=200, seconds=2, rate=30):
    """A white square on dark red, 320 x 180."""
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=0x500000:s=320x180:r={rate}:d={seconds}",
                    "-vf", f"drawbox=x={x}:y=60:w=60:h=60:color=white:t=fill", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def _read(path):
    cap, out = cv2.VideoCapture(str(path)), []
    while (got := cap.read())[0]:
        out.append(got[1])
    return out


def test_a_clip_keeps_its_subject_on_a_colour(tmp_path, fake):
    src = _clip(tmp_path / "a.mp4")
    out = cutout.make(src, 0.5, 1.0, 0.5, "#0000ff", (180, 320))
    frames = _read(out)
    assert 0.5 <= len(frames) / 30 < 1.0  # half a second of the clip, played at half speed
    b, g, r = frames[-1][10, 10].astype(int)
    assert b > 200 and g < 40 and r < 40
    assert frames[-1][90, 230].min() > 200
    # asked again: the kept one; another colour: a new one
    n = len(fake)
    assert cutout.make(src, 0.5, 1.0, 0.5, "#0000ff", (180, 320)) == out and len(fake) == n
    assert cutout.make(src, 0.5, 1.0, 0.5, "#00ff00", (180, 320)) != out
    assert not list((tmp_path / "cutout").glob("*.part*")) and not list((tmp_path / "cutout").glob("*.log"))


def test_a_picture_fills_the_frame_and_the_crop_follows_the_subject(tmp_path, fake):
    cv2.imwrite(str(tmp_path / "bg.png"), np.full((640, 360, 3), (0, 160, 0), np.uint8))
    out = cutout.make(_clip(tmp_path / "a.mp4"), 0, 0.5, 1.0, "bg.png", (180, 320))
    frame = _read(out)[0]
    assert abs(frame.shape[1] / frame.shape[0] - 9 / 16) < 0.02
    white = np.argwhere(frame.min(axis=2) > 200)
    assert abs(white[:, 1].mean() / frame.shape[1] - 0.5) < 0.1  # the square is in the middle
    assert set(fake) == {(180, 320, 3)}  # looked for in the whole frame: a close crop is only fur to the network


def test_photos_and_the_sample(tmp_path):
    cv2.imwrite(str(tmp_path / "p.png"), cv2.rectangle(np.zeros((200, 300, 3), np.uint8), (100, 50), (200, 150), (255,) * 3, -1))
    out = cutout.make(tmp_path / "p.png", 0, 3, 1, "blur", (180, 320))
    assert out.suffix == ".png" and cv2.imread(str(out)).shape == (200, 300, 3)
    jpg, found = cutout.still(tmp_path / "p.png", 0, "#ff0000", (180, 320))
    assert jpg.exists() and found
    cv2.imwrite(str(tmp_path / "empty.png"), np.zeros((200, 300, 3), np.uint8))
    assert cutout.still(tmp_path / "empty.png", 0, "blur", (180, 320))[1] is False


def test_when_it_cannot_be_done_the_original_stays_and_the_log_says_so(tmp_path):
    cv2.imwrite(str(tmp_path / "empty.png"), np.zeros((200, 300, 3), np.uint8))
    said = []
    got = cutout.swap(tmp_path / "empty.png", 1.5, 2, 1, "blur", (180, 320), "fill", True, said.append)
    assert got == (tmp_path / "empty.png", 1.5, True) and "NOT removed" in said[-1]
    assert cutout.swap(tmp_path / "empty.png", 1.5, 2, 1, "blur", (180, 320), "split") == (tmp_path / "empty.png", 1.5, False)
    # a path outside the data folder is never read
    for bad in ("../secret.png", "/etc/hosts", "missing.png"):
        with pytest.raises(RuntimeError, match="missing"):
            cutout.picture(bad)


def test_without_numpy_the_original_stays(tmp_path, monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "numpy", None)  # the installed app before its AI add-on
    said = []
    clip = tmp_path / "a.mp4"
    clip.write_bytes(b"x")
    assert cutout.swap(clip, 0, 1, 1, "blur", (180, 320), log=said.append)[0] == clip and "add-on" in said[-1]


def test_a_clip_that_ends_between_masks_loops(tmp_path):
    out = cutout.make(_clip(tmp_path / "a.mp4", seconds=0.5), 0, 1.0, 1.0, "blur", (180, 320))
    assert len(_read(out)) == 36


def test_the_long_video_uses_it_and_retries_a_failed_one(tmp_path, monkeypatch):
    src = _clip(tmp_path / "a.mp4")
    base = {"source": "own", "file": str(src), "start": 0.2}
    chosen = editor._footage(base, {"background": "#0000ff", "media_start": 0.2, "stabilize": True}, 1)
    assert chosen["background"] == "#0000ff"
    assert video.clip_key(chosen, 1, (320, 180), "") != video.clip_key(base, 1, (320, 180), "")
    seen = {}
    monkeypatch.setattr(video, "render_scene", lambda f, *a, **k: seen.update(k, file=f))
    assert video.scene_clip(chosen, 1, tmp_path / "o.mp4", (320, 180)) is True
    assert seen["file"].parent == tmp_path / "cutout" and seen["start"] == 0 and seen["stabilize"] is False
    monkeypatch.setattr(cutout, "make", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no network")))
    assert video.scene_clip(chosen, 1, tmp_path / "o.mp4", (320, 180), log=lambda *_: None) is False
    assert seen["file"] == src and seen["start"] == 0.2 and seen["stabilize"] is True


def test_the_render_takes_the_cut_out(tmp_path):
    out = cutout.make(_clip(tmp_path / "a.mp4"), 0, 1.0, 1.0, "#0000ff", (180, 320))
    render.render_scene(out, None, 1.0, tmp_path / "o.mp4", size=(180, 320), track=False)
    frames = _read(tmp_path / "o.mp4")
    assert len(frames) == 30 and frames[15][5, 5][0] > 200
