"""Footage for every shot of a Director Plan (AI-DIRECTOR.md 6, 9; milestone 3).

Per shot, in this order:
  1. your own file: <media>/shot-003-2.mp4 (or .mov / .jpg ...), or for a scene's first shot the long-video
     convention <media>/scene-03.*; used as it is
  2. the AI Director's searches, most specific first ("raven bending wire hook" before "raven close up"), in the
     same libraries and caches as long videos (longform/footage.py: Pexels, Pixabay, Wikimedia, iNaturalist, ...)
Each candidate is downloaded and measured first (FFprobe/FFmpeg: decodes, sharpness, exposure, how far the frame's
crop enlarges it); an unusable file is dropped before any AI check is paid for. Then Gemini looks at six moments of a
clip (one for a photo): is it the right subject and not a look-alike, does it show the action the narration states
(only asked when the shot needs the exact action), at which moment, would a vertical crop keep it, how sure it is,
and what it actually sees. A pretty clip of the wrong animal is never used. Resolution, length, motion and orientation come from the file itself.
The best match is kept with its source and licence, the others become alternatives, and every problem is written
in plain words on the shot. Shots the user locked keep their footage.
"""
import base64
import io
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import CACHE_DIR, LLM_MODEL
from . import footage_library, profiles
from .director_plan import DirectorPlan, Footage, Search, Shot
from .longform import footage as lf
from .visuals import IMAGE_EXTS, VIDEO_EXTS

PASS = lf.PASS          # 7: clearly right
EXACT_SUBJECT = 8       # an exact-action match also needs the subject at least this sure (visual intelligence 8.2)
SURE = 0.6              # the check's own confidence under this: shown for review, never a silent pass
LIBRARY = "your library"  # the query a clip from your footage library was found by
MOMENTS = 6             # moments of a clip the check looks at, in a 3 x 2 grid (8.1: an action needs time)
CHECK_VERSION = 2       # 2: six moments, look-alikes, objects, moment, crop, confidence; older verdicts are redone
MIN_SHOW = lf.MIN_SHOW  # 5: under it, never used
TRIES = 3               # candidates downloaded and checked per search before moving on (footage.tries)
KEEP = 4                # alternatives kept per shot
MOVING = {"tracking", "aerial", "handheld", "slow_motion"}  # camera moves a still photo can't fake
SIZES = {"short": (1080, 1920), "long": (1920, 1080)}
# words that mean nothing to a stock library and make its search return junk ("octopus coral reef vertical": a burger)
FORMAT_WORDS = re.compile(r"\b(vertical|horizontal|portrait|landscape|9:16|16:9|[48]k|hd|footage|video|clip|stock)\b", re.I)

# provenance (Hidden History Files spec 7.2-7.3): what kind of material each source gives, and which licences count
# as stated. A source category alone doesn't prove rights: an item whose licence isn't stated is rights_unknown.
STOCK = ("pexels", "pixabay", "mixkit", "unsplash")
TYPE_OF = {"own": "own", "card": "graphic", "reconstruction": "reconstruction", "archive": "archival", "nasa": "archival", "met": "museum",
           "commons": "photograph", "inaturalist": "photograph", **{k: "stock" for k in STOCK}}
LICENSED = re.compile(r"\bcc0\b|\bcc[ -]by|public domain|no (known copyright )?restrictions|nasa media|open access|made by the app|your own media|(pexels|pixabay content|unsplash|mixkit stock video free) license", re.I)

_INT = {"type": "integer"}
# subject/action/quality as before; specific (named item / required objects), moment (1-6, 0 = none), crop (a 9:16
# crop keeps it), confidence (0-10) and seen (what is actually visible) explain the verdict (visual intelligence 8.2)
CHECK_SCHEMA = {
    "type": "object",
    "properties": {"subject": _INT, "action": _INT, "quality": _INT, "specific": _INT, "moment": _INT, "crop": _INT,
                   "confidence": _INT, "problem": {"type": "string"}, "seen": {"type": "string"}},
    "required": ["subject", "action", "quality", "specific", "moment", "crop", "confidence", "problem", "seen"],
}
HISTORY_CHECK_SCHEMA = {
    "type": "object",
    "properties": {**CHECK_SCHEMA["properties"], "period": _INT},
    "required": [*CHECK_SCHEMA["required"], "period"],
}


# ---------- looking at a candidate ----------
def moment_at(length: float, k: int) -> float:
    """Seconds into a clip of moment k (1-based) of the MOMENTS the check looks at."""
    return length * (k - 0.5) / MOMENTS


