"""The talking host: when and where it shows, that it reaches the picture, and that old scripts have none."""
import hashlib
import io
import subprocess
import sys
import zipfile
from typing import get_args

import pytest

from crcontent import host
from crcontent.script import Host, VideoScript
from crcontent.tts import Word

BARE = {"title": "t", "scenes": [], "caption": "", "hashtags": []}


def test_old_scripts_have_no_host():
    assert VideoScript.model_validate(BARE).host is None
    kept = VideoScript.model_validate({**BARE, "host": {"place": {"x": 0.7}}})
    assert VideoScript.model_validate_json(kept.model_dump_json()).host.place.x == 0.7


def test_no_dark_fade_over_the_host():
    from crcontent import captions
    from crcontent.config import LANGS
    from crcontent.styles import CaptionStyle

    style = CaptionStyle(headline_style="kicker")
    with_fade, without = (captions.build_ass([(0, 2, [], "")], LANGS["en"], style, bottom_fade=b).count("Dialogue")
                          for b in (True, False))
    assert with_fade > 0 and without == 0


def spans(cards=((40, 47),), **kw):
    return [(s["start"], s["end"], s["x"], s["drop"]) for s in host.windows(Host(**kw), 5, 47, list(cards))]


def test_windows():
    corner, sign = Host().place.x, Host().end_place.x
    assert spans() == [(0, 40, corner, False), (40, 47, sign, True)]
    assert spans(end="stay") == [(0, 47, corner, False)]
    assert spans(end="hide") == [(0, 40, corner, False)]
    assert spans(show="ends") == [(0, 5, corner, False), (40, 47, sign, True)]
    assert spans(show="ends", end="stay") == [(0, 5, corner, False), (40, 47, corner, False)]
    assert spans(cards=()) == [(0, 47, corner, False)]
    assert spans(cards=((10, 14),)) == [(0, 47, corner, False)]  # a card in the middle isn't the end card


def test_rhubarb_is_downloaded_once_and_checked(tmp_path, monkeypatch):
    import requests

    from crcontent import config

    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name in ("rhubarb.exe", "res/sphinx/model", "LICENSE.md", "extras/big.bin"):
            z.writestr(f"Rhubarb-1/{name}", name)
    data = data.getvalue()

    class Reply(io.BytesIO):
        headers = {"content-length": str(len(data))}

        def raise_for_status(self):
            pass

        def iter_content(self, size):
            return iter([self.read()])

    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "CODE_DIR", tmp_path)
    monkeypatch.setattr(host.sys, "platform", "win32")
    monkeypatch.setattr(requests, "get", lambda *a, **k: Reply(data))
    with pytest.raises(RuntimeError, match="damaged"):
        host.install_rhubarb(lambda m: None)
    assert host.rhubarb() is None
    monkeypatch.setitem(host.RHUBARB_SHA256, "Windows", hashlib.sha256(data).hexdigest())
    program = host.install_rhubarb(lambda m: None)
    assert program == host.rhubarb() == tmp_path / "tools" / "rhubarb" / "rhubarb.exe"
    assert sorted(p.name for p in program.parent.iterdir()) == ["LICENSE.md", "res", "rhubarb.exe"]


def test_a_render_needs_no_numpy():
    """The installed app has no NumPy until its AI add-on is installed: plain renders must not import it."""
    code = ("import sys; sys.modules.update(numpy=None, cv2=None, scipy=None); "
            "import crcontent.pipeline, crcontent.host, crcontent.shorts.edit")
    subprocess.run([sys.executable, "-c", code], check=True)


def test_the_installed_app_without_its_add_on_says_so(tmp_path, monkeypatch):
    from crcontent import addons

    monkeypatch.setattr(addons, "needed", lambda: True)
    with pytest.raises(RuntimeError, match="AI add-on"):
        host.overlay(tmp_path, "joined.mp4", Host(), 1, [], "t", (1080, 1920))


