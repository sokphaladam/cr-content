"""A long video job as a draft for the editor (Storyboard + Timeline + live preview): long-video editor plan.

draft() turns the job into an editor draft (phase 1); apply() writes the editor's scene edits back into the job's own
files (phase 2), which the long-video render still reads: scenes.json, footage.json, timeline.json, voice/.
The timeline's sound clips and lane settings go in edits.json (phase 3): video.render mixes them in.
"""
import copy
import dataclasses
import hashlib
import json
import re
import shutil
import threading
from pathlib import Path

from ..config import CACHE_DIR, ROOT
from ..styles import clean_adjust
from ..tts import Word
from .. import voiceover
from . import FOOTAGE_PARTIAL, VOICE_PARTIAL
from .parse import Script
from .timing import SILENT_SEC, Timeline

EDITS = "edits.json"  # the editor's sound clips and lanes: {"clips": [...], "tracks": {...}}
SAVING = threading.RLock()  # one writer of a job's voice.json and timeline.json at a time (a save, a new take)
MEDIA_CACHE = CACHE_DIR / "longform-media"  # footage kept outside the data folder, linked in so the preview can load it


def _servable(file: str) -> str:
    """`file` as a data-folder path the engine serves (/cache, /media ...): linked (or copied) into the cache when
    it lives elsewhere, e.g. a media folder on another drive."""
    path = Path(file).resolve()
    try:
        return path.relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        pass
    key = hashlib.sha1(f"{path}|{path.stat().st_mtime}".encode()).hexdigest()[:20]
    dest = MEDIA_CACHE / f"{key}{path.suffix.lower()}"
    if not dest.exists():
        MEDIA_CACHE.mkdir(parents=True, exist_ok=True)
        try:
            dest.hardlink_to(path)
        except OSError:  # another drive
            shutil.copyfile(path, dest)
    return dest.relative_to(ROOT.resolve()).as_posix()


def _voice(audio: Path) -> str:
    """The key under which the editor's voiceover routes serve this scene's audio (an mp3 in the voiceover cache)."""
    # 20 hex characters, like voiceover.voice_key: the voiceover routes accept nothing else
    key = hashlib.sha1(f"longform|{audio.resolve()}|{audio.stat().st_mtime}".encode()).hexdigest()[:20]
    dest = voiceover.VOICE_CACHE / f"{key}.mp3"
    if not dest.exists():
        voiceover.VOICE_CACHE.mkdir(parents=True, exist_ok=True)
        if audio.suffix.lower() == ".mp3":
            shutil.copyfile(audio, dest)
        else:  # your own recording (wav, m4a, flac)
            tmp = dest.with_suffix(".part.mp3")
            voiceover.run(["ffmpeg", "-y", "-hide_banner", "-i", str(audio), "-q:a", "2", str(tmp)])
            tmp.replace(dest)
    return key


def _broll(chosen: dict, length: float) -> list[dict]:
    """A montage / Director Plan's later shots as cutaways, timed the way video.scene_clip cuts the parts."""
    parts = [p for p in chosen.get("parts") or []][1:]
    if not parts:
        return []
    weights = chosen.get("weights") or [1] * (len(parts) + 1)
    speeds = chosen.get("speeds") or [1.0] * (len(parts) + 1)
    begins = chosen.get("starts") or []
    unit = length / (sum(weights) or 1)
    starts = [unit * sum(weights[:k + 1]) for k in range(len(parts))]
    out = []
    for k, (p, at) in enumerate(zip(parts, starts)):
        if not Path(p).is_file():
            continue
        end = starts[k + 1] if k + 1 < len(starts) else length
        out.append({"media": _servable(p), "at": round(at, 2), "duration": round(end - at, 2), "fade": 0,
                    "speed": speeds[k + 1] if k + 1 < len(speeds) else 1.0,
                    "start": begins[k + 1] if k + 1 < len(begins) else 0})
    return out


def _start(chosen: dict) -> float:
    """Where a scene's first clip starts: set in the editor, else by the Director Plan."""
    return chosen.get("start", (chosen.get("starts") or [0])[0])