def _frames(path: Path) -> bytes:
    """A JPEG of the picture, or of MOMENTS frames of a clip in a numbered 3 x 2 grid (an action needs time). Kept
    as <clip>.check.jpg: the frames the verdict is about, shown in the editor."""
    from PIL import Image, ImageDraw

    from .render import duration, run

    if path.suffix.lower() in IMAGE_EXTS:
        pics = [Image.open(path).convert("RGB")]
    else:
        length, pics = duration(path), []
        for k in range(1, MOMENTS + 1):
            frame = path.with_suffix(f".m{k}.jpg")
            if not frame.exists():
                run(["ffmpeg", "-y", "-v", "error", "-ss", f"{moment_at(length, k):.2f}", "-i", str(path), "-frames:v", "1",
                     "-vf", "scale=-2:360", str(frame)])
            pics.append(Image.open(frame).convert("RGB"))
    for p in pics:
        p.thumbnail((480, 480))
    cols = min(len(pics), 3)
    w, h = max(p.width for p in pics), max(p.height for p in pics)
    grid = Image.new("RGB", (w * cols, h * ((len(pics) + cols - 1) // cols)))
    draw = ImageDraw.Draw(grid)
    for k, p in enumerate(pics):
        x, y = (k % cols) * w, (k // cols) * h
        grid.paste(p, (x, y))
        if len(pics) > 1:  # the moment's number, for the check's answer
            draw.rectangle((x, y, x + 26, y + 22), fill="black")
            draw.text((x + 8, y + 5), str(k + 1), fill="white")
    buf = io.BytesIO()
    grid.save(buf, "JPEG", quality=85)
    path.with_suffix(".check.jpg").write_bytes(buf.getvalue())
    return buf.getvalue()


def look(path: Path, shot: Shot, client=None, history: bool = False, portrait: bool = False) -> dict:
    """Gemini's verdict on `path` as footage for `shot`: 0-10 subject, action (None when the shot doesn't need the
    exact action), quality, specific (None unless the shot names required objects or it's history), crop (None
    unless the frame is 9:16), moment (the 1-based moment the action/subject shows best, None for a photo or none),
    confidence 0-1, problem and seen. Kept next to the file, keyed by the shot brief, so the same clip is never paid
    for twice. history: also the period, and whether it is the actual named subject or only looks like it."""
    exact = shot.evidence == "exact_action" and bool(shot.action)
    video = path.suffix.lower() in VIDEO_EXTS
    ask = {"v": CHECK_VERSION, "subject": shot.subject or shot.visual_description, "action": shot.action if exact else "",
           "identity": shot.subject_identity, "objects": shot.required_objects[:4], "portrait": portrait}
    if history:
        ask["history"] = shot.factual_requirements[:3]
    note = path.with_suffix(".shot-check.json")
    saved = json.loads(note.read_text(encoding="utf-8")) if note.exists() else {}
    if saved.get("ask") == ask:
        return saved["verdict"]
    if client is None:
        from .script import make_client

        client = make_client()
    what = f"a video ({MOMENTS} numbered moments in order, left to right, top row first)" if video else "a photo"
    objects = "; ".join(ask["objects"])
    task = (f"This is {what}, a candidate for one shot of a documentary.\nThe shot must show: {ask['subject']}\n"
            + (f"Tell it from look-alikes by: {ask['identity']}. A look-alike (similar species, model or place) scores "
               "subject 0-4.\n" if ask["identity"] else "")
            + (f"Doing exactly this (stated as fact in the narration): {ask['action']}\n" if exact else "")
            + (f"It must also show: {objects}\n" if objects else "")
            + f"Shot: {shot.shot_type.replace('_', ' ')}; {shot.visual_description}\n"
            "subject: 0 = a different animal/thing or not visible, 5 = recognisable but wrong in key features (a crow "
            "for a raven), 8 = clearly right, 10 = perfect. "
            + ("action: 0 = not happening in any moment, 5 = related but not the stated action, 8 = clearly this "
               "action. " if exact else "action: return 0 (not asked). ")
            + "quality: framing, sharpness and light as documentary footage, 0-10 (watermarks, text over the picture "
            "or heavy blur lower it). "
            + (f"specific: 0 = {objects} not visible, 10 = all clearly there. " if objects and not history else
               "" if history else "specific: return 0 (not asked). ")
            + (f"moment: the number of the moment where {'the action' if exact else 'the subject'} shows best, 0 if "
               "none does. " if video else "moment: return 0. ")
            + ("crop: would a centred tall 9:16 crop keep the subject" + (" and the action" if exact else "")
               + " in frame? 0 = cut off, 10 = fully kept. " if portrait else "crop: return 0 (not asked). ")
            + "confidence: 0-10, how sure you are of these scores (low if it's small, dark, ambiguous or partly "
            "hidden). problem: one short sentence on what's wrong for this shot, \"\" if nothing. seen: one short "
            "sentence on what is actually visible.")
    if history:  # a history documentary: the wrong person, artifact, building, place or period is the wrong shot
        task += ("\nThis is a HISTORY documentary. For subject, a different person, artifact, building, site or event is "
                 "0-3 even if it looks similar. period: 0 = clearly the wrong era (modern objects, clothes, vehicles or "
                 "buildings in a historical shot, or the wrong century), 5 = can't tell, 10 = clearly the right period "
                 "or a neutral landscape that could be any time. specific: 0 = generic or a lookalike, 10 = clearly the "
                 "actual named subject itself (that exact manuscript, site, ship or person), not something similar."
                 + (f" Facts it must respect: {'; '.join(ask['history'])}." if ask["history"] else ""))
    response = client.beta.messages.create(
        model=LLM_MODEL, max_tokens=1000,
        output_config={"effort": "low", "format": {"type": "json_schema",
                                                   "schema": HISTORY_CHECK_SCHEMA if history else CHECK_SCHEMA}},
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                         "data": base64.b64encode(_frames(path)).decode()}},
            {"type": "text", "text": task}]}])
    data = json.loads(next(b.text for b in response.content if b.type == "text"))
    clamp = lambda v: max(0, min(int(v), 10))  # noqa: E731
    moment = clamp(data.get("moment", 0)) if video else 0
    verdict = {"subject": clamp(data["subject"]), "action": clamp(data["action"]) if exact else None,
               "quality": clamp(data["quality"]), "problem": str(data.get("problem", "")).strip(),
               "specific": clamp(data["specific"]) if (objects or history) and "specific" in data else None,
               "crop": clamp(data["crop"]) if portrait and "crop" in data else None,
               "moment": moment if 1 <= moment <= MOMENTS else None,
               "confidence": clamp(data["confidence"]) / 10 if "confidence" in data else None,
               "seen": str(data.get("seen", "")).strip()}
    if history:
        verdict["period"] = clamp(data.get("period", 5))
    note.write_text(json.dumps({"ask": ask, "verdict": verdict}), encoding="utf-8")
    return verdict


