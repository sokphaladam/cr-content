"""A make survives the editor reading its progress file, and a bad Gemini take isn't served from the cache."""
import json
from pathlib import Path

from crcontent import longform, voiceover
from crcontent.tts import Word


def test_a_progress_file_held_open_for_a_moment_is_still_written(tmp_path, monkeypatch):
    target = tmp_path / "voice.partial.json"
    real = Path.replace
    tries = []

    def busy_then_free(self, dst):
        tries.append(1)
        if len(tries) < 3:  # Windows refuses while the editor has the file open
            raise PermissionError(5, "Access is denied")
        return real(self, dst)

    monkeypatch.setattr(Path, "replace", busy_then_free)
    monkeypatch.setattr(longform.time, "sleep", lambda s: None)
    longform._write(target, [{"scene": 1}])
    assert json.loads(target.read_text(encoding="utf-8")) == [{"scene": 1}] and len(tries) == 3


def test_a_cached_gemini_take_that_says_more_than_its_line_is_made_again(tmp_path, monkeypatch):
    monkeypatch.setattr(voiceover, "VOICE_CACHE", tmp_path)
    key = voiceover.voice_key("These birds", "en-US-Puck-Gemini", "+0%")
    (tmp_path / f"{key}.mp3").write_bytes(b"old")
    (tmp_path / f"{key}.json").write_text(json.dumps([{"text": "These", "start": 0.0, "end": 5.4}]), encoding="utf-8")
    monkeypatch.setattr(voiceover, "duration", lambda p: 12.2)  # the line read twice
    made = []

    def synth(text, voice, out, rate):
        made.append(text)
        out.write_bytes(b"new")
        return [Word("These", 0.0, 11.9)]

    monkeypatch.setattr(voiceover, "synthesize", synth)
    mp3, words = voiceover.scene_voice("These birds", "en-US-Puck-Gemini", "+0%")
    assert made and mp3.read_bytes() == b"new" and words[-1].end == 11.9
    made.clear()
    voiceover.scene_voice("These birds", "en-US-Puck-Gemini", "+0%")
    assert not made  # the good take is cached
