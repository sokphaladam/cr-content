"""Render a Short: 1080x1920, 30 fps, H.264 + AAC at -14 LUFS (NVENC, CPU fallback), hard cuts.

Every beat is its clip cropped to 9:16 around the animal (the hook's own 2 s window, where Gemini placed the animal),
then rule 3's loop tail: the last rules.loop_tail seconds cut back to the hook clip, ending on the very frame the
Short opens with, so when YouTube loops it the motion carries straight on into the first line. The voice, the music
bed (your tracks, no fade-out: a fade would mark the loop) and the text layer (captions.py) go on top.
"""
import shutil
from pathlib import Path

from ..config import FPS, LANGS
from ..longform.parse import Script
from ..longform.timing import Timeline
from ..longform.video import _fonts, encoder, music_bed, playlist, voice_track
from ..pipeline import _install_font, progress_reporter
from ..render import duration, export, intermediate, render_scene, run
from ..tts import Word
from ..visuals import IMAGE_EXTS
from . import captions, edit as editor


def _start(chosen: dict, length: float) -> float:
    """Where a beat's clip starts: the hook's chosen window, else past a stock clip's fade-in when there's room."""
    if "start" in chosen:
        return float(chosen["start"])
    path = Path(chosen["file"])
    return 0.0 if path.suffix.lower() in IMAGE_EXTS else min(0.5, max(duration(path) - length, 0.0))


def beat_clip(chosen: dict, length: float, out: Path, size: tuple[int, int], look: str, start: float | None = None,
              bright: bool = False, push: bool = True, words: list[Word] = (), hook: bool = False,
              enter: tuple[float, float] | None = None, track: bool = True) -> tuple[float, float] | None:
    """`push`: a video clip with no camera move of its own gets a slow push-in (photos always get one).
    `words`: the beat's voice (times from its start): punch-ins on its punchy words (one in the hook) and a new
    framing every few seconds, aimed at the animal (pacing.impacts / pacing.cuts). Cards are never punched.
    `enter` / `track` / returns: render_scene's eye trace."""
    from .. import pacing

    impacts = cuts = []
    if words and chosen.get("source") not in ("card", "placeholder"):
        impacts = pacing.impacts(words, None, length, hook=hook)
        cuts = pacing.cuts(length, impacts, 2.6)
    focus = tuple(chosen["focus"]) if chosen.get("focus") else None
    path = Path(chosen["file"])
    start = _start(chosen, length) if start is None else start
    speed = float(chosen.get("speed") or 1.0) if start == _start(chosen, length) else 1.0   # a trimmed beat's retime
    if push and path.suffix.lower() not in IMAGE_EXTS and chosen.get("source") not in ("card", "placeholder"):
        from . import hook
        push = not hook.has_camera_move(path, start, length * speed)
    return render_scene(path, None, length, out, start=start, size=size, look=look, bright=bright, focus=focus, push=push,
                 speed=speed, layout=chosen.get("layout", "fill"), impacts=impacts, cuts=cuts, enter=enter,
                        track=track and chosen.get("source") not in ("card", "placeholder"))


def frame_lengths(ends: list[float]) -> list[float]:
    """Clip lengths in whole frames for clips ending at `ends` (seconds into the video): each edge is rounded to its
    nearest frame on the running timeline, so the cuts never drift from the voice, and the stream-copy join keeps an
    even 30 fps (clips cut between frames leave it with uneven timestamps)."""
    edges = [0, *(round(e * FPS) for e in ends)]
    return [(b - a) / FPS for a, b in zip(edges, edges[1:])]


def join(clips: list[Path], work: Path, out_name: str, cuts: str = "") -> Path:
    """The clips' pictures back to back, every frame kept, at a constant 30 fps. The concat demuxer (render.concat)
    places each clip after its audio, which runs a few ms past the picture, and a frame is lost at that seam; the
    concat filter joins the pictures by their own lengths. Re-encoded near-lossless, once: seconds for a Short."""
    inputs = [a for c in clips for a in ("-i", c.name)]
    streams = "".join(f"[{k}:v]" for k in range(len(clips)))
    run(["ffmpeg", "-y", "-hide_banner", *inputs, "-filter_complex",
         f"{streams}concat=n={len(clips)}:v=1:a=0,fps={FPS}{',' + cuts if cuts else ''}[v]", "-map", "[v]",
         *intermediate(), "-pix_fmt", "yuv420p", out_name], cwd=work)
    return work / out_name


def loop_tail(hook: dict, tail: float) -> float:
    """Where in the hook clip the tail starts: `tail` seconds before the Short's first frame, so the cut back to the
    start continues the motion (from the first frame on when the clip has nothing before it)."""
    start = _start(hook, tail)
    return start - tail if start >= tail else start


