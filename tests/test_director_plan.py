"""Script to Video, milestone 1: the Director Plan schema, its storage, and /api/script-video for both formats."""
import json
import pytest
from pydantic import ValidationError

from crcontent import director_plan, drafts
from crcontent.longform.parse import parse

SCENES = [
    {"narration": "Ravens can bend wire into a hook.", "visual_query": "raven wire", "on_screen_text": "SMART"},
    {"narration": "Then they pull the food out of the tube.", "visual_query": "raven tube food", "on_screen_text": ""},
]
TABLE = """# Clever Birds

| Time | Visual | On-screen Text | Voiceover |
| --- | --- | --- | --- |
| 0:00 | raven on branch | #1 RAVEN | Ravens can bend wire into a hook. |
| 0:05 | crow in city | | Crows drop nuts on roads. |
"""


def test_seeded_plan_keeps_narration_and_stable_ids():
    plan = director_plan.from_scenes("Ravens", "short", "en", "cinematic_wildlife", SCENES)
    assert plan.project.aspect_ratio == "9:16" and plan.planned_by == "script"
    assert [s.id for s in plan.scenes] == ["scene-001", "scene-002"]
    assert [(s.id, s.scene_id) for s in plan.shots] == [("shot-001-1", "scene-001"), ("shot-002-1", "scene-002")]
    assert plan.scenes[0].narration == SCENES[0]["narration"]  # word for word
    assert plan.shots[0].footage_queries == ["raven wire"] and plan.shots[0].duration_seconds > 0
    again = director_plan.load(plan.model_dump())  # round trip through JSON-shaped data
    assert again == plan


def test_validation_and_migration():
    plan = director_plan.from_scenes("t", "long", "en", "educational", SCENES).model_dump()
    assert director_plan.load({**plan, "version": 0}).version == director_plan.VERSION
    with pytest.raises(ValidationError, match="newer version"):
        director_plan.load({**plan, "version": director_plan.VERSION + 1})
    with pytest.raises(ValidationError, match="unknown scenes"):
        director_plan.load({**plan, "shots": [{**plan["shots"][0], "scene_id": "scene-999"}]})
    with pytest.raises(ValidationError, match="unique"):
        director_plan.load({**plan, "scenes": [plan["scenes"][0], plan["scenes"][0]], "shots": []})
    stale = {**plan, "project": {**plan["project"], "aspect_ratio": "9:16"}}
    assert director_plan.load(stale).project.aspect_ratio == "16:9"


def test_khmer_duration_counts_letters():
    assert director_plan.spoken_seconds("សួស្តីពិភពលោក") > 0


def test_longform_markdown_reads_back(tmp_path):
    plan = director_plan.from_scenes("Ravens | Crows", "long", "en", "cinematic_wildlife", SCENES)
    md = tmp_path / "s.md"
    md.write_text(director_plan.longform_markdown(plan), encoding="utf-8")
    script = parse(md)
    assert [s.voiceover for s in script.scenes] == [s["narration"] for s in SCENES]
    assert script.scenes[1].planned > script.scenes[0].planned


def test_longform_markdown_keeps_a_routine_scripts_links_and_sounds(tmp_path):
    """A daily-routine style script picked as Long keeps its File: / Reference: / Sound: lines as table columns."""
    plan = director_plan.from_scenes("Ravens", "long", "en", "cinematic_wildlife", SCENES)
    plan.scenes[0].references = ["https://upload.wikimedia.org/wikipedia/commons/a/ab/Raven.jpg",
                                 "https://cdn.pixabay.com/video/1/raven.mp4",
                                 "https://commons.wikimedia.org/wiki/File:Raven.jpg"]
    plan.scenes[0].sounds = ["impact"]
    md = tmp_path / "s.md"
    md.write_text(director_plan.longform_markdown(plan), encoding="utf-8")
    first, second = parse(md).scenes
    assert first.files == plan.scenes[0].references[:2]
    assert first.sources == plan.scenes[0].references[2:] and first.sounds == ["impact"]
    assert second.files == [] and second.sounds == []


