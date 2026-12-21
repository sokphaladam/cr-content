"""Word times when alignment fails: the audio's pauses land on word breaks."""
import shutil
import subprocess

import pytest

from crcontent.tts import paused


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_pauses_pin_to_word_breaks(tmp_path):
    # speech 0-1 s, a 0.5 s pause, speech 1.5-3 s
    audio = tmp_path / "v.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=300:duration=3",
                    "-af", "volume=enable='between(t,1,1.5)':volume=0", str(audio)], check=True)
    words = paused(["aaaa", "bbbbbbbb", "cc"], audio, 3.0)
    assert len(words) == 3
    gaps = [b.start - a.end for a, b in zip(words, words[1:])]
    assert max(gaps) >= 0.4 and min(gaps) == 0  # one break takes the pause, the other stays joined
    assert abs(words[0].end - 1.0) < 0.05 or abs(words[1].end - 1.0) < 0.05


def test_khmer_phrases_split_into_glued_words():
    pytest.importorskip("khmernltk")
    from crcontent.tts import Word, split_khmer

    words = split_khmer([Word("វាបរបាញ់ដោយការលបចាំ", 1.0, 3.0), Word("ទេ។", 3.4, 3.8)])
    assert len(words) > 3 and words[0].start == 1.0 and abs(words[-2].end - 3.0) < 1e-6
    assert all(w.glue for w in words[:-2]) and not words[-2].glue  # no space inside the phrase, one after it
    assert words[-1].text == "ទេ។"  # the full stop stays on its word


def test_khmer_auto_keywords_pick_words_not_phrases():
    pytest.importorskip("khmernltk")
    from crcontent.pacing import auto_keywords
    from crcontent.voiceover import _phrases
    from crcontent.tts import Word

    assert auto_keywords("នេះគឺជាកន្ដ្រាំង។ វាបរបាញ់ដោយការលបចាំ", "praying mantis") == ["កន្ដ្រាំង"]
    assert auto_keywords("សត្វល្អិតមិនស៊ីសត្វស្លាបទេ។", "") == ["សត្វល្អិត"]   # សត្វ + word stays one name
    assert auto_keywords("វាមានជើង ៦ និងស្លាប", "")[0] == "៦"
    assert auto_keywords("Mantises strike in 50 milliseconds") == ["50", "milliseconds"]  # English unchanged
    glued = [Word("ក", 0, 1, True), Word("ខ", 1, 2), Word("គ", 2.5, 3)]
    assert [(w.text, w.start, w.end) for w in _phrases(glued)] == [("កខ", 0, 2), ("គ", 2.5, 3)]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_pause_inside_a_khmer_phrase_is_pinned(tmp_path):
    """Elephant seal scene 1: a space-free phrase was spread evenly over its 6 s, ignoring the pauses inside it."""
    pytest.importorskip("khmernltk")
    from crcontent.tts import khmer_paused

    audio = tmp_path / "v.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=300:duration=3",
                    "-af", "volume=enable='between(t,1.5,2)':volume=0", str(audio)], check=True)
    words = khmer_paused("វាបរបាញ់ដោយការលបចាំ", audio)  # one phrase, no spaces
    assert len(words) > 2 and all(w.glue for w in words[:-1]) and not words[-1].glue
    assert max(b.start - a.end for a, b in zip(words, words[1:])) >= 0.4


def test_digits_get_their_spoken_length():
    from crcontent.align import _weighted

    a, b = _weighted(["750", "abc"], 0, 1)
    assert a.end - a.start > 2 * (b.end - b.start)