def render(job: Path, script: Script, tl: Timeline, entries: list[dict], voices: dict[int, list[Word]], cfg: dict,
           log=print) -> dict:
    """work/ -> job/video.mp4. Returns {music, encoder, tail}."""
    rc = cfg["render"]
    size = (int(rc["width"]), int(rc["height"]))
    choice = editor.load(job, cfg)   # the pre-flight's Edit panel: mood, caption look, cut style
    look = choice["look"]
    tail = min(float(cfg["rules"]["loop_tail"]), tl.slots[-1].length / 2)
    work = job / "work"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir()

    log(f"      {len(tl.slots)} beats at {size[0]}x{size[1]}, loop tail {tail:.1f}s; mood {look or 'default'}, "
        f"captions {choice['caption']}, cuts {choice['transition']}, graphics {','.join(choice['graphics']) or 'none'}")
    lengths = frame_lengths([s.end for s in tl.slots[:-1]] + [tl.total - tail, tl.total])
    tail = lengths.pop()
    clips, eye = [], None
    for k, (entry, slot, length) in enumerate(zip(entries, tl.slots, lengths)):
        clip = work / f"beat_{slot.scene:02d}.mp4"
        eye = beat_clip(entry["chosen"], length, clip, size, editor.for_beat(choice, slot.scene, "look"), bright=k == 0,
                        push=choice["push"], words=voices.get(slot.scene) or [], hook=k == 0,  # opening frame lifted
                        enter=eye)  # eye trace: this beat opens where the last one left the eye
        clips.append(clip)
    hook = entries[0]["chosen"]
    if hook["source"] not in ("card", "placeholder") and tail > 0:
        clip = work / "loop_tail.mp4"
        beat_clip(hook, tail, clip, size, look, start=loop_tail(hook, tail), bright=True,
                  push=False, track=False)  # ends on the hook's first frame: a push or a moving crop would jump at the loop
        clips.append(clip)
    else:  # no hook clip to loop into: the last beat runs to the end
        render_scene(Path(entries[-1]["chosen"]["file"]), None, tail, work / "loop_tail.mp4", size=size, look=look)
        clips.append(work / "loop_tail.mp4")
    # the cuts between beats (not the one into the loop tail: that join has to stay the hook's own motion); each cut
    # takes the transition of the beat it cuts into
    ends = [s.end for s in tl.slots[:-1]]
    cuts = [editor.for_beat(choice, s.scene, "transition") for s in tl.slots[1:]]
    join(clips, work, "joined.mp4", editor.cut_filter([round(e * FPS) / FPS for e in ends], cuts))
    for c in clips:
        c.unlink(missing_ok=True)

    voice_track(tl, job / "voice", work / "voice.wav")
    run(["ffmpeg", "-y", "-hide_banner", "-i", "joined.mp4", "-i", "voice.wav", "-map", "0:v", "-map", "1:a",
         "-c:v", "copy", "-c:a", "pcm_s16le", "picture.mkv"], cwd=work)

    tracks = playlist(cfg, script.title)
    bed, used = None, []
    if tracks:
        bed, used = music_bed(tracks, tl.total, work / "music.wav")
        log(f"      music: {', '.join(t.stem for t in used)}")
    else:
        from ..longform.settings import folder
        log(f"      ! no music: {folder(cfg['music']['dir'])} has no tracks (mp3, wav, m4a, flac)")

    profile = LANGS.get(script.lang, LANGS["en"])
    fonts = _fonts(script.lang)
    for _, file in fonts:
        _install_font(profile, work / "fonts", file)
    picture, gfx, busy = "picture.mkv", list(choice["graphics"]), []
    from . import motion

    if wanted := [g for g in gfx if g in motion.NAMES]:
        heavy = fonts[0 if script.lang == "km" else 1][1]  # the captions' face (captions.build)
        where = motion.place(job, tl, voices, log) if "map_zoom" in wanted else None
        todo = motion.plan(tl, voices, motion.font_url(work / "fonts" / heavy), wanted,
                           lambda k: motion.photo(entries[k]["chosen"], work, k), where)
        drawn = motion.overlay(work, picture, todo, log)
        if drawn:
            picture, busy = drawn, [(c["at"], c["at"] + c["props"]["seconds"]) for c in todo]
            if "facts_remotion" in wanted:
                gfx = [g for g in gfx if g != "facts"]  # never both
        elif "facts_remotion" in wanted and "facts" not in gfx:  # Remotion unavailable: the built-in pop-ups
            gfx.append("facts")
    (work / "text.ass").write_text(captions.build(script, tl, voices, choice['caption'], gfx,
                                                  choice["caption_size"], choice["caption_y"],
                                                  [e["chosen"].get("focus") for e in entries], busy),
                                   encoding="utf-8")

    enc = encoder(cfg)
    log(f"      encoding ({'NVENC' if enc == 'nvenc' else 'x264'}), -14 LUFS, captions burned in")
    final = job / "video.mp4"
    volume = choice["music_volume"] if choice["music_volume"] is not None else float(cfg["music"]["volume"])
    from .. import sfx

    # a soft whoosh that lands on each cut between beats (not the loop tail's: that join must stay unnoticed)
    # (a rip or shutter cut brings its own sound instead)
    whooshes = [(sfx.sound(name), e - lead, vol) for e, k in zip(ends, cuts)
                for name, lead, vol in [sfx.cut_sound(k)] if e >= lead]
    # an effect transition (flash, glitch, blur, dip) gets the music dropping out into it, so it lands as a hit;
    # plain cuts keep the music flowing (a drop on every cut would chop the bed up)
    drops = [e for e, k in zip(ends, cuts) if k != "cut"]
    kw = dict(music=bed, music_volume=volume, fade_out=0.0, progress=progress_reporter(log), effects=whooshes,
              music_drops=drops)
    enc = export(work, picture, "text.ass", final, kw.pop("music"), log, cfg["render"]["encoder"], **kw)
    return {"music": [str(t) for t in used], "encoder": enc, "tail": tail}
