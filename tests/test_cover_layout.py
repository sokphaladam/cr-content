"""The cover headline (captions.build_thumbnail_ass): set in the Khmer channels' face, clear of the subject's face."""
import re

from crcontent.captions import build_thumbnail_ass, thumb_font
from crcontent.config import LANGS
from crcontent.styles import font_path

HEAD = (0.2, 0.41, 0.99, 0.58)  # the jumping spider cover's face: just above the middle


def boxes(ass: str) -> list[tuple[int, int]]:
    """(top, bottom) of each yellow box."""
    return [(int(a), int(b)) for a, b in re.findall(r"\\1cBOX\\1a&H00&\}m \d+ (\d+) l \d+ \d+ \d+ (\d+)", ass.replace("&H0000D7FF&", "BOX"))]


def test_khmer_cover_boxes_clear_the_face_and_each_other():
    ass = build_thumbnail_ass("គ្មានសំណាញ់ តែសាហាវ!", LANGS["km"], "box", "គ្មានសំណាញ់", size=(1080, 1920),
                              subject=(0.03, 0.41, 0.97, 0.99), head=HEAD)
    rows = boxes(ass)
    assert len(rows) == 2 and rows[0][1] < rows[1][0]  # a gap between the lines' boxes
    # the eyes (the face box's upper middle, ~0.47 down) stay clear; the box may touch the hair above them
    eyes = (HEAD[1] + (HEAD[3] - HEAD[1]) * 0.3) * 1920
    assert all(b <= eyes or t >= HEAD[3] * 1920 for t, b in rows)


def test_khmer_cover_uses_the_channel_face_when_installed():
    family, file = thumb_font(LANGS["km"])
    assert family == ("Kantumruy Pro" if font_path("KantumruyPro-Bold.ttf") else LANGS["km"].font_name)


def test_poster_draws_tag_headline_and_badge_and_wraps_khmer_by_word():
    """The AI cover's layout in Khmer: "tag | headline | badge"; a space-free phrase still breaks into two lines,
    with no space drawn where it breaks."""
    from crcontent.captions import JOIN

    ass = build_thumbnail_ass("ភាពត្រឹមត្រូវដ៏សាហាវ | ប្រមាញ់គ្មានសំណាញ់ | រីទីនមាន 4 ស្រទាប់", LANGS["km"], "poster",
                              "គ្មានសំណាញ់", size=(1080, 1920))
    assert "ភាពត្រឹមត្រូវដ៏សាហាវ" in ass and "រីទីនមាន 4 ស្រទាប់" in ass and JOIN not in ass
    heads = [l for l in ass.splitlines() if l.startswith("Dialogue: 2,") and "Thumb" in l]
    assert len(heads) == 2  # two lines
    assert all(" " not in l.rpartition("}")[2] for l in heads)  # no space was in the text, none drawn


def test_english_poster_keeps_its_words():
    ass = build_thumbnail_ass("Deadly accuracy | No web needed | Retina has 4 layers", LANGS["en"], "poster", "web",
                              size=(1080, 1920))
    assert "DEADLY ACCURACY" in ass and "RETINA HAS 4 LAYERS" in ass and "WEB" in ass