def _voice_view(audio: Path, text: str, v: dict) -> dict:
    """A scene's voice.json entry as the editor plays it."""
    return {"key": _voice(audio), "duration": round(float(v["seconds"]), 3),
            "words": voiceover.word_spans(text, [Word(**w) for w in v.get("words", [])])}


def draft(job: Path) -> dict:
    """The job as {script, lang, title, voices, pad, aspect}: script is a VideoScript the editor opens as a draft,
    voices[k] scene k's voiceover ({key, duration, words}, None when it has nothing to say)."""
    from . import settings

    job = Path(job)
    cfg = settings.for_job(job)
    script = Script.load(job / "scenes.json")
    # while Create Video is still making it, the steps done so far (partial files land scene by scene)
    timeline_file = job / "timeline.json"
    tl = Timeline.from_json(json.loads(timeline_file.read_text(encoding="utf-8"))) if timeline_file.exists() else None
    entries = {e["scene"]: e for e in _first_json(job, "footage.json", FOOTAGE_PARTIAL)}
    voices = {v["scene"]: v for v in _first_json(job, "voice.json", VOICE_PARTIAL)}
    slots = {s.scene: s for s in tl.slots} if tl else {}
    building = not (job / "footage.json").exists()

    starts = {ch.get("scene"): ch["title"] for ch in tl.chapters} if tl else {}  # scene number -> chapter it opens
    scenes, out_voices = [], []
    ordered = [entries.get(s.n) for s in script.scenes]
    for k, scene in enumerate(script.scenes):
        chosen = (entries.get(scene.n) or {}).get("chosen") or {}
        file = chosen.get("file") or ""
        slot = slots.get(scene.n)
        length = slot.length if slot else (0.0 if scene.voiceover.strip() else SILENT_SEC)
        v = voices.get(scene.n) or {}
        audio = job / "voice" / v["audio"] if v.get("audio") else None
        # narration edited (the render re-voices it), or not voiced yet while it's being made: no audio to play yet
        stale = _stale(v, scene.voiceover) or (building and scene.n not in voices and bool(scene.voiceover.strip()))
        spoken = bool(audio and audio.is_file() and scene.voiceover.strip()) and not stale
        scenes.append({
            "narration": scene.voiceover if spoken or stale else "",
            "visual_query": scene.visual,
            "on_screen_text": f"#{scene.rank} {scene.name}" if scene.rank else scene.text,
            "media": _servable(file) if file and Path(file).is_file() else "",
            **({} if spoken or stale else {"seconds": round(length, 2)}),
            "speed": (chosen.get("speeds") or [1.0])[0],
            "media_start": _start(chosen),
            **{k: chosen[k] for k in ENHANCE if k in chosen},
            "source_n": scene.n,  # which job scene it is (apply() matches edits back by it)
            **({"chapter": starts[scene.n]} if scene.n in starts else {}),
            **({"transition": _cut_in(ordered[k - 1])} if k else {}),  # the chapter label the preview shows
            "broll": _broll(chosen, length),
        })
        out_voices.append(_voice_view(audio, scene.voiceover, v) if spoken else None)
    edits = timeline_edits(job)
    raw = _edits_raw(job)
    post = raw.get("post") or {}  # the Post tab, as last saved
    for scene, out in zip(script.scenes, scenes):
        if words := raw.get("keywords", {}).get(str(scene.n)):
            out["keywords"] = words
    tracks = {k: v.model_dump() for k, v in edits.tracks.items()}
    clips = [c.model_dump() for c in edits.clips]
    if tl and not building and not _edits_raw(job).get("seeded"):
        # first open: the script's own sounds and graphics join the timeline (saved with the next edit)
        from ..script import Clip

        have = {c["id"] for c in clips}
        # as the saved ones are: every field filled in (the editor reads a sound clip's props too)
        clips += [Clip(**c).model_dump() for c in script_clips(job, script, tl, entries) if c["id"] not in have]
        clips += pack_clips(job, script, scenes, clips, [slots[s.n].length if s.n in slots else 0.0 for s in script.scenes])
    return {
        "script": {"title": script.title, "scenes": scenes, "caption": post.get("caption", script.description),
                   "hashtags": post.get("hashtags", []), "sources": post.get("sources", ""),
                   "pinned_comment": post.get("pinned_comment", ""),
                   "clips": clips, "tracks": tracks, **({"captions": raw["captions"]} if raw.get("captions") else {}),
                   "facts": raw.get("facts", [])},
        "lang": script.lang, "title": script.title, "voices": out_voices,
        # the narrator, speed and music it's made with (Create Video's choice over Settings), shown in the Audio tab
        "voice": (edge := cfg.get("voice", {}).get("edge", {})).get(script.lang, ""), "rate": edge.get("rate", ""),
        "music": cfg.get("music", {}).get("track", ""),  # "" = a random track
        "pad": float(cfg["timing"]["pad_seconds"]), "aspect": "16:9", "package": _package_view(job, cfg, script),
        # still being made: the scenes (numbers) waiting for a voiceover / footage
        "building": building,
        "waiting": {"voice": [s.n for s in script.scenes if s.n not in voices],
                    "footage": [s.n for s in script.scenes if s.n not in entries]} if building else None,
    }


