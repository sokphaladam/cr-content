"""The storyboard's live preview: it plays each scene's own footage files (only those) and the video's music."""
import json

import pytest
from fastapi.testclient import TestClient

from crcontent import web
from crcontent.longform import settings, storyboard
from crcontent.longform.parse import Scene, Script


@pytest.fixture
def job(tmp_path, monkeypatch):
    out = tmp_path / "out"
    job = out / "job1"
    job.mkdir(parents=True)
    clip, cut2 = tmp_path / "a.mp4", tmp_path / "b.jpg"
    clip.write_bytes(b"video"), cut2.write_bytes(b"photo")
    (tmp_path / "secret.txt").write_text("not footage")
    Script("Ravens", "ravens", "en", [Scene(1, 0, "v", "", "One.")]).save(job / "scenes.json")
    (job / "footage.json").write_text(json.dumps([{"scene": 1, "flags": [], "alternatives": [], "chosen": {
        "source": "commons", "kind": "video", "file": str(clip), "parts": [str(clip), str(cut2)]}}]))
    monkeypatch.setattr(web, "OUTPUT_DIR", out)
    track = tmp_path / "dark-tense.mp3"
    track.write_bytes(b"mp3")
    monkeypatch.setattr(settings, "for_job", lambda folder: {"music": {"track": "x"}})
    monkeypatch.setattr("crcontent.longform.video.playlist", lambda cfg, seed: [track])
    return TestClient(web.app)


def test_each_cut_of_a_scene_is_served_and_nothing_else(job):
    assert job.get("/api/longform/job1/scenes/1/file").content == b"video"
    assert job.get("/api/longform/job1/scenes/1/file?part=1").content == b"photo"
    assert job.get("/api/longform/job1/scenes/1/file?part=2").status_code == 404
    assert job.get("/api/longform/job1/scenes/9/file").status_code == 404
    assert job.get("/api/longform/..%2Fsecret.txt/scenes/1/file").status_code == 404


def test_the_music_the_render_would_use(job):
    r = job.get("/api/longform/job1/music")
    assert r.status_code == 200 and r.content == b"mp3"


def test_the_page_has_the_play_buttons():
    assert '<button id="play">' in open(storyboard.__file__, encoding="utf-8").read()  # the bar's Play preview
    assert "openPlayer(slot.start)" in storyboard.SCRIPT  # each scene's Play from here
