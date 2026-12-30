"""Style packs: each scene's graphic picked by its story beat, in one look."""
import sys
from types import SimpleNamespace

from crcontent import graphic_templates as gt
from crcontent import style_packs as sp
from crcontent.script import Clip, Scene, VideoScript


def script(*narrations, texts=None, clips=()):
    texts = texts or [""] * len(narrations)
    return VideoScript(title="Faster than a blink", caption="c", hashtags=[], clips=list(clips),
                       scenes=[Scene(narration=n, visual_query="q", on_screen_text=t) for n, t in zip(narrations, texts)])


SIX = ("A cuttlefish can vanish.", "How does it change colour if it's colour-blind?", "It takes 0.2 seconds.",
       "Its skin flashes stripes.", "It has 10 million colour cells.", "Its skin senses light by itself.")


def picks(out):
    return [(d["scene"], d["clip"]["template"]) for d in out["decisions"]]


def test_guessed_beats_give_each_scene_its_own_graphic_and_valid_props():
    out = sp.propose(script(*SIX, texts=["FASTER THAN A BLINK", "", "", "", "", ""]), None, [4, 5, 5, 5, 5, 8])
    assert [b["source"] for b in out["beats"]] == ["guess"] * 6 and out["notes"]
    assert picks(out) == [(0, "PaperHook"), (1, "PaperQuestion"), (2, "PaperFact"), (2, "PaperRip"), (3, "PaperRip"),
                          (4, "PaperFact"), (4, "PaperRip"), (5, "PaperAnswer"), (5, "WildlifePoster")]
    facts = [d["clip"]["props"]["shown"] for d in out["decisions"] if d["clip"]["template"] == "PaperFact"]
    assert facts == ["0.2", "10"]  # same beat, the scene's own number
    for d in out["decisions"]:
        assert gt.validate(d["clip"]["template"], d["clip"]["props"])[1] == []
    end = out["decisions"][-1]["clip"]
    assert end["start"] + end["duration"] == 32  # the end card fills the last seconds


def test_same_graphic_too_close_is_skipped_and_said():
    out = sp.propose(script(*SIX[:3], "It is 3 times faster.", SIX[5]), None, [4, 4, 3, 3, 6], end_card=False)
    assert [t for _, t in picks(out)].count("PaperFact") == 1
    assert "less than 8 s" in out["beats"][3]["skipped"]


def test_your_graphics_stay_and_block_the_spot():
    mine = Clip(id="m", track="graphics", start=0.5, duration=2, template="KineticTitle", props={})
    out = sp.propose(script(*SIX, clips=[mine]), None, [4, 5, 5, 5, 5, 8])
    assert (0, "PaperHook") not in picks(out) and out["beats"][0]["skipped"]


def test_history_pack_draws_figures_only_with_a_source_and_never_says_solved(monkeypatch):
    from crcontent import drawings
    monkeypatch.setattr(drawings, "make", lambda subject, reference=None, **_: "")  # no GPU in tests
    six = (*SIX[:5], "No one knows what happened to them.")
    out = sp.propose(script(*six, texts=["THE LIGHTHOUSE WENT DARK", "", "", "", "", ""]), None, [4, 5, 5, 5, 5, 8],
                     pack="history_paper")
    got = [t for _, t in picks(out)]
    assert got[0] == "HistHook" and "HistQuestion" in got and "HistEndCard" in got
    assert "HistEvidence" not in got and "no source" in out["beats"][2]["skipped"]  # no plan, so no source
    verdict = next(d["clip"]["props"] for d in out["decisions"] if d["clip"]["template"] == "HistVerdict")
    assert verdict["verdict"] == "Still unsolved"
    assert any("line drawing" in n for n in out["notes"])
    for d in out["decisions"]:
        assert gt.validate(d["clip"]["template"], d["clip"]["props"])[1] == [], d["clip"]["template"]


def test_the_drawing_reports_loading_then_each_step_with_the_time_left():
    said, now = [], iter([10.0, 12.0, 100.0]).__next__
    log, step = sp.drawing_status(lambda text, frac=None: said.append((text, frac)), clock=now)
    log("      loading IP-Adapter")
    log("      ! something else")
    step("drawing", 1, 20)
    step("drawing", 2, 20)
    step("drawing", 10, 20)
    step("drawing", 20, 20)
    assert [t for t, _ in said] == ["Line drawing: loading IP-Adapter…", "Line drawing: step 1 of 20",
                                    "Line drawing: step 2 of 20 · about 36 s left",
                                    "Line drawing: step 10 of 20 · about 2 min left", "Line drawing: step 20 of 20"]
    assert said[0][1] is None and said[-1][1] == sp.DRAWING_PART


