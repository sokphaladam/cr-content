"""Documentary -> Shorts drafts: one Short per chapter of a Script to Video script, each with its own hook and loop
(not a straight cut), written as a Shorts Mode content plan (.xlsx: Scripts + Plan sheets) so the drafts go through
the normal Shorts pipeline and its pre-flight checks. Every Short's pinned comment points to the full documentary.

The AI writes the beats from the chapter's own lines only (no new facts); without a key nothing is written.
"""
import json
from pathlib import Path

import openpyxl

from ..config import LLM_MODEL
from .parse import Scene, Script, parse
from .timing import _scene_for

MAX_SHORTS = 7
FRAMING = {"intro", "introduction", "outro", "ending", "conclusion"}  # chapters that frame the doc, not a story of their own

SCHEMA = {
    "type": "object",
    "properties": {"shorts": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "chapter": {"type": "integer"},
            "title": {"type": "string"},
            "hook_idea": {"type": "string"},
            "description": {"type": "string"},
            "beats": {"type": "array", "items": {
                "type": "object",
                "properties": {"start": {"type": "number"}, "end": {"type": "number"}, "visual": {"type": "string"},
                               "text": {"type": "string"}, "voiceover": {"type": "string"}},
                "required": ["start", "end", "visual", "text", "voiceover"],
                "additionalProperties": False,
            }},
        },
        "required": ["chapter", "title", "hook_idea", "description", "beats"],
        "additionalProperties": False,
    }}},
    "required": ["shorts"],
    "additionalProperties": False,
}

SYSTEM = (
    "You turn chapters of a wildlife documentary into YouTube Shorts (20-30 s, 9:16). Each Short is its own story with "
    "its own angle, not a trimmed copy of the chapter. Beats: 0-2 s hook (the most surprising moment, the animal in "
    "motion, plus a question or claim), animal intro, the behavior itself, why it works, a payoff that runs back into "
    "the opening. Rules: use only facts stated in the chapter, never add new ones; the on-screen text of every beat "
    "adds something the voiceover doesn't say (a number, a twist or a question), never repeats it; the last voiceover "
    "line ends mid-sentence so it runs straight into the first line when the Short loops; no hashtags in the title; "
    "put 3-5 hashtags at the end of the description; Visual describes real footage to search for, one shot per beat. "
    "Write in the documentary's language."
)


def chapter_parts(script: Script) -> list[tuple[str, list[Scene]]]:
    """(title, scenes) per chapter: the Chapters line, else each title card (as timing.build), else the whole script."""
    if script.chapters:
        marks = [(c.title, _scene_for(script, c.planned)) for c in script.chapters]
    else:
        marks = [(s.name.title() or f"Part {i + 1}", i) for i, s in enumerate(script.scenes) if s.rank]
        if not marks or marks[0][1] > 0:
            marks.insert(0, ("Intro", 0))
    marks = [m for k, m in enumerate(marks) if k == 0 or m[1] > marks[k - 1][1]]  # two marks on one scene: keep the first
    ends = [i for _, i in marks[1:]] + [len(script.scenes)]
    return [(title, script.scenes[i:end]) for (title, i), end in zip(marks, ends)
            if any(s.voiceover.strip() for s in script.scenes[i:end])]


def _ask(script: Script, parts: list[tuple[str, list[Scene]]], client) -> list[dict]:
    listing = "\n\n".join(
        f"Chapter {k}: {title}\n" + "\n".join(f"- Visual: {s.visual} | On-screen: {s.text} | Voiceover: {s.voiceover}"
                                             for s in scenes)
        for k, (title, scenes) in enumerate(parts, 1))
    response = client.beta.messages.create(
        model=LLM_MODEL,
        max_tokens=12000,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        system=SYSTEM,
        messages=[{"role": "user", "content": f"Documentary: {script.title}\n\n{listing}\n\n"
                                              f"Write one Short per chapter ({len(parts)} Shorts)."}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("the AI declined to write the Shorts")
    return json.loads(next(b.text for b in response.content if b.type == "text"))["shorts"]


def _loop_marked(voiceover: str) -> str:
    return voiceover if "[loop" in voiceover.lower() else f"{voiceover.rstrip()} [loops]"


def workbook(shorts: list[dict], pinned: str) -> openpyxl.Workbook:
    """The Shorts Mode plan (shorts/plan.py reads it): Scripts (one row per beat) and Plan (title, hook, description,
    pinned comment)."""
    wb = openpyxl.Workbook()
    beats = wb.active
    beats.title = "Scripts"
    beats.append(["Ep", "Time", "Visual", "On-screen Text", "Voiceover"])
    plan = wb.create_sheet("Plan")
    plan.append(["Ep", "Chapter", "New title", "Hook (first 2s)", "Description + hashtags", "Pinned comment"])
    for ep, sh in enumerate(shorts, 1):
        rows = sh["beats"]
        for k, b in enumerate(rows):
            vo = _loop_marked(b["voiceover"]) if k == len(rows) - 1 else b["voiceover"]
            beats.append([ep, f"{b['start']:g}-{b['end']:g}", b["visual"], b["text"], vo])
        plan.append([ep, sh.get("chapter_title", ""), sh["title"], sh["hook_idea"], sh["description"], pinned])
    return wb


def write_shorts(script_md: Path, out: Path | None = None, link: str = "", client=None, log=print) -> Path:
    """<script>-shorts.xlsx beside the script (or `out`): one Short draft per chapter. Returns its path."""
    script = parse(Path(script_md))
    parts = chapter_parts(script)
    stories = [p for p in parts if p[0].strip().lower() not in FRAMING]
    parts = (stories or parts)[:MAX_SHORTS]
    if not parts:
        raise ValueError(f"{Path(script_md).name}: no chapter with a voiceover to make a Short from")
    if client is None:
        from ..script import make_client

        client = make_client()
    log(f"writing {len(parts)} Short(s) from \"{script.title}\"...")
    shorts = [s for s in _ask(script, parts, client) if s.get("beats")]
    for s in shorts:
        k = int(s.get("chapter") or 0)
        s["chapter_title"] = parts[k - 1][0] if 1 <= k <= len(parts) else ""
    pinned = f"Full documentary: {script.title} → {link}" if link else f"Full documentary: {script.title} (on the channel)"
    out = Path(out) if out else Path(script_md).with_name(f"{Path(script_md).stem}-shorts.xlsx")
    workbook(shorts, pinned).save(out)
    log(f"{out.name}: {len(shorts)} Short draft(s). Make them with: python make.py --shorts \"{out}\"")
    return out
