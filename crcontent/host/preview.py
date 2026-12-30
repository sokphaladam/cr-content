"""A few seconds of a Short with its host moving, before the render: the same voice, movement and captions as the render
(pipeline.make_video), smaller, over the scenes' own footage without their effects and cut styles."""
import hashlib
import json
import shutil
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import config
from . import HERE, VERSION as RENDERER, analysis, overlay, runtime, windows

VERSION = 1  # raise it when the same request draws something else: older cached previews are then left alone
SIZE = (540, 960)


def _own(media: str) -> Path | None:
    """The scene's file, if it's there and inside the data folder."""
    path = (config.ROOT / media).resolve() if media else None
    return path if path and path.is_file() and config.ROOT.resolve() in path.parents else None


def _voices(script, voice: str, rate: str) -> list[Path | None]:
    """Each scene's voiceover file (None: a silent scene), whether it's been made or not."""
    from ..voiceover import VOICE_CACHE, voice_key

    return [VOICE_CACHE / f"{voice_key(s.narration, voice, rate)}.mp3" if s.narration.strip() else None for s in script.scenes]


def problem(script, voice: str, rate: str) -> str:
    """Why this script's host can't be previewed ("" = it can)."""
    from ..pipeline import script_aspect

    if script.host is None:
        return "Add the host first."
    if not any(s.narration.strip() for s in script.scenes):
        return "Write a voiceover first: the host speaks it."
    if any(v and not v.is_file() for v in _voices(script, voice, rate)):  # never made here: it can cost money
        return "The voiceover isn't ready. Press Play on the preview to make it, then try again."
    if script_aspect(script) != "9:16":
        return "The host only shows in vertical videos, and this one renders 16:9."
    state, message = runtime.check(script.host.character)
    return "" if state == "ready" else message


def _key(script, lang: str, voice: str, rate: str, start: float, seconds: float) -> str:
    """Changes with anything the preview shows: the script, the voice takes, the footage, the character, this code."""
    def stamp(path: Path | None):
        return path and path.is_file() and (path.name, path.stat().st_mtime_ns, path.stat().st_size)

    files = [_own(m) for s in script.scenes for m in (s.media, s.media2, *(b.media for b in s.broll))]
    made_from = {"script": script.model_dump(mode="json", exclude={"caption", "hashtags", "facts", "sources", "pinned_comment"}),
                 "lang": lang, "voice": voice, "rate": rate, "start": start, "seconds": seconds,
                 "files": [stamp(f) for f in (*_voices(script, voice, rate), *files)],
                 "art": [stamp(f) for f in sorted((HERE / script.host.character).rglob("*")) if f.suffix in (".png", ".json")],
                 "size": SIZE, "version": [VERSION, RENDERER, analysis.VERSION]}
    return hashlib.sha256(json.dumps(made_from, sort_keys=True).encode()).hexdigest()[:32]


