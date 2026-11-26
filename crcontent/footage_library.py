"""Your footage library (visual intelligence plan 10): every clip you approved (picked for a shot, or put into a video
from a Director Plan) with its full record: source page, author, licence and rights, what it was checked against and
how it scored, its quality measurements, a content hash, and every project and shot that used it.

A shot's footage search looks here first, by the shot's subject and action words. A library clip is still checked
against the new shot like any search result: a tag match alone proves nothing. Reuse is allowed, with a warning when
another project used the clip in the last REUSE_DAYS days (like Shorts Mode's registry). Your own files and the app's
drawn cards are not kept here: they already live in the project.
"""
import hashlib
import json
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path

from .config import CACHE_DIR
from .director_plan import Footage, Shot

PATH = CACHE_DIR / "footage-library.json"
REUSE_DAYS = 14
SKIP = ("own", "card", "reconstruction")
_lock = threading.Lock()


def _load() -> dict:
    try:
        return json.loads(PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(PATH)  # never a half-written library


def key(f: Footage) -> str:
    """longform/footage.key of its search result; a file without a provider id is told apart by its name."""
    return f"{f.source}-{f.kind}-{f.raw.get('id') or Path(f.file).stem}"


def _words(*texts: str) -> set[str]:
    return {w for t in texts for w in re.findall(r"[a-z]{3,}", re.sub(r"\(.*?\)", " ", t or "").lower())}


def _hash(path: Path) -> str:
    """sha1 of the size and first MB: enough to tell files apart without reading a 4K clip twice."""
    h = hashlib.sha1(str(path.stat().st_size).encode())
    with open(path, "rb") as fh:
        h.update(fh.read(1 << 20))
    return h.hexdigest()[:20]


def record(f: Footage | None, shot: Shot, project: str) -> None:
    """Keep `f` (approved for `shot` in `project`, "kind/ref") in the library, with this use."""
    if f is None or f.source in SKIP or not f.file or not Path(f.file).is_file():
        return
    now = datetime.now().isoformat(timespec="seconds")
    with _lock:
        data = _load()
        e = data.get(key(f)) or {"key": key(f), "uses": [], "tags": []}
        e["footage"] = f.model_dump()
        e["hash"] = e.get("hash") or _hash(Path(f.file))
        query = "" if f.query == "your library" else f.query  # shot_footage.LIBRARY: found here, nothing new to tag
        e["tags"] = sorted(set(e["tags"]) | _words(shot.subject, shot.action, query))
        e["uses"] = [u for u in e["uses"] if (u["project"], u["shot"]) != (project, shot.id)]
        e["uses"].append({"project": project, "shot": shot.id, "when": now})
        e["last_used"] = now
        data[key(f)] = e
        _save(data)


def search(shot: Shot, limit: int = 4) -> list[dict]:
    """Library clips whose tags name the shot's subject (every word of its plain name), best action overlap first,
    as search results (their original record) ready to check against this shot."""
    name = _words(shot.subject)
    if not name:
        return []
    action = _words(shot.action)
    hits = []
    for e in _load().values():
        tags, f = set(e.get("tags", [])), e.get("footage", {})
        if name <= tags and f.get("raw") and Path(f.get("file", "")).is_file():
            hits.append((len(action & tags), e["last_used"], {**f["raw"], "library": True}))
    hits.sort(key=lambda h: (-h[0], h[1]))  # the action named, then the least recently used
    return [h[2] for h in hits[:limit]]


def reuse_note(f: Footage | None, project: str) -> str:
    """A warning when another project used this clip in the last REUSE_DAYS days ("" otherwise)."""
    if f is None or f.source in SKIP:
        return ""
    e = _load().get(key(f))
    if not e:
        return ""
    since = datetime.now() - timedelta(days=REUSE_DAYS)
    other = sorted({u["project"] for u in e["uses"] if u["project"] != project and datetime.fromisoformat(u["when"]) >= since})
    if not other:
        return ""
    return (f"This clip is also in {len(other)} other project{'s' if len(other) > 1 else ''} from the last {REUSE_DAYS} "
            f"days ({', '.join(other[:3])}): fine on purpose, otherwise pick an alternative so videos don't look alike.")
