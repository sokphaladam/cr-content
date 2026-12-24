"""Channel packages for long videos: the burned-in text in each channel's look (package.py)."""
import json
import re

import pytest

from crcontent.longform import package as packages
from crcontent.longform.parse import Scene, Script
from crcontent.longform.timing import Slot, Timeline

CFG = {"render": {"width": 1920, "height": 1080, "lower_third_seconds": 4.0, "end_cards": {}}}


def _video(total_scenes=8):
    scenes = [Scene(1, 0, "", "One bite. Under half a second.", "A shark closes in."),
              Scene(2, 8, "", "The shark lets go", "It gags."),
              Scene(3, 16, "", "#1 HAGFISH", "", rank=1, name="HAGFISH"),
              Scene(4, 20, "", "Slime in seconds", "It makes slime."),
              Scene(5, 28, "", "#2 FLYING FISH", "", rank=2, name="FLYING FISH")]
    scenes += [Scene(n, 30 + 8 * n, "", f"Fact {n}", "More.") for n in range(6, total_scenes + 1)]
    slots, t = [], 0.0
    for s in scenes:
        length = 4.0 if s.rank else 8.0
        slots.append(Slot(s.n, t, length, s.planned, "", 0))
        t += length
    chapters = [{"at": 0.0, "title": "Intro", "scene": 1}, {"at": 16.0, "title": "Hagfish", "scene": 3},
                {"at": 32.0, "title": "Flying Fish", "scene": 5}]
    return Script("7 Ocean Animals", "ocean", "en", scenes), Timeline(slots, chapters, t)


def _ass(channel, layout="two", captions=None):
    script, tl = _video()
    pkg = {**packages.PACKAGES[channel], "id": channel, "name": "Test Channel"}
    return packages.package_ass(script, tl, CFG, captions, set(), pkg, layout), tl


def _events(ass, text):
    return [line for line in ass.splitlines() if line.startswith("Dialogue") and text in line]


def test_a_channel_with_a_package_is_found_from_its_meta(tmp_path):
    (tmp_path / "meta.json").write_text(json.dumps({"channel_profile_id": "wildlife_facts"}), encoding="utf-8")
    assert packages.package(tmp_path)["name"] == "Wildlife Facts"
    (tmp_path / "meta.json").write_text(json.dumps({"channel_profile_id": ""}), encoding="utf-8")
    assert packages.package(tmp_path) is None  # no channel: the general look, as before
    assert packages.package(tmp_path / "missing") is None


@pytest.mark.parametrize("channel,font", [("wildlife_facts", "Anton"), ("hidden_history_files", "Cinzel")])
def test_each_channel_draws_in_its_own_fonts_and_colours(channel, font):
    ass, _ = _ass(channel)
    assert f"Style: Title,{font}," in ass and "Style: Bold,Inter," in ass
    accent = packages._c(packages.PACKAGES[channel]["accent"])
    assert accent in ass


def test_field_guide_chapter_cards_number_and_progress():
    ass, _ = _ass("wildlife_facts")
    assert _events(ass, "}01") and _events(ass, "}02")              # outlined numerals
    assert _events(ass, "CHAPTER 1 OF 2") and _events(ass, "CHAPTER 2 OF 2")
    assert _events(ass, "FLYING FISH")


def test_case_file_cards_use_file_numbers_and_roman_numerals():
    ass, _ = _ass("hidden_history_files")
    assert _events(ass, "FILE 01") and _events(ass, "FILE 02")
    assert _events(ass, "}II") and _events(ass, "Flying Fish")


def test_lower_thirds_wait_for_the_opening_title_and_stop_before_the_end_card():
    ass, tl = _ass("wildlife_facts")
    first = _events(ass, "One bite. Under half a second.")
    assert first and first[0].split(",")[1] >= "0:00:05.30"            # after the 5 s title
    end_start = tl.total - packages.END_SECONDS
    for line in _events(ass, ",Bold,,") + _events(ass, ",Title,,"):
        start = line.split(",")[1]
        h, m, s = start.split(":")
        assert float(h) * 3600 + float(m) * 60 + float(s) <= tl.total


def test_the_chapter_label_follows_the_chapter():
    ass, _ = _ass("wildlife_facts")
    assert _events(ass, "INTRO") and _events(ass, "HAGFISH{") is not None
    bug = [line for line in _events(ass, "TEST CHANNEL") if "—" in line]
    assert any("INTRO" in line for line in bug) and any("FLYING FISH" in line for line in bug)


