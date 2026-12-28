"""A long video job opened as an editor draft (long-video editor plan, phase 1)."""
import json
from pathlib import Path

import pytest
import re

from crcontent import voiceover
from crcontent.longform import editor
from crcontent.longform.parse import Scene, Script


def test_job_becomes_a_draft(tmp_path, monkeypatch):
    root = tmp_path / "data"
    job = root / "output" / "job"
    (job / "voice").mkdir(parents=True)
    monkeypatch.setattr(editor, "ROOT", root)
    monkeypatch.setattr(editor, "MEDIA_CACHE", root / "cache" / "longform-media")
    monkeypatch.setattr(voiceover, "VOICE_CACHE", root / "cache" / "voiceover")

    clip, photo, elsewhere = job / "a.mp4", job / "b.jpg", tmp_path / "own.mp4"
    for f in (clip, photo, elsewhere):
        f.write_bytes(b"x")
    (job / "voice" / "scene-01.mp3").write_bytes(b"mp3")
    Script("Ocean", "ocean", "en", [
        Scene(1, 0, "reef", "The reef", "It gags. It swims."),
        Scene(2, 5, "title", "#3 SHARK", "", rank=3, name="SHARK"),
        Scene(3, 8, "own", "", ""),
    ]).save(job / "scenes.json")
    (job / "timeline.json").write_text(json.dumps({"planned_total": 12, "chapters": [], "slots": [
        {"scene": 1, "start": 0, "length": 8, "planned": 0, "voice": "scene-01.mp3", "voice_seconds": 7.6},
        {"scene": 2, "start": 8, "length": 3, "planned": 5, "voice": "", "voice_seconds": 0},
        {"scene": 3, "start": 11, "length": 2, "planned": 8, "voice": "", "voice_seconds": 0},
    ]}), encoding="utf-8")
    (job / "footage.json").write_text(json.dumps([
        {"scene": 1, "chosen": {"source": "pexels", "file": str(clip), "parts": [str(clip), str(photo)],
                                "weights": [3, 1], "speeds": [0.5, 1]}},
        {"scene": 2, "chosen": {"source": "card", "file": str(tmp_path / "gone.png")}},
        {"scene": 3, "chosen": {"source": "own", "file": str(elsewhere)}},
    ]), encoding="utf-8")
    (job / "voice.json").write_text(json.dumps([
        {"scene": 1, "audio": "scene-01.mp3", "seconds": 7.6,
         "words": [{"text": "It", "start": 0.1, "end": 0.3}, {"text": "gags.", "start": 0.3, "end": 0.9}]},
        {"scene": 2, "audio": "", "seconds": 0, "words": []},
        {"scene": 3, "audio": "", "seconds": 0, "words": []},
    ]), encoding="utf-8")

    d = editor.draft(job)
    one, card, own = d["script"]["scenes"]
    assert one["media"] == "output/job/a.mp4" and one["speed"] == 0.5 and "seconds" not in one
    # the photo is the montage's second shot: the last quarter of the scene (weights 3:1 of 8 s)
    assert one["broll"] == [{"media": "output/job/b.jpg", "at": 6.0, "duration": 2.0, "fade": 0, "speed": 1, "start": 0}]
    assert card["on_screen_text"] == "#3 SHARK" and card["media"] == "" and card["seconds"] == 3
    assert own["media"].startswith("cache/longform-media/") and (root / own["media"]).is_file()

    v = d["voices"][0]
    assert re.fullmatch(r"[0-9a-f]{20}", v["key"])  # what the voiceover routes serve
    assert v["duration"] == 7.6 and (root / "cache" / "voiceover" / f"{v['key']}.mp3").read_bytes() == b"mp3"
    assert [w["at"] for w in v["words"]] == [[0, 2], [3, 8]]
    assert d["voices"][1:] == [None, None] and d["aspect"] == "16:9"


