"""References in a pasted script: links (YouTube, TikTok, a page, a picture) and named sources ("Reference: BBC Earth,
octopus hunting"). Each is tied to the scene it's written in; a "References" / "Sources" block or a reference before
the first scene counts for every scene. shot_footage.find downloads them and offers them as footage, checked against
the shot like stock, flagged rights_unknown: a reference is someone else's material until you've checked.
"""
import hashlib
import re
import threading
from pathlib import Path

import requests

from .config import CACHE_DIR
from .visuals import IMAGE_EXTS, VIDEO_EXTS

CACHE = CACHE_DIR / "references"
_LOCKS: dict[str, threading.Lock] = {}  # one per link: two cuts of a scene fetch the same link at once
PER_SHOT = 3   # references tried per shot (each one is a download and a Gemini look)
URL = re.compile(r"https?://(?:[^\s<>\"'()\]]|\([^\s<>\"'()\]]*\))+")  # balanced (...) kept: Commons names use them
NAMED = re.compile(r"^\W*(?:ref(?:erence)?s?|sources?|footage|inspired by|b-?roll)\s*[:\-–]\s*(.+)$", re.I)
# a heading alone on its line. shortcut: the block runs to the end of the script; if scripts put one mid-way, end it
# at the next scene label instead
BLOCK = re.compile(r"^\W*(?:references?|sources?)\W*$", re.I)
FILE = re.compile(r"^\W*file\s*:\s*https?://", re.I | re.M)
CREDIT = re.compile(r"^\W*(?:references?|sources?)\s*:", re.I)


def extract(text: str) -> list[tuple[int, str]]:
    """(character offset, reference) for every link and named reference, in order. -1 = the whole script."""
    out, pos, block = [], 0, False
    files = bool(FILE.search(text))  # the daily routine's format: File: is the footage, Reference: only its credit page
    for line in text.splitlines(keepends=True):
        bare = line.strip()
        if BLOCK.match(bare):
            block = True
        if files and CREDIT.match(bare):
            pos += len(line)
            continue
        urls = list(URL.finditer(line))
        out += [(-1 if block else pos + u.start(), u.group().rstrip(".,;")) for u in urls]
        m = NAMED.match(bare)
        if m and not urls and len(m.group(1).strip()) > 2:
            out.append((-1 if block else pos, m.group(1).strip()))
        pos += len(line)
    return out


def attach(plan, text: str) -> None:
    """Each scene's `references`: those written inside it (from where its narration starts to where the next one
    does, or from its "[3–8s]" / "Scene 2" label when the links sit above its voiceover), plus the script-wide ones."""
    from .importer import SECTION

    starts = []
    for s in plan.scenes:
        probe = s.narration.strip()[:40]
        # its "Voiceover:" line first: a title or caption above the scenes often opens with the hook's own words
        said = re.search(rf"(?:voice-?over|narration|vo)\W*{re.escape(probe)}", text, re.I) if probe else None
        i = said.start() if said else text.find(probe) if probe else -1
        starts.append(i if i >= 0 else (starts[-1] if starts else 0))
    heads = [m.start() for m in re.finditer(r"(?m)^.*$", text) if SECTION.match(m.group())]
    for at, ref in extract(text):
        idx = [k for k, st in enumerate(starts) if at >= 0 and st <= at]
        i = idx[-1] if idx else -1
        if at >= 0 and i + 1 < len(plan.scenes) and any((starts[i] if i >= 0 else -1) < h <= at for h in heads):
            i += 1  # a scene label lies between the last voiceover and the link: it belongs to the next scene
        for s in [plan.scenes[i]] if at >= 0 and i >= 0 else plan.scenes:  # before the first scene or in a References block: every scene
            if ref not in s.references:
                s.references.append(ref)


def strip(text: str) -> str:
    """The script without its references, for the importer: a reference is a note, never voiceover."""
    out, block = [], False
    for line in text.splitlines():
        bare = line.strip()
        block = block or bool(BLOCK.match(bare))
        if block or NAMED.match(bare):
            continue
        out.append(URL.sub("", line).rstrip())
    return "\n".join(out)


def fetch(ref: str, log=print) -> Path | None:
    """A reference as a local file (cached): a direct picture or video link, a video page (yt-dlp), a page's main
    picture (og:image), or for a named reference the first YouTube result. None when nothing could be downloaded."""
    CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(ref.encode()).hexdigest()[:16]
    with _LOCKS.setdefault(key, threading.Lock()):
        path = _fetch(ref, key, log)
        if path:
            record(ref, path, log)
        return path


def record(ref: str, path: Path, log=print) -> None:
    """The licence of a direct Commons or stock file link, saved beside the file (<key>.json, read by
    commons.credit and the rights checks), so it isn't flagged as having no licence on record."""
    import json
    from urllib.parse import urlparse

    from . import commons
    from .rights import STOCK

    meta = path.with_suffix(".json")
    if meta.exists() or not URL.fullmatch(ref):
        return
    host = urlparse(ref).netloc.lower()
    site = next((s for s in STOCK if host == f"{s}.com" or host.endswith(f".{s}.com")), None)
    try:
        if site:
            item = {"source": site, "licence": STOCK[site][1], "page": ref}
        elif "noaa.gov" in ref.lower():  # noaa.gov, or its S3 bucket (s3.amazonaws.com/...noaa.gov/...)
            item = {"source": "noaa", "licence": "Public domain (US government work)", "author": "NOAA", "page": ref}
        else:
            item = commons.file_record(ref)
    except (requests.RequestException, ValueError) as e:
        log(f"      ! reference {ref[:60]}: couldn't look up its licence ({type(e).__name__})")
        return
    if item:
        item["kind"] = "video" if path.suffix.lower() in VIDEO_EXTS else "photo"
        meta.write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")


