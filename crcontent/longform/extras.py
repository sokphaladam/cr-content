"""What goes with the video: captions.srt, description.txt with chapters at their real times, credits.txt listing
every stock clip/photo and music track with its licence, plus the app's own post.txt, thumbnail and meta.json."""
import json
import re
from pathlib import Path

from ..music import credit as music_credit
from .parse import Script, stamp

SOURCES = {"pexels": "Pexels", "pixabay": "Pixabay", "mixkit": "Mixkit", "unsplash": "Unsplash", "commons": "Wikimedia Commons", "inaturalist": "iNaturalist",
           "met": "The Metropolitan Museum of Art", "nasa": "NASA", "archive": "the Internet Archive"}
MADE = {"own": "your own media", "placeholder": "placeholder card (made by the app)",
        "card": "graphic card (made by the app)", "montage": "montage of the video's other scenes",
        "editor": "picked in the editor: check you may use it"}
from .timing import Timeline


def _part(path: str) -> dict | None:
    """A montage part's credit, from the source record saved beside the download (commons.py, archives.py);
    Pexels/Pixabay keep none, so their file name says the site. None for anything else (own media, cards)."""
    p = Path(path)
    try:
        item = json.loads(p.with_suffix(".json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        item = None
    if isinstance(item, dict) and item.get("licence"):
        return {**item, "source": item.get("source", "commons"), "kind": item.get("kind", "photo"), "file": str(p)}
    site = p.name.split("-")[0]
    if site in ("pexels", "pixabay", "mixkit", "unsplash"):
        return {"source": site, "kind": "video" if "-video-" in p.name else "photo", "file": str(p),
                "licence": f"{SOURCES[site]} licence"}
    return None


def _shown(e: dict) -> list[dict]:
    """Everything a scene shows: its chosen footage (a montage's parts), and the other shots a Director Plan cuts
    in (plan_render.py)."""
    c = e["chosen"]
    if c["source"] == "montage":
        first = [r for r in map(_part, c.get("parts") or []) if r]
    else:
        first = [] if c["source"] in MADE else [c]
    return [*first, *e.get("credits", [])]


def credits(script: Script, entries: list[dict], music: list[str]) -> str:
    """Every downloaded file by scene: source page, author, licence. Your own files and placeholders are listed too,
    so nothing in the video is unaccounted for."""
    lines = [f"Credits: {script.title}", "", "FOOTAGE AND PHOTOS (by scene)"]
    for e in entries:
        c = e["chosen"]
        what = MADE.get(c["source"])
        if what:
            lines.append(f"Scene {e['scene']:02d}: {what} ({Path(c['file']).name})")
        for k, c in enumerate(_shown(e)):
            name = SOURCES.get(c["source"], c["source"])
            lines.append(f"Scene {e['scene']:02d}{f' (shot {k + 1})' if k else ''}: {c['kind']} by "
                         f"{c.get('author') or 'unknown'} on {name}, {c['licence']}"
                         + (f" ({c['licence_url']})" if c.get("licence_url") and c["licence_url"] != c.get("page") else "")
                         + f"\n          {c.get('page') or c.get('url', '')}")
    lines += ["", "MUSIC"]
    for t in music:
        lines.append(f"{Path(t).name}: {music_credit(t) or 'your own track (you hold the rights)'}")
    if not music:
        lines.append("none")
    lines += ["", "Voiceover: synthesized per scene (see longform.json, voice.engine).", ""]
    return "\n".join(lines)


def _attributions(entries: list[dict]) -> list[str]:
    """Credit lines the description must carry: Wikimedia and iNaturalist photos (CC BY / BY-SA need the author and
    licence named), and a line for the public-domain archives (not required, but it's how they ask to be cited).
    Unsplash photos name the photographer (its API terms ask for it); Pexels, Pixabay and Mixkit don't require credit:
    they're thanked in one line."""
    out = []
    shown = [c for e in entries for c in _shown(e)]
    for c in shown:
        if c["source"] == "unsplash" and (line := f"Photo by {c.get('author') or 'unknown'} on Unsplash") not in out:
            out.append(line)
        if c["source"] in ("commons", "inaturalist"):
            line = (f"Photo: {c.get('author') or 'unknown'}, {c['licence']}, via {SOURCES[c['source']]} "
                    f"({c.get('page', '')})")
            if line not in out:
                out.append(line)
    archive = [SOURCES[s] for s in ("archive", "nasa", "met") if any(c["source"] == s for c in shown)]
    if archive:
        out.append(f"Archive footage and images: {', '.join(archive)} (public domain).")
    stock = sorted({SOURCES[c["source"]] for c in shown if c["source"] in ("pexels", "pixabay", "mixkit")})
    if stock:
        out.append(f"Stock footage: {' and '.join(stock)}.")
    return out


def description(script: Script, tl: Timeline, entries: list[dict], music: list[str], post: dict | None = None) -> str:
    chapters = "\n".join(f"{stamp(c['at'])} {c['title']}" for c in tl.chapters)
    post = post or {}  # the editor's Post tab (editor.apply), over the script's own description
    parts = [(post.get("caption") or "").strip() or script.description or script.title, "Chapters:\n" + chapters]
    if (post.get("sources") or "").strip():
        parts.append("Sources:\n" + post["sources"].strip())
    music_lines = [c for c in (music_credit(t) for t in music) if c]
    credit_lines = _attributions(entries) + music_lines
    if credit_lines:
        parts.append("Credits:\n" + "\n".join(credit_lines))
    return "\n\n".join(parts) + "\n"


def thumbnail_text(script: Script) -> str:
    """The cover's words: the last short quoted phrase in the script's Thumbnail note ("SMARTER THAN APES?"), else
    the title."""
    quoted = [q for q in re.findall(r"[\"“]([^\"”]{2,40})[\"”]", script.thumbnail) if len(q.split()) <= 4]
    return quoted[-1] if quoted else script.title


def _best_cover_time(job: Path, text: str, title: str, payoff: float, lang: str, check, penalty) -> float:
    """The payoff frame plus the video's 3 best-looking frames, each drawn as a cover and checked at feed size;
    the time of the one with the fewest problems (ties keep the payoff). One fixed frame gave a jungle cover
    with no animal on it and 2.6% CTR."""
    from ..pipeline import draw_thumbnail, thumbnail_source
    from ..thumbs import best_frames

    times = [payoff] + [t for t in best_frames(thumbnail_source(job), 3) if abs(t - payoff) > 2]
    scored = []
    for i, t in enumerate(times):
        out = job / "work" / f"cover_try_{i}.jpg"
        t = draw_thumbnail(job, text, t, lang, out)
        scored.append((penalty(check(out, title, text, preview=False)[0]), i, t))
        out.unlink(missing_ok=True)
    return min(scored)[2]


def write(job: Path, script: Script, tl: Timeline, entries: list[dict], made: dict, log=print) -> None:
    from ..pipeline import make_thumbnail
    from .video import srt

    (job / "captions.srt").write_text(srt(made["cues"]), encoding="utf-8")
    from .editor import _edits_raw

    post = _edits_raw(job).get("post") or {}
    desc = description(script, tl, entries, made["music"], post)
    (job / "description.txt").write_text(desc, encoding="utf-8")
    (job / "credits.txt").write_text(credits(script, entries, made["music"]), encoding="utf-8")
    title = script.title_options[0] if script.title_options else script.title
    tags = " ".join(f"#{h.lstrip('#').replace(' ', '')}" for h in post.get("hashtags") or [] if h.strip("# "))
    (job / "post.txt").write_text(f"{title}\n\n{desc.strip()}\n" + (f"\n{tags}\n" if tags else ""), encoding="utf-8")
    log(f"      captions.srt ({len(made['cues'])} cues), description.txt ({len(tl.chapters)} chapters), credits.txt")

    meta_path = job / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta.update(aspect="16:9", title=title, duration=round(tl.total, 2), encoder=made["encoder"],
                music=", ".join(Path(t).name for t in made["music"]))
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    # the cover: the frame a moment into the #1 title card's scene (the payoff), with the Thumbnail note's words
    top = next((s for s, sc in zip(tl.slots, script.scenes) if sc.rank == 1), None)
    at = (top.start + min(top.length * 0.6, 3.0)) if top else tl.total * 0.1
    try:
        from ..thumb_check import check as check_cover, penalty
        from .retention import report

        text = thumbnail_text(script)
        at = _best_cover_time(job, text, title, at, script.lang, check_cover, penalty)
        make_thumbnail(job, text, at, script.lang)
        log(f"      thumbnail.jpg: \"{text}\" at {stamp(at)}")
        found, _ = check_cover(job / "thumbnail.jpg", title, text)
        (job / "thumbnail-check.txt").write_text(report(found) + "\n", encoding="utf-8")
        for f in found:
            if f.level != "ok":
                log(f"      ! cover: {f.message}" + (f" → {f.fix}" if f.fix else ""))
    except Exception as e:  # the video is done either way; the cover can be redone in the app
        log(f"      ! couldn't draw the thumbnail ({type(e).__name__}: {str(e)[:120]})")