def _job(tmp_path, monkeypatch):
    """A three-scene job (a montage scene, a title card, a plain clip) inside a data folder."""
    root = tmp_path / "data"
    job = root / "output" / "job"
    (job / "voice").mkdir(parents=True)
    monkeypatch.setattr(editor, "ROOT", root)
    monkeypatch.setattr(voiceover, "VOICE_CACHE", root / "cache" / "voiceover")
    files = {n: job / n for n in ("a.mp4", "b.jpg", "c.mp4", "d.mp4")}
    for f in files.values():
        f.write_bytes(b"x")
    (job / "voice" / "scene-01.mp3").write_bytes(b"mp3")
    (job / "voice" / "scene-03.mp3").write_bytes(b"mp3")
    Script("Ocean", "ocean", "en", [
        Scene(1, 0, "reef", "The reef", "It gags."),
        Scene(2, 8, "title", "#3 SHARK", "", rank=3, name="SHARK"),
        Scene(3, 11, "eel", "", "An eel."),
    ]).save(job / "scenes.json")
    (job / "timeline.json").write_text(json.dumps({"planned_total": 15, "chapters": [], "slots": [
        {"scene": 1, "start": 0, "length": 8, "planned": 0, "voice": "scene-01.mp3", "voice_seconds": 7.6},
        {"scene": 2, "start": 8, "length": 3, "planned": 8, "voice": "", "voice_seconds": 0},
        {"scene": 3, "start": 11, "length": 4, "planned": 11, "voice": "scene-03.mp3", "voice_seconds": 3.6},
    ]}), encoding="utf-8")
    (job / "footage.json").write_text(json.dumps([
        {"scene": 1, "chosen": {"source": "pexels", "file": str(files["a.mp4"]),
                                "parts": [str(files["a.mp4"]), str(files["b.jpg"])], "weights": [3, 1]}},
        {"scene": 2, "chosen": {"source": "card", "file": str(files["c.mp4"])}},
        {"scene": 3, "chosen": {"source": "pexels", "file": str(files["c.mp4"])}},
    ]), encoding="utf-8")
    (job / "voice.json").write_text(json.dumps([
        {"scene": 1, "audio": "scene-01.mp3", "seconds": 7.6, "words": []},
        {"scene": 2, "audio": "", "seconds": 0, "words": []},
        {"scene": 3, "audio": "scene-03.mp3", "seconds": 3.6, "words": []},
    ]), encoding="utf-8")
    (job / "approved.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr("crcontent.longform.storyboard.write", lambda job, media: job / "storyboard.html")
    monkeypatch.setattr("crcontent.longform.settings.for_job", lambda job: {
        "timing": {"pad_seconds": 0.4}, "footage": {"media_dir": str(tmp_path / "media")}})
    return job, files


def test_saving_an_unchanged_draft_changes_nothing(tmp_path, monkeypatch):
    job, _ = _job(tmp_path, monkeypatch)
    before = json.loads((job / "footage.json").read_text(encoding="utf-8"))
    assert editor.apply(job, editor.draft(job)["script"]["scenes"]) == []
    assert json.loads((job / "footage.json").read_text(encoding="utf-8")) == before
    # a title card keeps its "#3 SHARK" text: the render skips a scene with none
    assert [s.text for s in Script.load(job / "scenes.json").scenes] == ["The reef", "#3 SHARK", ""]


def test_editor_edits_reach_the_job(tmp_path, monkeypatch):
    job, files = _job(tmp_path, monkeypatch)
    one, card, eel = editor.draft(job)["script"]["scenes"]
    eel.update(media="output/job/d.mp4", media_start=1.5, speed=2, on_screen_text="Moray")
    one.update(broll=[], narration="Something else.")
    card["on_screen_text"] = "#2 BIG SHARK"
    notes = editor.apply(job, [eel, one, card, {"narration": "new", "media": ""}])

    entries = json.loads((job / "footage.json").read_text(encoding="utf-8"))
    assert [e["scene"] for e in entries] == [3, 1, 2]  # the new order
    assert entries[0]["chosen"] == {"source": "editor", "kind": "video", "file": str(files["d.mp4"].resolve()),
                                    "speeds": [2.0], "start": 1.5}
    assert "parts" not in entries[1]["chosen"] and "weights" not in entries[1]["chosen"]  # cutaway removed
    scenes = Script.load(job / "scenes.json").scenes
    assert [s.n for s in scenes] == [3, 1, 2] and scenes[0].text == "Moray" and (scenes[2].rank, scenes[2].name, scenes[2].text) == (2, "BIG SHARK", "#2 BIG SHARK")
    slots = json.loads((job / "timeline.json").read_text(encoding="utf-8"))["slots"]
    assert [s["scene"] for s in slots] == [3, 1, 2] and slots[0]["start"] == 0
    assert not (job / "approved.json").exists()
    assert notes == ["Scene 4 is new: add it to the script to give it a voiceover"]
    assert scenes[1].voiceover == "Something else."  # the narration edit is kept, voiced again at render time


def test_a_moved_cutaway_becomes_shot_weights(tmp_path, monkeypatch):
    job, files = _job(tmp_path, monkeypatch)
    one = editor.draft(job)["script"]["scenes"][0]
    one["broll"][0]["at"] = 2.0  # the photo now cuts in at 2 s of 8
    editor.apply(job, [one])
    chosen = json.loads((job / "footage.json").read_text(encoding="utf-8"))[0]["chosen"]
    assert chosen["weights"] == [2.0, 6.0] and "speeds" not in chosen
    assert chosen["parts"] == [str(files["a.mp4"]), str(files["b.jpg"].resolve())]


def test_render_reads_the_editor_start_and_speed(tmp_path, monkeypatch):
    from crcontent.longform import video

    seen = {}
    monkeypatch.setattr(video, "render_scene", lambda *a, **k: seen.update(k))
    monkeypatch.setattr(video, "aspect", lambda p: 1.78)
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"x")
    video.scene_clip({"source": "editor", "file": str(clip), "start": 2.5, "speeds": [0.5]}, 4, tmp_path / "o.mp4", (1920, 1080))
    assert seen["start"] == 2.5 and seen["speed"] == 0.5
    base = {"source": "pexels", "file": str(clip)}
    assert video.clip_key(base, 4, (1920, 1080), "") != video.clip_key({**base, "start": 0}, 4, (1920, 1080), "")