def test_drawing_takes_the_word_timing_model_off_the_gpu(monkeypatch):
    from crcontent import align, imagegen
    monkeypatch.setattr(align, "_model", object())
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=SimpleNamespace(empty_cache=lambda: None)))
    monkeypatch.setattr(imagegen, "_pipe", "warm")
    monkeypatch.setattr(imagegen, "_pipe_style", "flat")
    monkeypatch.setattr(imagegen, "device", lambda: "mps")
    imagegen._load("flat")
    assert align._model is not None  # not on the GPU there: kept for the next voiceover
    monkeypatch.setattr(imagegen, "device", lambda: "cuda")
    assert imagegen._load("flat") == "warm"
    assert align._model is None


def test_a_drawing_step_is_told_its_phase_and_a_broken_one_never_stops_the_picture():
    from crcontent import imagegen
    said, pipe = [], SimpleNamespace(num_timesteps=20)
    imagegen._guidance_until(0.6, [], "detail", lambda *a: said.append(a))(pipe, 0, None, {})
    imagegen._guidance_until(0.6, [], "detail", lambda *a: 1 / 0)(pipe, 0, None, {})
    assert said == [("detail", 1, 20)]


def test_the_drawing_copies_the_videos_own_photo_of_the_subject(tmp_path):
    from PIL import Image
    map_, face = tmp_path / "map.jpg", tmp_path / "face.jpg"
    for f in (map_, face):
        Image.new("RGB", (8, 8)).save(f)
    s = VideoScript(title="t", caption="c", hashtags=[], scenes=[
        Scene(narration="Denmark, 1950.", visual_query="map of denmark", media=str(map_)),
        Scene(narration="His face was calm.", visual_query="tollund man head", media=str(face)),
        Scene(narration="x", visual_query="bog", media=str(tmp_path / "gone.jpg"))])
    assert sp.subject_photo(s, "Tollund Man") == face
    assert sp.subject_photo(s, "Grauballe Man") == map_  # nothing names it: the first picture
    assert sp.subject_photo(script("a"), "Tollund Man") is None


def test_ink_keeps_the_strokes_as_white_lines_on_clear():
    from PIL import Image, ImageDraw
    from crcontent import drawings
    im = Image.new("RGB", (200, 200), "white")
    ImageDraw.Draw(im).line((20, 100, 180, 100), fill="black", width=6)
    out = drawings.ink(im)
    assert out.mode == "RGBA" and out.getpixel((100, 100))[3] > 200 and out.getpixel((100, 20))[3] == 0


def test_beat_lines_and_pack_names():
    assert sp.parse_beat("question 60 | Why was the clock stopped?") == {
        "phase": "setup", "beat_role": "curiosity_gap", "tension": 60, "viewer_question": "Why was the clock stopped?"}
    assert sp.parse_beat("Mini payoff")["beat_role"] == "mini_payoff" and sp.parse_beat("dance") is None
    assert sp.pack_name("History Paper") == sp.pack_name("history_paper") == "history_paper" and sp.pack_name("none") == ""


def test_a_long_video_gets_no_hook_page_rip_or_end_card_and_skips_chapter_cards():
    out = sp.propose(script(*SIX, texts=["", "", "#1 CUTTLEFISH", "", "", ""]), None, [4, 5, 5, 5, 5, 8], wide=True)
    got = picks(out)
    assert not {t for _, t in got} & {"PaperHook", "PaperRip", "WildlifePoster"}
    assert (2, "PaperFact") not in got  # the chapter card holds the start of scene 3


def test_a_long_video_keeps_graphics_off_its_end_screen():
    lengths = [9.0] * len(SIX)  # 54 s: the end screen holds the last 15 s
    out = sp.propose(script(*SIX), None, lengths, wide=True)
    assert all(d["clip"]["start"] + d["clip"]["duration"] <= 54 - 15 for d in out["decisions"] if "clip" in d)


def test_the_wildlife_end_card_asks_the_captions_question():
    s = script(*SIX)
    s.caption = "Crows hold funerals. Would a crow remember your face?"
    out = sp.propose(s, None, [9.0] * len(s.scenes))
    poster = next(d for d in out["decisions"] if d["clip"]["template"] == "WildlifePoster")["clip"]["props"]
    assert poster["body"] == "Would a crow remember your face?" and poster["footer"] == "Follow for more"