def test_editor_save_keeps_the_plan(tmp_path, monkeypatch):
    monkeypatch.setattr(drafts, "DRAFTS_DIR", tmp_path)
    from crcontent.script import VideoScript

    script = VideoScript(title="Ravens", scenes=[{"narration": "x", "visual_query": "y"}], caption="", hashtags=[])
    plan = director_plan.from_scenes("Ravens", "short", "en", "storytelling", SCENES)
    draft_id, _ = drafts.create(drafts.Draft(script=script, plan=plan))
    drafts.save(draft_id, drafts.Draft(script=script, topic="edited"))  # what the editor's autosave sends
    loaded = drafts.load(draft_id)
    assert loaded.topic == "edited" and loaded.plan == plan


@pytest.fixture
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from crcontent import web

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)  # the basic reader: no network
    monkeypatch.setattr(drafts, "DRAFTS_DIR", tmp_path / "drafts")
    monkeypatch.setattr(web, "LONG_SCRIPTS", tmp_path / "scripts")
    started = []
    monkeypatch.setattr(web.footage_pool, "submit", lambda fn, job_id, *args: web.jobs[job_id].update(status="done"))
    monkeypatch.setattr(web.renderer, "submit", lambda fn, *args: started.append((fn.__name__, args)))
    c = TestClient(web.app)
    c.started = started
    return c


PASTED = """Clever Ravens

Scene 1
Visual: raven close-up
Voiceover: Ravens can bend wire into a hook.

Scene 2
Visual: raven pulls food from tube
Voiceover: Then they pull the food out of the tube.
"""


