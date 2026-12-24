"""The host's mouth: Rhubarb's shapes checked and cached, at rest in silence, without flicker, on time."""
import json
import wave
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")

from crcontent import config  # noqa: E402
from crcontent.host import analysis, visemes  # noqa: E402

FPS = analysis.FPS


def cue(start, end, value):
    return {"start": start, "end": end, "value": value}


def shown(cues, level, **kw):
    """The main shape of every frame."""
    return "".join(max(m, key=m.get) for m in visemes.mouths(cues, np.array(level, float), **kw))


def test_cues_are_put_in_order_and_inside_the_sound():
    messy = [cue(1, 2, "B"), cue(-0.5, 0.4, "A"), cue(0.3, 1.2, "C"), cue(1.9, 9, "D"), cue(3, 2, "E"), cue(0, 1, "Q"),
             cue(0, 1, ""), cue(float("nan"), 1, "E"), {"start": 0}, None, cue("x", 1, "B")]
    assert analysis.clean(messy, 2.5) == [cue(0, 0.4, "A"), cue(0.4, 1.2, "C"), cue(1.2, 2, "B"), cue(2, 2.5, "D")]
    assert analysis.clean(None, 1) == []


def test_the_mouth_rests_in_pauses_but_not_in_the_stops_inside_words():
    level = [1] * 15 + [0] * 15 + [1] * 10 + [0] * 3 + [1] * 17
    mouths = shown([cue(0, 2, "D")], level)
    assert len(mouths) == 60
    assert mouths[17:28] == "X" * 11
    assert set(mouths[:15] + mouths[30:]) == {"D"}
    assert shown([cue(0, 1, "D")], [0] * 30) == "X" * 30              # silence only
    assert shown([cue(0, 2, "D")], [1] * 30 + [0] * 30)[33:] == "X" * 27  # shut after the last word
    assert shown([], [1] * 10) == "X" * 10


def test_flickers_go_but_shut_lips_stay():
    level = [1] * 30
    assert shown([cue(0, 0.5, "B"), cue(0.5, 0.53, "E"), cue(0.53, 1, "B")], level) == "B" * 30
    assert "A" in shown([cue(0, 0.5, "B"), cue(0.5, 0.54, "A"), cue(0.54, 1, "B")], level)


def test_changes_are_short_blends_on_time():
    frames = visemes.mouths([cue(0, 0.5, "B"), cue(0.5, 1, "D")], np.ones(30))
    assert all(sum(m.values()) == pytest.approx(1) and len(m) <= 2 for m in frames)
    assert frames[14] == {"B": 1} and frames[16] == {"D": 1}
    assert frames[15] == {"B": pytest.approx(0.5), "D": pytest.approx(0.5)}
    wide = visemes.mouths([cue(0, 0.5, "B"), cue(0.5, 1, "D")], np.ones(30), transition=0.2)
    assert len([m for m in wide if len(m) == 2]) > len([m for m in frames if len(m) == 2])
    # an hour in, a change is still on its frame
    late = visemes.mouths([cue(0, 3600, "B"), cue(3600, 3601, "D")], np.ones(3601 * FPS))
    assert len(late) == 3601 * FPS and late[3600 * FPS - 1] == {"B": 1} and late[3600 * FPS + 1] == {"D": 1}


@pytest.fixture
def ears(tmp_path, monkeypatch):
    """listen() with FFmpeg and Rhubarb stood in for: .sound is the voice, .heard Rhubarb's cues, .runs its runs."""
    class Ears:
        sound, heard, release, runs, said = 1000, [cue(0, 1, "D")], "Rhubarb 1", [], []

        def listen(self, recognizer="phonetic"):
            return analysis.listen(Path("voice.mp3"), tmp_path, Path("rhubarb"), recognizer, self.said.append)

    e = Ears()
    e.runs, e.said = [], []

    def run(cmd):
        if cmd[0] == "ffmpeg":
            with wave.open(str(cmd[-1]), "wb") as w:
                w.setnchannels(1), w.setsampwidth(2), w.setframerate(48000)
                w.writeframes(np.full(48000, e.sound, np.int16).tobytes())
        elif "--version" in cmd:
            return e.release
        else:
            e.runs.append(cmd)
            if e.heard is None:
                raise RuntimeError("rhubarb failed")
            cmd[cmd.index("-o") + 1].write_text(json.dumps({"mouthCues": e.heard}))
        return ""

    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(analysis, "_run", run)
    return e


def test_a_voice_is_analysed_once(ears, tmp_path, monkeypatch):
    first = ears.listen()
    assert first[1:] == ([cue(0, 1, "D")], 30)
    assert ears.listen() == first and len(ears.runs) == 1
    assert ears.runs[0][ears.runs[0].index("--threads") + 1] == 1  # or the shapes differ from run to run
    ears.sound = 2000
    ears.listen()
    ears.listen("pocketSphinx")
    ears.release = "Rhubarb 2"
    ears.listen()
    monkeypatch.setattr(analysis, "VERSION", 99)
    ears.listen()
    assert len(ears.runs) == 5
    saved = list((tmp_path / "cache" / "host").iterdir())
    assert len(saved) == 5 and {f.suffix for f in saved} == {".json"}
    for f in saved:
        f.write_text("{damaged")
    assert ears.listen()[1] == [cue(0, 1, "D")] and len(ears.runs) == 6


@pytest.mark.parametrize("heard", [None, []])
def test_without_shapes_the_mouth_follows_the_loudness(ears, tmp_path, heard):
    ears.heard = heard
    _, cues, total = ears.listen()
    assert total == 30 and {c["value"] for c in cues} == {"D"} and "loudness" in ears.said[0]
    assert not (tmp_path / "cache").exists()  # the next render tries again