def test_sound_clips_and_lanes_reach_the_mix(tmp_path, monkeypatch):
    from crcontent import sfx, timeline

    job, _ = _job(tmp_path, monkeypatch)
    hit = tmp_path / "hit.wav"
    hit.write_bytes(b"x")
    monkeypatch.setattr(sfx, "sound", lambda name: hit if name == "impact" else (_ for _ in ()).throw(KeyError(name)))
    d = editor.draft(job)
    assert d["script"]["clips"] == [] and d["script"]["tracks"] == {}
    clips = [{"id": "clip-1", "track": "sfx", "start": 2, "duration": 1, "sound": "impact", "gain": 1.5},
             {"id": "clip-2", "track": "graphics", "start": 0, "duration": 2, "template": "KineticTitle"}]
    tracks = {"music": {"mute": True}, "voice": {"volume": 0.5}, "graphics": {"hidden": True}}
    assert editor.apply(job, d["script"]["scenes"], clips, tracks) == []

    assert [c["id"] for c in editor.draft(job)["script"]["clips"]] == ["clip-1", "clip-2"]  # kept for the editor
    edits = editor.timeline_edits(job)  # what video.render reads
    events = timeline.sound_events(edits, 15.0, log=lambda *_: None)
    assert [(e[0], e[1], e[2]) for e in events] == [(hit, 2, 1.5)]
    assert timeline.graphic_clips(edits, 15.0, {}, log=lambda *_: None) == []  # the hidden lane renders nothing
    lanes = timeline.mix(edits)
    assert not lanes["music_on"] and lanes["voice_gain"] == 0.5


def test_bad_clips_are_refused_before_anything_is_written(tmp_path, monkeypatch):
    import pytest

    job, _ = _job(tmp_path, monkeypatch)
    scenes = editor.draft(job)["script"]["scenes"]
    with pytest.raises(ValueError):
        editor.apply(job, scenes, [{"id": "x", "track": "sfx", "gain": 9}], {})
    assert not (job / editor.EDITS).exists()


def test_a_long_video_without_a_director_plan_is_not_a_history_project(monkeypatch):
    """Long videos made before Director Plans (most of them) can be approved and rendered."""
    from fastapi import HTTPException

    from crcontent import web

    def no_plan(kind, ref):
        raise HTTPException(404, "This project has no Director Plan.")

    monkeypatch.setattr(web, "_plan_get", no_plan)
    assert web._history_gate_or_409("long", "old-video") is None


def test_the_draft_carries_the_channel_package_for_the_preview(tmp_path, monkeypatch):
    job, _ = _job(tmp_path, monkeypatch)
    assert editor.draft(job)["package"] is None  # no channel: the general look
    (job / "meta.json").write_text(json.dumps({"channel_profile_id": "hidden_history_files"}), encoding="utf-8")
    monkeypatch.setattr("crcontent.longform.settings.for_job", lambda job: {
        "timing": {"pad_seconds": 0.4}, "footage": {"media_dir": str(tmp_path / "media")},
        "render": {"lower_third_seconds": 4.0, "captions": False, "end_cards": {"hidden_history_files": "one"}}})
    d = editor.draft(job)
    pkg = d["package"]
    assert pkg["style"] == "case" and pkg["title_font"] == "Cinzel" and pkg["end_layout"] == "one"
    assert pkg["video_title"] == "Ocean"