def match_of(shot: Shot, v: dict | None) -> str:
    if v is None:
        return "unchecked"
    if v["subject"] < MIN_SHOW or (v.get("period") is not None and v["period"] < MIN_SHOW):
        return "weak"  # history: the wrong period is as wrong as the wrong subject
    if v["action"] is not None:  # the narration states an action: the subject alone isn't the shot
        if v["subject"] >= EXACT_SUBJECT and v["action"] >= PASS:  # both are hard gates; quality never makes up
            return "exact"
        return "subject_only" if v["subject"] >= PASS else "weak"
    return "good" if v["subject"] >= PASS else "weak"


# ---------- relevance before paying for a check ----------
# Words that say nothing about what is in a clip. A result's tags/title/page name is matched against the shot's
# subject and action, so the few candidates downloaded and checked are the ones most likely to be right.
STOP = {"the", "and", "with", "into", "onto", "from", "its", "his", "her", "their", "this", "that", "for", "off", "out",
        "over", "under", "near", "very", "close", "shot", "wide", "view", "slow", "motion", "footage", "video", "clip",
        "stock", "free", "photo", "image", "picture", "background", "nature", "animal", "animals", "wildlife", "beautiful"}


def _stem(w: str) -> str:
    """"catching" / "catches" / "caught"-less simple stem: enough to match "eating" to "eats" and "swimming" to "swim"."""
    for end in ("ing", "ies", "es", "ed", "s"):
        if w.endswith(end) and len(w) - len(end) >= 3:
            w = w[: -len(end)] + ("y" if end == "ies" else "")
            break
    if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "aeiouls":  # swimm -> swim
        w = w[:-1]
    return w


def _terms(*texts: str) -> set[str]:
    return {_stem(w) for t in texts for w in re.findall(r"[a-z]{3,}", re.sub(r"\(.*?\)", " ", (t or "").lower()))
            if w not in STOP}


def relevance(item: dict, shot: Shot) -> float | None:
    """How well a search result's own words (Pixabay tags, a Pexels page name, a Commons title) name the shot's
    subject and action; None when the result carries no words. The subject's head noun ("octopus" of "Common
    octopus") counts most: a clip tagged as another animal is the commonest wrong pick."""
    said = _terms(item.get("tags", ""), item.get("title", ""), item.get("description", ""))
    if not said:
        return None
    name = " ".join(re.sub(r"\(.*?\)", " ", shot.subject).split()) or shot.visual_description
    head = _terms(name.split()[-1]) if name.split() else set()
    subject = _terms(name, *re.findall(r"\(([A-Z][a-z]+ [a-z]+)\)", shot.subject))
    if not subject:
        return None
    hit = said & subject
    if not hit:
        return 0.0  # it says what it is, and it isn't this
    score = 1.0 + (2.0 if head & said else 0.0) + min(len(hit - head), 2) * 0.5
    if shot.action:
        doing = _terms(shot.action, *shot.required_objects[:4]) - subject
        weight = 2.0 if shot.evidence == "exact_action" else 0.5
        score += min(len(said & doing), 3) * weight
    return score


def by_relevance(found: list[dict], shot: Shot) -> list[dict]:
    """Search results reordered so the likeliest right ones are checked first. A result with no words of its own
    sits between those that name the subject and those that name something else. For a shot that must show an
    action, videos stay ahead of photos (a photo can't show it). Ties keep the library's own order."""
    exact = shot.evidence == "exact_action" and bool(shot.action)

    def key(pair):
        k, m = pair
        r = relevance(m, shot)
        return (exact and m.get("kind") == "photo", -(0.9 if r is None else r), k)

    return [m for _, m in sorted(enumerate(found), key=key)]


# ---------- technical pre-check (visual intelligence 7) ----------
def technical(path: Path, fmt: str) -> "Technical":
    """What FFprobe/FFmpeg measure on a downloaded file: format, decode errors, sharpness, exposure, and how far the
    frame's crop enlarges it. Cheap: run before the paid check."""
    from .director_plan import Technical
    from .quality import probe
    from .quality_preview import _media_look

    t = Technical()
    try:
        info = probe(path)
    except Exception as e:  # noqa: BLE001 - a broken file must never stop the search
        t.decode_error = f"FFprobe can't read it ({type(e).__name__})"
        return t
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    fmt_info = info.get("format", {})
    if not v or not v.get("width"):
        t.decode_error = "no picture stream"
        return t
    w, h = int(v["width"]), int(v["height"])
    rate = str(v.get("avg_frame_rate") or "0/1").split("/")
    t.fps = round(int(rate[0]) / int(rate[1]), 2) if len(rate) == 2 and rate[1] not in ("0", "") else None
    t.codec, t.pix_fmt = v.get("codec_name", ""), v.get("pix_fmt", "")
    t.bitrate = int(fmt_info["bit_rate"]) if str(fmt_info.get("bit_rate", "")).isdigit() else None
    t.file_size = path.stat().st_size
    W, H = SIZES[fmt]
    t.crop_scale = round(max(W / w, H / h), 2)
    still = path.suffix.lower() in IMAGE_EXTS
    m = _media_look(path, 0.0, still)
    if m is None:
        t.decode_error = "FFmpeg can't decode its frames"
        return t
    t.sharpness, t.exposure = m["blur"], m["yavg"]
    return t