def _fetch(ref: str, key: str, log) -> Path | None:
    # only <key>.<ext>: the checks write <key>.check.jpg frames beside it, which must never be taken for the file
    done = [p for p in CACHE.glob(f"{key}.*") if p.stem == key and p.suffix.lower() in (*VIDEO_EXTS, *IMAGE_EXTS)]
    if done:
        return done[0]
    url = ref if URL.fullmatch(ref) else f"ytsearch1:{ref}"
    ext = Path(ref.split("?")[0]).suffix.lower()
    try:
        if ext in (*VIDEO_EXTS, *IMAGE_EXTS):
            for small in commons_transcodes(url) if ext in VIDEO_EXTS else []:
                try:  # Wikimedia's own 720p / 480p copy: the original can be hundreds of MB
                    return _save(small, CACHE / f"{key}.webm")
                except (requests.RequestException, NotMedia):
                    continue  # not made for this file (an original smaller than that size): try the next
            try:
                return _save(url, CACHE / f"{key}{ext}")
            except NotMedia:  # a page whose address ends in .jpg (a wiki "File:" page): use its main picture
                image = _page_image(url)
                return _save(image, CACHE / f"{key}{Path(image.split('?')[0]).suffix.lower() or '.jpg'}") if image else None
        got = _video(url, key)
        if got or not url.startswith("http"):
            return got
        image = _page_image(url)
        if image:
            return _save(image, CACHE / f"{key}{Path(image.split('?')[0]).suffix.lower() or '.jpg'}")
    except (requests.RequestException, OSError, NotMedia) as e:
        log(f"      ! reference {ref[:60]}: couldn't download it ({type(e).__name__}: {str(e)[:80]})")
    return None


COMMONS_FILE = re.compile(r"https://upload\.wikimedia\.org/wikipedia/commons/([0-9a-f])/([0-9a-f]{2})/([^/?#]+)")


def commons_transcodes(url: str) -> list[str]:
    """A Wikimedia Commons video's smaller copies, 720p then 480p (Commons makes them for its videos); [] otherwise."""
    m = COMMONS_FILE.fullmatch(url.split("?")[0])
    if not m:
        return []
    a, ab, name = m.groups()
    base = f"https://upload.wikimedia.org/wikipedia/commons/transcoded/{a}/{ab}/{name}/{name}"
    return [f"{base}.720p.vp9.webm", f"{base}.480p.vp9.webm"]


def _headers(url: str) -> dict:
    """Wikimedia answers 429 to a browser-like agent (its User-Agent policy wants a contact); other sites get a browser's."""
    from .commons import HEADERS

    return HEADERS if "wikimedia.org" in url or "wikipedia.org" in url else {"User-Agent": "Mozilla/5.0"}


class NotMedia(ValueError):
    """The address answered with something that isn't a picture or a video (an HTML page)."""


def _save(url: str, dest: Path) -> Path:
    with requests.get(url, stream=True, timeout=60, headers=_headers(url)) as r:
        r.raise_for_status()
        kind = r.headers.get("content-type", "").split(";")[0].strip().lower()
        if kind and not kind.startswith(("image/", "video/", "application/octet-stream", "binary/")):
            raise NotMedia(f"{url[:80]} is {kind}, not a picture or video")  # never saved under a picture's name
        part = dest.with_name(dest.name + ".part")
        with part.open("wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    part.replace(dest)
    return dest


class _Silent:
    def debug(self, msg): pass
    def info(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


def _video(url: str, key: str) -> Path | None:
    try:
        import yt_dlp
    except ImportError:
        return None
    opts = {"outtmpl": str(CACHE / f"{key}.%(ext)s"), "noplaylist": True, "quiet": True, "no_warnings": True,
            "format": "bv*[height<=1080]+ba/b[height<=1080]/b", "merge_output_format": "mp4",
            "max_filesize": 300 << 20, "match_filter": yt_dlp.utils.match_filter_func("duration < 1200"),
            "logger": _Silent()}  # a page that isn't a video is expected: the og:image fallback handles it
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.extract_info(url, download=True)
    except Exception:  # not a video page (an article...), private, removed, or yt-dlp can't read that site
        return None
    found = [p for p in CACHE.glob(f"{key}.*") if p.stem == key and p.suffix.lower() in VIDEO_EXTS]
    return found[0] if found else None


def _page_image(url: str) -> str | None:
    """A page's main picture: its og:image / twitter:image."""
    r = requests.get(url, timeout=30, headers=_headers(url))
    r.raise_for_status()
    m = re.search(r"<meta[^>]+(?:property|name)=[\"'](?:og:image|twitter:image)[\"'][^>]*content=[\"']([^\"']+)",
                  r.text, re.I) or re.search(
        r"<meta[^>]+content=[\"']([^\"']+)[\"'][^>]*(?:property|name)=[\"'](?:og:image|twitter:image)[\"']", r.text, re.I)
    return requests.compat.urljoin(url, m.group(1)) if m else None
