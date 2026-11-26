"""Research written under a pasted script (the "Daily Shorts Scripts" routine's Hidden History scripts), read into a
research brief so the project starts researched instead of needing "Research" clicked. The block follows the script
after a line that is just "Research:":

    Research:
    Summary: In 1919 a molasses tank burst in Boston's North End.
    Period: 1919
    Places: Boston; North End
    People: Arthur Jell
    Source S1 [archive]: The Great Molasses Flood | Massachusetts Historical Society | https://www.masshist.org/...
    Quote S1: On January 15, 1919, a giant tank of molasses burst ...
    Claim [central]: The tank held about 2.3 million gallons of molasses. (S1, S2)
    Claim [supporting]: Some blamed the cold. (S2; disputed by S3)
    Timeline: 15 January 1919 | The tank bursts
    Open question: Why exactly did the steel fail?

Status is never taken from the text: claims.settle derives it from the quoted evidence, as for any brief, and the
brief waits for the creator's approval ("needs review"), with a note that the quotes came from the script."""
import re

from . import claims as cl
from . import research as hr
from . import sources as src
from .models import Evidence, HistoricalClaim, ResearchBrief, ResearchSource, TimelineEvent

START = re.compile(r"^\s*\**\s*research\s*\**\s*[:：]?\s*\**\s*$", re.I | re.M)
LINE = re.compile(r"^\s*(?:[-*•]\s*)?\**\s*(summary|period|places|people|source|quote|claim|timeline|open question)"
                  r"\s*(s\d+)?\s*(?:\[([^\]]*)\])?\s*\**\s*[:：]\s*(.+?)\s*$", re.I)
# a source's kind as the script states it ("Source S1 [archive]: ..."); without one it's guessed from the address
ROLES = {"primary": "primary", "scholarly": "scholarly_secondary", "archive": "museum_or_archive",
         "museum": "museum_or_archive", "reference": "reference"}
CITES = re.compile(r"\(\s*((?:s\d+[\s,]*)+)(?:;\s*disputed by\s+((?:s\d+[\s,]*)+))?\s*\)\s*\.?\s*$", re.I)
NOTE = ("Read from the script's research section: its sources and quotes were written with the script. Open a source "
        "and check its quote before approving.")


def split(text: str) -> tuple[str, str]:
    """(the script, its research section): everything from a line that is just "Research:" on is research ("" if
    there is none), so the importer never reads it as a scene."""
    m = START.search(text)
    return (text, "") if not m else (text[:m.start()].rstrip(), text[m.end():].strip())


def _ids(found: str | None) -> list[str]:
    return [i.upper() for i in re.findall(r"s\d+", found or "", re.I)]


def parse(block: str, topic: str = "") -> ResearchBrief | None:
    """A brief from a research section; None when it has no claim and no source."""
    brief = hr.new("draft", "", topic)
    named: dict[str, ResearchSource] = {}
    quotes: dict[str, list[str]] = {}
    pending: list[tuple[HistoricalClaim, list[str], list[str]]] = []
    for line in block.splitlines():
        m = LINE.match(line)
        if not m:
            continue
        label, ref, tag, value = m[1].lower(), (m[2] or "").upper(), (m[3] or "").strip().lower(), m[4].strip()
        if label == "summary":
            brief.summary = value
        elif label == "period":
            brief.period = value
        elif label in ("places", "people"):
            setattr(brief, label, [v.strip() for v in re.split(r"[;,]", value) if v.strip()])
        elif label == "source" and ref:
            parts = [p.strip() for p in value.split("|")]
            url = next((p for p in parts if re.match(r"^https?://", p)), "")
            rest = [p for p in parts if p != url]
            named[ref] = ResearchSource(id=src.source_id(url, rest[0] if rest else ref), title=rest[0] if rest else "",
                                        publisher=rest[1] if len(rest) > 1 else "", url=url, source_type="web",
                                        provider="script", accessed_at=hr._now(), source_role=ROLES.get(tag) or (src.role_of(url) if url else "reference"))
        elif label == "quote" and ref:
            quotes.setdefault(ref, []).append(value.strip().strip('"“”'))
        elif label == "claim":
            c = CITES.search(value)
            text = (value[:c.start()] if c else value).strip()
            importance = tag if tag in ("central", "supporting", "optional") else "supporting"
            claim = HistoricalClaim(id=f"c{len(pending) + 1}", claim_text=text, importance=importance)
            pending.append((claim, _ids(c[1]) if c else [], _ids(c[2]) if c else []))
        elif label == "timeline":
            date, _, event = value.partition("|")
            brief.timeline_events.append(TimelineEvent(date=date.strip(), event=event.strip()))
        elif label == "open question":
            brief.open_questions.append(value)
    for ref, s in named.items():
        s.excerpts = quotes.get(ref, [])
    brief.sources = src.merge([], list(named.values()))
    ids = {ref: s.id for ref, s in named.items()}
    for claim, backs, disputes in pending:
        # evidence: each cited source's quote (a source without a quote can't back anything: settle drops it)
        for refs, stance in ((backs, "supports"), (disputes, "disputes")):
            for ref in refs:
                if ref in ids and quotes.get(ref):
                    claim.evidence.append(Evidence(source_id=ids[ref], excerpt=quotes[ref][0], stance=stance))
        brief.claims.append(claim)
    if not brief.claims and not brief.sources:
        return None
    brief.provider_notes = [NOTE]
    brief.research_status = "needs_review"
    return cl.settle(brief)