def test_script_video_short_makes_a_draft_with_plan(client):
    r = client.post("/api/script-video", json={"text": PASTED, "format": "short", "visual_style": "cinematic_wildlife"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["format"] == "short" and body["scenes"] >= 1
    d = drafts.load(body["id"])
    assert d.plan.project.format == "short" and d.plan.project.visual_style == "cinematic_wildlife"
    assert [s.narration for s in d.plan.scenes] == [s.narration for s in d.script.scenes]


def test_script_video_long_from_prose_and_from_table(client):
    r = client.post("/api/script-video", json={"text": PASTED, "format": "long"})
    assert r.status_code == 200, r.text
    name, (job_id, dest, plan, choice, _) = client.started[-1]
    assert name == "_run_storyboard" and r.json()["id"] == job_id
    assert plan.project.aspect_ratio == "16:9" and parse(dest).scenes  # the existing long pipeline can read it
    assert choice is None  # nothing chosen: the Script Video settings as they are

    r = client.post("/api/script-video", json={"text": TABLE, "format": "long"})
    assert r.status_code == 200, r.text
    _, (_, dest2, plan2, _, _) = client.started[-1]
    assert dest2.read_text(encoding="utf-8") == TABLE  # a table is used as written (title cards, chapters)
    assert plan2.project.title == "Clever Birds" and len(plan2.scenes) == 2


def test_script_video_rejects_bad_input(client):
    assert client.post("/api/script-video", json={"text": PASTED, "format": "tiktok"}).status_code == 400
    assert client.post("/api/script-video", json={"text": PASTED, "format": "short", "visual_style": "8k"}).status_code == 400


def test_script_video_short_keeps_voice_music_and_target(client, tmp_path, monkeypatch):
    from crcontent import web

    monkeypatch.setattr(web, "_voices", lambda lang: {"en": ["en-US-AndrewNeural", "en-US-AvaNeural"],
                                                       "km": ["km-KH-PisethNeural"]}[lang])
    monkeypatch.setattr(web, "ASSETS_DIR", tmp_path / "assets")
    (tmp_path / "assets" / "music").mkdir(parents=True)
    (tmp_path / "assets" / "music" / "calm.mp3").write_bytes(b"x")
    body = {"text": PASTED, "format": "short", "lang": "en", "voice": "en-US-AvaNeural", "rate": "+15%",
            "music": "calm.mp3", "target_seconds": 30}
    r = client.post("/api/script-video", json=body)
    assert r.status_code == 200, r.text
    d = drafts.load(r.json()["id"])
    assert (d.voice, d.rate, d.music, d.plan.project.target_seconds) == ("en-US-AvaNeural", "+15%", "calm.mp3", 30)
    # a Khmer voice on an English script: the default voice, and a note saying so
    r = client.post("/api/script-video", json={**body, "voice": "km-KH-PisethNeural"})
    assert drafts.load(r.json()["id"]).voice == "" and "default voice" in r.json()["voice_note"]
    for bad in ({"voice": "en-US-Nobody"}, {"rate": "+99%"}, {"music": "gone.mp3"}, {"target_seconds": -5}):
        assert client.post("/api/script-video", json={**body, **bad}).status_code == 400, bad


def test_director_gets_the_target_length():
    from crcontent import ai_director

    plan = director_plan.from_scenes("T", "short", "en", director_plan.STYLES[0], [{"narration": "Ravens bend wire.", "visual_query": "raven"}])
    assert "aims for about" not in ai_director._task(plan, None, "")
    plan.project.target_seconds = 45
    assert "aims for about 45 seconds" in ai_director._task(plan, None, "")


def test_script_video_long_passes_its_voice_and_music(client, tmp_path, monkeypatch):
    from crcontent import web

    monkeypatch.setattr(web, "_voices", lambda lang: {"en": ["en-US-AvaNeural"], "km": ["km-KH-PisethNeural"]}[lang])
    monkeypatch.setattr(web, "ASSETS_DIR", tmp_path / "assets")
    (tmp_path / "assets" / "music").mkdir(parents=True)
    (tmp_path / "assets" / "music" / "calm.mp3").write_bytes(b"x")
    r = client.post("/api/script-video", json={"text": PASTED, "format": "long", "voice": "en-US-AvaNeural",
                                               "rate": "-10%", "music": "calm.mp3"})
    assert r.status_code == 200, r.text
    _, (_, _, _, choice, _) = client.started[-1]
    assert choice == {"voice": "en-US-AvaNeural", "rate": "-10%", "music": "calm.mp3"}


def test_long_video_choice_over_the_settings(tmp_path, monkeypatch):
    from crcontent.longform import settings, video

    monkeypatch.setattr(settings, "PATH", tmp_path / "longform.json")
    monkeypatch.setattr(settings, "ROOT", tmp_path)
    own = tmp_path / "assets" / "music" / "own"
    own.mkdir(parents=True)
    (own / "a.mp3").write_bytes(b"x")
    (tmp_path / "assets" / "music" / "calm.mp3").write_bytes(b"x")
    monkeypatch.setattr("crcontent.config.ASSETS_DIR", tmp_path / "assets")
    job = tmp_path / "job"
    job.mkdir()
    plain = settings.for_job(job)  # no choice.json: the settings as they are (an older video)
    assert plain == settings.load() and [p.name for p in video.playlist(plain, "t")] == ["a.mp3"]
    settings.save_choice(job, "en-US-AvaNeural", "-10%", "calm.mp3")
    cfg = settings.for_job(job)
    assert cfg["voice"]["edge"]["en"] == "en-US-AvaNeural" and cfg["voice"]["edge"]["rate"] == "-10%"
    assert [p.name for p in video.playlist(cfg, "t")] == ["calm.mp3"]
    settings.save_choice(job, music="none")
    assert video.playlist(settings.for_job(job), "t") == []


def test_make_storyboard_saves_the_choice_and_voices_with_it(tmp_path, monkeypatch):
    from crcontent import longform
    from crcontent.longform import settings, voice

    monkeypatch.setattr(settings, "PATH", tmp_path / "longform.json")
    monkeypatch.setattr("crcontent.config.OUTPUT_DIR", tmp_path / "out")
    seen = {}

    class Stop(Exception):
        pass

    def fake_voices(script, media, out, cfg, log=print, on_voice=None):
        seen["edge"] = dict(cfg["voice"]["edge"])
        raise Stop  # far enough: the rest needs the network

    monkeypatch.setattr(voice, "make_voices", fake_voices)
    md = tmp_path / "s.md"
    md.write_text(TABLE, encoding="utf-8")
    logged = []
    with pytest.raises(Stop):
        longform.make_storyboard(md, log=logged.append, choice={"voice": "en-US-AvaNeural", "rate": "-10%", "music": "none"})
    assert seen["edge"]["en"] == "en-US-AvaNeural" and seen["edge"]["rate"] == "-10%"
    [job] = (tmp_path / "out").iterdir()
    assert json.loads((job / settings.CHOICE).read_text())["music"] == "none"
    # a Khmer voice on an English script is dropped, with a note
    with pytest.raises(Stop):
        longform.make_storyboard(md, log=logged.append, job=job, choice={"voice": "km-KH-PisethNeural"})
    assert "en-US-AvaNeural" not in seen["edge"].values() and any("doesn't speak" in m for m in logged)


def _beats(*rows, loops=()):
    plan = director_plan.from_scenes("t", "short", "en", "educational",
                                     [{"narration": n} for n, *_ in rows])
    plan.planned_by = "ai"
    plan.story.loops = [director_plan.Loop(id=i, question=q, left_open=o) for i, q, o in loops]
    for scene, (_, phase, role, opens, resolves) in zip(plan.scenes, rows):
        scene.phase, scene.beat_role, scene.opens, scene.resolves = phase, role, opens, resolves
        scene.viewer_question = "why?" if opens else ""
    return plan


def test_story_check_passes_a_clean_story():
    plan = _beats(("Ravens bend wire into hooks.", "setup", "curiosity_gap", ["q1"], []),
                  ("Scientists hid food inside a narrow tube.", "tension", "stakes", [], []),
                  ("The raven pulls the food free with its hook.", "payoff", "final_payoff", [], ["q1"]),
                  loops=[("q1", "How do they get the food?", False)])
    assert director_plan.story_check(plan) == []
    assert director_plan.story_check(director_plan.from_scenes("t", "short", "en", "educational", SCENES)) == []


def test_story_check_finds_the_usual_problems():
    plan = _beats(("Ravens bend wire into hooks today.", "tension", "escalation", ["q1"], []),
                  ("Ravens bend wire into hooks today again.", "tension", "contrast", [], ["q9"]),
                  ("Then they fly away from the tube.", "setup", "context", [], []),
                  loops=[("q1", "How?", False), ("q2", "Why?", True)])
    found = " | ".join(director_plan.story_check(plan))
    for bit in ("opens in its tension", "goes back to setup", "No payoff", "unknown question 'q9'",
                "'How?' (scene-001) is never answered", "'Why?' is never raised", "repeats what scene-001"):
        assert bit in found, bit


def test_v1_plan_loads_with_empty_story_beats():
    v1 = director_plan.from_scenes("t", "short", "en", "educational", SCENES).model_dump()
    for s in v1["scenes"]:
        for k in ("phase", "beat_role", "viewer_question", "opens", "resolves", "tension"):
            s.pop(k)
    v1["story"].pop("loops"); v1.pop("story_warnings"); v1["version"] = 1
    plan = director_plan.load(v1)
    assert plan.version == director_plan.VERSION and plan.scenes[0].phase == "" and plan.story.loops == []
    assert [s.narration for s in plan.scenes] == [s["narration"] for s in SCENES]


def test_v2_plan_loads_with_empty_shot_brief_and_scores():
    """Phase 0: a plan saved before v3 (no shot brief, no new footage scores) loads unchanged, new fields empty."""
    shot_keys = ("subject_identity", "required_objects", "location_or_habitat", "period", "crop_priority", "requested_duration")
    foot_keys = ("specificity_score", "crop_score", "confidence", "explanation", "quality_label", "tech")
    v2 = director_plan.from_scenes("t", "short", "en", "educational", SCENES).model_dump()
    v2["shots"][0]["footage"] = {"source": "pexels", "kind": "video", "file": "a.mp4", "subject_score": 8,
                                 "action_score": 7, "quality_score": 6, "problem": "", "match": "exact"}
    for s in v2["shots"]:
        for k in shot_keys:
            s.pop(k)
    v2["version"] = 2
    before = json.loads(json.dumps(v2))
    plan = director_plan.load(v2)
    shot, foot = plan.shots[0], plan.shots[0].footage
    assert plan.version == director_plan.VERSION and shot.required_objects == [] and shot.requested_duration == 0
    assert (foot.match, foot.subject_score, foot.action_score) == ("exact", 8, 7)
    assert all(getattr(foot, k) in (None, "") for k in foot_keys)
    dumped = plan.model_dump()  # every field the old plan had survives the round trip
    assert {k: v for k, v in dumped["shots"][0].items() if k in before["shots"][0] and k != "footage"} == \
        {k: v for k, v in before["shots"][0].items() if k != "footage"}
    assert [s["narration"] for s in dumped["scenes"]] == [s["narration"] for s in before["scenes"]]


def test_script_cuts_one_shot_per_file_link_without_the_ai():
    from crcontent.director_plan import from_scenes, script_cuts

    plan = from_scenes("T", "short", "en", "cinematic_wildlife", [
        {"narration": "One two three four five six seven eight nine ten eleven twelve.", "visual_query": "Spider on a leaf, wide, then its silk line, close-up"},
        {"narration": "Short line here.", "visual_query": "Moth flying"}])
    assert script_cuts(plan) is None  # no links: the AI Director plans it
    plan.scenes[0].references = ["https://x.org/a.jpg", "https://x.org/b.mp4", "https://commons.wikimedia.org/wiki/File:a.jpg"]
    assert script_cuts(plan) is None  # a scene without a file link: still the AI Director
    plan.scenes[1].references = ["https://x.org/c.jpg"]
    cut = script_cuts(plan)
    assert [s.id for s in cut.shots] == ["shot-001-1", "shot-001-2", "shot-002-1"]
    assert cut.shots[0].visual_description == "Spider on a leaf, wide" and cut.shots[1].visual_description == "its silk line, close-up"
    assert abs(sum(s.duration_seconds for s in cut.shots[:2]) - plan.shots[0].duration_seconds) < 0.05


def test_script_story_fills_beats_and_subject_by_order():
    from crcontent.director_plan import from_scenes, script_story

    plan = script_story(from_scenes("T", "short", "en", "cinematic_wildlife", [
        {"narration": "Hook.", "visual_query": "Bolas spider (Mastophora hutchinsoni) on a leaf, close-up"},
        {"narration": "Why?", "visual_query": "Moth"}, {"narration": "It swings 5 cm.", "visual_query": "Silk"},
        {"narration": "Wait.", "visual_query": "Spider"}, {"narration": "Twist.", "visual_query": "Moth caught"}]))
    assert [(s.phase, s.beat_role) for s in plan.scenes] == [
        ("setup", "pattern_interrupt"), ("tension", "curiosity_gap"), ("tension", "evidence"),
        ("tension", "delayed_reveal"), ("payoff", "final_payoff")]
    assert plan.continuity.subjects == ["Bolas spider (Mastophora hutchinsoni)"]


ROUTINE = """Title: Ravens Bend Wire
Description: How ravens make tools.

[0–8s]
File: https://upload.wikimedia.org/wikipedia/commons/a/ab/Raven.jpg
File: https://cdn.pixabay.com/video/1/raven.mp4
Reference: https://commons.wikimedia.org/wiki/File:Raven.jpg
Reference: https://pixabay.com/videos/raven-1/
Visual: Raven bending wire, then raven close-up
On-screen Text: TOOLS | Ravens
Sound: impact
Voiceover: Ravens can bend wire into a hook.

[8–14s]
File: https://cdn.pixabay.com/video/2/tube.mp4
Reference: https://pixabay.com/videos/tube-2/
Visual: Raven pulling food from a tube
On-screen Text: FOOD | Out
Voiceover: Then they pull the food out of the tube.

Hashtags: #raven #crow #birds
"""


def test_a_routine_script_picked_as_long_keeps_its_footage_links(client, tmp_path):
    from crcontent import web

    r = client.post("/api/script-video", json={"text": ROUTINE, "format": "long"})
    assert r.status_code == 200, r.text
    fn, (_, md, plan, _, _) = client.started[-1]
    first, second = parse(md).scenes
    assert first.files == ["https://upload.wikimedia.org/wikipedia/commons/a/ab/Raven.jpg",
                           "https://cdn.pixabay.com/video/1/raven.mp4"]
    assert first.sounds == ["impact"]  # Reference: lines are credit pages, read from each file's licence record
    assert second.files == ["https://cdn.pixabay.com/video/2/tube.mp4"]


def test_a_music_line_picks_the_track_by_mood(client, tmp_path, monkeypatch):
    from crcontent import pipeline

    (tmp_path / "music").mkdir()
    for name in ("calm-soft-piano_Gymnopedie.mp3", "dark-tense-suspense_Crypto.mp3"):
        (tmp_path / "music" / name).write_bytes(b"x")
    monkeypatch.setattr(pipeline, "ASSETS_DIR", tmp_path)
    text = ROUTINE.replace("Description: How ravens make tools.\n",
                           "Description: How ravens make tools.\nMusic: dark tense mysterious\n")
    r = client.post("/api/script-video", json={"text": text, "format": "long"})
    assert r.status_code == 200, r.text
    choice = client.started[-1][1][3]
    assert choice["music"] == "dark-tense-suspense_Crypto.mp3"
    md = client.started[-1][1][1].read_text(encoding="utf-8")
    assert "mysterious" not in md  # the Music: line is a note, never narration

    r = client.post("/api/script-video", json={"text": text, "format": "long", "music": "none"})
    assert client.started[-1][1][3]["music"] == "none"  # a track chosen in the form wins

    r = client.post("/api/script-video", json={"text": text, "format": "short"})
    assert drafts.load(r.json()["id"]).script.mood == "dark tense mysterious"  # a Short picks by it at render


def test_a_routine_scripts_style_and_beat_lines_set_the_pack_and_the_beats_free(client):
    text = ROUTINE.replace("Description: How ravens make tools.\n", "Description: How ravens make tools.\nStyle: Wildlife Poster\n")
    text = text.replace("Sound: impact\n", "Sound: impact\nBeat: hook 55\n")
    text = text.replace("On-screen Text: FOOD | Out\n", "On-screen Text: FOOD | Out\nBeat: question 65 | How do they get it out?\n")
    r = client.post("/api/script-video", json={"text": text, "format": "short"})
    assert r.status_code == 200, r.text
    d = drafts.load(r.json()["id"])
    assert d.script.style_pack == "wildlife_poster" and d.plan.project.style_pack == "wildlife_poster"
    first, second = d.plan.scenes
    assert (first.phase, first.beat_role, first.tension) == ("setup", "pattern_interrupt", 55)
    assert (second.beat_role, second.viewer_question) == ("curiosity_gap", "How do they get it out?")
    spoken = " ".join(s.narration for s in d.script.scenes)
    for note in ("Beat", "Style", "Poster", "55", "get it out"):  # note lines, never voiceover
        assert note not in spoken

    r = client.post("/api/script-video", json={"text": text, "format": "long"})
    assert client.started[-1][1][2].project.style_pack == "wildlife_poster"  # the long job keeps it in plan.json


def test_a_long_script_keeps_its_research_section_as_the_brief(client):
    """A pasted long History script's "Research:" section becomes the video's research brief, as a Short's does."""
    text = ("Title: Lost Scripts\n\n[0:00–0:08]\nVisual: tablet\nVoiceover: In 1864, a missionary saw the tablets.\n\n"
            "Research:\nSource S1 [reference]: Rongorongo | Wikipedia | https://en.wikipedia.org/wiki/Rongorongo\n"
            "Quote S1: A missionary saw the tablets in 1864.\n"
            "Claim [central]: A missionary saw the tablets in 1864. (S1)\n")
    r = client.post("/api/script-video", json={"text": text, "format": "long", "lang": "en"})
    assert r.status_code == 200, r.text
    fn, (_, md, plan, _, research) = client.started[-1]
    assert research is not None and research.claims and research.sources
    assert "Research:" not in md.read_text(encoding="utf-8")  # never read into a scene
