"""A long-video script that links its own footage (Footage / Source / Sound columns) is used as written: no Gemini
plan, no Gemini check, each link a cut, its credit and sounds kept."""
import copy

from crcontent.longform import footage, settings
from crcontent.longform.parse import parse
from crcontent.longform.timing import Slot
from crcontent.longform.video import plan_sounds

SCRIPT = """# Ocean Survivors

| Time | Visual | On-screen Text | Voiceover | Footage | Source | Sound |
| --- | --- | --- | --- | --- | --- | --- |
| 0:00 | Hagfish in slime | "#1 HAGFISH" | The hagfish fills a shark's mouth. | https://upload.wikimedia.org/a/Hag.jpg https://cdn.pixabay.com/v/slime.mp4 | https://commons.wikimedia.org/wiki/File:Hag.jpg https://pixabay.com/videos/slime-1/ | impact |
| 0:08 | Reef at dusk | "" | The reef goes quiet. | | | water |
"""


def test_script_footage_is_used_without_gemini(tmp_path, monkeypatch):
    md = tmp_path / "ocean.md"
    md.write_text(SCRIPT, encoding="utf-8")
    script = parse(md)
    first, second = script.scenes
    assert len(first.files) == 2 and first.sources[1] == "https://pixabay.com/videos/slime-1/"
    assert first.sounds == ["impact"] and second.files == [] and second.sounds == ["water"]

    import crcontent.script as llm
    monkeypatch.setattr(llm, "make_client", lambda: (_ for _ in ()).throw(AssertionError("Gemini was called")))
    monkeypatch.setattr(footage, "check", lambda *a: (_ for _ in ()).throw(AssertionError("Gemini check")))
    plans = footage.plan_queries(script, log=lambda *_: None)
    assert plans[1]["query"] == "hagfish reef dusk"  # the chapter's animal + the Visual words

    files = {u: tmp_path / f"f{k}{'.mp4' if u.endswith('.mp4') else '.jpg'}" for k, u in enumerate(first.files)}
    for p in files.values():
        p.write_bytes(b"x")
    monkeypatch.setattr("crcontent.references.fetch", lambda url, log=print: files[url])
    stock = {"source": "pixabay", "kind": "video", "id": 9, "url": "u", "duration": 30}
    monkeypatch.setattr(footage, "search", lambda *a, **k: [dict(stock)])
    monkeypatch.setattr(footage, "fetch", lambda item: tmp_path / "stock.mp4")
    monkeypatch.setattr(footage, "_thumb", lambda *a, **k: None)
    cfg = copy.deepcopy(settings.DEFAULTS)
    cfg["footage"]["check_subject"] = False  # the stock scene: Gemini's own off-switch, not under test here
    slots = [Slot(1, 0, 8, 0, "a.mp3", 7), Slot(2, 8, 6, 8, "b.mp3", 5)]
    entries = footage.choose(script, plans, slots, tmp_path, tmp_path / "out", cfg, log=lambda *_: None)

    one = entries[0]
    assert one["chosen"]["parts"] == [str(files[u]) for u in first.files]
    assert one["chosen"]["page"] == first.sources[0] and one["credits"][0]["page"] == first.sources[1]
    assert any("no licence on record" in f for f in one["flags"])  # nothing recorded beside the stub files
    assert entries[1]["chosen"]["source"] == "pixabay"

    tl = type("TL", (), {"slots": slots})()
    placed = plan_sounds(entries, tl, 0.5)
    assert [round(at, 2) for _, at, _ in placed] == [0, 8]
