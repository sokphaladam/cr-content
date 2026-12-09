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
    monkeypatch.setattr(tts, "says_the_line", lambda *a: True)  # no Whisper in tests
    import crcontent.align as align
    monkeypatch.setattr(align, "_align", lambda *a, **k: [type("S", (), {"words": [tts.Word("w", 0.1, 0.5)]})()])
    import crcontent.render as render
    monkeypatch.setattr(render, "duration", lambda p: 0.8)
    assert tts.synthesize("hi there", "en-US-Charon-Gemini", tmp_path / "o.mp3") == [tts.Word("w", 0.1, 0.5)]
    assert not replies and seen  # the empty reply was retried, the second one used
    assert prompts == [tts.GEMINI_PROMPT.format(style=s, text="hi there") for s in (tts.GEMINI_STYLE, tts.GEMINI_FALLBACK)]


def test_always_empty_gives_a_clear_error(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(tts.time, "sleep", lambda s: None)
    monkeypatch.setattr(tts.requests, "post", lambda *a, **k: Reply({"candidates": [{"finishReason": "OTHER"}]}))
    with pytest.raises(RuntimeError, match="no audio"):
        tts.synthesize("hi", "en-US-Charon-Gemini", tmp_path / "o.mp3")


def test_a_failed_align_spreads_the_words_instead_of_piling_them_up(monkeypatch, tmp_path):
    import crcontent.align as align
    import crcontent.render as render
    W = align.Word if hasattr(align, "Word") else tts.Word
    monkeypatch.setattr(align, "_align", lambda *a, **k: [type("S", (), {"words": [W("a", 9.0, 9.0), W("b", 9.0, 9.0)]})()])
    monkeypatch.setattr(render, "duration", lambda p: 10.0)
    words = tts._timed(tmp_path / "o.mp3", "a b", "km-KH-Sami-Gemini")
    assert words[0].start < 1 and words[-1].start > words[0].start


def test_an_align_that_starts_late_is_not_trusted(monkeypatch, tmp_path):
    import crcontent.align as align
    import crcontent.render as render
    monkeypatch.setattr(align, "_align", lambda *a, **k: [type("S", (), {"words": [tts.Word("a", 5.8, 6.0), tts.Word("b", 8.0, 9.0)]})()])
    monkeypatch.setattr(render, "duration", lambda p: 10.0)
    assert tts._timed(tmp_path / "o.mp3", "a b", "km-KH-Sami-Gemini")[0].start < 1


def test_a_take_that_says_more_than_its_line_is_made_again_without_the_notes(monkeypatch, tmp_path):
    """gemini-3.8 read lines twice and read its delivery notes aloud: the take runs long past the line's last word."""
    import crcontent.align as align
    import crcontent.render as render

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(tts.time, "sleep", lambda s: None)
    good = Reply({"candidates": [{"content": {"parts": [{"inlineData": {"data": base64.b64encode(b"\0\0").decode()}}]}}]})
    prompts = []

    def post(*a, json, **k):
        prompts.append(json["contents"][0]["parts"][0]["text"])
        return good

    monkeypatch.setattr(tts.requests, "post", post)
    monkeypatch.setattr(tts.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(tts, "says_the_line", lambda *a: True)  # no Whisper in tests
    monkeypatch.setattr(align, "_align", lambda *a, **k: [type("S", (), {"words": [tts.Word("w", 0.1, 5.4)]})()])
    lengths = [12.2, 12.2, 5.9]  # twice the line read twice, then a clean take
    monkeypatch.setattr(render, "duration", lambda p: lengths.pop(0))
    assert tts.synthesize("These birds", "en-US-Puck-Gemini", tmp_path / "o.mp3") == [tts.Word("w", 0.1, 5.4)]
    assert not lengths and prompts[-1] == "These birds"  # the third try: the line alone, no notes to read aloud
    assert all("DIRECTOR NOTES" in p for p in prompts[:2])


def _heard(monkeypatch, said):
    import crcontent.align as align
    seg = type("Seg", (), {"text": said})()
    model = type("M", (), {"transcribe": lambda self, *a, **k: type("R", (), {"segments": [seg]})()})()
    monkeypatch.setattr(align, "_load_model", lambda: model)


# real takes from the crows video (Whisper's transcripts of them)
LINE = "Crows shown a masked person holding a dead crow later avoided that feeding spot."


def test_a_take_cut_short_by_its_notes_is_caught(monkeypatch, tmp_path):
    _heard(monkeypatch, "Crows shown a masked person holding a friend something interesting. Natural and warm.")
    assert not tts.says_the_line(tmp_path / "o.mp3", LINE)


def test_a_take_read_twice_is_caught(monkeypatch, tmp_path):
    line = "These same birds also gather around their own dead, often in large, noisy crowds."
    _heard(monkeypatch, line + " " + line)
    assert not tts.says_the_line(tmp_path / "o.mp3", line)


def test_digits_and_us_spellings_still_pass(monkeypatch, tmp_path):
    _heard(monkeypatch, "So show the symbol for 3 and the crow must call exactly 3 times.")
    assert tts.says_the_line(tmp_path / "o.mp3", "Show the symbol for three, and the crow must call exactly three times.")
    _heard(monkeypatch, "Each crow linked four colored symbols and four sounds to the numbers 1 to 4.")
    assert tts.says_the_line(tmp_path / "o.mp3", "Each crow linked four coloured symbols, and four sounds, to the numbers one to four.")
