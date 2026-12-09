"""Milestone 3: footage per planned shot, user files first, checked for subject and action, with plain warnings."""
import json
from types import SimpleNamespace

import pytest
from PIL import Image

from crcontent import director_plan, drafts, shot_footage
from crcontent.longform import footage as lf

CFG = {"footage": {"sources": ["pexels"], "by_kind": {"species": ["pexels", "commons"]}, "check_subject": True}}


def make_plan(fmt="short"):
    plan = director_plan.from_scenes("Ravens", fmt, "en", "cinematic_wildlife", [
        {"narration": "Ravens can bend wire into a hook to get food.", "visual_query": "raven wire"},
        {"narration": "They live almost everywhere.", "visual_query": "raven"},
    ])
    plan.shots[0] = plan.shots[0].model_copy(update={
        "subject": "Common raven", "action": "bending a wire into a hook", "evidence": "exact_action",
        "footage_queries": ["raven bending wire hook", "raven close up"], "camera": director_plan.Camera(movement="tracking")})
    plan.shots[1] = plan.shots[1].model_copy(update={"subject": "Common raven", "footage_queries": ["raven perched"]})
    return plan


def item(i, kind="video", duration=10, width=2160, height=3840):
    return {"source": "pexels", "id": i, "kind": kind, "url": f"https://x/{i}", "thumb": f"https://x/{i}.jpg",
            "page": f"https://pexels/{i}", "author": "A", "licence": "Pexels License", "licence_url": "https://l",
            "duration": duration, "width": width, "height": height}


class Vision:
    """Fake Gemini: scores by the clip id, as given in `scores` {id: (subject, action, quality)}."""

    def __init__(self, scores):
        self.scores, self.calls = scores, []
        outer = self

        class messages:
            @staticmethod
            def create(**kw):
                import base64
                import io

                content = kw["messages"][0]["content"]
                outer.calls.append(content[1]["text"])
                cid = Image.open(io.BytesIO(base64.b64decode(content[0]["source"]["data"]))).width - 100
                s, a, q = outer.scores[cid]
                body = json.dumps({"subject": s, "action": a, "quality": q, "problem": "" if s >= 7 else "a crow"})
                return SimpleNamespace(content=[SimpleNamespace(type="text", text=body)])

        self.beta = SimpleNamespace(messages=messages)


@pytest.fixture
def stock(tmp_path, monkeypatch):
    """Searches return `results[query]`; downloads write a tiny picture named after the id."""
    results = {}
    vision = Vision({})

    def fetch(it):
        path = tmp_path / f"clip-{it['id']}.jpg"
        Image.new("RGB", (100 + it["id"], 32), "gray").save(path)  # the width tells the fake Gemini which clip
        return path

    monkeypatch.setattr(lf, "search", lambda q, *a, **k: list(results.get(q, [])))
    monkeypatch.setattr(lf, "fetch", fetch)
    # these tests are about matching: every download measures as clean (technical() has its own tests)
    monkeypatch.setattr(shot_footage, "technical", lambda path, fmt: director_plan.Technical(crop_scale=1.0))
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    return SimpleNamespace(results=results, vision=vision)


def test_exact_action_beats_a_pretty_subject_only_clip(stock):
    stock.results["raven bending wire hook"] = [item(1), item(2)]
    stock.results["raven perched"] = [item(3, kind="photo")]
    stock.vision.scores = {1: (9, 3, 10), 2: (8, 8, 6), 3: (8, 0, 7)}
    plan = shot_footage.find(make_plan(), None, CFG, client=stock.vision)
    first, second = plan.shots
    assert first.footage.raw["id"] == 2 and first.footage.match == "exact"  # the action, not the prettier clip
    assert [c.raw["id"] for c in first.candidates] == [1] and first.candidates[0].match == "subject_only"
    assert first.footage.licence == "Pexels License" and first.footage.page and first.footage.file
    asked = [c for c in stock.vision.calls if "Doing exactly this" in c]
    assert len(asked) == 2 and len(stock.vision.calls) == 3  # the action is asked only for the shot that needs it
    assert second.footage.match == "good"
    assert not first.warnings


