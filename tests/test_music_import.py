import subprocess

from fastapi.testclient import TestClient

from crcontent import music, web


def test_imported_track_is_found_by_mood_and_carries_its_credit(tmp_path, monkeypatch):
    monkeypatch.setattr(music, "MUSIC_DIR", tmp_path / "music")
    mp3 = tmp_path / "x.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "2", str(mp3)], check=True)
    client = TestClient(web.app)
    form = {"title": "Deep Water", "moods": "suspense dark ocean", "licence": "CC BY"}

    def post(**extra):
        return client.post("/api/music/import", data={**form, **extra}, files={"file": ("x.mp3", mp3.read_bytes(), "audio/mpeg")})

    assert post().status_code == 400  # CC BY without its credit
    assert post(licence="I found it online").status_code == 400
    r = post(credit="Deep Water by Someone, CC BY 4.0")
    assert r.status_code == 200, r.text
    name = r.json()["file"]
    assert name.startswith("local-suspense-dark-ocean") and music.local_match("dark suspense") == name
    assert music.credit(name) == "Deep Water by Someone, CC BY 4.0" and music.track_use(name) == "ok"