def quality_label(t, gemini_quality: int | None, archival: bool, crop: int | None = None) -> tuple[str, list[str]]:
    """(excellent | good | review | reject, why). Thresholds are the preview inspector's (quality_rules.json). A
    deliberately soft or dark look, and old archive material, is never rejected for it: at worst it's for review."""
    from .quality import rules_for

    rules, notes, label = rules_for("short"), [], "excellent"

    def worse(to: str, why: str) -> None:
        nonlocal label
        order = ("excellent", "good", "review", "reject")
        label = max(label, to, key=order.index)
        notes.append(why)

    if t.decode_error:
        worse("reject", t.decode_error)
        return label, notes
    if t.sharpness is not None and t.sharpness > rules["blur"]:
        severe = t.sharpness > 2 * rules["blur"] and not archival
        worse("reject" if severe else "review", f"{'very ' if severe else ''}soft or blurry (blur {t.sharpness:.0f}, "
              f"threshold {rules['blur']:.0f})")
    if t.exposure is not None and not rules["dark"] <= t.exposure <= rules["bright"]:
        worse("review", "very dark" if t.exposure < rules["dark"] else "very bright")
    if t.crop_scale is not None and t.crop_scale > 1.5:
        worse("review", f"the frame enlarges it {t.crop_scale:.1f}x: soft on screen")
    elif t.crop_scale is not None and t.crop_scale > 1.0:
        worse("good", f"enlarged {t.crop_scale:.1f}x to fill the frame")
    if crop is not None and crop < MIN_SHOW:
        worse("review", f"a vertical crop may cut the subject off ({crop}/10): try a whole-frame layout")
    if gemini_quality is not None and gemini_quality <= 3:
        worse("review", f"looks poor as footage ({gemini_quality}/10)")
    elif gemini_quality is not None and gemini_quality < PASS:
        worse("good", f"quality {gemini_quality}/10")
    return label, notes


def _evidence_url(path: Path) -> str:
    frames = path.with_suffix(".check.jpg")
    try:
        return f"/cache/{frames.resolve().relative_to(CACHE_DIR.resolve()).as_posix()}" if frames.exists() else ""
    except ValueError:  # a file outside the cache (your own media): no URL for it
        return ""


TIER = {"own": 0, "drawn": 0, "exact": 1, "good": 1, "unchecked": 2, "subject_only": 3, "weak": 4}
CARDS = CACHE_DIR / "director-cards"


def graphic(shot: Shot, scene_text: str, fmt: str, lang: str, theme: dict | None = None) -> Footage:
    """A graphic shot drawn by the app as a card: the scene's on-screen text (or the shot's subject) as the title,
    and a short list when the shot's description names a few items ("hearts: 3; blood: blue; brains: 9")."""
    import hashlib

    from .longform import cards

    title = scene_text or shot.subject or shot.purpose
    pieces = [p.strip(" .") for p in re.split(r"[;\n]|, (?=[A-Z0-9])", shot.visual_description) if p.strip(" .")]
    items = pieces if 2 <= len(pieces) <= 5 and all(len(p) <= 40 for p in pieces) else []
    card = {"style": "list" if items else "headline", "title": title, "items": items}
    # "v2": cards drawn before the portrait fix are cached under the old key and get redrawn
    # theme: the channel's card colours (profiles.card_theme); a general card keeps its old cache key
    key = hashlib.sha1(json.dumps([card, fmt, lang, "v2", *([theme] if theme else [])], ensure_ascii=False).encode()).hexdigest()[:16]
    out = CARDS / f"{key}.png"
    if not out.exists():
        CARDS.mkdir(parents=True, exist_ok=True)
        cards.draw(card, out, SIZES[fmt], lang, theme=theme)
    return Footage(source="card", kind="photo", file=str(out), thumb=f"/cache/{CARDS.name}/{out.name}",
                   author="drawn by the app", licence="made by the app", match="drawn")


def _footage(item: dict, query: str) -> Footage:
    return Footage(source=item["source"], kind=item["kind"], thumb=item.get("thumb", ""), page=item.get("page", ""),
                   author=item.get("author", ""), licence=item.get("licence", ""),
                   licence_url=item.get("licence_url", ""), query=query, width=int(item.get("width") or 0),
                   height=int(item.get("height") or 0), duration=float(item.get("duration") or 0),
                   raw={k: v for k, v in item.items() if k not in ("check", "problem")})


def _scored(f: Footage, shot: Shot, v: dict | None, named: list[str] = ()) -> Footage:
    """named: the entities the shot is about ("Voynich Manuscript"). Looking like it is not being it (a live check
    took a facsimile of another manuscript for the Voynich): "actual" also needs the item's own record to name one."""
    if v:
        f.subject_score, f.action_score, f.quality_score, f.problem = v["subject"], v["action"], v["quality"], v["problem"]
        f.period_score, f.specificity_score = v.get("period"), v.get("specific")
        f.crop_score, f.confidence, f.explanation = v.get("crop"), v.get("confidence"), v.get("seen", "")
        if v.get("moment") and f.kind == "video" and f.duration:  # start the edit a beat before the action shows
            f.action_start = round(max(moment_at(f.duration, v["moment"]) - 1.0, 0.0), 2)
    f.match = match_of(shot, v)
    provenance(f)
    if v and "specific" in v and f.asset_type != "stock":
        record = f"{f.raw.get('title', '')} {f.page}".replace("_", " ").replace("%20", " ").lower()
        says = not named or any(n.lower() in record for n in named)
        f.depicts = "actual" if (v["specific"] or 0) >= PASS and f.match in ("exact", "good") and says else "illustrative"
    return f


