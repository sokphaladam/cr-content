"""Gemini TTS sometimes answers 200 with no audio: that is retried, not a KeyError back to the editor."""
import base64

import pytest

from crcontent import tts


class Reply:
    def __init__(self, body):
        self.status_code, self._body, self.content, self.text = 200, body, b"x", ""

    def json(self):
        return self._body


def test_empty_gemini_reply_tries_the_plain_prompt(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(tts.time, "sleep", lambda s: None)
    empty = Reply({"candidates": [{"finishReason": "OTHER"}]})
    good = Reply({"candidates": [{"content": {"parts": [{"inlineData": {"data": base64.b64encode(b"\0\0" * 2400).decode()}}]}}]})
    replies, prompts = [empty, good], []

    def post(*a, json, **k):
        prompts.append(json["contents"][0]["parts"][0]["text"])
        return replies.pop(0)

    monkeypatch.setattr(tts.requests, "post", post)
    seen = []
    monkeypatch.setattr(tts.subprocess, "run", lambda *a, **k: seen.append(1))
    import crcontent.align as align
    monkeypatch.setattr(align, "_align", lambda *a, **k: [type("S", (), {"words": ["w"]})()])
    assert tts.synthesize("hi there", "en-US-Charon-Gemini", tmp_path / "o.mp3") == ["w"]
    assert not replies and seen  # the empty reply was retried, the second one used
    assert prompts[0].startswith(tts.GEMINI_STYLE) and prompts[1] == f"{tts.GEMINI_FALLBACK} hi there"


def test_always_empty_gives_a_clear_error(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(tts.time, "sleep", lambda s: None)
    monkeypatch.setattr(tts.requests, "post", lambda *a, **k: Reply({"candidates": [{"finishReason": "OTHER"}]}))
    with pytest.raises(RuntimeError, match="no audio"):
        tts.synthesize("hi", "en-US-Charon-Gemini", tmp_path / "o.mp3")
