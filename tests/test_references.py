from crcontent import references, shot_footage
from crcontent.director_plan import Scene, Shot

SCRIPT = """Octopus facts
Hook: Octopuses have three hearts.
Reference: BBC Earth octopus hunting
Body: They taste with their arms. https://example.com/arm.jpg
Ending: Follow for more.

References
https://youtube.com/watch?v=abc
"""


class Plan:
    def __init__(self):
        self.scenes = [Scene(id="s1", narration="Octopuses have three hearts."),
                       Scene(id="s2", narration="They taste with their arms."),
                       Scene(id="s3", narration="Follow for more.")]


def test_references_go_to_their_scene_and_the_block_to_all():
    plan = Plan()
    references.attach(plan, SCRIPT)
    yt = "https://youtube.com/watch?v=abc"
    assert plan.scenes[0].references == ["BBC Earth octopus hunting", yt]
    assert plan.scenes[1].references == ["https://example.com/arm.jpg", yt]
    assert plan.scenes[2].references == [yt]


def test_strip_keeps_only_the_voiceover():
    text = references.strip(SCRIPT)
    assert "Reference" not in text and "http" not in text and "youtube" not in text
    assert "They taste with their arms." in text and "Follow for more." in text


def test_a_matching_reference_beats_stock(monkeypatch, tmp_path):
    from PIL import Image

    pic = tmp_path / "ref.jpg"
    Image.new("RGB", (64, 64), "gray").save(pic)  # a real picture: references are measured like any download
    monkeypatch.setattr(references, "fetch", lambda ref, log=print: pic)
    monkeypatch.setattr(shot_footage, "look", lambda *a, **k: {"subject": 9, "action": 9, "quality": 8, "problem": ""})
    shot = Shot(id="s1-a", scene_id="s1", subject="octopus")
    got = shot_footage.from_references(shot, ["BBC Earth octopus"], True, None, False, [], print)
    assert got[0].source == "reference" and got[0].rights == "rights_unknown" and got[0].match in ("exact", "good")


class _Answer:
    """A requests.get answer: `kind` as its content-type, `body` as its bytes/text."""

    def __init__(self, kind, body=b""):
        self.headers, self.body = {"content-type": kind}, body
        self.text = body.decode(errors="ignore") if isinstance(body, bytes) else body

    def raise_for_status(self):
        pass

    def iter_content(self, n):
        yield self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_a_page_whose_address_ends_in_jpg_gives_its_picture_not_its_html(monkeypatch, tmp_path):
    """A wiki "File:...jpg" page is HTML: never saved under a picture's name. Its main picture (og:image) is used."""
    monkeypatch.setattr(references, "CACHE", tmp_path)
    page = '<html><meta property="og:image" content="https://upload.example/real.jpg"></html>'

    def get(url, **kw):
        return _Answer("text/html; charset=utf-8", page.encode()) if "wiki" in url else _Answer("image/jpeg", b"\xff\xd8jpeg")

    monkeypatch.setattr(references.requests, "get", get)
    got = references.fetch("https://en.wikipedia.org/wiki/File:Cymothoa_exigua.jpg", log=lambda m: None)
    assert got is not None and got.read_bytes() == b"\xff\xd8jpeg"
    monkeypatch.setattr(references.requests, "get", lambda url, **kw: _Answer("text/html", b"<html>no picture</html>"))
    assert references.fetch("https://example.com/page.jpg", log=lambda m: None) is None  # nothing usable: no file


def test_an_unusable_reference_file_is_never_a_shots_footage(monkeypatch, tmp_path):
    from crcontent import director_plan, shot_footage

    html = tmp_path / "e0fc.jpg"
    html.write_text("<!DOCTYPE html><html></html>", encoding="utf-8")  # cached before this fix
    monkeypatch.setattr(references, "fetch", lambda ref, log=print: html)
    shot = director_plan.Shot(id="shot-001-1", scene_id="scene-001", subject="tongue-eating louse")
    assert shot_footage.from_references(shot, ["https://x/a.jpg"], False, None, False, [], log=lambda m: None) == []


def test_a_cached_reference_is_never_its_own_check_frame(tmp_path, monkeypatch):
    """The checks write <key>.check.jpg beside a reference; taking that for the reference made <key>.check.check.jpg,
    and so on, until the name was too long for the rights list (a 500 on the Quality check)."""
    import hashlib

    from crcontent import references, rights

    monkeypatch.setattr(references, "CACHE", tmp_path)
    key = hashlib.sha1(b"https://example.org/a.jpg").hexdigest()[:16]
    (tmp_path / f"{key}.check.jpg").write_bytes(b"x")
    (tmp_path / f"{key}.jpg").write_bytes(b"x")
    assert references.fetch("https://example.org/a.jpg").name == f"{key}.jpg"
    long = rights._media_asset(f"cache/references/{key}{'.check' * 40}.jpg", 1)  # an old one still in a project
    assert len(long.id) <= 120 and long.id == rights._media_asset(f"cache/references/{key}{'.check' * 40}.jpg", 1).id


def test_each_cut_of_a_beat_gets_its_own_reference(monkeypatch, tmp_path):
    from PIL import Image

    from crcontent import director_plan
    from crcontent.longform import footage as lf

    def fetch(ref, log=print):
        pic = tmp_path / f"{ref[-5]}.jpg"
        Image.new("RGB", (64, 64), "gray").save(pic)
        return pic

    monkeypatch.setattr(references, "fetch", fetch)
    monkeypatch.setattr(shot_footage, "technical", lambda path, fmt: director_plan.Technical(crop_scale=1.0))
    monkeypatch.setattr(lf, "search", lambda *a, **k: [])
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    plan = director_plan.from_scenes("Frogs", "short", "en", "cinematic_wildlife",
                                     [{"narration": "Its blood hides in its liver.", "visual_query": "glass frog"}])
    plan.scenes[0].references = ["https://x/a.jpg", "https://x/b.jpg"]
    plan.shots.append(plan.shots[0].model_copy(update={"id": "shot-001-2"}))
    got = shot_footage.find(plan, None, {"footage": {"sources": ["pexels"]}})
    assert [s.footage.query for s in got.shots] == ["https://x/a.jpg", "https://x/b.jpg"]


