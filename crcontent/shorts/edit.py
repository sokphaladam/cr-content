"""A Short's edit choices, kept in <job>/edit.json: the mood (colour grade), the caption look and the cut style.

Chosen on the pre-flight page's Edit panel and used by render.py; nothing here changes the checks, so a new choice
only asks for the approval again. preview() draws one frame of a beat the way the render will (grade + captions).
"""
import json
import subprocess
from pathlib import Path

from ..sfx import RIP_LEAD, SHUTTER_LEAD  # the picture's timing is the sound's: one constant each
from ..styles import LOOKS, look_filter
from . import captions

TRANSITIONS = {"cut": "Hard cut", "flash": "Flash on the cut", "dip": "Dip to black", "glitch": "Glitch on the cut",
               "blur": "Blur whip", "rip": "Paper rip", "shutter": "Camera shutter",
               "zoom": "Zoom punch", "shake": "Camera shake", "grid": "Grid split"}
DEFAULT = {"look": "", "caption": "classic", "transition": "cut", "graphics": [], "beats": {}, "caption_size": 1.0,
           "caption_y": 0.64, "music_volume": None, "push": True, "voice": "", "rate": ""}
# the fine-tune sliders: (lowest, highest). caption_y is the caption's middle as a share of the height: 0.72 keeps two
# rows clear of the bottom 20% the apps draw over
NUMBERS = {"caption_size": (0.7, 1.4), "caption_y": (0.45, 0.72), "music_volume": (0.0, 1.0)}
PER_BEAT = ("look", "transition")   # what a beat can set for itself; the rest is the whole Short's
FLASH, DIP, GLITCH, WHIP = 0.3, 0.16, 0.16, 0.12   # seconds after the cut (dip and whip: each side)
FLASH_LEAD, GLITCH_LEAD = 0.067, 0.04  # the build-up before the cut
SHUTTER_OPEN = 0.08  # the overexposure after the shutter opens
ZOOM, SHAKE, GRID = 0.15, 0.12, 0.17  # seconds each side of the cut


def options() -> dict:
    return {"look": {"": "Channel default", **{k: v["label"] for k, v in LOOKS.items()}},
            "caption": {k: v["label"] for k, v in captions.STYLES.items()},
            "transition": TRANSITIONS}


def graphics_names() -> dict:
    from . import graphics

    return graphics.NAMES