def provenance(f: Footage) -> Footage:
    """Fill in what kind of material it is and whether its rights are stated (spec 7.3). Stock is never the actual
    historical subject; other material is "unknown" until a history check says whether it shows the real thing."""
    f.asset_type = f.asset_type or TYPE_OF.get(f.source, "photograph")
    f.rights = "licensed" if f.source in (*STOCK, "own", "card", "reconstruction") or LICENSED.search(f.licence or "") else "rights_unknown"
    if not f.depicts and f.asset_type not in ("own", "graphic", "reconstruction"):
        f.depicts = "illustrative" if f.asset_type == "stock" else "unknown"
    return f


def warnings_for(shot: Shot, fmt: str, history: bool = False) -> list[str]:
    """Plain-words problems with a shot's footage."""
    f, what = shot.footage, shot.subject or shot.visual_description or "this shot"
    if f is None and history and shot.visual_origin == "reconstruction":
        return [f"A reconstruction: draw it from the research (AI, on this computer, labelled on screen), or add your "
                f"own picture named {shot.id}.jpg."]
    if f is None:
        tip = f" Try: {'; '.join(shot.alternatives)}." if shot.alternatives else ""
        return [f"No footage found that really shows {shot.action or what}.{tip} "
                f"Pick an alternative, or add your own file named {shot.id}.mp4."]
    out = []
    if history and shot.visual_origin == "reconstruction" and f.asset_type != "reconstruction":
        out.append("A reconstruction shot showing found footage: draw the reconstruction, or change the shot's origin.")
    if f.asset_type == "reconstruction" and f.kind == "video":
        out.append("Your video stands for an AI reconstruction: make sure it carries an 'AI reconstruction' label.")
    if f.match == "subject_only":
        out.append(f"Shows {what}, but not the stated action ({shot.action}): mark it for review or add real footage.")
    elif f.match == "weak":
        out.append(f"May not show {what} ({f.subject_score}/10): {f.problem or 'check it'}")
    elif f.match == "unchecked" and f.source == "reference":
        out.append("From your script, used as written (not checked by AI).")
    elif f.match == "unchecked":
        out.append("Not checked by Gemini (no key): make sure it shows the right subject.")
    if f.confidence is not None and f.confidence < SURE and f.match in ("exact", "good", "subject_only"):
        out.append(f"The check wasn't sure ({f.confidence:.0%}){': ' + f.explanation if f.explanation else ''}. "
                   "Look at it before using it.")
    if f.specificity_score is not None and not history and f.specificity_score < PASS and shot.required_objects:
        out.append(f"May not show {', '.join(shot.required_objects)} ({f.specificity_score}/10).")
    if f.quality_label in ("review", "reject") and f.tech and f.tech.notes:
        out.append(f"Quality to review: {'; '.join(f.tech.notes)}.")
    if f.source in ("own", "card", "reconstruction"):
        return out
    if f.rights == "rights_unknown":
        out.append(f"The source doesn't state a licence ({f.licence or 'none given'}): check {f.page or 'its page'} "
                   "before publishing.")
    if history and shot.visual_origin in ("archive", "evidence") and f.depicts == "illustrative":
        out.append(f"{'Stock footage' if f.asset_type == 'stock' else 'This picture'} stands in for {what}: it is "
                   "illustrative, not the real thing. Don't present it as the actual evidence.")
    if history and f.period_score is not None and f.period_score < PASS:
        out.append(f"The period may be wrong ({f.period_score}/10): {f.problem or 'check it against the date'}")
    if f.kind == "photo" and shot.camera.movement in MOVING:
        out.append(f"A still photo can't be a {shot.camera.movement.replace('_', ' ')} shot: it gets a slow zoom instead.")
    if f.kind == "video" and f.duration and shot.duration_seconds and f.duration < shot.duration_seconds:
        out.append(f"The clip is {f.duration:.0f} s for a {shot.duration_seconds:.1f} s shot: it loops.")
    width = SIZES[fmt][0]
    usable = lf.usable_width({"width": f.width, "height": f.height}, fmt == "short")
    if f.tech is None and f.width and f.source in lf.LICENCES and usable < width * 0.95:  # measured: the quality note says it
        out.append(f"Only {usable:.0f} px wide{' once cropped to 9:16' if fmt == 'short' else ''}: soft on screen.")
    return out


def plan_warnings(plan: DirectorPlan) -> list[str]:
    """Variety problems across the whole video (section 9.3)."""
    out = []
    run_size, run_photo = 1, 0
    for a, b in zip(plan.shots, plan.shots[1:]):
        run_size = run_size + 1 if a.shot_type == b.shot_type else 1
        if run_size == 3:
            out.append(f"Three {b.shot_type.replace('_', ' ')} shots in a row (up to {b.id}): vary the framing.")
    for s in plan.shots:
        # a drawn card is a designed graphic, not a stock still: it breaks a slideshow run instead of extending it
        run_photo = run_photo + 1 if s.footage and s.footage.kind == "photo" and s.footage.source != "card" else 0
        if run_photo == 3:
            out.append(f"Three still photos in a row (up to {s.id}): the video feels like a slideshow there.")
    found = [s for s in plan.shots if s.footage]
    if plan.shots and len(found) < len(plan.shots):
        first = next(s.id for s in plan.shots if not s.footage)
        out.append(f"{len(plan.shots) - len(found)} of {len(plan.shots)} shots have no footage yet (first: {first}).")
    return out


