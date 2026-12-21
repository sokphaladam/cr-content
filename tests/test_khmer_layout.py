"""Khmer text layout: phrases wrap between words (no spaces added), captions show a phrase, labels keep shaping."""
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
