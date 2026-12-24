"""A long video in two languages: the linked folder, and what carries over between the two."""
import json

import pytest

from crcontent.longform import _save, cards, editor, footage, pair, settings, storyboard, voice
from crcontent.longform.parse import Chapter, Scene, Script
from crcontent.script import Clip
from crcontent.script import Scene as S
from crcontent.script import VideoScript


def read(job, name):
    return json.loads((job / name).read_text(encoding="utf-8"))


def clip(cid, start, **over):
    return Clip(**{"id": cid, "track": "graphics", "template": "Fact", "start": start, "duration": 2,
                   "props": {"shown": "3", "unit": "sharks", "accent": "#FACC15"}, **over}).model_dump()


@pytest.fixture
def job(tmp_path, monkeypatch):
    cfg = json.loads(json.dumps(settings.DEFAULTS))
    cfg["footage"]["media_dir"] = str(tmp_path / "media")
    monkeypatch.setattr(settings, "load", lambda: json.loads(json.dumps(cfg)))
    monkeypatch.setattr(editor, "ROOT", tmp_path)
    monkeypatch.setattr(editor, "_voice", lambda audio: "k" * 20)
    monkeypatch.setattr(cards, "draw", lambda card, out, *a, **k: out.write_text(card["title"], encoding="utf-8") and out)

    def voices(script, media, out, cfg, log=print, on_voice=None, fresh=False):
        out.mkdir(parents=True, exist_ok=True)
        made = [voice.Voice(s.n, f"scene-{s.n:02d}.mp3", 19.6 if script.lang == "km" else 9.6, [], "engine", s.voiceover) for s in script.scenes]
        for v in made:
            (out / v.audio).write_bytes(b"mp3")
        return made
    monkeypatch.setattr(voice, "make_voices", voices)

    j = tmp_path / "output" / "one"
    (j / "storyboard").mkdir(parents=True)
    for f in ("a.mp4", "b.mp4", "new.mp4"):
        (tmp_path / f).write_bytes(b"x")
    script = Script("Sharks", "sharks", "en", [
        Scene(1, 0, "shark", "", "One."), Scene(2, 10, "reef", "#1 REEF", "Two.", rank=1, name="REEF"),
        Scene(3, 20, "chart", "THE END", "Three.")], chapters=[Chapter(0, "Start"), Chapter(20, "End")])
    script.save(j / "scenes.json")
    (j / "meta.json").write_text(json.dumps({"kind": "long_video", "lang": "en", "channel_profile_id": "wildlife_facts"}))
    made = voices(script, None, j / "voice", cfg)
    (j / "voice.json").write_text(json.dumps([v.to_json() for v in made]))
    from crcontent.longform import timing
    (j / "timeline.json").write_text(json.dumps(timing.build(script, made, cfg).to_json()))
    own = lambda n, f, src="pexels": {"scene": n, "chosen": {"source": src, "kind": "video", "file": str(tmp_path / f)}, "alternatives": [], "flags": []}
    (j / "footage.json").write_text(json.dumps([own(1, "a.mp4"), own(2, "b.mp4", "own"), own(3, "gone.png", "card")]))
    (j / "edits.json").write_text(json.dumps({"seeded": True, "clips": [clip("g", 15)], "tracks": {}}))
    return j


WORDS = dict(title="ត្រី", caption="c", hashtags=["shark"],
             scenes=[S(narration=n, visual_query="x", on_screen_text=t) for n, t in (("មួយ។", ""), ("ពីរ។", "ផ្កាថ្ម"), ("បី។", "ចប់"))])


def linked(job):
    other = pair.create(job, "km", VideoScript(**WORDS, clips=[Clip(**{**clip("g", 15), "props": {"unit": "ក្បាល", "accent": "#FACC15"}})]), ["ដើម", "ចប់"], "km-KH-PisethNeural")
    assert not any(s["media"] for s in editor.draft(other)["script"]["scenes"])  # none before there is a timing to cut it by
    pair.finish(other, log=lambda *_: None)
    return other


def edit(job, change):
    """Open in the editor, change the draft, save: what the app does."""
    d = editor.draft(job)["script"]
    change(d)
    editor.apply(job, d["scenes"], d["clips"], d["tracks"])


def test_the_other_language_has_its_own_words_and_the_same_footage(job):
    other = linked(job)
    assert pair.twin(job) == other and pair.twin(other) == job
    script = Script.load(other / "scenes.json")
    assert (script.lang, script.slug, script.scenes[0].voiceover) == ("km", "sharks-km", "មួយ។")
    assert (script.scenes[1].rank, script.scenes[1].text) == (1, "#1 ផ្កាថ្ម")  # still a title card
    assert [c["title"] for c in read(other, "timeline.json")["chapters"]] == ["ដើម", "ចប់"]
    mine, theirs = read(job, "footage.json"), read(other, "footage.json")
    assert theirs[0]["chosen"] == mine[0]["chosen"] and theirs[1]["chosen"] == mine[1]["chosen"]
    assert theirs[2]["chosen"]["file"].startswith(str(other))  # a card has words on it: drawn again
    c = read(other, "edits.json")["clips"][0]
    assert c["start"] == 30 and c["props"]["unit"] == "ក្បាល"  # halfway into scene 2 there too (20 s scenes)
    assert read(other, "choice.json")["voice"] == "km-KH-PisethNeural"
    assert not (other / pair.PENDING).exists() and not editor.draft(other)["building"]


