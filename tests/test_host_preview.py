"""The host's animated preview: the same frames as the render, made again only when something in it changes."""
import subprocess
import time

import pytest

from crcontent import config, host, voiceover
from crcontent.host import preview, runtime
from crcontent.script import Host, VideoScript


def script(**scene):
    return VideoScript(title="t", caption="", hashtags=[], host=Host(),
                       scenes=[{"narration": "Hello there.", "visual_query": "sea", "on_screen_text": "", **scene},
                               {"narration": "", "seconds": 3, "visual_query": "sea", "on_screen_text": ""}])


@pytest.fixture
def library(tmp_path, monkeypatch):
    """A data folder with the first scene's voiceover made, and a host that is ready to draw."""
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(voiceover, "VOICE_CACHE", tmp_path / "voice")
    monkeypatch.setattr(runtime, "check", lambda character: ("ready", ""))
    (tmp_path / "voice").mkdir()
    (tmp_path / "voice" / f"{voiceover.voice_key('Hello there.', 'v', '+0%')}.mp3").write_bytes(b"take 1")
    return tmp_path


def test_it_says_why_it_cant(library, monkeypatch):
    assert preview.problem(script(), "v", "+0%") == ""
    assert "voiceover isn't ready" in preview.problem(script(), "another voice", "+0%")
    assert "voiceover first" in preview.problem(script(narration="", seconds=2), "v", "+0%")
    assert "Add the host" in preview.problem(script().model_copy(update={"host": None}), "v", "+0%")
    monkeypatch.setattr(runtime, "check", lambda character: ("no_libraries", "It needs a download."))
    assert preview.problem(script(), "v", "+0%") == "It needs a download."


def test_what_makes_a_new_preview(library):
    def key(s=None, start=1.0):
        return preview._key(s or script(), "en", "v", "+0%", start, 5)

    first = key()
    assert key() == first == key(script().model_copy(update={"caption": "the post", "hashtags": ["x"]}))
    moved, calm = script(), script()
    moved.host.place.x, calm.host.energy = 0.7, 0.6
    raven = script().model_copy(update={"host": Host(character="raven")})
    assert len({first, key(moved), key(calm), key(raven), key(start=2.0)}) == 5
    next((library / "voice").iterdir()).write_bytes(b"another take")
    assert key() != first


def test_only_files_of_the_library(library):
    (library / "in.mp4").write_bytes(b"x")
    outside = library.parent / "outside.mp4"
    outside.write_bytes(b"x")
    assert preview._own("in.mp4") == (library / "in.mp4").resolve()
    assert preview._own("../outside.mp4") is None and preview._own(str(outside)) is None and preview._own("") is None


@pytest.mark.parametrize("text", ["", "t.ass"])
def test_a_part_is_the_same_as_in_the_whole(tmp_path, monkeypatch, text):
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=270x480:r=30:d=3", "-f", "lavfi",
                    "-i", "sine=300:d=3", "-pix_fmt", "yuv420p", "-shortest", str(tmp_path / "joined.mp4")], check=True)
    if text:
        from crcontent.captions import build_ass
        from crcontent.config import LANGS

        box = r"Dialogue: 0,0:00:01.50,0:00:03.00,Clean,,0,0,0,,{\an7\pos(0,0)\bord0\shad0\1c&HFFFFFF&\p1}m 0 0 l 1080 0 1080 300 0 300"
        (tmp_path / text).write_text(build_ass([], LANGS["en"], None, [box]), "utf-8")

    def listen(audio, tmp, program, log, about):
        about["lip_sync"] = "new"
        wav = tmp / "voice.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(audio), "-vn", "-ac", "1", "-c:a", "pcm_s16le", str(wav)], check=True)
        return wav, [{"start": 0, "end": 1.4, "value": "D"}, {"start": 1.4, "end": 3, "value": "B"}], 90

    monkeypatch.setattr(host, "rhubarb", lambda: tmp_path)
    monkeypatch.setattr(host, "listen", listen)

    def frames(**kw):
        out = host.overlay(tmp_path, "joined.mp4", Host(), 1, [(2.0, 3.0)], "t", (270, 480), log=lambda m: None, text=text, **kw)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / out), "-fps_mode", "passthrough", "-f", "rawvideo",
                              "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
        return np.frombuffer(raw, np.uint8).reshape(-1, 480, 270).astype(int)

    done = []
    whole, part = frames(), frames(part=(1.0, 2.5), progress=done.append)  # over a landing on the end card
    assert len(part) == 45 and done[0] == 0 and done == sorted(done) and done[-1] < 1
    assert np.abs(part - whole[30:75]).mean() < 0.5
    assert np.abs(part - whole[31:76]).mean() > 2 * np.abs(part - whole[30:75]).mean()  # not a frame off
    with pytest.raises(RuntimeError, match="after the video"):
        host.overlay(tmp_path, "joined.mp4", Host(), 1, [], "t", (270, 480), log=lambda m: None, part=(9, 12))


def test_the_job_reports_stops_and_fails(library, monkeypatch):
    from fastapi.testclient import TestClient

    from crcontent import web

    client = TestClient(web.app)
    body = {"script": script().model_dump(mode="json"), "voice": "v", "rate": "+0%", "start": 1}

    def finished(job_id):
        for _ in range(200):
            job = client.get(f"/api/jobs/{job_id}").json()
            if job["status"] in ("done", "error"):
                return job
            time.sleep(0.02)
        raise AssertionError("it never ended")

    monkeypatch.setattr(preview, "make", lambda *a: {"video": "cache/host/x.mp4", "start": a[4], "seconds": a[5], "notes": []})
    assert finished(client.post("/api/host/preview", json=body).json()["id"])["result"]["seconds"] == 5

    def slow(*a):
        for n in range(1000):
            a[-1](f"@progress {n / 1000} Drawing the host")
            time.sleep(0.01)

    monkeypatch.setattr(preview, "make", slow)
    job_id = client.post("/api/host/preview", json=body).json()["id"]
    client.post(f"/api/jobs/{job_id}/cancel")
    assert finished(job_id)["cancelled"]

    def broken(*a):
        raise RuntimeError("no luck")

    monkeypatch.setattr(preview, "make", broken)
    assert finished(client.post("/api/host/preview", json=body).json()["id"])["error"] == "no luck"
    assert client.post("/api/host/preview", json={**body, "voice": "other"}).status_code == 400
    assert client.post("/api/host/preview", json={**body, "seconds": 500}).status_code == 422