def test_wrong_subject_is_never_used_and_missing_is_explained(stock):
    stock.results["raven bending wire hook"] = [item(1)]
    stock.results["raven close up"] = [item(2)]
    stock.vision.scores = {1: (2, 0, 9), 2: (8, 2, 8)}  # a crow; then a raven not using a tool
    plan = shot_footage.find(make_plan(), None, CFG, ["shot-001-1"], client=stock.vision)
    shot = plan.shots[0]
    assert shot.footage.raw["id"] == 2 and shot.footage.match == "subject_only"
    assert any("not the stated action" in w for w in shot.warnings)
    assert all(c.raw["id"] != 1 for c in shot.candidates)  # the crow isn't even offered
    assert plan.shots[1].footage is None  # not asked for

    stock.results.clear()
    plan = shot_footage.find(make_plan(), None, CFG, client=stock.vision)
    assert plan.shots[0].footage is None and "add your own file named shot-001-1.mp4" in plan.shots[0].warnings[0]
    assert any("have no footage" in w for w in plan.warnings)


def test_own_files_come_first(stock, tmp_path):
    media = tmp_path / "media"
    media.mkdir()
    (media / "shot-001-1.mp4").write_bytes(b"x")
    (media / "scene-02.jpg").write_bytes(b"x")  # the long-video convention, for a scene's first shot
    stock.results["raven perched"] = [item(3)]
    plan = shot_footage.find(make_plan(), media, CFG, client=stock.vision)
    assert [s.footage.source for s in plan.shots] == ["own", "own"] and not stock.vision.calls
    assert plan.shots[1].footage.kind == "photo"


def test_quality_warnings_and_no_reuse(stock, monkeypatch):
    # clip 4 is 1920 x 1080: a 9:16 frame crops it and enlarges it 1.78x
    monkeypatch.setattr(shot_footage, "technical",
                        lambda path, fmt: director_plan.Technical(crop_scale=1.78 if path.stem == "clip-4" else 1.0))
    stock.results["raven bending wire hook"] = [item(1, kind="photo")]
    stock.results["raven perched"] = [item(1, kind="photo"), item(4, duration=1, width=1920, height=1080)]
    stock.vision.scores = {1: (9, 9, 8), 4: (9, 0, 8)}
    plan = shot_footage.find(make_plan(), None, CFG, client=stock.vision)
    first, second = plan.shots
    assert first.footage.raw["id"] == 1 and any("still photo can't be a tracking" in w for w in first.warnings)
    assert second.footage.raw["id"] == 4  # the same photo isn't used twice
    assert any("loops" in w for w in second.warnings) and any("soft" in w for w in second.warnings)


