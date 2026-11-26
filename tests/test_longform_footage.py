from crcontent.longform import cards, footage
from crcontent.longform.extras import _attributions, credits
from crcontent.longform.parse import Scene, Script


def _item(source, kind="photo", n=0, **kw):
    return {"source": source, "kind": kind, "id": n, "width": 1920, **kw}


def test_graphic_and_montage_scenes_are_told_apart_without_claude():
    assert footage.local_kind(Scene(1, 0, "Channel logo sting", "", "")) == "graphic"
    assert footage.local_kind(Scene(2, 0, "Split screen: Monet painting vs Picasso painting", "", "")) == "graphic"
    assert footage.local_kind(Scene(3, 0, "Recap montage of all 10 birds", "", "")) == "montage"
    assert footage.local_kind(Scene(4, 0, "Green heron standing at pond edge", "", "")) == "footage"
    assert footage.local_card(Scene(5, 0, "End screen with two video slots", "", ""))["style"] == "end"


def test_checks_are_spread_across_libraries():
    got = footage.spread([_item("pixabay", n=1), _item("pixabay", n=2), _item("inaturalist", n=3),
                          _item("commons", n=4)])
    assert [(m["source"], m["id"]) for m in got] == [("pixabay", 1), ("inaturalist", 3), ("commons", 4),
                                                     ("pixabay", 2)]


def test_rank_puts_long_enough_video_first_and_archive_clips_count_as_long_enough():
    sources = ["archive", "nasa", "commons"]
    short = _item("nasa", "video", duration=3)
    archive = _item("archive", "video")  # cut to the scene's length: no duration
    photo = _item("commons")
    got = sorted([photo, short, archive], key=lambda m: footage.rank(m, sources, 1920, 8.0))
    assert got == [archive, short, photo]


def test_a_card_for_a_graphic_scene_is_not_flagged_but_a_fallback_card_is():
    entry = {"subject": "", "query": "crowds watching tv", "kind": "graphic",
             "chosen": {"source": "card", "kind": "photo"}}
    assert footage.flags(entry, 5.0, (1920, 1080)) == []
    entry["kind"] = "archival"
    assert "nothing found really shows crowds watching tv" in footage.flags(entry, 5.0, (1920, 1080))[0]


def test_title_card_scenes_get_an_empty_card():
    scene = Scene(1, 0, "Kea in the mountains", "#5 KEA", "", rank=5, name="KEA")
    assert footage.plan_card({"card": {"style": "headline", "title": "Kea", "items": []}}, scene)["title"] == ""


def test_cards_draw_every_style(tmp_path):
    for style in cards.STYLES:
        out = cards.draw({"style": style, "title": "Brain power", "items": ["Parrot", "Monkey", "Crow"]},
                         tmp_path / f"{style}.png", (640, 360))
        assert out.exists() and out.stat().st_size > 0


def test_credits_name_the_new_libraries():
    script = Script("Moon", "moon", "en", [Scene(1, 0, "v", "", "")])
    entries = [{"scene": 1, "chosen": {"source": "inaturalist", "kind": "photo", "author": "A. Birder",
                                       "licence": "CC BY 4.0", "page": "https://www.inaturalist.org/observations/1",
                                       "licence_url": "", "file": "x.jpg"}},
               {"scene": 2, "chosen": {"source": "archive", "kind": "video", "author": "Internet Archive",
                                       "licence": "Public domain (Internet Archive)", "page": "p", "licence_url": "",
                                       "file": "y.mp4"}},
               {"scene": 3, "chosen": {"source": "card", "kind": "photo", "file": "card-03.png"}}]
    text = credits(script, entries, [])
    assert "on iNaturalist, CC BY 4.0" in text and "graphic card (made by the app)" in text
    lines = _attributions(entries)
    assert lines[0].startswith("Photo: A. Birder, CC BY 4.0, via iNaturalist")
    assert "Internet Archive" in lines[1]


