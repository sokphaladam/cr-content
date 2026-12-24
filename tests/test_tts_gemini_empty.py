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
        prompts.append(json["contents"][0]["parts"][0])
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
    # the style rides in speechMetadata (never in the text, where it was read aloud); the retry drops it
    style = tts.gemini_style("en-US-Charon-Gemini")
    assert prompts == [{"text": "## Transcript:\nhi there", "speechMetadata": {"style": style}},
                       {"text": "## Transcript:\nhi there"}]
    assert "history documentary" in style  # Charon is Hidden History Files' narrator


def test_each_channel_narrator_gets_its_own_style():
    assert "wildlife documentary" in tts.gemini_style("km-KH-Tari-Gemini")
    assert tts.gemini_style("en-US-Puck-Gemini") == tts.gemini_style("km-KH-Tari-Gemini")
    assert tts.gemini_style("en-US-Kore-Gemini") == tts.GEMINI_STYLE  # no channel's: the general one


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


def test_words_piled_into_one_moment_are_spread_instead(monkeypatch, tmp_path):
    """The Khmer spider scene 5: 'Osaka City' aligned, then 10 words in the last 0.04 s (never shown as captions)."""
    import crcontent.align as align
    import crcontent.render as render
    good = [tts.Word("a", 0.0, 1.3), tts.Word("b", 1.3, 1.5), tts.Word("Osaka", 1.5, 1.6), tts.Word("City", 1.6, 2.0)]
    pile = good + [tts.Word(c, 6.25, 6.27) for c in "cdefghij"]
    assert not tts.piled(good) and tts.piled(pile)
    monkeypatch.setattr(align, "_align", lambda *a, **k: [type("S", (), {"words": pile})()])
    monkeypatch.setattr(render, "duration", lambda p: 6.3)
    monkeypatch.setattr(tts, "silences", lambda a: [])
    words = tts._timed(tmp_path / "o.mp3", "a b Osaka City c d e f g h i j", "km-KH-Tari-Gemini")
    assert len(words) == 12 and not tts.piled(words) and words[-1].start < 6


def test_a_khmer_take_that_says_its_line_twice_is_too_long():
    """Measured: normal Khmer takes 6-12 s per 100 characters, doubled Gemini takes 18-24."""
    line = "ក" * 100
    assert not tts.khmer_too_long(line, 12.0)
    assert tts.khmer_too_long(line, 18.0)
    assert not tts.khmer_too_long("ក" * 44, 2.3) and tts.khmer_too_long("ក" * 29, 5.7)


def test_an_english_gemini_take_that_starts_late_said_something_first(monkeypatch, tmp_path):
    """gemini-3.8 read its delivery notes aloud before the line: English aligns reliably, so it's asked again."""
    import pytest
    import crcontent.align as align
    monkeypatch.setattr(align, "_align", lambda *a, **k: [type("S", (), {"words": [tts.Word("a", 5.8, 6.0), tts.Word("b", 8.0, 9.0)]})()])
    with pytest.raises(RuntimeError):
        tts._timed(tmp_path / "o.mp3", "a b", "en-US-Charon-Gemini")


def test_a_take_that_says_more_than_its_line_is_made_again_without_the_notes(monkeypatch, tmp_path):
    """gemini-3.8 read lines twice and read its delivery notes aloud: the take runs long past the line's last word."""
    import crcontent.align as align
    import crcontent.render as render

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(tts.time, "sleep", lambda s: None)
    good = Reply({"candidates": [{"content": {"parts": [{"inlineData": {"data": base64.b64encode(b"\0\0").decode()}}]}}]})
    prompts = []

    def post(*a, json, **k):
        prompts.append(json["contents"][0]["parts"][0])
        return good

    monkeypatch.setattr(tts.requests, "post", post)
    monkeypatch.setattr(tts.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(tts, "says_the_line", lambda *a: True)  # no Whisper in tests
    monkeypatch.setattr(align, "_align", lambda *a, **k: [type("S", (), {"words": [tts.Word("w", 0.1, 5.4)]})()])
    lengths = [12.2, 12.2, 5.9]  # twice the line read twice, then a clean take
    monkeypatch.setattr(render, "duration", lambda p: lengths.pop(0))
    assert tts.synthesize("These birds", "en-US-Puck-Gemini", tmp_path / "o.mp3") == [tts.Word("w", 0.1, 5.4)]
    assert not lengths and prompts[-1] == {"text": "## Transcript:\nThese birds"}  # the third try: no style
    assert all("speechMetadata" in p and p["text"] == "## Transcript:\nThese birds" for p in prompts[:2])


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


def test_a_year_in_words_heard_as_digits_passes(monkeypatch, tmp_path):
    line = "Nineteen hundred and twenty-eight metres. That is how deep scientists have tracked this shark."
    _heard(monkeypatch, "1,928 meters. That is how deep scientists have tracked this shark.")
    assert tts.says_the_line(tmp_path / "o.mp3", line)