def test_without_gemini_it_picks_and_says_unchecked(stock, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    stock.results["raven bending wire hook"] = [item(1)]
    stock.results["raven perched"] = [item(2)]
    plan = shot_footage.find(make_plan(), None, CFG)
    assert [s.footage.match for s in plan.shots] == ["unchecked", "unchecked"]
    assert "Not checked" in plan.shots[0].warnings[0]


def test_locked_shots_keep_their_footage_and_pick_swaps(stock):
    stock.results["raven bending wire hook"] = [item(1), item(2)]
    stock.results["raven perched"] = [item(3)]
    stock.vision.scores = {1: (9, 9, 9), 2: (8, 6, 6), 3: (8, 0, 8)}
    plan = shot_footage.find(make_plan(), None, CFG, client=stock.vision)
    assert plan.shots[0].footage.raw["id"] == 1
    swapped = shot_footage.pick(plan, "shot-001-1", 0)
    assert swapped.shots[0].footage.raw["id"] == 2 and swapped.shots[0].locked
    assert swapped.shots[0].candidates[0].raw["id"] == 1
    again = shot_footage.find(swapped, None, CFG, client=stock.vision)
    assert again.shots[0].footage.raw["id"] == 2
    with pytest.raises(IndexError):
        shot_footage.pick(plan, "shot-001-1", 9)


def test_variety_warnings():
    plan = make_plan()
    plan.shots = [plan.shots[0].model_copy(update={"id": f"shot-001-{k}", "shot_type": "close_up"}) for k in range(1, 4)]
    assert any("Three close up shots in a row" in w for w in shot_footage.plan_warnings(plan))


def test_cancel_stops_between_shots(stock):
    stock.results["raven bending wire hook"] = [item(1)]
    stock.vision.scores = {1: (9, 9, 9)}
    plan = shot_footage.find(make_plan(), None, CFG, cancelled=lambda: True, client=stock.vision)
    assert all(s.footage is None for s in plan.shots) and not stock.vision.calls


# ---------- API ----------

@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from crcontent import web

    monkeypatch.setattr(drafts, "DRAFTS_DIR", tmp_path / "drafts")
    monkeypatch.setattr(web, "_plan_media", lambda kind, ref: tmp_path / "media" / ref)
    ran = []

    def run_now(fn, *args):  # run the job inline, so the test sees its result
        ran.append(args)
        fn(*args)

    monkeypatch.setattr(web.footage_pool, "submit", run_now)
    monkeypatch.setattr(web.renderer, "submit", lambda fn, *a: None)
    c = TestClient(web.app)
    c.ran = ran
    return c


def test_footage_api(client, stock, monkeypatch):
    from crcontent.longform import settings as lsettings
    from crcontent.script import VideoScript
    from crcontent import web

    monkeypatch.setattr(lsettings, "load", lambda: CFG)
    import crcontent.script as script_mod

    monkeypatch.setattr(script_mod, "make_client", lambda: stock.vision)
    stock.results["raven bending wire hook"] = [item(1), item(2)]
    stock.results["raven perched"] = [item(3)]
    stock.vision.scores = {1: (9, 9, 9), 2: (8, 8, 7), 3: (8, 0, 8)}
    script = VideoScript(title="Ravens", scenes=[{"narration": "a", "visual_query": "b"}], caption="", hashtags=[])
    draft_id = drafts.create(drafts.Draft(script=script, plan=make_plan()))[0]

    r = client.post(f"/api/plans/draft/{draft_id}/footage", json={})
    assert r.status_code == 200, r.text
    assert web.jobs[r.json()["id"]]["status"] == "done"
    plan = client.get(f"/api/plans/draft/{draft_id}").json()
    assert plan["shots"][0]["footage"]["match"] == "exact" and plan["media_folder"].endswith(draft_id)

    # an edit from the editor can't wipe the footage
    edited = {**plan, "shots": [{**plan["shots"][0], "footage": None, "visual_description": "mine", "locked": True},
                                plan["shots"][1]]}
    saved = client.put(f"/api/plans/draft/{draft_id}", json=edited).json()
    assert saved["shots"][0]["footage"]["match"] == "exact" and saved["shots"][0]["visual_description"] == "mine"

    r = client.post(f"/api/plans/draft/{draft_id}/shots/shot-001-1/pick", json={"index": 0})
    assert r.status_code == 200 and r.json()["shots"][0]["footage"]["raw"]["id"] == 2
    assert client.post(f"/api/plans/draft/{draft_id}/shots/shot-001-1/pick", json={"index": 7}).status_code == 400
    assert client.post(f"/api/plans/draft/{draft_id}/shots/nope/pick", json={"index": 0}).status_code == 404
    assert client.post(f"/api/plans/draft/{draft_id}/footage", json={"shots": ["nope"]}).status_code == 400


def test_searches_drop_format_words_and_end_with_the_subject():
    shot = director_plan.Shot(id="shot-001-1", scene_id="scene-001", subject="Common octopus (Octopus vulgaris)",
                              footage_queries=["octopus swimming coral reef vertical", "octopus 4K close up"])
    assert shot_footage.queries(shot) == ["octopus swimming coral reef", "octopus close up", "Common octopus",
                                          "Octopus vulgaris"]  # the scientific name last (Commons, iNaturalist)


def test_the_shot_brief_widens_the_searches():
    """Visual intelligence Phase 2 (6.1): the exact action, then the period or habitat, then the plain name."""
    hagfish = director_plan.Shot(id="s", scene_id="c", subject="Pacific hagfish (Eptatretus stoutii)",
                                 action="releasing slime", evidence="exact_action", location_or_habitat="deep sea",
                                 footage_queries=["hagfish slime"])
    assert shot_footage.queries(hagfish) == ["hagfish slime", "Pacific hagfish releasing slime", "Pacific hagfish deep sea",
                                             "Pacific hagfish", "Eptatretus stoutii"]
    subject_only = hagfish.model_copy(update={"evidence": "subject", "location_or_habitat": "", "period": "1918"})
    assert "Pacific hagfish releasing slime" not in shot_footage.queries(subject_only)  # no action claimed: not searched
    assert "Pacific hagfish 1918" in shot_footage.queries(subject_only)
    many = hagfish.model_copy(update={"footage_queries": [f"q{i}" for i in range(9)]})
    assert len(shot_footage.queries(many)) == shot_footage.MAX_QUERIES


def test_a_shot_records_what_was_searched_where(stock, monkeypatch):
    """Every query and library a shot's search used is kept on the shot, including libraries that were skipped."""
    plan = make_plan()
    def search(query, libs, width, length, log, portrait, report):
        report.append({"query": query, "source": libs[0], "found": 0, "note": ""})
        return []

    monkeypatch.setattr(lf, "search", search)
    out = shot_footage.find(plan, None, {**CFG, "footage": {**CFG["footage"], "check_subject": False}}, log=lambda m: None)
    shot = out.shots[1]
    assert shot.footage is None and [(s.query, s.source) for s in shot.searches] == [("raven perched", "pexels"),
                                                                                    ("Common raven", "pexels")]


def test_junk_searches_offer_no_unchecked_alternatives(stock):
    stock.results["raven perched"] = [item(5), item(6), item(7), item(8), item(9)]
    stock.vision.scores = {5: (0, 0, 8), 6: (1, 0, 8), 7: (0, 0, 2)}  # a burger, bacon, a beach
    plan = shot_footage.find(make_plan(), None, CFG, ["shot-002-1"], client=stock.vision)
    assert plan.shots[1].footage is None and plan.shots[1].candidates == []


def test_footage_cases_keep_todays_match_rules():
    """Visual intelligence test set: known situations (look-alikes, missing action, wrong period, a borderline subject,
    a blurry clip) get the match and quality label in tests/fixtures/footage_cases.json."""
    from pathlib import Path

    cases = json.loads((Path(__file__).parent / "fixtures" / "footage_cases.json").read_text(encoding="utf-8"))["cases"]
    for c in cases:
        shot = director_plan.Shot(id="s", scene_id="c", **c["shot"])
        assert shot_footage.match_of(shot, c["verdict"]) == c["now"], c["id"]
        f = shot_footage._scored(director_plan.Footage(source="commons", kind="video"), shot, c["verdict"])
        assert f.specificity_score == c["verdict"].get("specific"), c["id"]
        if "quality" in c:
            assert shot_footage.quality_label(director_plan.Technical(crop_scale=1.0), c["verdict"]["quality"], False)[0]                 == c["quality"], c["id"]


def test_technical_check_measures_and_labels(tmp_path):
    """Visual intelligence Phase 3 (7): FFprobe/FFmpeg measure a file; a broken one is rejected, a soft one is for
    review (never rejected when it's archive material), a small one is flagged for its crop enlargement."""
    from PIL import ImageDraw, ImageFilter

    sharp = Image.new("RGB", (1200, 2000), "gray")
    d = ImageDraw.Draw(sharp)
    for x in range(0, 1200, 24):
        d.line((x, 0, x, 2000), fill="white", width=3)
    sharp.save(tmp_path / "sharp.jpg")
    sharp.filter(ImageFilter.GaussianBlur(14)).save(tmp_path / "soft.jpg")
    (tmp_path / "broken.mp4").write_bytes(b"not a video")

    t = shot_footage.technical(tmp_path / "sharp.jpg", "short")
    assert (t.decode_error, t.crop_scale) == ("", 0.96) and t.sharpness is not None and t.exposure is not None
    assert shot_footage.quality_label(t, 8, False) == ("excellent", [])
    broken = shot_footage.technical(tmp_path / "broken.mp4", "short")
    assert broken.decode_error and shot_footage.quality_label(broken, None, False)[0] == "reject"
    soft = shot_footage.technical(tmp_path / "soft.jpg", "short")
    if soft.sharpness is not None:  # blurdetect needs FFmpeg 5.1+
        label, notes = shot_footage.quality_label(soft, None, False)
        assert label in ("review", "reject") and "blurry" in notes[0]
        assert shot_footage.quality_label(soft, None, True)[0] == "review"  # an old archive scan is never rejected for it
    small = director_plan.Technical(crop_scale=2.4)
    assert shot_footage.quality_label(small, 8, False)[0] == "review"
    assert shot_footage.quality_label(director_plan.Technical(crop_scale=1.0), 8, False, crop=2)[0] == "review"


def test_a_broken_download_is_never_sent_to_the_check(stock, monkeypatch):
    plan = make_plan()
    stock.results["raven perched"] = [item(5)]
    monkeypatch.setattr(shot_footage, "technical", lambda path, fmt: director_plan.Technical(decode_error="no picture stream"))
    out = shot_footage.find(plan, None, CFG, shot_ids=["shot-002-1"], client=stock.vision, log=lambda m: None)
    assert out.shots[1].footage is None and stock.vision.calls == []


def test_the_check_reports_moment_crop_confidence_and_what_it_saw(tmp_path):
    """The check is asked about look-alikes and required objects, and its answer says when the action shows, whether
    a vertical crop keeps it and how sure it is; the edit starts just before that moment."""
    clip = tmp_path / "clip.jpg"
    Image.new("RGB", (64, 64), "gray").save(clip)
    asked = []

    class Client:
        class beta:
            class messages:
                @staticmethod
                def create(**kw):
                    asked.append(kw["messages"][0]["content"][1]["text"])
                    body = {"subject": 9, "action": 8, "quality": 7, "specific": 8, "moment": 4, "crop": 9, "confidence": 4,
                            "problem": "", "seen": "a raven bends a wire with its beak"}
                    return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(body))])

    shot = director_plan.Shot(id="s", scene_id="c", subject="Common raven", action="bending a wire", evidence="exact_action",
                              subject_identity="shaggy throat, wedge tail", required_objects=["wire"])
    v = shot_footage.look(clip, shot, Client, portrait=True)
    assert "shaggy throat, wedge tail" in asked[0] and "It must also show: wire" in asked[0]
    assert (v["crop"], v["confidence"], v["specific"], v["moment"]) == (9, 0.4, 8, None)  # a photo has no moment
    assert shot_footage.look(clip, shot, Client, portrait=True) == v and len(asked) == 1  # cached by the brief
    assert (tmp_path / "clip.check.jpg").exists()  # the frames the verdict is about

    f = shot_footage._scored(director_plan.Footage(source="pixabay", kind="video", duration=12), shot, {**v, "moment": 4})
    assert f.match == "exact" and f.action_start == 6.0 and f.explanation.startswith("a raven")  # moment 4 of 6: 7 s
    shot.footage = f
    assert any("wasn't sure (40%)" in w for w in shot_footage.warnings_for(shot, "short"))