def test_edited_narration_is_voiced_again_at_render_time(tmp_path, monkeypatch):
    from crcontent.longform import voice as voice_mod
    from crcontent.tts import Word

    job, _ = _job(tmp_path, monkeypatch)
    one = editor.draft(job)["script"]["scenes"][0]
    one["narration"] = "A brand new line."
    editor.apply(job, [one] + editor.draft(job)["script"]["scenes"][1:])
    assert editor.draft(job)["voices"][0] is None  # stale: the preview voices it itself, not with the old audio

    made = []

    def fake_make(script, media, out, cfg, log=print):
        made.extend(s.n for s in script.scenes)
        (out / "scene-01.mp3").write_bytes(b"new")
        return [voice_mod.Voice(1, "scene-01.mp3", 9.5, [Word("A", 0.1, 0.2)], "engine", "A brand new line.")]

    monkeypatch.setattr(voice_mod, "make_voices", fake_make)
    assert editor.revoice(job, log=lambda *_: None) == 1 and made == [1]  # only the edited scene
    slots = json.loads((job / "timeline.json").read_text(encoding="utf-8"))["slots"]
    assert slots[0]["length"] == 9.9 and slots[1]["start"] == 9.9  # re-timed to the new audio (+0.4 s pad)
    assert editor.revoice(job, log=lambda *_: None) == 0  # nothing left to voice
    assert editor.draft(job)["voices"][0]["duration"] == 9.5


def test_cut_ins_map_to_the_long_render_transitions(tmp_path, monkeypatch):
    job, _ = _job(tmp_path, monkeypatch)
    one, card, eel = editor.draft(job)["script"]["scenes"]
    assert "transition" not in one and card["transition"] == "dissolve" and eel["transition"] == "dissolve"
    editor.apply(job, [one, card, eel])  # unchanged: nothing written
    assert all("transition" not in e for e in json.loads((job / "footage.json").read_text(encoding="utf-8")))

    card["transition"], eel["transition"] = "dip", "cut"
    editor.apply(job, [one, card, eel])
    entries = json.loads((job / "footage.json").read_text(encoding="utf-8"))
    # a scene's cut in sits on the scene before it
    assert [e.get("transition") for e in entries] == ["dip_to_black", "cut", None]
    _, card2, eel2 = editor.draft(job)["script"]["scenes"]
    assert (card2["transition"], eel2["transition"]) == ("dip", "cut")


def test_graphics_on_a_long_video_are_drawn_on_its_16_9_frame(tmp_path, monkeypatch):
    from crcontent import graphic_templates as gt
    from crcontent.shorts import motion

    cmds = []
    monkeypatch.setattr(motion, "node", lambda: "node")
    monkeypatch.setattr(motion, "PROJECT", tmp_path)
    (tmp_path / "node_modules").mkdir()
    monkeypatch.setattr(gt, "CACHE_DIR", tmp_path / "cache")

    def fake_run(cmd, **k):
        cmds.append(cmd)
        if cmd[0] == "node":  # Remotion writes the clips it was given
            for c in json.loads(Path(cmd[-1]).read_text(encoding="utf-8"))["clips"]:
                Path(c["out"]).write_bytes(b"webm")

    monkeypatch.setattr(motion, "run", fake_run)
    todo = [{"id": "Fact", "at": 3.0, "clip": "clip-1", "props": {}}]
    assert motion.overlay(tmp_path, "picture.mkv", todo, log=lambda *_: None, panel=(1920, 1080)) == "picture_gfx.mkv"
    graph = cmds[-1][cmds[-1].index("-filter_complex") + 1]
    assert "scale=1920:1080" in graph and "x=(W-w)" not in graph and "PTS+3.000/TB" in graph
    assert json.loads((tmp_path / "gfx.json").read_text(encoding="utf-8"))["clips"][0]["props"] == {"wide": True}
    todo = [{"id": "Fact", "at": 3.0, "clip": "clip-1", "props": {}}]
    motion.overlay(tmp_path, "picture.mkv", todo, log=lambda *_: None)  # a Short: laid over as it is
    assert "scale=" not in cmds[-1][cmds[-1].index("-filter_complex") + 1]
    assert json.loads((tmp_path / "gfx.json").read_text(encoding="utf-8"))["clips"][0]["props"] == {}