# ---------- choosing ----------

def own_file(media: Path | None, shot: Shot, first_in_scene: bool) -> Path | None:
    if not media or not media.is_dir():
        return None
    for ext in (*VIDEO_EXTS, *IMAGE_EXTS):
        if (path := media / f"{shot.id}{ext}").is_file():
            return path
    if first_in_scene:
        return lf.own_media(media, int(shot.scene_id.split("-")[1]))
    return None


def entities(plan: DirectorPlan) -> list[str]:
    """The proper names a history project is about (title, narration, the Director's subjects and places)."""
    from .history.sources import names

    text = ". ".join([plan.project.title, *(s.narration for s in plan.scenes), *plan.continuity.subjects,
                      *plan.continuity.locations])
    return names(text, 12)


def anchored(shot: Shot, qs: list[str], known: list[str]) -> list[str]:
    """History searches name the entity: when the shot's subject or description names one (a site, artifact or
    person) and no search does, a search for it comes first ("Voynich Manuscript manuscript pages", then the bare
    name), then the Director's. A context shot (no specific event) and a graphic keep their searches."""
    if shot.visual_origin in ("context", "graphic"):
        return qs
    said = f"{shot.subject} {shot.visual_description}".lower()
    hits = [n for n in known if n.lower() in said]
    if not hits or (qs and any(n.lower() in qs[0].lower() for n in known)):  # the first search already names it
        return qs
    rest = [w for w in (qs[0] if qs else shot.subject).split() if w.lower() not in hits[0].lower().split()][:3]
    return list(dict.fromkeys([" ".join([hits[0], *rest]), hits[0], *qs]))


MAX_QUERIES = 6  # searches tried per shot; each runs only when the ones before found nothing right


def queries(shot: Shot) -> list[str]:
    """The shot's searches without format words, most specific first, ending with the subject's plain name
    ("Common octopus (Octopus vulgaris)" -> "Common octopus") when the specific ones find nothing right.
    The shot brief widens them (visual intelligence plan 6.1): the subject doing the exact action, in its period or
    habitat, and its scientific name (what Commons and iNaturalist file things under)."""
    qs = [" ".join(FORMAT_WORDS.sub(" ", q).split()) for q in (shot.footage_queries or [shot.visual_description])]
    name = " ".join(re.sub(r"\(.*?\)", " ", shot.subject).split())
    if name and shot.evidence == "exact_action" and shot.action:
        qs.append(f"{name} {shot.action}")
    if name and (shot.period or shot.location_or_habitat):
        qs.append(f"{name} {shot.period or shot.location_or_habitat}")
    qs.append(name)
    qs += re.findall(r"\(([A-Z][a-z]+ [a-z]+)\)", shot.subject)  # "(Octopus vulgaris)": a binomial name
    return list(dict.fromkeys(q for q in qs if q))[:MAX_QUERIES]


def sources(plan: DirectorPlan, cfg: dict) -> list[str]:
    from .ai_director import is_history

    if is_history(plan):  # archives and museums first, then stock for context (spec 7.2); Settings decides which
        return list(dict.fromkeys([*lf.sources_for("archival", cfg), *lf.sources_for("footage", cfg)]))
    kind = "species" if plan.project.visual_style == "cinematic_wildlife" else "footage"
    return lf.sources_for(kind, cfg)


def from_references(shot: Shot, refs: list[str], check: bool, client, history: bool, named: list[str],
                    log, plan_fmt: str = "short") -> list[Footage]:
    """The script's references for this shot, downloaded and checked like stock, best first (wrong subject left out)."""
    from . import references

    out = []
    for ref in refs[:references.PER_SHOT]:
        path = references.fetch(ref, log)
        if not path:
            continue
        tech = technical(path, plan_fmt)
        if tech.decode_error:  # a link that gave something unusable is never a shot's footage
            log(f"      ! {shot.id}: reference {ref[:60]} can't be used ({tech.decode_error})")
            continue
        try:
            v = look(path, shot, client, history) if check else None
        except (OSError, ValueError, RuntimeError, KeyError) as e:
            log(f"      ! {shot.id}: couldn't check reference {ref[:60]} ({type(e).__name__})")
            v = None
        kind = "photo" if path.suffix.lower() in IMAGE_EXTS else "video"
        try:  # references.record: the licence of a Commons or stock file link
            rec = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rec = {}
        f = _scored(Footage(source="reference", kind=kind, file=str(path),
                            page=rec.get("page") or (ref if ref.startswith("http") else ""),
                            query=ref, author=rec.get("author") or "from your script's references",
                            licence=rec.get("licence", ""),
                            raw={"source": "reference", "kind": kind, "id": ref}), shot, v, named)
        if f.subject_score is None or f.subject_score >= MIN_SHOW:
            out.append(f)
    out.sort(key=lambda f: (TIER[f.match], -(f.subject_score or 0)))
    return out