def load(job: Path, cfg: dict | None = None) -> dict:
    """The job's choices over the defaults (the look falls back to shorts.json render.look)."""
    out = dict(DEFAULT)
    if cfg:
        out["look"] = str(cfg["render"].get("look") or "")
    try:
        saved = json.loads((Path(job) / "edit.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    for k, allowed in options().items():
        if saved.get(k) in allowed:
            out[k] = saved[k]
    if isinstance(saved.get("graphics"), list):
        out["graphics"] = [g for g in saved["graphics"] if g in graphics_names()]
    try:
        out["beats"] = _beats(saved.get("beats") or {})
    except ValueError:
        pass
    for k, (lo, hi) in NUMBERS.items():
        if isinstance(saved.get(k), (int, float)):
            out[k] = min(max(float(saved[k]), lo), hi)
    if isinstance(saved.get("push"), bool):
        out["push"] = saved["push"]
    for k in ("voice", "rate"):
        if isinstance(saved.get(k), str):
            out[k] = saved[k]
    return out


def _beats(beats: dict) -> dict:
    """{"N": {look?, transition?}} with only real overrides kept ("" = as the whole Short); bad names raise."""
    if not isinstance(beats, dict):
        raise ValueError("Per-beat edits must be {beat: {look, transition}}.")
    out = {}
    for n, over in beats.items():
        if not str(n).isdigit() or not isinstance(over, dict):
            raise ValueError(f"Bad per-beat edit for beat {n!r}.")
        kept = {}
        for k in PER_BEAT:
            v = over.get(k) or ""
            if v and v not in options()[k]:
                raise ValueError(f"Unknown {k} for beat {n}: {v!r}.")
            if v:
                kept[k] = v
        if kept:
            out[str(int(n))] = kept
    return out


def for_beat(choice: dict, n: int, key: str) -> str:
    """Beat `n`'s own look or transition, else the whole Short's."""
    return choice.get("beats", {}).get(str(n), {}).get(key) or choice[key]


def write(job: Path, edit: dict) -> dict:
    (Path(job) / "edit.json").write_text(json.dumps(edit, indent=2), encoding="utf-8")
    return edit


def save(job: Path, choice: dict) -> dict:
    """Keep the valid parts of `choice`; unknown names and numbers out of range raise ValueError. The narrator
    ("voice", "rate") isn't set here: changing it re-voices the Short (shorts.set_voice)."""
    job = Path(job)
    edit = load(job)
    for k, allowed in options().items():
        if k in choice:
            if choice[k] not in allowed:
                raise ValueError(f"Unknown {k}: {choice[k]!r}.")
            edit[k] = choice[k]
    if "graphics" in choice:
        if not isinstance(choice["graphics"], list) or any(g not in graphics_names() for g in choice["graphics"]):
            raise ValueError("Unknown motion graphic.")
        edit["graphics"] = list(dict.fromkeys(choice["graphics"]))
    if "beats" in choice:
        edit["beats"] = _beats(choice["beats"])
    for k, (lo, hi) in NUMBERS.items():
        if choice.get(k) is not None:
            if not lo <= float(choice[k]) <= hi:
                raise ValueError(f"{k} must be between {lo} and {hi}.")
            edit[k] = float(choice[k])
    if "push" in choice:
        edit["push"] = bool(choice["push"])
    return write(job, edit)


# ---- the "Suggest edit" button: what fits this Short, from what it is about and how fast it moves
HABITAT = {   # words in the title / voiceover / animal -> the mood (look) that suits the place or the feeling
    "teal": ("ocean", "sea", "fish", "shark", "whale", "dolphin", "octopus", "squid", "reef", "underwater", "turtle",
             "jellyfish", "crab", "seal"),
    "ice": ("arctic", "polar", "penguin", "snow", "ice", "winter", "frozen", "cold", "antarctic"),
    "golden": ("savanna", "safari", "desert", "lion", "giraffe", "elephant", "sunrise", "sunset", "zebra", "camel",
               "golden", "meerkat"),
    "moody": ("night", "owl", "bat", "dark", "nocturnal", "raven", "crow", "wolf", "midnight", "shadow"),
    "pastel": ("baby", "puppy", "kitten", "cute", "tiny", "fluffy", "bunny", "rabbit", "duckling", "hamster", "panda"),
    "noir": ("deadly", "venom", "venomous", "poison", "predator", "scary", "danger", "kill", "snake", "spider"),
    "vibrant": ("parrot", "colorful", "colourful", "peacock", "butterfly", "frog", "rainbow", "tropical", "toucan",
                "chameleon", "flamingo"),
    "cinematic": ("fastest", "speed", "dive", "falcon", "eagle", "hunt", "cheetah", "strongest", "biggest", "largest"),
}
CALM = ("sleep", "relax", "gentle", "calm", "peace", "quiet", "slow", "soft", "cozy", "sloth", "koala")
DRAMA = ("deadly", "danger", "venom", "poison", "predator", "kill", "scary", "shocking", "terrifying", "never", "secret")
NIGHT = ("night", "owl", "bat", "dark", "midnight", "nocturnal", "neon", "glow", "firefly", "jellyfish")


def _hits(text: str, words: tuple[str, ...]) -> list[str]:
    import re

    return [w for w in words if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text)]


def suggest(job: Path) -> dict:
    """The mood, captions, cuts and motion graphics that fit this Short, from its subject and its pace:
    {look, caption, transition, graphics, reasons: {field: why}, summary}. Nothing is saved: the Edit panel fills in
    the suggestion for you to preview and keep."""
    from . import _load

    cfg, ep, tl, voices, entries, media = _load(Path(job))
    text = " ".join([ep.title, ep.animal or "", ep.animal_search or "", ep.hook_idea or "",
                     *[s.voiceover for s in ep.script.scenes]]).lower()
    lengths = [s.length for s in tl.slots]
    avg = sum(lengths) / max(len(lengths), 1)
    pace = "fast" if avg <= 2.6 else "calm" if avg >= 4.5 else "steady"
    bangs = text.count("!") + text.count("?")
    reasons: dict[str, str] = {}

    def best(table: dict[str, tuple[str, ...]]) -> tuple[str, list[str]]:
        scored = {k: _hits(text, w) for k, w in table.items()}
        k = max(scored, key=lambda x: len(scored[x]))
        return (k, scored[k]) if scored[k] else ("", [])

    look, why = best(HABITAT)
    if look:
        reasons["look"] = f"{', '.join(why[:2])} → {LOOKS[look]['label']}"
    else:
        look = "teal"
        reasons["look"] = "no strong setting in the script: a clean teal & orange grade flatters most animal footage"

    night = _hits(text, NIGHT)
    if night and look in ("moody", "noir"):
        caption, reasons["caption"] = "neon", f"{night[0]} / dark mood → Neon captions glow against it"
    elif pace == "fast" or bangs >= 4:
        caption, reasons["caption"] = "pop", f"{avg:.1f} s beats{' and lots of ! and ?' if bangs >= 4 else ''} → Pop captions keep up"
    elif pace == "calm" or _hits(text, CALM):
        caption, reasons["caption"] = "minimal", f"{'calm' if _hits(text, CALM) else 'slow'} pace → Minimal captions stay out of the way"
    else:
        caption, reasons["caption"] = "classic", f"a steady {avg:.1f} s per beat → Classic captions read best"

    drama = _hits(text, DRAMA)
    if pace == "fast":
        transition, reasons["transition"] = "flash", f"cuts every {avg:.1f} s → a flash on each cut gives them punch"
    elif drama:
        transition, reasons["transition"] = "dip", f"{drama[0]} → a dip to black adds weight to the cuts"
    else:
        transition, reasons["transition"] = "cut", "a steady pace → hard cuts look cleanest"

    # one kit, never a pile: the same thin shapes, only as many as the pace carries
    if pace == "fast":
        graphics = ["progress", "burst", "sweep"]
        reasons["graphics"] = "fast cuts → progress bar, a ring burst and a light sweep on each cut"
    elif pace == "calm":
        graphics = ["progress"]
        reasons["graphics"] = "a calm pace → just the progress bar"
    else:
        graphics = ["progress", "burst"] if len(lengths) >= 5 else ["progress", "brackets"]
        reasons["graphics"] = ("a steady pace → progress bar and a ring burst on the cuts" if len(lengths) >= 5
                               else "few beats → progress bar and a quiet inset frame")
    if tl.total < 12:
        graphics = [g for g in graphics if g != "progress"] or ["brackets"]
        reasons["graphics"] += " (too short for a progress bar)"
    # the attention traps carry the story at any pace: numbers pop, the hook opens a loop, the counter shows the finish
    graphics += ["facts", "teaser"] + (["chapters"] if len(lengths) >= 4 else []) + (["callout"] if pace != "calm" else [])
    reasons["graphics"] += "; fact pop-ups and an open-loop teaser keep them watching"

    summary = (f"{LOOKS[look]['label']} mood, {captions.STYLES[caption]['label']} captions, "
               f"{TRANSITIONS[transition].lower()}, {', '.join(graphics_names()[g].lower() for g in graphics)}")
    return {"look": look, "caption": caption, "transition": transition, "graphics": graphics, "reasons": reasons,
            "summary": summary, "pace": pace}


def _cut(b: float, transition: str) -> str:
    if transition == "flash":
        # exposure blowing out, not a grey wash: highlights clip first, the colour drains, two frames of lead-in so it
        # swells into the cut, then an exponential fade (geq only runs inside the window)
        f = f"(if(lt(T,{b:.3f}),(T-{b - FLASH_LEAD:.3f})/{FLASH_LEAD},exp(-(T-{b:.3f})/{FLASH / 3:.3f})))"
        return (f"geq=lum='min(235,lum(X,Y)*(1+4*{f})+190*{f}*{f})':cb='128+(cb(X,Y)-128)*(1-0.85*{f})':"
                f"cr='128+(cr(X,Y)-128)*(1-0.85*{f})':"
                f"enable='between(t,{b - FLASH_LEAD:.3f},{b + FLASH:.3f})'")
    if transition == "dip":
        # a real fade to black (scales toward black instead of shifting brightness, which went muddy red), eased
        f = f"(1-pow(abs(T-{b:.3f})/{DIP},2))"
        return (f"geq=lum='16+(lum(X,Y)-16)*(1-{f})':cb='128+(cb(X,Y)-128)*(1-{f})':cr='128+(cr(X,Y)-128)*(1-{f})':"
                f"enable='between(t,{b - DIP:.3f},{b + DIP:.3f})'")
    if transition == "glitch":
        # a digital tear: random bands of rows jump sideways (new bands each frame), the colour planes split apart
        # and alternate lines flicker; strongest on the cut. Sizes are shares of W/H, so the half-size chroma planes
        # tear in step with the luma
        amp = f"(if(lt(T,{b:.3f}),(T-{b - GLITCH_LEAD:.3f})/{GLITCH_LEAD},1-(T-{b:.3f})/{GLITCH}))"
        band = f"abs(mod(sin(floor(Y/H*28)*12.9898+floor(T*30)*78.233)*43758.5453,1))"
        off = f"(W*{amp}*if(gt({band},0.55),({band}-0.775)*0.6,0))"
        split = f"(W*0.018*{amp})"
        on = f"enable='between(t,{b - GLITCH_LEAD:.3f},{b + GLITCH:.3f})'"
        return (f"geq=lum='lum(X+{off},Y)*(1-0.18*{amp}*mod(floor(Y/H*480),2))':"
                f"cb='cb(X+{off}+{split},Y)':cr='cr(X+{off}-{split},Y)':{on}")
    if transition == "blur":
        # a whip: a sideways motion blur that builds into the cut and eases off after (a plain blur just switched on
        # and off). The blurred copy is blended in by T.
        tag = f"blur{round(b * 1000)}"
        f = f"(1-pow(abs(T-{b:.3f})/{WHIP},2))"
        return (f"split[{tag}a][{tag}b];[{tag}b]avgblur=sizeX=36:sizeY=1,avgblur=sizeX=36:sizeY=1[{tag}m];"
                f"[{tag}a][{tag}m]blend=all_expr='A+(B-A)*{f}':enable='between(t,{b - WHIP:.3f},{b + WHIP:.3f})'")
    if transition == "shutter":
        # the shutter closes (black) for two frames, then opens on the new scene with a little overexposure
        # half a frame (at 30 fps) of slack each way: the cut may sit a hair off the frame grid (lengths rounded)
        h = 1 / 60
        return (f"drawbox=c=black:t=fill:enable='between(t,{b - SHUTTER_LEAD - h:.4f},{b - h:.4f})',"
                f"eq=brightness='0.7*max(0,1-(t-{b:.3f})/{SHUTTER_OPEN})':eval=frame:"
                f"enable='between(t,{b - h + 0.0001:.4f},{b + SHUTTER_OPEN:.3f})'")
    if transition == "rip":
        return _rip(b)
    # zoom and shake: an enlarged copy laid over the frame around the cut (overlay keeps the frame size); the labels
    # carry the cut's time, so several such cuts in one chain don't clash
    tag = f"{transition}{round(b * 1000)}"
    if transition == "zoom":
        k = f"(1+0.3*max(0,1-abs(t-{b:.3f})/{ZOOM}))"
        return (f"split[{tag}a][{tag}b];[{tag}b]scale=w='iw*{k}':h='ih*{k}':eval=frame[{tag}s];"
                f"[{tag}a][{tag}s]overlay=x='(W-w)/2':y='(H-h)/2':eval=frame:"
                f"enable='between(t,{b - ZOOM:.3f},{b + ZOOM:.3f})'")
    if transition == "shake":
        return (f"split[{tag}a][{tag}b];[{tag}b]scale=iw*1.08:ih*1.08[{tag}s];"
                f"[{tag}a][{tag}s]overlay=x='-W*0.04+W*0.035*sin(t*97)':y='-H*0.04+H*0.035*cos(t*83)':"
                f"enable='between(t,{b - SHAKE / 2:.3f},{b + SHAKE:.3f})'")
    if transition == "grid":
        # the picture shrinks onto black as 3x2 cards with thin white gaps, the old one then the new (a CapCut-style
        # grid cut); fixed sizes, so the overlay never re-sizes
        on = f"enable='between(t,{b - GRID:.3f},{b + GRID:.3f})'"
        return (f"split[{tag}a][{tag}b];[{tag}b]scale=trunc(iw*0.86/2)*2:trunc(ih*0.86/2)*2,"
                f"drawgrid=w=iw/3:h=ih/2:t='max(2,iw/180)':c=white[{tag}s];"
                f"[{tag}a]drawbox=c=black:t=fill:{on}[{tag}k];[{tag}k][{tag}s]overlay=x=(W-w)/2:y=(H-h)/2:{on}")
    return ""


def _rip(b: float) -> str:
    """A paper sheet with a torn edge sweeps in from the left over RIP_LEAD s, covers the frame on the cut, then
    tears away to the right. What makes it read as paper (like the Remotion paper graphics): a frayed white core
    along the tear, fine grain and an uneven tone that move with the sheet, and a soft shadow on the picture beside
    the tear. Sizes relative to W/H, so the chroma planes (half size) line up with the luma."""
    r = RIP_LEAD
    tear = "W*(0.03*sin(Y/H*40)+0.017*sin(Y/H*97+1)+0.008*sin(Y/H*230))"
    edge = f"if(lt(T,{b:.3f}),W*(1.2*(T-{b - r:.3f})/{r}-0.06),W*(1.2*(T-{b:.3f})/{r}-0.06))+{tear}"
    # ld(0): how far into the uncovered side (< 0 under the paper); ld(1): this row's white rim width, frayed (each
    # thin row its own width, like torn fibres)
    hash_ = "abs(mod(sin({})*43758.5453,1))".format
    setup = (f"st(0,if(lt(T,{b:.3f}),X-({edge}),({edge})-X));"
             f"st(1,W*(0.005+0.012*{hash_('floor(Y/H*700)*12.9898')}))")
    tone = "6*sin(ld(0)/W*9+Y/H*4)*sin(Y/H*11-ld(0)/W*5)"  # the sheet's coordinates: the texture moves with it
    grain = f"9*({hash_('floor(ld(0)/W*540)*0.7311+floor(Y/H*960)*1.37')}-0.5)"
    # paper #EDE3CC and its white core as limited-range YUV; the shadow fades out over 2% of the width
    lum = (f"{setup};if(lt(ld(0),-ld(1)),209+{tone}+{grain},if(lt(ld(0),0),236,"
           f"if(lt(ld(0),W*0.02),lum(X,Y)*(0.5+25*ld(0)/W),lum(X,Y))))")
    cb = f"{setup};if(lt(ld(0),-ld(1)),116,if(lt(ld(0),0),126,cb(X,Y)))"
    cr = f"{setup};if(lt(ld(0),-ld(1)),134,if(lt(ld(0),0),129,cr(X,Y)))"
    return f"geq=lum='{lum}':cb='{cb}':cr='{cr}':enable='between(t,{b - r:.3f},{b + r:.3f})'"


def cut_filter(boundaries: list[float], transition: str | list[str]) -> str:
    """An ffmpeg filter chain for the cuts at `boundaries` (seconds), one transition for all of them or one each: ""
    when they're all hard cuts. Every effect is eased in place around its cut, so the picture's length and the voice
    sync don't change."""
    kinds = [transition] * len(boundaries) if isinstance(transition, str) else transition
    return ",".join(f for f in (_cut(b, k) for b, k in zip(boundaries, kinds)) if f)


def grade(look: str) -> str:
    return look_filter(look) if look else ""


def preview(job: Path, n: int, choice: dict, out: Path, log=print) -> Path:
    """beat `n` as one 360x640 jpg with `choice`'s grade and caption look (the text layer as at 60% of the beat)."""
    from ..config import LANGS
    from ..longform.video import _fonts
    from ..pipeline import _install_font
    from . import _load

    job = Path(job)
    cfg, ep, tl, voices, entries, _ = _load(job)
    if not 1 <= n <= len(entries):
        raise ValueError(f"There's no beat {n}.")
    chosen, slot = entries[n - 1]["chosen"], tl.slots[n - 1]
    work = job / "work_preview"
    work.mkdir(exist_ok=True)
    try:
        words = {v.scene: v.words for v in voices}
        (work / "text.ass").write_text(captions.build(ep.script, tl, words, choice.get("caption", "classic"),
                                                      choice.get("graphics", []), choice.get("caption_size", 1.0),
                                                      choice.get("caption_y"),
                                                      [e["chosen"].get("focus") for e in entries]), encoding="utf-8")
        profile = LANGS.get(ep.script.lang, LANGS["en"])
        for _, file in _fonts(ep.script.lang):
            _install_font(profile, work / "fonts", file)
        path = Path(chosen["file"])
        fx, fy = chosen.get("focus") or (0.5, 0.5)
        shown = min(0.3, slot.length * 0.6)   # early in the beat: its cut graphics are still moving
        at = float(chosen.get("start", 0.0)) + shown
        crop = (f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920:"
                f"x='min(max(iw*{fx:.3f}-ow/2,0),iw-ow)':y='min(max(ih*{fy:.3f}-oh/2,0),ih-oh)'")
        vf = ",".join(x for x in (crop, grade(choice.get("look", "")), "ass=text.ass:fontsdir=fonts:shaping=complex",
                                  "scale=360:640") if x)
        still = path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
        src = ["-loop", "1", "-i", str(path)] if still else ["-ss", f"{at:.2f}", "-i", str(path)]
        # the text layer runs on the beat's own clock: the frame is given the time it has in the Short
        shift = ["-itsoffset", f"{slot.start + shown:.3f}"]
        subprocess.run(["ffmpeg", "-y", "-v", "error", *shift, *src, "-vf", vf, "-frames:v", "1", "-q:v", "3",
                        str(out.resolve())], cwd=work, stdin=subprocess.DEVNULL, check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        raise RuntimeError((e.stderr or b"").decode(errors="replace")[-300:] or "ffmpeg failed")
    finally:
        import shutil

        shutil.rmtree(work, ignore_errors=True)
    return out
