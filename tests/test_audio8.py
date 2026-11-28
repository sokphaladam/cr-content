"""Audio8 recorded voices: ids, text splitting, the voices endpoints and a channel's recommended voice."""
import json
import subprocess

import pytest
from fastapi.testclient import TestClient

from crcontent import audio8, tts, web


def test_voice_id_and_routing():
    assert audio8.voice_id("my narrator 2") == "en-US-MyNarrator2-Audio8"
    with pytest.raises(ValueError):
        audio8.voice_id("!!!")
    assert tts.is_voice("en-US-MyNarrator-Audio8")


def test_split_keeps_parts_short_and_whole():
    text = ("Kublai Khan failed once in 1274. This time, records claim 4,400 ships. " * 4).strip()
    parts = audio8.split(text)
    assert all(len(p) <= audio8.MAX_CHARS for p in parts)
    assert " ".join(parts).split() == text.split()
    long = "word, " * 60
    assert all(len(p) <= audio8.MAX_CHARS for p in audio8.split(long))
    assert audio8.split("Short line.") == ["Short line."]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(audio8, "HOME", tmp_path)
    monkeypatch.setattr(audio8, "VOICES_DIR", tmp_path / "voices")
    monkeypatch.setattr(audio8, "available", lambda: True)
    return TestClient(web.app)


_real_run = subprocess.run


def _tone(path, seconds):
    _real_run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=duration={seconds}", str(path)],
                   check=True)
    return path


def test_add_list_recommend_delete(client, tmp_path):
    ok = _tone(tmp_path / "me.mp3", 6)
    r = client.post("/api/voices/audio8", files={"file": ("me.mp3", ok.read_bytes())},
                    data={"name": "History Me", "transcript": "This is exactly what I said in the clip.",
                          "channel": "hidden_history_files"})
    assert r.status_code == 200, r.text
    vid = r.json()["id"]
    assert vid == "en-US-HistoryMe-Audio8" and (audio8.VOICES_DIR / f"{vid}.wav").is_file()
    assert [v["id"] for v in client.get("/api/voices/audio8").json()["voices"]] == [vid]
    profiles = {p["id"]: p for p in client.get("/api/profiles").json()}
    assert profiles["hidden_history_files"]["voice"] == vid  # the channel recommends your recording
    assert vid in web._voices("en") and vid not in web._voices("km")
    # same name again, too short, unknown channel
    dup = client.post("/api/voices/audio8", files={"file": ("me.mp3", ok.read_bytes())},
                      data={"name": "History Me", "transcript": "This is exactly what I said."})
    assert dup.status_code == 409
    short = _tone(tmp_path / "s.mp3", 1)
    assert client.post("/api/voices/audio8", files={"file": ("s.mp3", short.read_bytes())},
                       data={"name": "Short", "transcript": "This is exactly what I said."}).status_code == 400
    assert not (audio8.VOICES_DIR / "en-US-Short-Audio8.wav").exists()
    assert client.post("/api/voices/audio8", files={"file": ("me.mp3", ok.read_bytes())},
                       data={"name": "X", "transcript": "This is exactly what I said.", "channel": "nope"}).status_code == 400
    assert client.delete(f"/api/voices/audio8/{vid}").json() == {"ok": True}
    assert client.get("/api/voices/audio8").json()["voices"] == []
    assert client.delete("/api/voices/audio8/..%2Fx").status_code in (400, 404)


def test_speak_batches_parts_and_joins_them(tmp_path, monkeypatch):
    monkeypatch.setattr(audio8, "HOME", tmp_path)
    monkeypatch.setattr(audio8, "VOICES_DIR", tmp_path / "voices")
    monkeypatch.setattr(audio8, "available", lambda: True)
    (tmp_path / "voices").mkdir()
    vid = "en-US-Me-Audio8"
    _tone(tmp_path / "voices" / f"{vid}.wav", 4)
    (tmp_path / "voices" / f"{vid}.json").write_text(json.dumps({"transcript": "ref words"}), encoding="utf-8")
    seen = {}

    def fake_run(cmd, **kw):  # stands in for Audio8: one 1 s wav per manifest row
        rows = [json.loads(x) for x in open(cmd[cmd.index("--input-jsonl") + 1], encoding="utf-8")]
        seen["rows"] = rows
        out = cmd[cmd.index("--output-dir") + 1]
        for row in rows:
            _tone(f"{out}/{row['id']}.wav", 1)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    real = subprocess.run
    monkeypatch.setattr(audio8.subprocess, "run", lambda cmd, **kw: fake_run(cmd) if "--input-jsonl" in cmd
                        else real(cmd, **kw))
    out = audio8.speak("One sentence here. " * 12, vid, tmp_path / "o.wav")
    assert len(seen["rows"]) > 1 and all(r["reference_text"] == "ref words" for r in seen["rows"])
    from crcontent.render import duration
    assert abs(duration(out) - len(seen["rows"])) < 0.2
    assert not (tmp_path / "o.audio8").exists()