def make(script, lang: str, voice: str, rate: str, start: float, seconds: float, log=print) -> dict:
    """{"video": its path in the data folder, "start", "seconds", "notes": what to know about it}. `log` also gets
    "@progress fraction text" lines, and stops the work by raising."""
    from .. import graphic_templates as gt, pacing, timeline
    from ..pipeline import host_events, voice_scenes, write_captions
    from ..render import _with_emoji, concat, render_scene, run
    from ..shorts import motion
    from ..visuals import IMAGE_EXTS, project_path

    folder = config.ROOT / "cache" / "host"
    key = _key(script, lang, voice, rate, start, seconds)
    video, about = folder / f"preview-{key}.mp4", folder / f"preview-{key}.json"
    if video.is_file() and about.is_file():
        return json.loads(about.read_text("utf-8"))
    notes: list[str] = []

    def say(line: str) -> None:
        if line.strip().startswith("! "):  # what the render would warn about too
            notes.append(line.strip()[2:])
        log(line)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        log("@progress 0 Reading the voiceover")
        timed = voice_scenes(script, voice, rate, work)
        total = sum(length for _, _, length in timed)
        start = round(max(0.0, min(start, total - seconds)), 3)
        end = min(total, start + seconds)

        def small(path: Path | None) -> Path | None:
            """A big still, made small once: FFmpeg would otherwise shrink all of it again for every frame."""
            if path is None or path.suffix.lower() not in IMAGE_EXTS:
                return path
            out = work / f"still_{hashlib.sha256(str(path).encode()).hexdigest()[:12]}.png"
            if not out.exists():
                part = out.with_suffix(f".{threading.get_ident()}.png")
                run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-frames:v", "1", "-vf",
                     f"scale='min(iw,{SIZE[0] * 2})':'min(ih,{SIZE[1] * 2})':force_original_aspect_ratio=increase:flags=lanczos", str(part)])
                part.replace(out)
            return out

        # the whole video's length, so that every time in it (and the voice the host hears) is the render's; only the
        # scenes in this part get their footage
        def clip(i: int, at: float) -> Path:
            log(f"@progress {0.05 + 0.25 * i / len(timed):.3f} Preparing the scenes")
            scene, (mp3, words, length), out = script.scenes[i], timed[i], work / f"scene_{i:02d}.mp4"
            if at >= end or at + length <= start:
                render_scene(None, mp3, length, out, size=SIZE)
                return out
            footage = _own(scene.media)
            if not footage:
                notes.append(f"Scene {i + 1} has no footage yet, so it's on a plain background.")
            calm = scene.calm in ("auto", "on") or (script.motion == "measured" and scene.calm != "off")
            hits = pacing.impacts(words, scene.impacts, length, hook=i == 0, auto=not calm)
            broll = [(small(path), b.at * f, b.duration * f, b.fade, b.speed) for b in scene.broll
                     for f in [length / b.basis if b.basis > 0 else 1.0]
                     if (path := _own(b.media)) and b.duration > 0 and b.at * f < length]
            still = footage is not None and footage.suffix.lower() in IMAGE_EXTS
            cuts = [] if broll else pacing.cuts(length, hits, (pacing.CUT_EVERY if still else 2.6) * (1.8 if calm else 1))
            render_scene(small(footage), mp3, length, out, size=SIZE, start=max(scene.media_start, 0.0), layout=scene.layout,
                         footage2=small(_own(scene.media2) or footage), broll=broll, bright=i == 0, impacts=hits, cuts=cuts,
                         speed=scene.speed, look=scene.look or script.look, adjust=scene.adjust, stabilize=scene.stabilize,
                         hit_style=scene.hit_style)  # `smooth` is slow to draw: only in the render
            return out

        starts = [sum(length for _, _, length in timed[:i]) for i in range(len(timed))]
        with ThreadPoolExecutor(3) as pool:
            clips = list(pool.map(clip, range(len(timed)), starts))
        concat(clips, work, "joined.mp4")
        picture = "joined.mp4"
        style, total = write_captions(work, script, timed, lang, config.frame_size("9:16"), True)

        log("@progress 0.3 Drawing the graphics")
        profile = config.LANGS[lang]
        graphics = [c for c in timeline.graphic_clips(script, total, gt.house(style, lang, profile.font_file), say,
                                                      timeline.frame_taker(work, "joined.mp4", say))
                    if c["at"] < end and c["at"] + c["props"]["seconds"] > start]
        if graphics:
            picture = motion.overlay(work, picture, graphics, say, scale=SIZE) or picture

        cards = gt.card_windows(script)
        if not any(s["start"] < end and s["end"] > start for s in windows(script.host, timed[0][2], total, cards)):
            notes.append("The host isn't on screen in this part of the video.")
        front = script.host.front
        picture = overlay(work, picture, script.host, timed[0][2], cards, script.title, SIZE, say,
                          faces=host_events(script, timed), text="captions.ass" if front else "", part=(start, end),
                          progress=lambda f: log(f"@progress {0.4 + 0.55 * f:.3f} Drawing the host"))
        log("@progress 0.95 Saving the preview")
        # text over the host: burnt in last, at its time in the whole video
        text = "" if front else (f"setpts=PTS+{start}/TB,ass={_with_emoji(work, 'captions.ass')}:fontsdir=fonts:shaping=complex,"
                                 "setpts=PTS-STARTPTS,")
        run(["ffmpeg", "-y", "-hide_banner", "-i", picture, "-vf", f"{text}format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "21", "-c:a", "copy", "-movflags", "+faststart", "preview.mp4"], cwd=work)
        folder.mkdir(parents=True, exist_ok=True)
        part = video.with_suffix(".part")  # the finished name only ever holds a whole video
        shutil.copyfile(work / "preview.mp4", part)
        part.replace(video)
    found = {"video": project_path(video), "start": start, "seconds": round(end - start, 3), "notes": notes}
    about.write_text(json.dumps(found), "utf-8")
    return found
