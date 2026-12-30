"""New Shorts cut the voiceover's long pauses by themselves, and the opening check wants a change within 2 s."""
import json
import subprocess

import pytest

from crcontent import pipeline, voiceover
from crcontent.importer import parse_basic
from crcontent.render import duration
from crcontent.script import Scene, VideoScript
from crcontent.tts import Word

LINE, VOICE, RATE = "One two.", "v", "+0%"
KEY = voiceover.voice_key(LINE, VOICE, RATE)


@pytest.fixture
def take(tmp_path, monkeypatch):
    """A cached voiceover: 1 s of sound, 0.8 s of silence, 1 s of sound."""
    monkeypatch.setattr(voiceover, "VOICE_CACHE", tmp_path)
    mp3 = tmp_path / f"{KEY}.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=300:d=2.8", "-af",
                    "volume=0:enable='between(t,1,1.8)'", str(mp3)], check=True)
    words = [Word("One", 0.0, 1.0), Word("two", 1.8, 2.8)]
    mp3.with_suffix(".json").write_text(json.dumps([w.__dict__ for w in words]), encoding="utf-8")
    return mp3, words


def length(tmp_path, cut_pauses, **scene):
    s = VideoScript(title="T", caption="", hashtags=[], cut_pauses=cut_pauses,
                    scenes=[Scene(narration=LINE, visual_query="q", **scene)])
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    ((_, words, seconds),) = pipeline.voice_scenes(s, VOICE, RATE, work)
    return [w.text for w in words], seconds


def test_the_pause_is_found_and_leaves_a_short_one(take):
    ((a, b),) = voiceover.pause_cuts(*take)
    assert a == pytest.approx(1.06, abs=0.06) and b == pytest.approx(1.74, abs=0.06)


def test_a_pause_a_word_is_timed_inside_stays(take):
    assert voiceover.pause_cuts(take[0], [Word("One", 0.0, 1.0), Word("two", 1.2, 1.6)]) == []


def test_the_editor_gets_the_same_cuts_as_the_render(take, tmp_path):
    pauses = voiceover.transcript(LINE, VOICE, RATE)["pauses"]
    words, seconds = length(tmp_path, True)
    assert pauses and words == ["One", "two"]
    assert seconds == pytest.approx(duration(take[0]) - sum(b - a for a, b in pauses) + pipeline.SCENE_PAD_SEC, abs=0.05)


def test_old_drafts_and_the_creators_own_cuts_are_left_alone(take, tmp_path):
    whole = duration(take[0]) + pipeline.SCENE_PAD_SEC
    assert length(tmp_path, False)[1] == pytest.approx(whole, abs=0.01)  # a draft from before
    assert length(tmp_path, True, cuts=[], cuts_key=KEY)[1] == pytest.approx(whole, abs=0.01)  # pauses put back by hand
    assert length(tmp_path, True, cuts=[(1.2, 1.4)], cuts_key=KEY)[1] == pytest.approx(whole - 0.2, abs=0.05)


def test_only_new_shorts_start_with_it():
    assert parse_basic("A shark swims by the reef.\nIt is older than America.").cut_pauses
    old = {"title": "T", "scenes": [], "caption": "", "hashtags": []}
    assert not VideoScript.model_validate(old).cut_pauses