def pack_clips(job: Path, script: Script, scenes: list[dict], clips: list[dict], lengths: list[float]) -> list[dict]:
    """The script's style pack ("Style:" line, kept in plan.json) as graphics clips, on the editor's first open: the
    16:9 version (style_packs.propose wide), clear of the script's own graphics. [] without a pack."""
    from ..director_plan import DirectorPlan
    from ..script import Clip, Scene, VideoScript
    from .. import style_packs

    try:
        plan = DirectorPlan.model_validate_json((job / "plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not plan.project.style_pack:
        return []
    vs = VideoScript(title=script.title, caption="", hashtags=[], clips=[Clip(**c) for c in clips],
                     scenes=[Scene(narration=s.voiceover, visual_query=s.visual or "x", on_screen_text=out["on_screen_text"])
                             for s, out in zip(script.scenes, scenes)])
    found = style_packs.propose(vs, plan, lengths, plan.project.style_pack, wide=True)
    return [Clip(id=f"pack-{d['id']}", origin="pack", **d["clip"]).model_dump() for d in found["decisions"]]


def _first_json(job: Path, *names: str) -> list:
    """The first of `names` in the job that exists, read as JSON; [] when none does yet."""
    for name in names:
        try:
            return json.loads((job / name).read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue
    return []


def _package_view(job: Path, cfg: dict, script: Script) -> dict | None:
    """The channel package as the editor's live preview draws it (package.py), or None for the general look."""
    from . import package as packages

    pkg = packages.package(job, script.lang)
    if pkg is None:
        return None
    keep = ("id", "style", "name", "accent", "text", "headline", "ground", "label", "chapter", "end_label", "end_title",
            "thanks", "title_seconds", "card_seconds", "of", "lang")
    rc = cfg["render"]
    sizes = packages.metrics(pkg)
    return {**{k: pkg[k] for k in keep}, **{k: sizes[k] for k in ("title_scale", "body_scale", "label_scale", "title_line")}, "title_font": pkg["title_font"][0], "body_font": pkg["body_font"][0],
            "end_layout": packages.end_layout(cfg, pkg["id"]), "end_seconds": packages.END_SECONDS,
            "lower_third_seconds": float(rc["lower_third_seconds"]), "captions": bool(rc["captions"]),
            "video_title": script.title}


RANK_TEXT = re.compile(r"^#(\d{1,3})\s+(.+)$")
# the editor's "Cut in" for a long video <-> the long render's transition on the scene before (video.TRANSITIONS):
# no plan = the crossfade setting, which the editor calls a dissolve
CUT_IN = {"cross_dissolve": "dissolve", "dip_to_black": "dip"}
CUT_OUT = {"dissolve": "cross_dissolve", "dip": "dip_to_black"}


def _cut_in(before: dict | None) -> str:
    """The editor's cut into a scene from the long render's transition on the scene before it."""
    if before is None:
        return ""
    if "transition" not in before:
        return "dissolve"
    return CUT_IN.get(before["transition"], "cut")


def _abs(media: str) -> str:
    """An editor media path (data-folder relative, or absolute) as the absolute path footage.json keeps."""
    return str(Path(media) if Path(media).is_absolute() else (ROOT / media).resolve())


ENHANCE = ("look", "adjust", "stabilize", "smooth", "background")  # a scene's own colour and clip fixes, as video.scene_clip reads them


def _footage(chosen: dict, scene: dict, length: float) -> dict:
    """`chosen` with the editor's footage edits: another clip, where it starts, its speed, and the cutaways."""
    chosen = dict(chosen)
    media = _abs(scene["media"]) if scene.get("media") else chosen.get("file", "")
    if media != chosen.get("file"):
        kind = "photo" if Path(media).suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") else "video"
        chosen = {"source": "editor", "kind": kind, "file": media}  # credits.txt asks you to check its licence
    old_broll = [(b["media"], b["at"], b["duration"], b["start"]) for b in _broll(chosen, length)]
    new_broll = sorted(scene.get("broll") or [], key=lambda b: b["at"])
    speed = float(scene.get("speed") or 1)
    first = _start(chosen)
    if old_broll != [(b["media"], b["at"], b["duration"], b.get("start") or 0) for b in new_broll]:
        # shortcut: the render cuts the shots back to back, so a cutaway lasts until the next one (or the scene's
        # end) whatever its own length; upgrade when scene_clip can return to the main clip between cutaways
        starts = [min(max(float(b["at"]), 0.0), length) for b in new_broll]
        if new_broll:
            chosen["parts"] = [media, *(_abs(b["media"]) for b in new_broll)]
            chosen["weights"] = [round(w, 3) for w in
                                 [starts[0], *(b - a for a, b in zip(starts, starts[1:])), length - starts[-1]]]
            chosen["speeds"] = [speed, *(float(b.get("speed") or 1) for b in new_broll)]
            begins = [first, *(float(b.get("start") or 0) for b in new_broll)]
            if any(begins):
                chosen["starts"] = begins
            else:
                chosen.pop("starts", None)
        else:
            for k in ("parts", "weights", "speeds", "starts"):
                chosen.pop(k, None)
    speeds = [speed, *(chosen.get("speeds") or [1.0] * len(chosen.get("parts") or [media]))[1:]]
    if any(v != 1 for v in speeds):
        chosen["speeds"] = speeds
    else:  # all normal speed: left out, as scene_clip's default (so the kept scene clip's key doesn't change)
        chosen.pop("speeds", None)
    start = float(scene.get("media_start") or 0)
    if start != first:
        chosen["start"] = round(start, 2)
    for k in ENHANCE:
        value = clean_adjust(scene.get(k)) if k == "adjust" else scene.get(k)
        if value:
            chosen[k] = value
        else:  # left out, so a scene without them keeps its clip's key
            chosen.pop(k, None)
    return chosen


def timeline_edits(job: Path):
    """The job's sound clips and lanes (edits.json) as a VideoScript, the shape timeline.sound_events / mix read."""
    from ..script import VideoScript

    try:
        data = json.loads((Path(job) / EDITS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return VideoScript(title="", scenes=[], caption="", hashtags=[], clips=data.get("clips", []),
                       tracks=data.get("tracks", {}))


def _stale(voice: dict, narration: str) -> bool:
    """Whether a scene's voiceover no longer fits: its narration was edited since it was made (voice.json keeps what
    it was made from), or the narrator or speed changed since (`stale`, choose())."""
    return bool(voice.get("stale")) or (bool(voice.get("text")) and voice["text"].strip() != narration.strip())


def revoice(job: Path, log=print) -> int:
    """Voice the scenes whose narration was edited (voice.make_voices, the job's own voice engine), then re-time the
    video. Returns how many scenes were voiced again. Runs at render time, so typing never pays for a voiceover."""
    from . import media_folder, settings, timing
    from .voice import Voice, make_voices

    job = Path(job)
    cfg = settings.for_job(job)
    script = Script.load(job / "scenes.json")
    voices = [Voice.from_json(v) for v in json.loads((job / "voice.json").read_text(encoding="utf-8"))]
    by_n = {v.scene: v for v in voices}
    todo = [s for s in script.scenes if s.n in by_n and _stale(by_n[s.n].__dict__, s.voiceover)]
    if not todo:
        return 0
    log(f"      voicing {len(todo)} edited scene{'s' if len(todo) > 1 else ''} again")
    made = make_voices(Script(script.title, script.slug, script.lang, todo), media_folder(script.slug, cfg),
                       job / "voice", cfg, log=log)
    by_n.update({v.scene: v for v in made})
    voices = [by_n[v.scene] for v in voices]
    (job / "voice.json").write_text(json.dumps([v.to_json() for v in voices], ensure_ascii=False), encoding="utf-8")
    tl = timing.build(script, voices, cfg)
    (job / "timeline.json").write_text(json.dumps(tl.to_json(), ensure_ascii=False, indent=2), encoding="utf-8")
    return len(todo)


def new_take(job: Path, n: int, narration: str, log=print):
    """Scene `n` voiced again (the editor's Re-voice) with the job's own voice engine: the Voice, its audio in
    voice/take/ until keep_take. ValueError when the job's scene doesn't say `narration` (an edit not saved yet)."""
    from . import media_folder, settings
    from .voice import make_voices, recording

    job = Path(job)
    cfg = settings.for_job(job)
    script = Script.load(job / "scenes.json")
    scene = next((s for s in script.scenes if s.n == n), None)
    if scene is None or not narration.strip() or scene.voiceover.strip() != narration.strip():
        raise ValueError("This scene's last edit isn't saved yet. Try Re-voice again in a moment.")
    media = media_folder(script.slug, cfg)
    if own := recording(media, n):
        raise ValueError(f"This scene uses your own recording ({own.name}). Replace that file to change it.")
    return make_voices(Script(script.title, script.slug, script.lang, [scene]), media, job / "voice" / "take", cfg,
                       log=log, fresh=True)[0]


def keep_take(job: Path, made) -> dict:
    """Put a new_take in the video: its audio and words in place of the scene's old ones, and the video re-timed. It
    needs approving again. Returns {pad, scenes: [the voice as the editor plays it]}, like /api/voiceover."""
    from . import settings, storyboard, timing
    from .voice import Voice

    job = Path(job)
    cfg = settings.for_job(job)
    with SAVING:  # read now, not before the voicing: the editor may have saved meanwhile
        script = Script.load(job / "scenes.json")
        voices = json.loads((job / "voice.json").read_text(encoding="utf-8"))
        audio = job / "voice" / made.audio
        (job / "voice" / "take" / made.audio).replace(audio)
        new = made.to_json()
        voices = [new if v["scene"] == made.scene else v for v in voices]
        (job / "voice.json").write_text(json.dumps(voices, ensure_ascii=False), encoding="utf-8")
        tl = timing.build(script, [Voice.from_json(v) for v in voices], cfg)
        (job / "timeline.json").write_text(json.dumps(tl.to_json(), ensure_ascii=False, indent=2), encoding="utf-8")
        (job / storyboard.APPROVAL).unlink(missing_ok=True)
    return {"pad": float(cfg["timing"]["pad_seconds"]), "scenes": [_voice_view(audio, made.text, new)]}


def choose(job: Path, voice: str, rate: str, music: str) -> bool:
    """The editor's narrator, speed and music as the video's own (choice.json). True when the voice it's made with
    changed: every voiced scene is then marked to be voiced again at render time (revoice)."""
    from . import pair, settings, storyboard

    job = Path(job)
    before = settings.for_job(job)["voice"]
    try:
        kept = json.loads((job / settings.CHOICE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        kept = {}
    # the editor shows the voice and speed the video uses (draft()): sent back unchanged, they stay as they were
    # stored (an empty choice keeps the Settings engine, e.g. ElevenLabs, instead of picking an Edge voice)
    if voice and voice == before["edge"].get(voice.split("-")[0]):
        voice = kept.get("voice", "")
    if rate == before["edge"].get("rate"):
        rate = kept.get("rate", "")
    settings.save_choice(job, voice, rate, music)
    if music != kept.get("music", ""):
        pair.sync_music(job, music)
    if settings.for_job(job)["voice"] == before:
        return False
    path = job / "voice.json"
    if path.exists():
        voices = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps([{**v, "stale": True} if v.get("audio") else v for v in voices], ensure_ascii=False),
                        encoding="utf-8")
    (job / storyboard.APPROVAL).unlink(missing_ok=True)  # the approval was for the old voice
    return True


def _split_voice(job: Path, v: dict, original: str, head: str, tail: str, n: int, tail_seconds: float = 0.0) -> dict | None:
    """A scene split in the editor: its voiceover `v` cut in the pause between `head` and `tail`, so each half keeps
    its piece of the same take (no new voice). No `tail`: cut `tail_seconds` before the end, in the silence after
    the last word (the second half is that silence). `v` becomes the first half; the second half's entry (scene `n`)
    is returned. None when the halves aren't `original` split in two or the audio doesn't say it (then the render
    voices them again)."""
    from ..render import run

    original, head, tail = original.strip(), head.strip(), tail.strip()
    src = job / "voice" / (v.get("audio") or "")
    words = v.get("words") or []
    if not (v.get("audio") and src.is_file() and words and head) or _stale(v, original):
        return None
    if not tail:
        at = round(float(v["seconds"]) - tail_seconds, 3)
        if head != original or tail_seconds <= 0 or at <= words[-1]["end"]:
            return None
        k = len(words)
    else:
        if not original.endswith(tail) or " ".join(original.split()) != " ".join(f"{head} {tail}".split()):
            return None
        c = len(original) - len(tail)  # where the second half starts in the text
        spans = voiceover.word_spans(original, [Word(w["text"], w["start"], w["end"]) for w in words])
        k = next((i for i, w in enumerate(spans) if w["at"] and w["at"][0] >= c), 0)
        if k == 0:
            return None
        at = round((words[k - 1]["end"] + words[k]["start"]) / 2, 3)  # in the pause between the two words
    tag = hashlib.md5(f"{v['audio']}|{at}".encode()).hexdigest()[:6]
    first, second = f"scene-{v['scene']:02d}-{tag}a.mp3", f"scene-{n:02d}-{tag}b.mp3"
    run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-t", str(at), "-c:a", "libmp3lame", "-q:a", "2", str(job / "voice" / first)])
    run(["ffmpeg", "-v", "error", "-y", "-ss", str(at), "-i", str(src), "-c:a", "libmp3lame", "-q:a", "2", str(job / "voice" / second)])
    rest = {**v, "scene": n, "audio": second, "seconds": round(float(v["seconds"]) - at, 3), "text": tail, "stale": False,
            "words": [{**w, "start": round(max(0.0, w["start"] - at), 3), "end": round(max(0.0, w["end"] - at), 3)} for w in words[k:]]}
    v.update(audio=first, seconds=at, text=head, stale=False, words=words[:k])
    return rest


def apply(job: Path, scenes: list[dict], clips: list[dict] | None = None, tracks: dict | None = None,
          captions: dict | None = None, facts: list[str] | None = None, post: dict | None = None,
          split: dict | None = None) -> list[str]:
    """Write the editor's scenes back into the job: their order (scenes deleted in the editor are left out),
    on-screen text, narration (voiced again at render time: revoice) and footage edits; and its sound clips and lanes
    (edits.json, when given). The timeline (scene starts, chapters) is rebuilt and the storyboard needs approving
    again. Returns notes on what wasn't used: new scenes (no voiceover for them). `split`, when given, is filled with
    each split scene's new scene numbers ({old n: [new n, ...]}, in order), for the editor to take on."""
    from . import _save, pair, settings, storyboard, timing
    from .voice import Voice

    job = Path(job)
    if not (job / "footage.json").exists():
        raise ValueError("It's still getting the footage: your edits are saved once that's done.")
    cfg = settings.for_job(job)
    pair.check_scenes(job, [e.get("source_n") or 0 for e in scenes])
    script = Script.load(job / "scenes.json")
    tl = Timeline.from_json(json.loads((job / "timeline.json").read_text(encoding="utf-8")))
    entries = {e["scene"]: e for e in json.loads((job / "footage.json").read_text(encoding="utf-8"))}
    lengths = {s.scene: s.length for s in tl.slots}
    by_n = {s.n: s for s in script.scenes}
    voices = json.loads((job / "voice.json").read_text(encoding="utf-8"))
    voice_of = {v["scene"]: v for v in voices}
    notes, kept, out, used = [], [], [], []  # used: the edits kept, in the same order as kept and out
    said_before = {s.n: s.voiceover for s in script.scenes}
    next_n = max(by_n, default=0) + 1
    for k, edit in enumerate(scenes):
        old = by_n.get(edit.get("source_n"))
        if old is None:
            notes.append(f"Scene {k + 1} is new: add it to the script to give it a voiceover")
            continue
        if any(s.n == old.n for s in kept):  # a scene split in the editor: this half becomes a scene of its own
            src = old.n
            # voiceover "": this half says what its edit says (none for the silence after the last word)
            old = dataclasses.replace(old, n=next_n, voiceover="", sounds=[], files=list(old.files), sources=list(old.sources))
            entries[old.n] = {**copy.deepcopy(entries[src]), "scene": old.n}
            lengths[old.n] = lengths.get(src, 0.0)
            if src in voice_of:
                head = next((s.voiceover for s in kept if s.n == src), "")
                # shortcut: only a scene cut in two per save keeps its take; more pieces at once are voiced again
                tail = edit.get("narration") or ""
                try:
                    rest = _split_voice(job, voice_of[src], said_before[src], head, tail, old.n,
                                        float(edit.get("seconds") or 0) - float(cfg["timing"]["pad_seconds"]))  # its seconds hold the pause too
                except (RuntimeError, OSError):  # couldn't cut the audio: voiced again at render, the edit still saves
                    rest = None
                # else the old take until the render voices its own words (revoice: text != narration); a silent half
                # that couldn't be cut is a silent scene
                if rest or tail.strip():
                    voice_of[old.n] = rest or {**voice_of[src], "scene": old.n, "text": voice_of[src].get("text") or said_before[src]}
                    voices.append(voice_of[old.n])
            if split is not None:
                split.setdefault(src, []).append(old.n)
            next_n += 1
        said = (edit.get("narration") or "").strip()
        if said and said != old.voiceover.strip() and old.n in voice_of:
            v = voice_of[old.n]
            if not v.get("text"):  # remember what the audio says before the narration changes (older voice.json)
                v["text"] = old.voiceover
            old.voiceover = said
        text = (edit.get("on_screen_text") or "").strip()
        rank = RANK_TEXT.match(text)
        # like parse.py: a title card keeps "#1 HAGFISH" as its text too (video.text_ass skips a scene with none)
        old.rank, old.name = (int(rank[1]), rank[2]) if rank else (None, "")
        old.text = text
        kept.append(old)
        used.append(edit)
        entry = entries[old.n]
        entry["chosen"] = _footage(entry["chosen"], edit, lengths.get(old.n, 0.0))
        out.append(entry)
    if not kept:
        raise ValueError("A long video needs at least one of its scenes.")
    # each scene's cut in is kept on the scene before it (video.transition), in the new order
    for k, edit in enumerate(used[1:], start=1):
        want = edit.get("transition")
        if want is not None and want != _cut_in(out[k - 1]):
            out[k - 1]["transition"] = CUT_OUT.get(want, "cut")
    before = _edits_raw(job)
    if clips is not None or tracks is not None or captions is not None:
        from ..script import VideoScript

        # validated like a Short's timeline (script.Clip / TrackState) before it's kept
        edits = VideoScript(title="", scenes=[], caption="", hashtags=[], clips=clips or [], tracks=tracks or {})
        # seeded: the script's own sounds and graphics are on the timeline now, and the render plays the timeline's.
        # captions / keywords: the editor's caption style and caption keywords (by job scene), kept so they reopen as
        # left (the long render draws its own text from the channel package and doesn't read them yet)
        (job / EDITS).write_text(json.dumps({
            "clips": [c.model_dump() for c in edits.clips] if clips is not None else before.get("clips", []),
            "tracks": {k: v.model_dump() for k, v in edits.tracks.items()} if tracks is not None else before.get("tracks", {}),
            "seeded": True,
            "captions": captions if captions is not None else before.get("captions", {}),
        "facts": [f.strip() for f in facts if f.strip()] if facts is not None else before.get("facts", []),  # Fact check notes
        # the Post tab: {caption, hashtags, sources, pinned_comment}; the render's description.txt and post.txt use it
        "post": post if post is not None else before.get("post", {}),
            "keywords": {str(s.n): e["keywords"] for s, e in zip(kept, used) if e.get("keywords")},
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    script.scenes = kept
    script.save(job / "scenes.json")
    (job / "voice.json").write_text(json.dumps(voices, ensure_ascii=False), encoding="utf-8")
    voices = [Voice.from_json(v) for v in voices]
    tl = timing.build(script, voices, cfg)
    (job / "timeline.json").write_text(json.dumps(tl.to_json(), ensure_ascii=False, indent=2), encoding="utf-8")
    _save(job, out, cfg, script)  # footage.json and storyboard.html
    # the approval's fingerprint doesn't see start, speed, cutaways or text: any edit needs approving again
    (job / storyboard.APPROVAL).unlink(missing_ok=True)
    pair.sync_edits(job, before, _edits_raw(job))  # both timelines are rebuilt by now
    return notes


def _edits_raw(job: Path) -> dict:
    try:
        return json.loads((Path(job) / EDITS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def script_clips(job: Path, script: Script, tl: Timeline, entries: dict) -> list[dict]:
    """The script's own sounds (its Sound column, one per cut) and graphics (its Director Plan's "Graphic:" lines) as
    timeline clips, at the times the render plays them (video.plan_sounds). The editor puts them on the timeline the
    first time the video opens, so you see and move what you wrote; from then on the timeline is what renders."""
    from .. import edit_director, sfx
    from ..render import duration
    from ..director_plan import DirectorPlan

    slots = {s.scene: s for s in tl.slots}
    clips, k = [], 0
    for scene in script.scenes:
        slot = slots.get(scene.n)
        entry = entries.get(scene.n) or {}
        if not slot:
            continue
        chosen = entry.get("chosen") or {}
        weights = chosen.get("weights") or [1] * max(len(chosen.get("parts") or []), 1)
        unit = slot.length / (sum(weights) or 1)
        for i, name in enumerate(chosen.get("sounds") or entry.get("sounds") or scene.sounds or []):
            if name not in sfx.SOUNDS:
                continue
            k += 1
            try:
                length = duration(sfx.sound(name))
            except Exception:  # noqa: BLE001 - a sound that can't be made yet: its usual length
                length = 1.0
            at = slot.start + unit * sum(weights[:i])
            clips.append({"id": f"script-sfx-{k}", "track": "sfx", "start": round(at, 2), "duration": round(min(length, 3.0), 2),
                          "sound": name, "gain": 0.9, "note": f"From your script (scene {scene.n})."})
    try:
        plan = DirectorPlan.model_validate_json((Path(job) / "plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        plan = None
    order = {s.n: i for i, s in enumerate(script.scenes)}
    for i, p in enumerate(plan.scenes if plan else []):
        if not p.graphic or i >= len(script.scenes):
            continue
        slot = slots.get(script.scenes[i].n)
        card = edit_director.CARD_SEC if script.scenes[i].rank else 0.0  # after its chapter card, not under it
        d = slot and edit_director.script_graphic(p.graphic, slot.start + card, slot.length - card, order[script.scenes[i].n],
                                                  None, edit_director._graphic)
        if d:
            # the Edit Director's: Remove its edits / Direct again replace it (it makes the script's graphics again)
            clips.append({**d["clip"], "id": f"script-gfx-{i + 1}", "origin": "director", "note": f"From your script (scene {i + 1})."})
    return clips
