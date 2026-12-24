"""The talking host in the quality checks, before and after the render, and what a render records of it."""
import json
import subprocess

import pytest

from crcontent import config, host, quality, quality_preview
from crcontent.host import analysis, runtime
from crcontent.script import Host, HostPlace, VideoScript

DRAWN = {"status": "drawn", "character": "jackdaw", "art": "a1", "renderer": 1, "fps": 30, "warnings": [], "frames": 300,
         "draw_seconds": 9.0, "encoder": "CPU", "shown": [[0, 10]], "video_seconds": [10, 10.03], "audio": "f" * 64,
         "sound_seconds": 10.0, "recognizer": "phonetic", "program": "Rhubarb 1.14.0", "lip_sync": "new", "cue_end": 9.9}


def script(**kw):
    return VideoScript(title="t", caption="", hashtags=[], scenes=[], host=Host(**kw))


def after(tmp_path, record, s=None):
    (tmp_path / "script.json").write_text((s or script()).model_dump_json(), "utf-8")
    (tmp_path / "meta.json").write_text(json.dumps({"host": record} if record else {}), "utf-8")
    checks = []
    quality.host_checks(checks, tmp_path)
    return {c["detector"]: c["status"] for c in checks}


def test_after_the_render(tmp_path):
    assert after(tmp_path, DRAWN) == {"host.drawn": "pass", "host.lip_sync": "pass"}
    assert after(tmp_path, None) == {"host.drawn": "not_checked"}
    assert after(tmp_path, {"status": "skipped", "reason": "no NumPy"}) == {"host.drawn": "fail"}
    assert after(tmp_path, {**DRAWN, "video_seconds": [10, 11]})["host.length"] == "fail"
    assert after(tmp_path, {**DRAWN, "lip_sync": "loudness"})["host.lip_sync"] == "warning"
    assert after(tmp_path, {**DRAWN, "cue_end": 12})["host.lip_sync"] == "fail"
    assert after(tmp_path, None, script().model_copy(update={"host": None})) == {}


def before(monkeypatch, s, aspect="9:16", preview="", state="ready"):
    monkeypatch.setattr(runtime, "check", lambda character: (state, "why"))
    checks = []
    quality_preview.host_checks(checks, s, aspect, preview)
    return {c["detector"]: c["status"] for c in checks}


def test_before_the_render(monkeypatch):
    assert before(monkeypatch, script()) == {"host.ready": "pass", "host.place": "pass", "host.preview": "not_checked"}
    assert before(monkeypatch, script(), preview="current")["host.preview"] == "pass"
    assert before(monkeypatch, script(), preview="outdated")["host.preview"] == "warning"
    assert before(monkeypatch, script(), state="no_libraries")["host.ready"] == "fail"
    assert before(monkeypatch, script(), state="no_lipsync")["host.ready"] == "warning"
    assert before(monkeypatch, script(), aspect="16:9") == {"host.ready": "warning"}
    assert before(monkeypatch, script().model_copy(update={"host": None})) == {}


def test_where_a_character_starts_is_in_the_picture(monkeypatch):
    """frontend/lib/api.ts HOST_PLACES, and a bird dragged half out at the side."""
    raven = script(character="raven", place=HostPlace(x=0.255, y=1.06, size=0.926), end_place=HostPlace(x=0.82, y=0.47, size=0.36))
    assert before(monkeypatch, raven)["host.place"] == "pass"
    assert before(monkeypatch, script(place=HostPlace(x=-0.05, y=0.8, size=0.9)))["host.place"] == "warning"


def test_the_render_records_the_host(tmp_path, monkeypatch):
    pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    monkeypatch.setattr(config, "ROOT", tmp_path / "library")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=270x480:r=30:d=2", "-f", "lavfi",
                    "-i", "sine=300:d=2", "-pix_fmt", "yuv420p", "-shortest", str(tmp_path / "joined.mp4")], check=True)
    monkeypatch.setattr(host, "rhubarb", lambda: tmp_path / "rhubarb")
    ran, real = [], analysis._run

    def run(cmd):
        if "rhubarb" not in str(cmd[0]):
            return real(cmd)
        if "--version" in cmd:
            return "Rhubarb 9"
        ran.append(cmd)
        out = cmd[cmd.index("-o") + 1]
        out.write_text(json.dumps({"mouthCues": [{"start": 0, "end": 1.5, "value": "D"}]}), "utf-8")
        return ""

    monkeypatch.setattr(analysis, "_run", run)

    def record():
        r = {}
        host.overlay(tmp_path, "joined.mp4", Host(), 1, [], "t", (270, 480), log=lambda m: None, record=r)
        return {**r, "status": "drawn"}

    first, second = record(), record()
    assert (first["lip_sync"], second["lip_sync"], len(ran)) == ("new", "cached", 1)
    assert first["frames"] == pytest.approx(60, abs=4) and first["program"] == "Rhubarb 9" and first["art"] == runtime.art_version("jackdaw")
    assert after(tmp_path, json.loads(json.dumps(first))) == {"host.drawn": "pass", "host.lip_sync": "pass"}
    monkeypatch.setattr(analysis, "_run", lambda cmd: real(cmd) if "rhubarb" not in str(cmd[0]) else (_ for _ in ()).throw(RuntimeError("no")))
    assert after(tmp_path, record())["host.lip_sync"] == "warning"


def test_a_small_canvas_draws_the_same_bird(tmp_path):
    np = pytest.importorskip("numpy")
    cv2 = pytest.importorskip("cv2")
    wav = tmp_path / "v.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=300:d=2", "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(wav)], check=True)

    def frame(scale):
        c = host.Character(host.HERE / "jackdaw", scale)
        data = next(c.frames(wav, [{"start": 0, "end": 2, "value": "D"}], 60, ["neutral"] * 60, "s", part=(40, 41), background=(90, 90, 90)))
        return cv2.resize(np.frombuffer(data, np.uint8).reshape(c.height, c.width, 4)[..., :3], (270, 270), interpolation=cv2.INTER_AREA).astype(int)

    assert np.abs(frame(1) - frame(0.6)).mean() < 1.5
