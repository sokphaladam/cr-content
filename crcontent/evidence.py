"""Evidence-aware storytelling, from the project's text alone (no model, no AI credit): which narration sentences make
a factual claim and whether a fact-check note covers it, a line that names one animal over footage of another, and
pictures that aren't the real thing (AI art, stand-in footage) carrying a claim without an on-screen label.
Used by the Preview Inspector (quality_preview.evidence_checks). Whether footage shows the stated *action* needs
eyes: the Gemini footage check (a button) and the Director Plan's shot checks do that."""
from __future__ import annotations

import re

NUMBER_WORDS = r"two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|hundred|thousand|million|billion|half|thirds|quarters|dozens?"
_RESEARCH = re.compile(r"\b(scientists?|researchers?|biologists?|stud(?:y|ies)|research|experiments?|lab(?:oratory)?|"
                       r"published|proven|according to|records? show|discovered|found that|measured)\b", re.I)
_QUANTITY = re.compile(rf"\d|\b({NUMBER_WORDS})\b|\b(percent|per cent|times (?:more|less|faster|stronger|bigger))\b", re.I)
_LABEL = re.compile(r"illustrat|reconstruct|artist'?s|impression|\bai\b|simulat|not the actual|dramati[sz]|context footage|^context$", re.I)
_STOP = set("the a an and or but of in on at to for with from by is are was were be been it its this that these those "
            "as can may might will would has have had not no so than then there their they them which who what when "
            "where how into out up down over more most some any all each".split())


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?។])\s+", text.strip()) if s.strip()]


def claims(narration: str) -> list[str]:
    """The sentences that state a checkable fact: a research finding, or a quantity (a number, a share, "x times").
    Questions and calls to action aren't claims. Plain "one" isn't a quantity ("one creature that...")."""
    return [s for s in sentences(narration) if not s.endswith("?") and (_RESEARCH.search(s) or _QUANTITY.search(s))]


def _words(text: str) -> set[str]:
    """Content words as short stems ("octopuses" and "octopus" -> "octopu"), numbers left out (see _numbers)."""
    return {w.rstrip("s")[:6] for w in re.findall(r"[a-z]+", text.lower())
            if w not in _STOP and len(w) > 2 and not re.fullmatch(NUMBER_WORDS, w)}


def _numbers(text: str) -> set[str]:
    """The quantities in a text: digits ("2015", "1.5") and number words ("three", "thirds")."""
    return set(re.findall(r"\d+(?:[.,]\d+)*", text)) | set(re.findall(rf"(?:{NUMBER_WORDS})", text.lower()))


def covered(claim: str, notes: list[str]) -> bool:
    """A fact-check note backs the claim: it has every number the claim has (digits and number words), and shares at
    least 2 other words with it (all of them when the claim is shorter: "Denmark, 1950.")."""
    nums, words = _numbers(claim), _words(claim)
    need = min(2, len(words))
    for note in notes:
        if nums <= _numbers(note) and len(words & _words(note)) >= need:
            return True
    return False


def named(narration: str, heads: set[str]) -> set[str]:
    """Which of the story's subjects (their last words: "jellyfish", "octopus") the line names, plurals included."""
    low = narration.lower()
    return {h for h in heads if h and re.search(rf"\b{re.escape(h)}(?:e?s|i)?\b", low)}


def labelled(texts: list[str]) -> bool:
    """Something on screen says the picture isn't the real thing (a SourceLabel graphic, or a scene text)."""
    return any(_LABEL.search(t or "") for t in texts)