def test_footage_sounds_and_order_follow_and_words_dont(job):
    other = linked(job)
    storyboard.approve(other)

    def change(d):
        d["scenes"][0]["media"] = "new.mp4"
        d["scenes"][0]["narration"] = "Changed."
        d["scenes"].reverse()
        d["clips"][0].update(start=5, props={**d["clips"][0]["props"], "unit": "whales", "accent": "#FF0000"})
        d["clips"].append(clip("s", 1, track="sfx", template="", sound="impact", props={}))
    edit(job, change)
    theirs = read(other, "footage.json")
    assert [e["scene"] for e in theirs] == [3, 2, 1] and theirs[2]["chosen"]["file"].endswith("new.mp4")
    assert [s["voiceover"] for s in read(other, "scenes.json")["scenes"]] == ["បី។", "ពីរ។", "មួយ។"]
    g, s = read(other, "edits.json")["clips"]
    assert (g["start"], g["props"]["unit"], g["props"]["accent"]) == (10, "ក្បាល", "#FF0000")
    assert (s["sound"], s["start"]) == ("impact", 2)
    assert not storyboard.approved(other)
    edit(other, lambda d: d["clips"].pop(0))  # and back the other way
    assert [c["id"] for c in read(job, "edits.json")["clips"]] == ["s"]


def test_the_languages_keep_the_same_scenes(job):
    other = linked(job)
    before = read(job, "scenes.json")
    with pytest.raises(ValueError, match="same scenes"):
        edit(job, lambda d: d["scenes"].pop())
    assert read(job, "scenes.json") == before
    pair.unlink(other)
    assert pair.twin(job) is None
    edit(job, lambda d: d["scenes"].pop())
    with pytest.raises(ValueError, match="same scenes"):
        pair.link(job, other)


def test_your_own_file_survives_reloading_the_other_languages_folder(job):
    other = linked(job)
    from crcontent.longform import _load
    cfg, script, tl, entries = _load(other)
    footage.reload_own(entries, script, job / "nothing", tl.slots, cfg, other / "storyboard")
    assert entries[1]["chosen"]["source"] == "own"


def test_a_pasted_script_must_match(job):
    table = "# ត្រី\n\n| Time | Visual | On-screen Text | Voiceover |\n|---|---|---|---|\n"
    row = "| 0:00 | x | | នេះគឺជាត្រីឆ្លាម។ |\n"
    words, titles = pair.pasted(job, table + row * 3, "km")
    assert len(words.scenes) == 3 and titles == []
    with pytest.raises(ValueError, match="this video has 3, that script has 2"):
        pair.pasted(job, table + row * 2, "km")
    with pytest.raises(ValueError, match="language"):
        pair.pasted(job, table + "| 0:00 | x | | A shark swims. |\n" * 3, "km")


def test_translating_in_parts_keeps_every_scene(job, monkeypatch):
    from crcontent import script as sc

    asked = []

    def fake(vs, target, client=None):
        asked.append(len(vs.scenes))
        out = vs.model_copy(deep=True)
        for s in out.scenes:
            s.narration = "km " + s.narration
            for t in s.texts:
                t.text = "km " + t.text
        return out
    monkeypatch.setattr(sc, "translate_script", fake)
    monkeypatch.setattr(pair, "CHUNK", 2)
    words, titles = pair.translate(job, "km", log=lambda *_: None)
    assert sorted(asked) == [1, 2]
    assert [s.narration for s in words.scenes] == ["km One.", "km Two.", "km Three."]
    assert titles == ["km Start", "km End"] and [c.id for c in words.clips] == ["g"]


def test_a_pasted_scripts_graphics_are_remade_and_still_paired(job, monkeypatch):
    from crcontent import director_plan
    plan = director_plan.from_scenes("Sharks", "long", "en", "cinematic_wildlife", [
        {"narration": n, "visual_query": "x", "on_screen_text": ""} for n in ("Deleted since.", "One.", "Two.", "Three.")])
    plan.project.style_pack, plan.scenes[1].viewer_question = "wildlife_poster", "Why?"
    (job / "plan.json").write_text(plan.model_dump_json(), encoding="utf-8")
    edits = read(job, "edits.json")
    edits["clips"][0]["origin"] = "pack"
    (job / "edits.json").write_text(json.dumps(edits), encoding="utf-8")
    monkeypatch.setattr(editor, "pack_clips", lambda *a: [clip("pack-p1", 5), clip("pack-p2", 25)])
    other = pair.create(job, "km", VideoScript(**WORDS), [])
    kept = read(other, "plan.json")["scenes"][1]
    assert (kept["narration"], kept["viewer_question"]) == ("មួយ។", "")  # it was English
    pair.finish(other, log=lambda *_: None)
    assert [c["id"] for c in read(other, "edits.json")["clips"]] == ["pack-p1", "g"]  # scene 2's is the English one's


def test_clips_with_the_same_name_are_not_mixed_up():
    x, tilde = {"id": "x"}, {"id": "x~"}
    assert pair._find([tilde], x, {"x": x}) is tilde and pair._find([x], tilde, {"x~": tilde}) is x
    assert pair._find([x], x, {"x": x}) is x
    assert pair._find([x], x, {"x": x, "x~": tilde}) is None  # theirs is this side's x~
    assert pair._find([x, tilde], x, {"x": x}) is tilde