def find(plan: DirectorPlan, media: Path | None, cfg: dict, shot_ids: list[str] | None = None, log=print,
         save=None, cancelled=lambda: False, client=None, project: str = "") -> DirectorPlan:
    """Footage for every shot (or `shot_ids`), skipping locked shots that already have some. Your footage library is
    searched first (footage_library.py), then the stock and archive libraries. `project` ("kind/ref") is for the
    library's reuse warning. `save(shot)` is called
    after each shot (to keep progress); `cancelled()` stops between shots. Returns the plan with footage."""
    import os

    import requests

    from .ai_director import is_history

    out = plan.model_copy(deep=True)
    fmt = plan.project.format
    width, portrait = SIZES[fmt][0], fmt == "short"
    libs = sources(plan, cfg)
    history = is_history(plan)
    known = entities(plan) if history else []
    fc = cfg["footage"]
    check = bool(fc.get("check_subject", True)) and bool(os.getenv("GEMINI_API_KEY") or client)
    tries = max(int(fc.get("tries", TRIES)), 1)  # Settings: candidates checked per search (more: better odds, more cost)
    firsts = {s.scene_id: s.id for s in reversed(out.shots)}
    scene_refs = {s.id: s.references for s in out.scenes}
    nth, count = {}, {}  # a shot's place in its scene: each cut of a beat tries a different script reference first
    for s in out.shots:
        nth[s.id] = count.get(s.scene_id, 0)
        count[s.scene_id] = nth[s.id] + 1
    used = {f"{s.footage.source}-{s.footage.kind}-{s.footage.raw.get('id', '')}" for s in out.shots
            if s.footage and s.footage.source != "own"}
    lock = threading.Lock()
    todo = [s for s in out.shots if (not shot_ids or s.id in shot_ids) and not (s.locked and s.footage)]
    done = [0]

    def claim(item: dict) -> bool:
        with lock:
            if lf.key(item) in used:
                return False
            used.add(lf.key(item))
            return True

    def one(shot: Shot) -> None:
        if cancelled():
            return
        own = own_file(media, shot, firsts.get(shot.scene_id) == shot.id)
        rebuilt = history and shot.visual_origin == "reconstruction"
        if own and rebuilt:
            from .history import reconstruct

            shot.footage, shot.candidates = reconstruct.own(own, shot), []
        elif own:
            shot.footage = Footage(source="own", kind="photo" if own.suffix.lower() in IMAGE_EXTS else "video",
                                   file=str(own), author="you", licence="your own media", match="own")
            shot.candidates = []
        elif rebuilt:  # drawn on request (history/reconstruct.py), never searched: found footage isn't a reconstruction
            if not (shot.footage and shot.footage.asset_type == "reconstruction"):
                shot.footage, shot.candidates = None, []
        elif shot.shot_type == "graphic":
            try:
                text = next((s.on_screen_text for s in out.scenes if s.id == shot.scene_id), "")
                theme = profiles.card_theme(profiles.resolve(plan.project.channel_profile_id)[0])
                shot.footage, shot.candidates = graphic(shot, text, fmt, plan.project.language, theme), []
            except (OSError, ValueError) as e:
                log(f"      ! {shot.id}: couldn't draw the graphic ({type(e).__name__})")
                shot.footage, shot.candidates = None, []
        else:
            best, tried, report = None, [], []
            named = [n for n in known if n.lower() in f"{shot.subject} {shot.visual_description}".lower()]
            rs = scene_refs.get(shot.scene_id, [])
            k = nth[shot.id] % len(rs) if rs else 0
            rs = rs[k:] + rs[:k]
            # the script's own links are used as written: no Gemini look paid for them (stock found later is still checked)
            refs = from_references(shot, rs, False, client, history, named, log, fmt)
            ok = [f for f in refs if f.match in ("exact", "good", "unchecked")]
            if ok:  # the script's own reference shows it; this cut's own link wins over a sibling cut's
                pick = min(ok, key=lambda f: rs.index(f.query) if f.query in rs else len(rs))
                best, tried = (None, pick), [f for f in refs if f is not pick]
            else:
                tried = refs
            searches = [] if best else anchored(shot, queries(shot), known) if history else queries(shot)
            mine = footage_library.search(shot) if searches and fc.get("library", True) else []
            if mine:
                report.append({"query": shot.subject, "source": "your library", "found": len(mine), "note": ""})
            for query in ([LIBRARY] if mine else []) + searches:
                # your library's clips go through the same check: a tag match alone doesn't prove they fit this shot
                found = [m for m in (mine if query is LIBRARY else
                                     lf.search(query, libs, width, shot.duration_seconds or 3, log, portrait, report))
                         if lf.key(m) not in used]
                found = by_relevance(found, shot)  # tags naming the subject and action are checked first
                if history:  # the sources' priority beats size: an archive scan of the real thing over sharp stock
                    found.sort(key=lambda m: libs.index(m["source"]) if m["source"] in libs else len(libs))
                checked, satisfied, pending, trusted = 0, False, [], not check
                for item in lf.spread(found):
                    if satisfied or checked >= (tries if check else 1):
                        pending.append(_footage(item, query))  # an alternative, not downloaded yet
                        continue
                    if not claim(item):
                        continue
                    archival = TYPE_OF.get(item["source"], "photograph") != "stock"
                    try:
                        path = lf.fetch(item)
                        tech = technical(path, fmt) if fc.get("technical_check", True) else None
                        if tech is not None and quality_label(tech, None, archival)[0] == "reject":  # unusable: no AI check paid for it
                            log(f"      ! {shot.id}: {lf.key(item)} rejected: {'; '.join(quality_label(tech, None, archival)[1])}")
                            with lock:
                                used.discard(lf.key(item))
                            continue
                        v = look(path, shot, client, history, portrait) if check else None
                    except (requests.RequestException, OSError, ValueError, RuntimeError, KeyError) as e:
                        log(f"      ! {shot.id}: couldn't use {lf.key(item)} ({type(e).__name__})")
                        with lock:
                            used.discard(lf.key(item))
                        continue
                    checked += 1
                    f = _scored(_footage(item, query), shot, v, named)
                    f.file, f.tech, f.evidence = str(path), tech, _evidence_url(path)
                    if tech is not None:
                        f.quality_label, tech.notes = quality_label(tech, f.quality_score, archival, f.crop_score)
                    rank = (TIER[f.match], history and f.depicts != "actual", f.quality_label == "review",
                            -((f.subject_score or 0) + (f.action_score or 0)), -(f.quality_score or 0))
                    if best is None or rank < best[0]:
                        if best:
                            tried.append(best[1])
                            with lock:
                                used.discard(lf.key(best[1].raw))
                        best = (rank, f)
                    else:
                        tried.append(f)
                        with lock:
                            used.discard(lf.key(item))
                    satisfied = f.match in ("exact", "good") or not check
                    trusted = trusted or (f.subject_score or 0) >= PASS
                if trusted:  # this search found the real subject, so its other results are worth offering
                    tried += pending
                if best and best[1].match in ("exact", "good", "unchecked"):
                    break  # good enough: the less specific searches aren't needed
            if best and best[1].subject_score is not None and best[1].subject_score < MIN_SHOW:
                tried.append(best[1])  # the wrong subject is worse than none
                with lock:
                    used.discard(lf.key(best[1].raw))
                best = None
            shot.footage = best[1] if best else None
            ok = [t for t in tried if not (t.subject_score is not None and t.subject_score < MIN_SHOW)]
            ok.sort(key=lambda t: (t.subject_score is None, TIER[t.match], -(t.subject_score or 0)))
            shot.candidates = list({lf.key(t.raw): t for t in ok}.values())[:KEEP]
            shot.searches = [Search(**r) for r in report[:40]]
        for f in [shot.footage, *shot.candidates]:
            if f is not None:
                provenance(f)  # alternatives not downloaded yet too: their source page and licence go with them
        open_on_action(shot)
        shot.warnings = warnings_for(shot, fmt, history)
        if note := footage_library.reuse_note(shot.footage, project):
            shot.warnings.append(note)
        with lock:
            done[0] += 1
            f = shot.footage
            if save:  # before logging: a stopped job's log raises, and this shot's footage is kept
                save(shot)
            log(f"@progress {done[0] / max(len(todo), 1):.2f} {done[0]} of {len(todo)} shots")
            log(f"      {shot.id}: " + (f"{f.source} {f.kind} [{f.match}]" if f else "no footage")
                + (f"  ! {shot.warnings[0]}" if shot.warnings else ""))

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, todo))
    out.warnings = plan_warnings(out)
    return out