def test_a_video_still_being_made_opens_with_what_is_ready(tmp_path, monkeypatch):
    """Create Video opens the editor as soon as the script is read; voices and footage arrive scene by scene."""
    from crcontent.longform import FOOTAGE_PARTIAL, VOICE_PARTIAL

    job, files = _job(tmp_path, monkeypatch)
    footage = json.loads((job / "footage.json").read_text(encoding="utf-8"))
    voice = json.loads((job / "voice.json").read_text(encoding="utf-8"))
    for name in ("footage.json", "voice.json", "timeline.json"):
        (job / name).unlink()

    d = editor.draft(job)  # only the script so far
    assert d["building"] and d["waiting"] == {"voice": [1, 2, 3], "footage": [1, 2, 3]}
    assert [s["narration"] for s in d["script"]["scenes"]] == ["It gags.", "", "An eel."]
    assert d["voices"] == [None, None, None] and all(s["media"] == "" for s in d["script"]["scenes"])

    (job / VOICE_PARTIAL).write_text(json.dumps(voice[:1]), encoding="utf-8")  # scene 1 voiced
    (job / FOOTAGE_PARTIAL).write_text(json.dumps(footage[2:]), encoding="utf-8")  # scene 3's footage found
    d = editor.draft(job)
    assert d["waiting"] == {"voice": [2, 3], "footage": [1, 2]}
    assert d["voices"][0]["duration"] == 7.6 and d["script"]["scenes"][2]["media"] == "output/job/c.mp4"

    with pytest.raises(ValueError):  # nothing is written back while it's being made
        editor.apply(job, d["script"]["scenes"])

    (job / "footage.json").write_text(json.dumps(footage), encoding="utf-8")
    assert editor.draft(job)["building"] is False


def test_a_long_video_dissolve_is_a_valid_script_cut():
    """The editor sends the open long video's scenes to the engine's checks as a VideoScript (it was refused)."""
    from crcontent.script import Scene as ShortScene

    assert ShortScene(narration="x", visual_query="", on_screen_text="", transition="dissolve").transition == "dissolve"


def test_the_scripts_own_sounds_and_graphics_join_the_timeline(tmp_path, monkeypatch):
    from crcontent import sfx
    from crcontent.director_plan import DirectorPlan

    job, _ = _job(tmp_path, monkeypatch)
    hit = tmp_path / "hit.wav"
    hit.write_bytes(b"x")
    monkeypatch.setattr(sfx, "sound", lambda name: hit)
    monkeypatch.setattr("crcontent.render.duration", lambda p: 0.8)
    entries = json.loads((job / "footage.json").read_text(encoding="utf-8"))
    entries[2]["sounds"] = ["whoosh"]  # scene 3 (starts at 11 s): its Sound column
    (job / "footage.json").write_text(json.dumps(entries), encoding="utf-8")
    plan = DirectorPlan.model_validate({"project": {"title": "Ocean", "format": "long"}, "scenes": [
        {"id": "s1", "narration": "It gags.", "graphic": "Fact | 17 days"}, {"id": "s2", "narration": ""},
        {"id": "s3", "narration": "An eel.", "graphic": "Label | Moray eel (Gymnothorax)"}]})
    (job / "plan.json").write_text(plan.model_dump_json(), encoding="utf-8")

    clips = editor.draft(job)["script"]["clips"]
    sound = [c for c in clips if c["track"] == "sfx"]
    assert [(c["sound"], c["start"], c["duration"]) for c in sound] == [("whoosh", 11.0, 0.8)]
    assert all("props" in c and "layer" in c for c in clips)  # every field, as the timeline reads them
    gfx = {c["template"]: c for c in clips if c["track"] == "graphics"}
    assert gfx["Fact"]["props"]["shown"] == "17" and gfx["Fact"]["start"] == 0.2
    assert gfx["LowerThird"]["props"]["title"] == "Moray eel" and gfx["LowerThird"]["start"] == 11.3
    assert all(c["origin"] == "director" for c in gfx.values())  # Remove its edits / Direct again replace them

    # the first save keeps them, and from then on they're the timeline's: not added again, not doubled in the render
    d = editor.draft(job)
    editor.apply(job, d["script"]["scenes"], d["script"]["clips"], d["script"]["tracks"])
    assert editor._edits_raw(job)["seeded"] is True
    kept = [c for c in editor.draft(job)["script"]["clips"] if c["track"] == "sfx"]
    assert len(kept) == 1
    editor.apply(job, d["script"]["scenes"], [], {})  # you deleted them all: they stay deleted
    assert editor.draft(job)["script"]["clips"] == []


