"""A long video in two languages: two job folders linked by meta.json "pair", with the same scenes (by number).

create() / finish() make the other language's folder from a finished one: its footage as it is, its own words, voice,
timing, cards and title cards. After that sync_footage() and sync_edits() carry one's footage, order, sounds, graphics
and music over to the other as they're edited; words, voice and when things play stay each language's own.
"""
import copy
import json
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from . import VOICE_PARTIAL, _write, media_folder
from .parse import Chapter, Script, parse
from .timing import Timeline

PENDING = "linked.json"  # in a folder still being made: the footage, clips and post text waiting for its timing
CHUNK = 20               # scenes per translation request: a whole script at once can be cut off
OWN_CARDS = ("card", "placeholder")  # pictures with words drawn on them: each language draws its own


def _json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _meta(job: Path, **changes) -> dict:
    """meta.json with `changes` (None removes a key), saved when there are any."""
    meta = _json(job / "meta.json", {})
    if changes:
        meta = {k: v for k, v in {**meta, **changes}.items() if v is not None}
        tmp = job / "meta.json.tmp"
        tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, job / "meta.json")
    return meta


def twin(job: Path) -> Path | None:
    """The same video in the other language (None: not linked, or that one was deleted)."""
    job = Path(job)
    name = _meta(job).get("pair") or ""
    other = job.parent / Path(name).name
    return other if name and other.is_dir() and _meta(other).get("pair") == job.name else None


def link(a: Path, b: Path) -> None:
    """Link two finished long videos of the same script. ValueError when they don't match."""
    for job in (a, b):
        if not (job / "footage.json").exists():
            raise ValueError("Both videos have to be finished being made first.")
        if twin(job):
            raise ValueError("One of them is already linked to another video.")
    one, two = Script.load(a / "scenes.json"), Script.load(b / "scenes.json")
    if one.lang == two.lang:
        raise ValueError("Both videos are in the same language.")
    if [s.n for s in one.scenes] != [s.n for s in two.scenes]:
        raise ValueError(f"Both languages need the same scenes: this video has {len(one.scenes)}, the other has "
                         f"{len(two.scenes)}" + (" in another order." if len(one.scenes) == len(two.scenes) else "."))
    _meta(a, pair=b.name)
    _meta(b, pair=a.name)


def unlink(job: Path) -> None:
    """Two separate videos again; both are kept as they are."""
    other = twin(job)
    _meta(job, pair=None)
    if other:
        _meta(other, pair=None)


# ---------- making the other language ----------

def _video_script(job: Path):
    """The job as the editor shows it (its clips and post text included), as a VideoScript."""
    from ..script import VideoScript
    from .editor import draft

    return VideoScript(**draft(job)["script"])


def translate(job: Path, lang: str, log=print):
    """(the job's words in `lang` as a VideoScript, its chapters' titles), by Gemini in parts."""
    from ..script import TextOverlay, VideoScript, translate_script

    script = Script.load(job / "scenes.json")
    base = _video_script(job)
    starts = [s.start for s in _timeline(job).slots]
    cuts = list(range(0, len(base.scenes), CHUNK))
    log(f"      translating {len(base.scenes)} scenes in {len(cuts)} part{'s' if len(cuts) > 1 else ''}")

    def part(i: int):
        lo, hi = (0.0 if i == 0 else starts[i]), (starts[i + CHUNK] if i + CHUNK < len(starts) else float("inf"))
        first = i == 0
        scenes = [s.model_copy(deep=True) for s in base.scenes[i:i + CHUNK]]
        if first:  # the chapters' titles go along as texts of the first scene
            scenes[0].texts = [TextOverlay(text=c.title) for c in script.chapters]
        return translate_script(VideoScript(
            title=base.title, scenes=scenes, caption=base.caption if first else "", hashtags=base.hashtags if first else [],
            pinned_comment=base.pinned_comment if first else "", clips=[c for c in base.clips if lo <= c.start < hi]), lang)

    with ThreadPoolExecutor(4) as pool:
        parts = list(pool.map(part, cuts))
    out = parts[0].model_copy(update={"scenes": [s for p in parts for s in p.scenes], "clips": [c for p in parts for c in p.clips]})
    return out, [t.text for t in parts[0].scenes[0].texts]


