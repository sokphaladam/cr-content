"""Fact-check notes from a content plan (its Fact Check sheet): the sources line for the description and a pinned
comment that shares the notes with viewers."""
import re

# a note that cites something: an author list, a year in brackets, a journal, a university, a link or a DOI
_CITES = re.compile(r"\bet al\b|\(\d{4}\)|https?://|\bdoi\b|\bjournal\b|\buniversity\b|\breports\b", re.I)
_LEAD = re.compile(r"^(based on|source[s]?:|from|according to)\s+", re.I)


def sources_line(notes: list[str]) -> str:
    """The cited works in `notes`, for a "Sources:" line: each citing note's first sentence, without "Based on"."""
    found = []
    for note in notes:
        if not _CITES.search(note):
            continue
        # first sentence; "et al. (2020)" isn't a sentence end because "(" follows it, not a capital letter
        first = re.split(r"(?<=[.!?])\s+(?=[A-Z])", note.strip())[0]
        found.append(_LEAD.sub("", first).rstrip(". "))
    return "; ".join(dict.fromkeys(f for f in found if f))


def pinned_comment(notes: list[str]) -> str:
    """A comment to pin under the video: the notes as a short list (the sheet's column is "Note for comments")."""
    notes = [n.strip() for n in notes if n.strip()]
    if not notes:
        return ""
    return "📌 Fact check & sources:\n" + "\n".join(f"• {n}" for n in notes)


# ---------- auto fact-check (Gemini + Google Search) ----------

BATCH = 8  # claims per grounded call: fewer calls, and each answer stays short enough to parse
_LINE = re.compile(r"^\s*(\d+)\s*\|\s*(true|mostly true|false|unclear)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*$", re.I | re.M)
CHECK = """Fact-check each numbered claim from a short video's narration using Google Search. Prefer reliable sources
(universities, museums, journals, government agencies, reputable news and reference works). Answer one line per
claim, nothing else, exactly:
N | verdict | one short sentence on what the source says | source name
verdict is one of: true, mostly true, false, unclear. Use unclear when no reliable source confirms it.

"""


def auto_check(claims: list[str], client=None, status=lambda text, frac=None: None) -> dict:
    """{notes, problems}: a Fact check note for each claim a source backs ("<claim>" (Source): what it says), each
    quoting its claim so the Preview Inspector counts it covered; claims found false or unconfirmed go in problems
    ({claim, verdict, says, source}) and get no note, so they stay flagged for the creator to fix."""
    from . import llm

    client = client or llm.make_client()
    notes, problems = [], []
    for k in range(0, len(claims), BATCH):
        part = claims[k:k + BATCH]
        status(f"Checking claims {k + 1}-{k + len(part)} of {len(claims)} against sources…", k / len(claims))
        ask = CHECK + "\n".join(f"{n}. {c}" for n, c in enumerate(part, 1))
        data = client.post(llm.model_name(None), {"contents": [{"role": "user", "parts": [{"text": ask}]}],
                                                  "tools": [{"google_search": {}}],
                                                  "generationConfig": {"maxOutputTokens": 4096}})
        parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        text = re.sub(r"[*`]+", "", "".join(p.get("text", "") for p in parts if not p.get("thought")))
        answered = {int(m[0]): m for m in _LINE.findall(text)}
        for n, claim in enumerate(part, 1):
            m = answered.get(n)
            if not m:
                problems.append({"claim": claim, "verdict": "unclear", "says": "No answer for this claim.", "source": ""})
            elif m[1].lower() in ("true", "mostly true"):
                notes.append(f"“{claim}” ({m[3]}): {m[2]}")
            else:
                problems.append({"claim": claim, "verdict": m[1].lower(), "says": m[2], "source": m[3]})
    return {"notes": notes, "problems": problems}