def test_the_audio_tabs_voice_speed_and_music_are_saved(tmp_path, monkeypatch):
    """The editor shows the voice the video uses; sent back unchanged nothing is re-voiced, a new one re-voices all."""
    from crcontent.longform import settings

    real = settings.for_job  # the fixture stubs it; this test needs the choice laid over the settings
    job, _ = _job(tmp_path, monkeypatch)
    base = {"voice": {"engine": "elevenlabs", "edge": {"en": "en-US-AndrewMultilingualNeural", "rate": "+0%"}},
            "music": {}, "timing": {"pad_seconds": 0.4}, "footage": {"media_dir": str(tmp_path / "media")}}
    monkeypatch.setattr(settings, "load", lambda: json.loads(json.dumps(base)))
    monkeypatch.setattr(settings, "for_job", real)
    (job / settings.CHOICE).write_text(json.dumps({"voice": "", "rate": "", "music": ""}), encoding="utf-8")

    # as shown (the Settings voice, ElevenLabs kept): only the music changes
    assert not editor.choose(job, "en-US-AndrewMultilingualNeural", "+0%", "own/track.mp3")
    assert json.loads((job / settings.CHOICE).read_text(encoding="utf-8")) == {"voice": "", "rate": "", "music": "own/track.mp3"}
    assert editor.draft(job)["music"] == "own/track.mp3" and editor.draft(job)["voices"][0] is not None

    assert editor.choose(job, "en-US-AvaNeural", "+5%", "own/track.mp3")  # a new narrator: every voiced scene again
    voices = json.loads((job / "voice.json").read_text(encoding="utf-8"))
    assert [v.get("stale", False) for v in voices] == [True, False, True]  # scene 2 says nothing
    d = editor.draft(job)
    assert (d["voice"], d["rate"]) == ("en-US-AvaNeural", "+5%") and d["voices"][0] is None  # no old audio played


def test_caption_style_and_keywords_reopen_as_left(tmp_path, monkeypatch):
    job, _ = _job(tmp_path, monkeypatch)
    scenes = editor.draft(job)["script"]["scenes"]
    scenes[0]["keywords"] = ["gags"]
    editor.apply(job, scenes, captions={"size": "l", "y": 0.7})
    d = editor.draft(job)["script"]
    assert d["captions"] == {"size": "l", "y": 0.7} and d["scenes"][0]["keywords"] == ["gags"]
    assert "keywords" not in d["scenes"][2]
    editor.apply(job, d["scenes"], clips=[])  # a save without a caption style keeps the one there
    assert editor.draft(job)["script"]["captions"] == {"size": "l", "y": 0.7}


def test_an_interrupted_make_is_finished_from_its_saved_progress(tmp_path, monkeypatch):
    """The engine closed after every scene had its footage: the video is finished, not left 'being made' forever."""
    from crcontent import longform

    job, _ = _job(tmp_path, monkeypatch)
    entries = json.loads((job / "footage.json").read_text(encoding="utf-8"))
    (job / "footage.json").unlink()
    (job / longform.FOOTAGE_PARTIAL).write_text(json.dumps(entries[:2]), encoding="utf-8")
    assert not longform.finish_interrupted(job)  # scene 3 never got its footage: it has to be made again
    assert not (job / "footage.json").exists()
    (job / longform.FOOTAGE_PARTIAL).write_text(json.dumps(entries[::-1]), encoding="utf-8")  # done in any order
    assert longform.finish_interrupted(job)
    assert [e["scene"] for e in json.loads((job / "footage.json").read_text(encoding="utf-8"))] == [1, 2, 3]
    assert not (job / longform.FOOTAGE_PARTIAL).exists() and editor.draft(job)["building"] is False


def test_a_scene_split_in_the_editor_becomes_two_scenes(tmp_path, monkeypatch):
    job, _ = _job(tmp_path, monkeypatch)
    one, card, eel = editor.draft(job)["script"]["scenes"]
    one["narration"] = "It"
    second = {**one, "narration": "gags.", "on_screen_text": "", "media_start": 3.0, "broll": [], "transition": "cut"}
    assert editor.apply(job, [one, second, card, eel]) == []

    scenes = Script.load(job / "scenes.json").scenes
    assert [(s.n, s.voiceover) for s in scenes] == [(1, "It"), (4, "gags."), (2, ""), (3, "An eel.")]
    entries = json.loads((job / "footage.json").read_text(encoding="utf-8"))
    assert [e["scene"] for e in entries] == [1, 4, 2, 3] and entries[1]["chosen"]["start"] == 3.0
    assert entries[0]["transition"] == "cut"  # a hard cut between the halves
    voices = {v["scene"]: v for v in json.loads((job / "voice.json").read_text(encoding="utf-8"))}
    assert voices[4]["text"] == "It gags." and voices[1]["text"] == "It gags."  # both halves voiced again at render
    d = editor.draft(job)
    assert d["voices"][0] is None and d["voices"][1] is None
    assert [s["source_n"] for s in d["script"]["scenes"]] == [1, 4, 2, 3]