def open_on_action(shot: Shot) -> None:
    """A clip no check found the moment in (a script's own link, stock without Gemini) starts where the most happens
    in it (shorts/hook.best_start: local, free, 0 when its opening is as lively as the rest). Your own files start
    where you cut them."""
    f = shot.footage
    if not f or f.kind != "video" or f.source == "own" or f.action_start is not None or not f.file:
        return
    from .shorts.hook import best_start

    if start := best_start(Path(f.file), shot.duration_seconds):
        f.action_start = start


def use_own(plan: DirectorPlan, shot_id: str, path: Path) -> DirectorPlan:
    """Your own file for a shot (uploaded from the editor): used as it is, and the shot is locked so a new search
    keeps it. The footage it replaces becomes the first alternative."""
    out = plan.model_copy(deep=True)
    shot = next((s for s in out.shots if s.id == shot_id), None)
    if shot is None:
        raise KeyError(shot_id)
    if shot.footage and shot.footage.source != "own":
        shot.candidates.insert(0, shot.footage)
    shot.footage = Footage(source="own", kind="photo" if path.suffix.lower() in IMAGE_EXTS else "video", file=str(path),
                           author="you", licence="your own media", match="own")
    provenance(shot.footage)
    shot.locked = True
    from .ai_director import is_history

    shot.warnings = warnings_for(shot, out.project.format, is_history(out))
    out.warnings = plan_warnings(out)
    return out


def pick(plan: DirectorPlan, shot_id: str, index: int) -> DirectorPlan:
    """Use alternative `index` for a shot (downloading it if needed); the old pick becomes an alternative and the
    shot is locked so a new search keeps the user's choice."""
    out = plan.model_copy(deep=True)
    shot = next((s for s in out.shots if s.id == shot_id), None)
    if shot is None:
        raise KeyError(shot_id)
    if not 0 <= index < len(shot.candidates):
        raise IndexError(index)
    chosen = shot.candidates.pop(index)
    if not chosen.file:
        chosen.file = str(lf.fetch(chosen.raw))
    if shot.footage and shot.footage.source != "own":
        shot.candidates.insert(0, shot.footage)
    shot.footage, shot.locked = chosen, True
    open_on_action(shot)
    from .ai_director import is_history

    shot.warnings = [w for w in warnings_for(shot, out.project.format, is_history(out))
                     if not w.startswith(("May not show", "Not checked"))]  # the user looked at it
    out.warnings = plan_warnings(out)
    return out