def pasted(job: Path, text: str, lang: str):
    """The same two things from a pasted script in `lang`: the long-video table, or any layout the importer reads."""
    import tempfile

    from .. import references
    from ..history import pasted as research
    from ..importer import detect_lang, import_script
    from ..script import Scene, VideoScript

    text = research.split(text)[0]  # a research section is never narration
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp) / "script.md"
        probe.write_text(text, encoding="utf-8")
        try:
            table = parse(probe)
        except ValueError:
            table = None
    if table:
        words = VideoScript(title=table.title, caption=table.description, hashtags=[], scenes=[
            Scene(narration=s.voiceover, visual_query=s.visual, on_screen_text=s.text) for s in table.scenes])
        titles = [c.title for c in table.chapters]
    else:
        words = import_script(references.strip(text), "auto", bool(os.getenv("GEMINI_API_KEY")) and not references.FILE.search(text))[0]
        titles = []
    if detect_lang(" ".join(s.narration for s in words.scenes)) != lang:
        raise ValueError("That script isn't in the language you're adding.")
    have = len(Script.load(job / "scenes.json").scenes)
    if len(words.scenes) != have:
        raise ValueError(f"Both languages need the same scenes: this video has {have}, that script has {len(words.scenes)}.")
    return words, titles


def create(job: Path, lang: str, words, titles: list[str], voice: str = "") -> Path:
    """The other language's folder, linked and with its footage, ready for finish() to voice. `words`: a VideoScript of
    the same scenes; its clips are used when it has any (a translation), else the job's own."""
    from ..director_plan import DirectorPlan, longform_markdown
    from ..pipeline import slugify
    from ..plan_render import _match
    from ..profiles import PROFILES, theme_captions
    from .editor import RANK_TEXT, _edits_raw
    from .settings import for_job, save_choice

    script, base = Script.load(job / "scenes.json"), _video_script(job)
    if twin(job):
        raise ValueError("This video already has its other language.")
    if len(words.scenes) != len(script.scenes):
        raise ValueError("The video's scenes changed meanwhile. Try again.")
    if lang == script.lang:
        raise ValueError("This video is already in that language.")
    spoken = [s.voiceover for s in script.scenes]
    for scene, new in zip(script.scenes, words.scenes):
        scene.voiceover, scene.text = new.narration.strip(), new.on_screen_text.strip()
        rank = RANK_TEXT.match(scene.text)
        if scene.rank and not rank:  # a title card stays one, whatever the translation did with its "#3"
            scene.text = f"#{scene.rank} {scene.text.lstrip('# ') or scene.name}"
            rank = RANK_TEXT.match(scene.text)
        scene.rank, scene.name = (int(rank[1]), rank[2]) if rank else (None, "")
    # chapters without titles in this language start at the title cards instead (timing.build)
    chapters = [Chapter(c.planned, t) for c, t in zip(script.chapters, titles)] if len(titles) == len(script.chapters) else []
    folder = job.parent / f"{datetime.now():%Y%m%d-%H%M%S}-{lang}-{slugify(words.title)}"
    folder.mkdir(parents=True)
    # its own slug: your recordings in media/<slug>/ are the first language's
    Script(words.title, f"{script.slug}-{lang}", lang, script.scenes, description=words.caption, chapters=chapters).save(folder / "scenes.json")
    meta = _meta(job)
    _meta(folder, kind="long_video", lang=lang, title=words.title, topic=words.title, script=str((folder / "script.md").resolve()),
          created=datetime.now().isoformat(timespec="seconds"), **{k: v for k, v in meta.items() if k.startswith("channel_profile_")})
    cfg = for_job(job)
    save_choice(folder, voice, cfg["voice"]["edge"].get("rate", ""), cfg["music"].get("track", ""))
    try:
        plan = DirectorPlan.model_validate_json((job / "plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        plan = None
    if plan:
        plan.project.title, plan.project.language = words.title, lang
        said, by_id = {}, {p.id: p for p in plan.scenes}
        for i, pid in _match(plan, spoken).items():  # by words: scenes may have been deleted or reworded since
            p, new = by_id[pid], script.scenes[i]
            p.narration, p.on_screen_text = new.voiceover, new.text
            p.viewer_question = ""  # still in the first language, and a style pack puts it on screen
            said[pid] = new.voiceover
        for shot in plan.shots:
            shot.narration_reference = said.get(shot.scene_id, shot.narration_reference)
        for loop in plan.story.loops:
            loop.question = ""
        (folder / "plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
        (folder / "script.md").write_text(longform_markdown(plan), encoding="utf-8")
    # a history video's research goes along; its approvals don't: this language's words get their own review
    if research := _json(job / "research.json"):
        _write(folder / "research.json", {**research, "id": folder.name, "project_ref": folder.name})
    shutil.copytree(job / "storyboard", folder / "storyboard", dirs_exist_ok=True)
    raw = _edits_raw(job)
    clips = words.clips
    remade = []
    if not clips:  # a pasted script: a style pack's graphics are made again from its words (finish), yours are kept
        packed = bool(plan and plan.project.style_pack)
        clips = [c for c in base.clips if not (packed and c.origin == "pack")]
        remade = [[c.id, _scene_at(c.start, _spans(job)), c.template] for c in base.clips if packed and c.origin == "pack"]
    _write(folder / PENDING, {  # not footage.partial.json: an editor open on it before the timing would save its cuts at 0 s
        "footage": _json(job / "footage.json", []),
        "clips": [c.model_dump() for c in clips], "pack": not words.clips, "remade": remade, "slots": _spans(job),
        "edits": {"tracks": raw.get("tracks", {}), "facts": raw.get("facts", []), "seeded": True, "keywords": {},
                  "captions": theme_captions(PROFILES.get(meta.get("channel_profile_id", "")), lang).model_dump(),
                  "post": {"caption": words.caption, "hashtags": words.hashtags, "sources": base.sources,
                           "pinned_comment": words.pinned_comment}}})
    _meta(job, pair=folder.name)
    _meta(folder, pair=job.name)
    return folder


def finish(job: Path, log=print) -> None:
    """Voice a folder create() made, time it and put its footage, cards and clips in place. Safe to run again after it
    stopped part way: scenes already voiced come from the cache."""
    from . import footage, settings, storyboard, timing, voice
    from .editor import EDITS, pack_clips

    cfg, script, pending = settings.for_job(job), Script.load(job / "scenes.json"), _json(job / PENDING)
    media = media_folder(script.slug, cfg)
    log(f"[2/7] Voiceover ({cfg['voice']['engine']})")
    voices = voice.make_voices(script, media, job / "voice", cfg, log=log,
                               on_voice=lambda so_far: _write(job / VOICE_PARTIAL, [v.to_json() for v in so_far]))
    _write(job / "voice.json", [v.to_json() for v in voices])
    (job / VOICE_PARTIAL).unlink(missing_ok=True)
    log("[3/7] Timing")
    tl = timing.build(script, voices, cfg)
    _write(job / "timeline.json", tl.to_json())
    log("[4/7] Footage (the same as the other language)")
    entries = pending["footage"]
    lengths = {s.scene: s.length for s in tl.slots}
    for entry, scene in zip(entries, script.scenes):
        entry["length"], entry["card"] = lengths[scene.n], footage.local_card(scene)
        if entry["chosen"]["source"] in OWN_CARDS:
            entry["chosen"] = footage.make_card(entry, scene, job / "storyboard", cfg, script.lang)
    log("[5/7] Storyboard")
    clips = [{**c, "start": moment(c["start"], pending["slots"], _spans(job))} for c in pending["clips"]]
    if pending["pack"]:
        packed = pack_clips(job, script, [{"on_screen_text": s.text} for s in script.scenes], clips, [lengths[s.n] for s in script.scenes])
        remade = pending["remade"]
        for c in packed:  # the first language's one in the same scene: the same id, so an edit to it reaches this one
            same = next((r for r in remade if r[1:] == [_scene_at(c["start"], _spans(job)), c["template"]]), None)
            if same:
                remade.remove(same)
                c["id"] = same[0]
        clips += packed
    _write(job / EDITS, {**pending["edits"], "clips": clips})
    _write(job / "footage.json", entries)  # last: the video counts as made once this is there
    storyboard.write(job, media)
    (job / PENDING).unlink(missing_ok=True)


# ---------- keeping the two in step ----------

def _timeline(job: Path) -> Timeline:
    return Timeline.from_json(json.loads((job / "timeline.json").read_text(encoding="utf-8")))


def _spans(job: Path) -> list:
    """[scene number, start, length] of each scene."""
    return [[s.scene, s.start, s.length] for s in _timeline(job).slots]


def _scene_at(t: float, spans: list) -> int:
    return next((n for n, start, length in spans if t < start + length), 0)


def moment(t: float, here: list, there: list) -> float:
    """`t` seconds into the video that `here` measures -> the same moment in the other one: as far into its scene."""
    to = {n: (start, length) for n, start, length in there}
    for n, start, length in here:
        if length > 0 and t < start + length and n in to:
            return round(to[n][0] + max(0.0, t - start) / length * to[n][1], 2)
    end = lambda spans: spans[-1][1] + spans[-1][2] if spans else 0.0
    return round(max(0.0, t - end(here) + end(there)), 2)


def _ready(job: Path) -> Path | None:
    other = twin(job)
    return other if other and (other / "footage.json").exists() else None


def check_scenes(job: Path, numbers: list[int]) -> None:
    """ValueError when a save would leave the two languages with different scenes."""
    if twin(job) and sorted(numbers) != sorted(s.n for s in Script.load(job / "scenes.json").scenes):
        raise ValueError("This video has two languages, and both need the same scenes. Undo the scene you added, split "
                         "or deleted, or unlink the languages first.")


def sync_footage(job: Path, before: list[dict], after: list[dict]) -> None:
    """Carry what changed in this video's footage.json (a scene's footage, its cut, the order) to the other language."""
    from . import settings, storyboard, timing
    from .editor import SAVING
    from .voice import Voice

    other = _ready(job)
    was = {e["scene"]: e for e in before}
    order = [e["scene"] for e in after]
    changed = [e for e in after if e["scene"] in was
               and any(e.get(k) != was[e["scene"]].get(k) for k in ("chosen", "transition", "alternatives"))]
    if not other or not (changed or order != [e["scene"] for e in before]):
        return
    with SAVING:
        theirs = {e["scene"]: e for e in _json(other / "footage.json", [])}
        script = Script.load(other / "scenes.json")
        if sorted(theirs) != sorted(order) or sorted(s.n for s in script.scenes) != sorted(order):
            return  # not the same scenes any more: nothing to match them by
        for e in changed:
            mine = theirs[e["scene"]]
            if "transition" in e:
                mine["transition"] = e["transition"]
            if e["chosen"]["source"] in OWN_CARDS:
                continue
            if e["chosen"] != was[e["scene"]].get("chosen"):
                thumb = f"scene-{e['scene']:02d}.jpg"
                if (job / "storyboard" / thumb).exists():
                    shutil.copy(job / "storyboard" / thumb, other / "storyboard" / thumb)
                mine.pop("credits", None)
            for k in ("chosen", "credits", "alternatives", "query", "kind", "flags"):
                if k in e:
                    mine[k] = copy.deepcopy(e[k])
        by_n = {s.n: s for s in script.scenes}
        script.scenes = [by_n[n] for n in order]
        script.save(other / "scenes.json")
        cfg = settings.for_job(other)
        voices = [Voice.from_json(v) for v in _json(other / "voice.json", [])]
        _write(other / "timeline.json", timing.build(script, voices, cfg).to_json())
        _write(other / "footage.json", [theirs[n] for n in order])
        (other / storyboard.APPROVAL).unlink(missing_ok=True)
        storyboard.write(other, media_folder(script.slug, cfg))


def _text_keys(template: str) -> set[str]:
    from ..graphic_templates import TEMPLATES

    return {f["key"] for f in TEMPLATES.get(template, {"fields": []})["fields"] if f["type"] == "text"}


def _find(theirs: list[dict], c: dict, mine: dict) -> dict | None:
    """The other language's version of clip `c`: the one with its id. A clip whose id was taken over there got "~"
    added, so with X and X~ on one side, X~ is the other side's X, and X was never there."""
    cid = c["id"]
    if cid + "~" in mine:
        return None
    ids = {o["id"]: o for o in theirs}
    return ids.get(cid[:-1] if cid.endswith("~") else cid + "~") or (None if cid.endswith("~") else ids.get(cid))


def sync_edits(job: Path, before: dict, after: dict) -> None:
    """Carry what changed in this video's edits.json (its sounds, graphics and lanes) to the other language: a
    graphic's words stay each language's own, and a moved clip lands as far into its scene there."""
    from . import storyboard
    from .editor import EDITS, SAVING

    other = _ready(job)
    if not other or not before.get("seeded"):  # the first save only writes down what the other one already got
        return
    old, new = ({c["id"]: c for c in e.get("clips", [])} for e in (before, after))
    lanes = {k: v for k, v in after.get("tracks", {}).items() if v != before.get("tracks", {}).get(k)}
    if old == new and not lanes:
        return
    with SAVING:
        theirs = _json(other / EDITS, {})
        clips = theirs.get("clips", [])
        here, there = _spans(job), _spans(other)
        for cid, c in old.items():
            if cid not in new and (gone := _find(clips, c, old)):
                clips.remove(gone)
        for cid, c in new.items():
            was = old.get(cid)
            if c == was:
                continue
            if was is None:  # new here: new there too, with these words until you change them
                taken = any(o["id"] == cid for o in clips)
                clips.append({**copy.deepcopy(c), "id": cid + "~" if taken else cid, "start": moment(c["start"], here, there)})
                continue
            mine = _find(clips, was, old)
            if mine is None:
                continue  # it never had this one
            words = _text_keys(c.get("template", ""))
            mine.update({k: v for k, v in c.items() if k not in ("id", "props", "start") and v != was.get(k)})
            if c["start"] != was["start"]:
                mine["start"] = moment(c["start"], here, there)
            mine["props"] = {**mine.get("props", {}), **{k: v for k, v in c.get("props", {}).items()
                                                        if k not in words and v != was.get("props", {}).get(k)}}
        _write(other / EDITS, {**theirs, "clips": clips, "tracks": {**theirs.get("tracks", {}), **lanes}})
        (other / storyboard.APPROVAL).unlink(missing_ok=True)


def sync_music(job: Path, music: str) -> None:
    """The same music in the other language; its narrator and speed stay its own."""
    from . import settings, storyboard

    if other := _ready(job):
        kept = _json(other / settings.CHOICE, {})
        settings.save_choice(other, kept.get("voice", ""), kept.get("rate", ""), music)
        (other / storyboard.APPROVAL).unlink(missing_ok=True)