def test_a_split_scene_keeps_its_take_cut_in_the_pause(tmp_path, monkeypatch):
    import subprocess

    job, _ = _job(tmp_path, monkeypatch)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=3", str(job / "voice" / "scene-01.mp3")], check=True)
    voices = json.loads((job / "voice.json").read_text(encoding="utf-8"))
    voices[0].update(seconds=3.0, text="It gags.", words=[{"text": "It", "start": 0.2, "end": 0.6},
                                                         {"text": "gags.", "start": 1.4, "end": 2.6}])
    (job / "voice.json").write_text(json.dumps(voices), encoding="utf-8")
    one, card, eel = editor.draft(job)["script"]["scenes"]
    split = {}
    editor.apply(job, [{**one, "narration": "It"}, {**one, "narration": "gags.", "on_screen_text": ""}, card, eel], split=split)

    assert split == {1: [4]}
    v = {x["scene"]: x for x in json.loads((job / "voice.json").read_text(encoding="utf-8"))}
    assert (v[1]["seconds"], v[1]["text"], [w["text"] for w in v[1]["words"]]) == (1.0, "It", ["It"])  # cut at 1.0 s
    assert (v[4]["seconds"], v[4]["text"], v[4]["words"][0]["start"]) == (2.0, "gags.", 0.4)
    from crcontent.render import duration
    assert abs(duration(job / "voice" / v[4]["audio"]) - 2.0) < 0.1
    assert editor.revoice(job, log=lambda *_: None) == 0  # both halves keep the take: nothing to voice again


def test_a_split_in_the_silence_after_the_words_makes_a_silent_scene(tmp_path, monkeypatch):
    import subprocess

    job, _ = _job(tmp_path, monkeypatch)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=6", str(job / "voice" / "scene-01.mp3")], check=True)
    voices = json.loads((job / "voice.json").read_text(encoding="utf-8"))
    voices[0].update(seconds=6.0, text="It gags.", words=[{"text": "It", "start": 0.2, "end": 0.6},
                                                         {"text": "gags.", "start": 1.4, "end": 2.6}])
    (job / "voice.json").write_text(json.dumps(voices), encoding="utf-8")
    one, card, eel = editor.draft(job)["script"]["scenes"]
    split = {}
    # the playhead at 3.5 s, after the last word: the second half is the 2.5 s of silence (+ the 0.4 s pad)
    editor.apply(job, [one, {**one, "narration": "", "seconds": 2.9, "on_screen_text": ""}, card, eel], split=split)

    assert split == {1: [4]}
    scenes = Script.load(job / "scenes.json").scenes
    assert [(s.n, s.voiceover) for s in scenes] == [(1, "It gags."), (4, ""), (2, ""), (3, "An eel.")]
    v = {x["scene"]: x for x in json.loads((job / "voice.json").read_text(encoding="utf-8"))}
    assert (v[1]["seconds"], v[1]["text"]) == (3.5, "It gags.") and (v[4]["seconds"], v[4]["words"]) == (2.5, [])
    assert editor.revoice(job, log=lambda *_: None) == 0
    d = editor.draft(job)
    assert d["voices"][1] is None and d["script"]["scenes"][1]["seconds"] == 2.9  # silent: 2.5 s + the 0.4 s pad


def test_a_graphic_drawn_once_is_kept_and_not_drawn_again(tmp_path, monkeypatch):
    from crcontent import graphic_templates as gt
    from crcontent.shorts import motion

    drawn = []

    def fake_run(cmd, **k):
        if cmd[0] == "node":  # Remotion: writes each clip it was given
            for c in json.loads(Path(cmd[-1]).read_text(encoding="utf-8"))["clips"]:
                drawn.append(c["id"])
                Path(c["out"]).write_bytes(b"webm")

    monkeypatch.setattr(motion, "node", lambda: "node")
    monkeypatch.setattr(motion, "PROJECT", tmp_path)
    monkeypatch.setattr(gt, "CACHE_DIR", tmp_path / "cache")
    (tmp_path / "node_modules").mkdir()
    monkeypatch.setattr(motion, "run", fake_run)
    todo = lambda: [{"id": "Fact", "at": 3.0, "clip": "c1", "props": {"text": "A"}},  # noqa: E731
                    {"id": "Fact", "at": 9.0, "clip": "c2", "props": {"text": "B"}}]
    motion.overlay(tmp_path, "picture.mkv", todo(), log=lambda *_: None)
    assert drawn == ["Fact", "Fact"]
    moved = todo()
    moved[0]["at"], moved[1]["props"] = 5.0, {"text": "B changed"}  # moving one doesn't redraw it; editing one does
    motion.overlay(tmp_path, "picture.mkv", moved, log=lambda *_: None)
    assert drawn == ["Fact", "Fact", "Fact"]
    assert (tmp_path / "gfx_00.webm").read_bytes() == b"webm"


