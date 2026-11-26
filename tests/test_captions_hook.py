import re

from crcontent.captions import build_ass
from crcontent.config import LANGS
from crcontent.tts import Word


def test_first_scene_voiceover_is_captioned_under_the_hook():
    ass = build_ass([(0.0, 2.0, [Word("hello", 0.1, 0.5)], "Big hook")], LANGS["en"])
    assert ",Caption,," in ass and "hello" in ass.lower()


def test_clean_captions_and_headlines():
    """Approved mockup B: captions on a see-through box; a clean headline on a dark fade, its "label | title" split,
    no box behind it. Kicker: label above the title, left; rule: centred, an accent rule, the label under it."""
    from crcontent import profiles
    from crcontent.styles import CaptionStyle

    words = [Word("its", 0.0, 0.3), Word("blood", 0.3, 0.6)]
    for pid, an in (("wildlife_facts", r"\an7"), ("hidden_history_files", r"\an8")):
        style = profiles.theme_captions(profiles.PROFILES[pid], "en")
        assert (style.outline, style.headline_style) == ("soft_box", "kicker" if pid == "wildlife_facts" else "rule")
        ass = build_ass([(0.0, 2.0, words, "Glass frog | Its blood disappears"),
                         (2.0, 4.0, words, "Second headline")], LANGS["en"], style)
        caption = next(line for line in ass.splitlines() if line.startswith("Style: Caption,"))
        assert caption.split(",")[15] == "1"  # no box per line: one rounded 66% near-black box round the caption
        assert any(r"\an5" in line and r"\1a&H57&" in line and " b " in line for line in ass.splitlines())
        clean = [line for line in ass.splitlines() if ",Clean,," in line]
        assert any("GLASS FROG" in line for line in clean)
        if pid == "wildlife_facts":  # one word in the highlight colour, every headline (its longest word here)
            assert any(an in line and re.search(r"ITS BLOOD \{\\c&H\w+&\}DISAPPEARS\{", line) for line in clean)
            assert any("SECOND {" in line and "}HEADLINE{" in line for line in clean)
        else:  # History's centred title has no accent word
            assert any(an in line and "ITS BLOOD DISAPPEARS" in line for line in clean)
            assert any("SECOND HEADLINE" in line for line in clean)
        assert not [line for line in ass.splitlines() if line.startswith("Dialogue") and ",Headline,," in line]  # no box
        assert sum(r"\p1}m 0 " in line for line in clean) >= 10  # the fade
        assert sum(r"\p1}m 0 " in line for line in clean) >= 20  # and the one under the captions
        rule = re.search(r"\\p1}m 0 0 l \d+ 0 \d+ 3 0 3", "".join(clean))  # a 3 px accent line
        assert bool(rule) == (pid == "hidden_history_files")  # only "rule" draws it
    old = build_ass([(0.0, 2.0, words, "Hook"), (2.0, 4.0, words, "Plain")], LANGS["en"], CaptionStyle())
    assert ",Clean,," not in old and ",Headline,," in old  # a project without the new look is drawn as before
    assert CaptionStyle(headline_style="nope").clean("en").headline_style == "box"
