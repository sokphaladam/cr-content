"""Khmer text layout: phrases wrap between words (no spaces added), captions show a phrase, labels keep shaping."""
import pytest

from crcontent import captions
from crcontent.config import LANGS
from crcontent.styles import CaptionStyle
from crcontent.tts import Word


def test_khmer_title_wraps_between_words_without_spaces():
    title = "តើសត្វនេះរស់រានបានដោយរបៀបណា?"
    rows, _ = captions._fit_rows(title, "Koulen", 156, "km", 830)
    assert len(rows) > 1 and "".join(rows) == title and captions.BREAK not in "".join(rows)


def test_khmer_captions_are_phrases_not_single_words():
    w = lambda t, glue: Word(t, 0, 0, glue)  # noqa: E731
    words = [w("សត្វនេះ", True), w("មាន", True), w("សមត្ថភាព", False),  # one phrase
             w("ពិសេស", False),  # a one-word phrase joins the one before it
             w("ក្នុង", True), w("ការ", True), w("រស់", True), w("រាន", True), w("ក្នុង", True), w("រដូវ", True), w("រងា។", False),
             w("វា", False)]  # after a sentence end: its own caption
    groups = captions.khmer_groups(words)
    assert [len(g) for g in groups] == [4, 4, 3, 1]


def test_khmer_label_has_no_letter_spacing():
    style = CaptionStyle(headline_style="rule", outline="soft_box")
    ass = captions.build_ass([(0, 2, [], "ឆ្នាំ ១៩០០ | អាថ៌កំបាំង", set())], LANGS["km"], style)
    assert "\\fsp0" in ass


def test_khmer_text_stays_whole_when_the_splitter_cannot_load(monkeypatch):
    """The installed app before its AI add-on has khmer-nltk but no numpy: it fails on first use, not on import."""
    import sys
    from types import SimpleNamespace

    from crcontent.tts import khmer_words

    def word_tokenize(_):
        raise ModuleNotFoundError("No module named 'numpy'")

    monkeypatch.setitem(sys.modules, "khmernltk", SimpleNamespace(word_tokenize=word_tokenize))
    assert khmer_words("តើសត្វនេះ") == ["តើសត្វនេះ"]


def test_a_font_libass_draws_bigger_is_measured_bigger(monkeypatch, tmp_path):
    """macOS's Khmer Sangam MN: a long headline was measured 28% too narrow and ran out of its card."""
    from fontTools.ttLib import TTFont
    from crcontent import styles

    source = next((p for n in ("Khmer Sangam MN", "Battambang", "Khmer OS Battambang") if (p := styles.font_path(styles.FONTS["km"][n]))), None)
    if not source:
        pytest.skip("no Khmer font here")
    font = TTFont(str(source), fontNumber=0)
    height = font["hhea"].ascent - font["hhea"].descent
    font["OS/2"].usWinAscent, font["OS/2"].usWinDescent = height, 0
    font.save(tmp_path / "same.ttf")
    font["OS/2"].usWinAscent, font["OS/2"].usWinDescent = height // 2 + 100, 65536 - 100  # -100, as Khmer MN writes it
    font.save(tmp_path / "big.ttf")
    widths = []
    for name in ("same.ttf", "big.ttf"):
        monkeypatch.setattr(styles, "font_path", lambda _, n=name: tmp_path / n)
        widths.append(captions._text_width("កម្ពុជា", "Battambang", 100, "km"))
        assert captions._libass_scale("Battambang", "km") == 1.0  # only ever narrows
    assert widths[1] == pytest.approx(widths[0] * 2, rel=0.01)