def test_footage_library_records_finds_and_warns_on_reuse(tmp_path):
    """Visual intelligence Phase 4 (10): an approved clip keeps its whole record and uses; it's found again by the
    subject's words; another project's recent use is a warning, never a block."""
    from crcontent import footage_library

    clip = tmp_path / "pixabay-video-9.mp4"
    clip.write_bytes(b"x" * 100)
    f = director_plan.Footage(source="pixabay", kind="video", file=str(clip), licence="Pixabay Content License",
                              page="https://pixabay/9", raw={"source": "pixabay", "id": 9, "kind": "video", "url": "u"},
                              match="exact", subject_score=9, quality_label="good", query="raven wire")
    shot = director_plan.Shot(id="shot-001-1", scene_id="scene-001", subject="Common raven (Corvus corax)",
                              action="bending a wire")
    footage_library.record(f, shot, "draft/a")
    footage_library.record(f, shot, "draft/a")  # the same use again: kept once
    e = footage_library._load()["pixabay-video-9"]
    assert e["footage"]["licence"] == "Pixabay Content License" and e["footage"]["subject_score"] == 9 and e["hash"]
    assert len(e["uses"]) == 1 and {"common", "raven", "bending", "wire"} <= set(e["tags"])
    found = footage_library.search(director_plan.Shot(id="s", scene_id="c", subject="Common raven", action="flying"))
    assert [m["id"] for m in found] == [9] and found[0]["library"]
    assert footage_library.search(director_plan.Shot(id="s", scene_id="c", subject="Carrion crow")) == []
    assert footage_library.reuse_note(f, "draft/a") == ""  # its own project
    assert "1 other project" in footage_library.reuse_note(f, "draft/b")
    footage_library.record(director_plan.Footage(source="own", kind="video", file=str(clip)), shot, "draft/a")
    assert len(footage_library._load()) == 1  # your own files stay in their project