def test_overlay_draws_the_host_where_it_was_put(tmp_path, monkeypatch):
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=270x480:r=30:d=2", "-f", "lavfi",
                    "-i", "sine=300:d=2", "-pix_fmt", "yuv420p", "-shortest", str(tmp_path / "joined.mp4")], check=True)

    def listen(audio, tmp, program, recognizer="phonetic"):  # no Rhubarb on the test machine
        wav = tmp / "voice.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(audio), "-vn", "-ac", "1", "-c:a", "pcm_s16le", str(wav)], check=True)
        return wav, [{"start": 0, "end": 2, "value": "D"}], 60

    monkeypatch.setattr(host, "rhubarb", lambda: tmp_path)
    monkeypatch.setattr(host, "listen", listen)
    out = host.overlay(tmp_path, "joined.mp4", Host(end="hide"), 1, [(1.0, 2.0)], "t", (270, 480), log=lambda m: None)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / out), "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    video = np.frombuffer(raw, np.uint8).reshape(-1, 480, 270, 3).astype(int)
    changed = np.abs(video - video[-1]).max(-1) > 60
    assert len(video) == 60
    assert changed[15, 380:, :150].mean() > 0.3   # the bird in the corner
    assert not changed[15, :300].any()            # and nowhere else
    assert not changed[45].any()                  # gone on the end card

    # in front of the text: a white caption across the corner shows beside the bird, not over it
    from crcontent.captions import build_ass
    from crcontent.config import LANGS

    box = r"Dialogue: 0,0:00:00.00,0:00:02.00,Clean,,0,0,0,,{\an7\pos(0,0)\bord0\shad0\1c&HFFFFFF&\p1}m 0 1720 l 1080 1720 1080 1800 0 1800"
    (tmp_path / "t.ass").write_text(build_ass([], LANGS["en"], None, [box]), "utf-8")
    out = host.overlay(tmp_path, "joined.mp4", Host(end="hide"), 1, [(1.0, 2.0)], "t", (270, 480), log=lambda m: None, text="t.ass")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / out), "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    row = np.frombuffer(raw, np.uint8).reshape(-1, 480, 270, 3)[15, 440].min(-1)
    assert row[200:].min() > 200 and (row[40:100] < 120).mean() > 0.5


def faces(text, marked=(), scene=1, glue=False):
    """The faces of a scene said at one word a second."""
    words = [Word(w, float(i), i + 0.9, glue) for i, w in enumerate(text.split())]
    silent = [(0.0, [], [])] * scene
    return [(round(c["start"]), c["value"]) for c in host.expressions([*silent, (0.0, words, list(marked))])]


def test_faces_follow_the_script():
    assert faces("How do we know? Marine scientists tagged 35 sharks.") == [(0, "curious")]
    assert faces("The dive reached 1,928 metres.") == [(3, "surprised")]
    assert faces("They found it in 2015 again.") == []            # a year isn't a big number
    assert faces("It eats a hummingbird whole.", ["hummingbird"]) == [(3, "surprised")]
    assert faces("Nearly 300 were killed. They sleep.") == [(0, "serious")]
    assert faces("They sleep at sea.") == []
    assert faces("They sleep at sea. Really.", scene=0) == [(0, "curious")]  # the hook's first sentence only
    assert faces("តើ វា ស៊ី អ្វី។ វា មាន ៣០០ ក្បាល។", glue=True) == [(0, "curious"), (6, "surprised")]
    long = host.expressions([(10.0, [Word("500", 0, 1), *(Word("x", i, i + 1) for i in range(1, 9))], [])])
    assert long == [{"start": 9.9, "end": 12.5, "value": "surprised"}]  # not a whole long sentence


def test_every_face_is_drawn():
    for character in get_args(Host.model_fields["character"].annotation):
        for name in ("neutral", "curious", "surprised", "serious"):
            for look in ("", "_left", "_right", "_up"):
                assert (host.HERE / character / "face" / f"{name}{look}.png").is_file()
        pytest.importorskip("numpy")
        assert host.Character(host.HERE / character).rig
        assert (host.HERE.parents[1] / "frontend" / "public" / f"host-{character}.webp").is_file()