def test_links_above_the_voiceover_belong_to_their_own_beat():
    text = ("Title: Glass frog\n\n[0–3s]\nFile: https://x/a.jpg\nVisual: Glass frog\nVoiceover: This frog hides its blood.\n\n"
            "[3–8s]\nFile: https://x/b.jpg\nFile: https://x/c.mp4\nVisual: Glass frog belly\n"
            "Voiceover: Its liver takes it in.\n\nHashtags: #frog\n")
    plan = Plan()
    plan.scenes = plan.scenes[:2]
    plan.scenes[0].narration, plan.scenes[1].narration = "This frog hides its blood.", "Its liver takes it in."
    references.attach(plan, text)
    assert plan.scenes[0].references == ["https://x/a.jpg"]
    assert plan.scenes[1].references == ["https://x/b.jpg", "https://x/c.mp4"]


def test_routine_format_uses_file_links_not_their_credit_pages():
    script = """Title: Octopus
[0–3s]
File: https://upload.wikimedia.org/a/one.jpg
Reference: https://commons.wikimedia.org/wiki/File:one.jpg
Visual: Octopus
Voiceover: Octopuses have three hearts.
[3–8s]
File: https://upload.wikimedia.org/b/two.mp4
File: https://upload.wikimedia.org/b/three.jpg
Reference: https://commons.wikimedia.org/wiki/File:two.mp4
Reference: https://commons.wikimedia.org/wiki/File:three.jpg
Voiceover: They taste with their arms.
"""
    plan = Plan()
    plan.scenes = plan.scenes[:2]
    references.attach(plan, script)
    assert plan.scenes[0].references == ["https://upload.wikimedia.org/a/one.jpg"]
    assert plan.scenes[1].references == ["https://upload.wikimedia.org/b/two.mp4", "https://upload.wikimedia.org/b/three.jpg"]


def test_a_commons_or_stock_file_link_keeps_its_licence(monkeypatch, tmp_path):
    from crcontent import commons, rights

    asked = []
    monkeypatch.setattr(commons, "file_record", lambda url: asked.append(url) or {
        "source": "commons", "licence": "CC BY-SA 4.0", "author": "Ann", "page": "https://commons.wikimedia.org/wiki/File:A.jpg"})
    pic, clip, other = tmp_path / "a.jpg", tmp_path / "b.mp4", tmp_path / "c.jpg"
    for p in (pic, clip, other):
        p.write_bytes(b"x")
    references.record("https://upload.wikimedia.org/wikipedia/commons/a/ab/A.jpg", pic)
    references.record("https://videos.pexels.com/video-files/1/1.mp4", clip)
    assert "CC BY-SA 4.0" in commons.credit(pic) and commons.site(clip) == "Pexels"
    assert shot_footage.LICENSED.search(rights.STOCK["pexels"][1])
    references.record("https://upload.wikimedia.org/wikipedia/commons/a/ab/A.jpg", pic)
    assert len(asked) == 1  # recorded once, never looked up again


def test_links_keep_balanced_brackets_and_filepath_links_get_a_licence(monkeypatch):
    from crcontent import commons

    link = "https://commons.wikimedia.org/wiki/Special:FilePath/Chopa_(Spondyliosoma_cantharus).jpg"
    assert [r for _, r in references.extract(f"See ({link}).")] == [link]
    asked = []

    class R:
        def json(self):
            return {"query": {"pages": {"1": {"imageinfo": [{"extmetadata": {"LicenseShortName": {"value": "CC BY 4.0"}}}]}}}}

    monkeypatch.setattr(commons.requests, "get", lambda *a, params, **k: asked.append(params["titles"]) or R())
    assert commons.file_record(link)["licence"] == "CC BY 4.0"
    assert asked == ["File:Chopa_(Spondyliosoma_cantharus).jpg"]


def test_noaa_links_are_recorded_as_public_domain(tmp_path):
    import json

    clip = tmp_path / "a.jpg"
    clip.write_bytes(b"x")
    references.record("https://s3.amazonaws.com/s3-east-testmedia-noaa.woc.noaa.gov/dam/Photos/legacy/pl23_fish9172.jpg", clip)
    assert json.loads(clip.with_suffix(".json").read_text())["licence"].startswith("Public domain")


def test_a_caption_that_repeats_the_hook_does_not_move_the_links():
    from crcontent.director_plan import from_scenes, script_cuts

    hook, rest = "One meerkat stops eating to watch the sky.", "Danger comes from the air."
    script = "\n".join(["# Why One Meerkat Stops Eating", f"Caption: {hook[:-1]}, on guard.", "",
                        "[0-4s]", "File: https://x.com/a.mp4", "File: https://x.com/b.mp4", f"Voiceover: {hook}", "",
                        "[4-10s]", "File: https://x.com/c.mp4", f"Voiceover: {rest}"])
    plan = from_scenes("T", "short", "en", "documentary", [
        {"narration": n, "visual_query": "meerkat", "on_screen_text": ""} for n in (hook, rest)])
    references.attach(plan, script)
    assert [s.references for s in plan.scenes] == [["https://x.com/a.mp4", "https://x.com/b.mp4"], ["https://x.com/c.mp4"]]
    assert len(script_cuts(plan).shots) == 3  # every scene has its files: no AI Director call