def test_a_library_clip_comes_first_and_is_still_checked(stock):
    from crcontent import footage_library

    plan = make_plan()
    # the stock libraries have nothing for this shot: only the library can answer
    old = director_plan.Footage(source="pexels", kind="video", file=str(lf.fetch(item(6))),
                                raw={k: v for k, v in item(6).items()}, match="good")
    footage_library.record(old, plan.shots[1], "draft/old")
    stock.vision.scores = {6: (9, 0, 8)}
    out = shot_footage.find(plan, None, CFG, shot_ids=["shot-002-1"], client=stock.vision, log=lambda m: None,
                            project="draft/new")
    shot = out.shots[1]
    assert shot.footage.raw["id"] == 6 and shot.footage.match == "good" and len(stock.vision.calls) == 1  # re-checked
    assert shot.searches[0].source == "your library" and shot.footage.query == shot_footage.LIBRARY
    assert any("other project" in w for w in shot.warnings)  # draft/old used it today


def test_your_own_clip_for_a_shot(client, stock, monkeypatch, tmp_path):
    from crcontent import web
    from crcontent.script import VideoScript

    monkeypatch.setattr(web, "_plan_media", lambda kind, ref: tmp_path / "media")
    script = VideoScript(title="Ravens", scenes=[{"narration": "a", "visual_query": "b"}], caption="", hashtags=[])
    draft_id = drafts.create(drafts.Draft(script=script, plan=make_plan()))[0]
    url = f"/api/plans/draft/{draft_id}/shots/shot-001-1/own"
    r = client.post(url, files={"file": ("mine.mp4", b"video bytes", "video/mp4")})
    assert r.status_code == 200, r.text
    shot = r.json()["shots"][0]
    assert shot["footage"]["match"] == "own" and shot["locked"] and (tmp_path / "media" / "shot-001-1.mp4").exists()
    r = client.post(url, files={"file": ("mine.jpg", b"jpg bytes", "image/jpeg")})  # a newer file replaces it
    assert sorted(p.name for p in (tmp_path / "media").iterdir()) == ["shot-001-1.jpg"]
    assert client.post(url, files={"file": ("x.exe", b"no", "application/octet-stream")}).status_code == 400
    assert client.post(f"/api/plans/draft/{draft_id}/shots/..%2Fevil/own",
                       files={"file": ("a.mp4", b"v", "video/mp4")}).status_code in (400, 404)