def _remotion_skipping(tmp_path, monkeypatch, skip_runs):
    """Remotion that finishes without error but writes nothing on its first `skip_runs` runs."""
    from crcontent import graphic_templates as gt
    from crcontent.shorts import motion

    runs = []

    def fake_run(cmd, **k):
        if cmd[0] == "node":
            runs.append(1)
            if len(runs) > skip_runs:
                for c in json.loads(Path(cmd[-1]).read_text(encoding="utf-8"))["clips"]:
                    Path(c["out"]).write_bytes(b"webm")

    monkeypatch.setattr(motion, "node", lambda: "node")
    monkeypatch.setattr(motion, "PROJECT", tmp_path)
    monkeypatch.setattr(gt, "CACHE_DIR", tmp_path / "cache")
    (tmp_path / "node_modules").mkdir(exist_ok=True)
    monkeypatch.setattr(motion, "run", fake_run)
    return motion, runs


def test_a_graphic_remotion_didnt_write_is_drawn_again(tmp_path, monkeypatch):
    motion, runs = _remotion_skipping(tmp_path, monkeypatch, skip_runs=1)
    todo = [{"id": "Fact", "at": 3.0, "clip": "c1", "props": {"text": "A"}}]
    assert motion.overlay(tmp_path, "picture.mkv", todo, log=lambda *_: None, strict=True) == "picture_gfx.mkv"
    assert len(runs) == 2


def test_a_long_video_stops_rather_than_finishing_without_its_graphics(tmp_path, monkeypatch):
    import pytest

    motion, _ = _remotion_skipping(tmp_path, monkeypatch, skip_runs=9)
    todo = lambda: [{"id": "Fact", "at": 3.0, "clip": "c1", "props": {"text": "A"}}]  # noqa: E731
    with pytest.raises(RuntimeError, match="render stopped"):
        motion.overlay(tmp_path, "picture.mkv", todo(), log=lambda *_: None, strict=True)
    assert motion.overlay(tmp_path, "picture.mkv", todo(), log=lambda *_: None) is None  # a Short: left out, as before


def test_a_new_take_replaces_one_scenes_voice_and_retimes_the_video(tmp_path, monkeypatch):
    """Re-voice in a long video: asked for fresh, only that scene, refused for an unsaved edit or your own recording."""
    from crcontent.longform import voice as voice_mod
    from crcontent.tts import Word

    job, _ = _job(tmp_path, monkeypatch)
    said = editor.draft(job)["script"]["scenes"][0]["narration"]
    before = json.loads((job / "voice.json").read_text(encoding="utf-8"))

    def fake_make(script, media, out, cfg, log=print, on_voice=None, fresh=False):
        assert fresh and [s.n for s in script.scenes] == [1]
        out.mkdir(parents=True, exist_ok=True)
        (out / "scene-01.mp3").write_bytes(b"new take")
        return [voice_mod.Voice(1, "scene-01.mp3", 7.5, [Word("A", 0.1, 0.2)], "engine", said)]
    monkeypatch.setattr(voice_mod, "make_voices", fake_make)

    with pytest.raises(ValueError, match="isn't saved"):
        editor.new_take(job, 1, "Something the job doesn't say.")
    got = editor.keep_take(job, editor.new_take(job, 1, said))
    assert got["scenes"][0]["duration"] == 7.5 and (job / "voice" / "scene-01.mp3").read_bytes() == b"new take"
    after = json.loads((job / "voice.json").read_text(encoding="utf-8"))
    assert after[0]["seconds"] == 7.5 and after[1:] == before[1:]
    slots = json.loads((job / "timeline.json").read_text(encoding="utf-8"))["slots"]
    assert slots[1]["start"] == slots[0]["length"] == pytest.approx(7.5 + got["pad"])
    monkeypatch.setattr(voice_mod, "recording", lambda media, n: media / "scene-01.wav")
    with pytest.raises(ValueError, match="own recording"):
        editor.new_take(job, 1, said)