def test_clues_are_numbered_and_a_banner_is_never_cut_mid_phrase(monkeypatch):
    roles = ["pattern_interrupt", "mini_payoff", "stakes", "mini_payoff", "stakes", "mini_payoff"]
    monkeypatch.setattr(sp, "beats", lambda s, p: [{"phase": sp.PHASE_OF[r], "role": r, "tension": 50, "question": "",
                                                     "source": "plan"} for r in roles])
    texts = ["", "Grief?", "Its neighbours learn the face too", "A warning", "Seen = eaten", "A lesson"]
    out = sp.propose(script(*(["It moves."] * 6), texts=texts), None, [10] * 6, end_card=False)
    clues = [d["clip"]["props"]["label"] for d in out["decisions"] if d["clip"]["template"] == "PaperClue"]
    assert clues == ["Clue 1", "Clue 2", "Clue 3"]
    banners = [d["clip"]["props"]["text"] for d in out["decisions"] if d["clip"]["template"] == "PaperBanner"]
    assert banners == ["Seen = eaten"]  # the 33-character line gets no banner rather than "...learn the"


def test_style_pack_endpoint_runs_as_a_job_with_its_plan_as_result():
    import time

    from fastapi.testclient import TestClient

    from crcontent import web

    c = TestClient(web.app)
    assert c.post("/api/style/pack", json={"script": script("a").model_dump(), "lengths": [3], "pack": "nope"}).status_code == 400
    job = c.post("/api/style/pack", json={"script": script("a").model_dump(), "lengths": [0], "draft": ""}).json()["id"]
    for _ in range(100):
        j = c.get(f"/api/jobs/{job}").json()
        if j["status"] != "running":
            break
        time.sleep(0.05)
    assert j["status"] == "done" and "voiceover first" in j["result"]["notes"][0]


def test_steps_and_fact_lines_land_on_the_paper_cards(monkeypatch):
    """The approved design (2026-12-19): a Steps line is the paper steps card headed by the on-screen line, a Fact
    line's sticker carries the on-screen line above and under the number, and the answer is stamped in the script's
    language."""
    from types import SimpleNamespace as NS

    lines = {1: "Steps | Light enters; Layer 1 sharp; Layer 2 blurred", 2: "Fact | 630 nm"}
    monkeypatch.setattr(sp, "_scene_index", lambda s, p: {i: NS(graphic=g, phase="") for i, g in lines.items()})
    texts = ["", "4 retina layers | Humans: 1", "Under red light | Every jump falls short", "", "", "ព្រិល = ចម្ងាយ | អាន"]
    narr = (*SIX[:5], "គឺរូបភាពព្រិលៗ ដែលវាចេះអាន។")
    out = sp.propose(script(*narr, texts=texts), None, [4, 5, 5, 5, 5, 8], end_card=False)
    got = {d["scene"]: d["clip"] for d in out["decisions"] if d["clip"]["template"] != "PaperRip"}
    assert got[1]["template"] == "PaperSteps" and got[1]["props"]["title"] == "4 retina layers | Humans: 1"
    assert got[2]["template"] == "PaperFact" and (got[2]["props"]["label"], got[2]["props"]["note"]) == ("Under red light", "Every jump falls short")
    assert got[5]["props"]["stamp"] == "ចម្លើយ" and got[5]["props"]["answer"] == "ព្រិល = ចម្ងាយ"
    for c in got.values():
        assert not gt.validate(c["template"], c["props"])[1]


def test_the_plans_question_stays_out_of_the_other_language():
    from types import SimpleNamespace as N

    scene = N(id="s1", narration="How do turtles stay down?", on_screen_text="", viewer_question="Where does the air go?", graphic="",
              phase="setup", beat_role="curiosity_gap", tension=2, opens=[], closes=[])
    plan = N(scenes=[N(**{**vars(scene), "id": "s0", "beat_role": "context", "viewer_question": ""}), scene], shots=[],
             story=N(loops=[]), continuity=N(subjects=[], locations=[]))
    asked = lambda *said: [d["clip"]["props"]["question"] for d in sp.propose(script(*said), plan, [5, 5], end_card=False)["decisions"]  # noqa: E731
                           if "question" in d["clip"]["props"]]
    assert asked("Turtles breathe air.", "How do turtles stay down?") == ["Where does the air go?"]
    assert asked("អណ្ដើកដកដង្ហើម។", "ហេតុអ្វីមុជបានយូរ?") == ["ហេតុអ្វីមុជបានយូរ?"]


def test_the_check_names_a_graphic_left_in_khmer():
    from crcontent import quality_preview

    def found(said):
        checks = []
        clip = Clip(id="c", track="graphics", template="PaperFact", start=0, duration=2, props={"shown": "9", "label": "ប្រភព"})
        quality_preview.timeline_checks(checks, script(said, clips=[clip]), 5)
        return [c["detector"] for c in checks if c["detector"].startswith("timeline.language")]

    assert (found("Nine minutes."), found("ប្រាំបួននាទី។")) == (["timeline.language.c"], [])