def test_the_new_footage_steps_can_be_switched_off(stock, monkeypatch):
    """Visual intelligence Phase 6 rollout: footage.technical_check and footage.library (on by default) turn the
    pre-check and the library search off."""
    from crcontent import footage_library

    measured = []
    monkeypatch.setattr(shot_footage, "technical", lambda path, fmt: measured.append(path) or director_plan.Technical(crop_scale=1.0))
    monkeypatch.setattr(footage_library, "search", lambda shot, limit=4: (_ for _ in ()).throw(AssertionError("searched")))
    stock.results["raven perched"] = [item(3)]
    stock.vision.scores = {3: (8, 0, 8)}
    off = {"footage": {**CFG["footage"], "technical_check": False, "library": False}}
    out = shot_footage.find(make_plan(), None, off, shot_ids=["shot-002-1"], client=stock.vision, log=lambda m: None)
    assert out.shots[1].footage.match == "good" and out.shots[1].footage.quality_label == "" and measured == []


def test_results_naming_the_subject_and_action_are_checked_first():
    shot = director_plan.Shot(id="s", scene_id="c", subject="Common raven (Corvus corax)", action="bending a wire into a hook",
                              evidence="exact_action")
    found = [
        {"source": "pixabay", "id": 1, "kind": "video", "tags": "crow, bird, city"},             # a look-alike
        {"source": "mixkit", "id": 2, "kind": "video"},                                          # says nothing
        {"source": "pexels", "id": 3, "kind": "video", "tags": "raven perched on a branch"},     # subject only
        {"source": "pexels", "id": 4, "kind": "photo", "tags": "raven bending wire hook"},       # a photo can't show it
        {"source": "pixabay", "id": 5, "kind": "video", "tags": "raven, bends, wire, hook, tool"},  # subject + action
    ]
    assert [m["id"] for m in shot_footage.by_relevance(found, shot)] == [5, 3, 2, 1, 4]
    assert shot_footage.relevance(found[0], shot) == 0.0 and shot_footage.relevance(found[1], shot) is None
    # a shot that needs only the subject: a well-tagged photo may come first
    still = shot.model_copy(update={"evidence": "subject"})
    assert shot_footage.by_relevance(found, still)[0]["id"] in (4, 5)


def test_stems_match_word_forms():
    assert {shot_footage._stem(w) for w in ("eating", "eats", "eat")} == {"eat"}
    assert shot_footage._stem("swimming") == shot_footage._stem("swims") == "swim"
    assert shot_footage._stem("butterflies") == "butterfly"