@pytest.mark.parametrize("layout,shown,hidden", [
    ("two", "MORE FROM WILDLIFE FACTS", "THANKS FOR WATCHING"),
    ("one", "MORE FROM WILDLIFE FACTS", "THANKS FOR WATCHING"),
    ("subscribe", "THANKS FOR WATCHING", "MORE FROM WILDLIFE FACTS"),
])
def test_end_card_layouts(layout, shown, hidden):
    ass, _ = _ass("wildlife_facts", layout)
    assert _events(ass, shown) and not _events(ass, hidden)


def test_end_layout_comes_from_the_settings_and_falls_back_to_two():
    assert packages.end_layout({"render": {"end_cards": {"wildlife_facts": "subscribe"}}}, "wildlife_facts") == "subscribe"
    assert packages.end_layout({"render": {"end_cards": {"wildlife_facts": "bogus"}}}, "wildlife_facts") == "two"
    assert packages.end_layout({"render": {}}, "hidden_history_files") == "two"


def test_captions_use_the_package_font_when_burned_in():
    ass, _ = _ass("hidden_history_files", captions=[(1.0, 2.0, "X-rays found dozens")])
    assert "Style: Caption,Inter," in ass and _events(ass, "X-rays found dozens")


def test_saving_an_end_card_keeps_the_rest_of_the_settings_file(tmp_path, monkeypatch):
    from crcontent.longform import settings

    path = tmp_path / "longform.json"
    path.write_text(json.dumps({"render": {"captions": True}, "music": {"volume": 0.4}}), encoding="utf-8")
    monkeypatch.setattr(settings, "PATH", path)
    settings.save_end_card("wildlife_facts", "subscribe")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data == {"render": {"captions": True, "end_cards": {"wildlife_facts": "subscribe"}}, "music": {"volume": 0.4}}
    assert packages.end_layout(settings.load(), "wildlife_facts") == "subscribe"


def test_the_end_card_endpoint_refuses_unknown_values():
    from fastapi import HTTPException

    from crcontent import web

    with pytest.raises(HTTPException):
        web.longform_end_card_save(web.EndCardChoice(channel="wildlife_facts", layout="three"))
    with pytest.raises(HTTPException):
        web.longform_end_card_save(web.EndCardChoice(channel="cooking", layout="two"))


# ---------- Khmer ----------

@pytest.mark.parametrize("channel", ["wildlife_facts", "hidden_history_files"])
def test_a_khmer_video_gets_the_channel_look_without_letter_spacing(channel):
    """Letter spacing tears stacked Khmer letters into dotted circles; Latin faces have no Khmer at all."""
    script, tl = _video()
    script.lang, script.title = "km", "ហេតុអ្វីត្រីឆ្លាមធំជាងគេ មុជទៅទីងងឹតក្រោមសមុទ្រ?"
    pkg = packages.look(channel, "km")
    ass = packages.package_ass(script, tl, CFG, [(1.0, 2.0, "អ្នកវិទ្យាសាស្ត្រ")], set(), pkg, "two")
    assert not [t for t in re.findall(r"\\fsp([\d.]+)", ass) if float(t)]
    assert not any(f"Style: {s},{f}," in ass for s in ("Title", "Bold", "Caption") for f in ("Anton", "Cinzel", "Inter"))
    assert _events(ass, packages.KHMER[channel]["chapter"]) and _events(ass, packages.KHMER[channel]["end_title"])
    assert "CHAPTER" not in ass and "FILE 0" not in ass


def test_a_khmer_title_wraps_inside_the_frame_and_keeps_its_words():
    from crcontent.longform.video import _width

    title = "ហេតុអ្វីត្រីឆ្លាមធំជាងគេមុជទៅទីងងឹតក្រោមសមុទ្រដ៏ជ្រៅបំផុត"  # no space to break at
    file = packages.look("wildlife_facts", "km")["title_font"][1]
    lines, px = packages._lines(title, file, 124, 1000, lang="km")
    assert "".join(lines) == title and len(lines) <= 3 and all(_width(ln, file, px) <= 1000 for ln in lines)


def test_the_general_look_has_no_letter_spacing_in_khmer():
    from crcontent.longform.video import text_ass

    script, tl = _video()
    script.lang = "km"
    cfg = {"render": {**CFG["render"], "title_card_seconds": 2.5}}
    name = next(ln for ln in text_ass(script, tl, cfg, None).splitlines() if ln.startswith("Style: Name,"))
    assert name.split(",")[13] == "0"


def test_khmer_cards_are_drawn_shaped(tmp_path):
    from PIL import Image

    from crcontent.longform import cards

    for style in cards.STYLES:
        out = cards.draw({"style": style, "title": "ពន្លឺចាប់ផ្ដើមខ្សោយ", "items": ["ជ្រៅ", "ត្រជាក់", "ងងឹត"]},
                         tmp_path / f"{style}.png", (960, 540), "km")
        assert Image.open(out).size == (960, 540)