def test_a_montage_credits_each_part_from_its_source_record(tmp_path):
    import json
    com = tmp_path / "abc.jpg"
    com.with_suffix(".json").write_text(json.dumps({"author": "G. L.", "licence": "CC BY-SA 4.0", "page": "https://c/f"}))
    inat = tmp_path / "inaturalist-photo-1.jpg"
    inat.with_suffix(".json").write_text(json.dumps({"source": "inaturalist", "kind": "photo", "author": "J. E.",
                                                     "licence": "CC BY 4.0", "page": "https://i/o"}))
    stock, own = tmp_path / "pixabay-video-9.mp4", tmp_path / "mine.mp4"  # no records
    parts = [str(p) for p in (com, inat, stock, own)]
    script = Script("Birds", "birds", "en", [Scene(1, 0, "v", "", "")])
    entries = [{"scene": 1, "chosen": {"source": "montage", "kind": "video", "file": parts[0], "parts": parts,
                                       "page": "", "author": "", "licence": "", "licence_url": ""}}]
    text = credits(script, entries, [])
    assert "montage of the video's other scenes" in text
    assert "by G. L. on Wikimedia Commons, CC BY-SA 4.0" in text and "by J. E. on iNaturalist, CC BY 4.0" in text
    assert "on Pixabay" in text and "mine.mp4" not in text.split("montage")[1]
    assert _attributions(entries) == ["Photo: G. L., CC BY-SA 4.0, via Wikimedia Commons (https://c/f)",
                                      "Photo: J. E., CC BY 4.0, via iNaturalist (https://i/o)",
                                      "Stock footage: Pixabay."]


def _libraries(monkeypatch, tmp_path, pixabay):
    """Pexels without a key, Pixabay answering with `pixabay(query, kind)`, Mixkit with one clip; no cache."""
    monkeypatch.setattr(footage, "SEARCH_CACHE", tmp_path)
    monkeypatch.setattr(footage, "_down", {})
    monkeypatch.setattr(footage.visuals, "pexels_key", lambda: "")
    monkeypatch.setattr(footage.visuals, "pixabay_key", lambda: "k")
    monkeypatch.setattr(footage, "_pixabay", lambda q, kind, w, portrait=False: pixabay(q, kind))
    monkeypatch.setattr(footage.visuals, "mixkit_search", lambda q, w, portrait=False: [
        {"source": "mixkit", "id": 1, "kind": "video", "duration": 9, "width": 1920, "height": 1080, "url": "u"}])
    monkeypatch.setattr(footage, "_cached", lambda key, fetch: fetch())


def test_a_missing_key_or_a_dead_library_never_stops_the_search(monkeypatch, tmp_path):
    """Visual intelligence Phase 2: Pexels without a key is skipped (and said so), a rate-limited library is skipped
    for COOLDOWN, the others still answer, and duplicates count once."""
    import requests

    calls = []

    def pixabay(q, kind):
        calls.append(kind)
        if q == "busy":
            err = requests.HTTPError("429")
            err.response = type("R", (), {"status_code": 429})()
            raise err
        clip = {"source": "pixabay", "id": 7, "kind": kind, "duration": 9, "width": 1920, "height": 1080, "url": "u"}
        return [clip, dict(clip)]  # the same clip twice

    _libraries(monkeypatch, tmp_path, pixabay)
    libs = ["pexels", "pixabay", "mixkit"]
    report = []
    found = footage.search("otter", libs, 1080, 5, log=lambda m: None, report=report)
    assert sorted(footage.key(m) for m in found) == ["mixkit-video-1", "pixabay-photo-7", "pixabay-video-7"]
    assert report[0] == {"query": "otter", "source": "pexels", "found": 0, "note": "no API key (add it in Settings)"}
    assert [r["found"] for r in report[1:]] == [4, 1]  # before de-duplication: what each library answered

    report = []
    assert [m["source"] for m in footage.search("busy", libs, 1080, 5, log=lambda m: None, report=report)] == ["mixkit"]
    assert "rate limited" not in report[1]["note"] and "skipped for 10 min" in report[1]["note"]
    n = len(calls)
    report = []
    footage.search("otter", libs, 1080, 5, log=lambda m: None, report=report)
    assert len(calls) == n and report[1]["note"].startswith("rate limited")  # not asked again while cooling down
    state = {s["source"]: s for s in footage.status(libs)}
    assert not state["pexels"]["available"] and not state["pixabay"]["available"] and state["mixkit"]["available"]
