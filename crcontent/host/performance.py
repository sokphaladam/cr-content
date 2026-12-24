"""What the host reacts to: moments in the script and the voice, in seconds from the video's start.

An event is {"type", "start", "end", "at", "source", "reason"}, plus "value" (a face) when it changes the face. `at` is
the moment a gesture lands on; `source` is "script" or "voice"; `reason` says what made it, for the render's log."""
import re

from .analysis import FPS

SENTENCE_END = re.compile(r"[.!?។៕…][\"'”’)]*$")
QUESTION = re.compile(r"\?[\"'”’)]*$|^(តើ|ហេតុអ្វី)")  # Khmer often asks without a question mark
GRAVE = re.compile(r"\b(extinct(ion)?|endangered|threatened|die[sd]?|dying|dead(ly)?|death|kill(s|ed|ing)?|danger(s|ous)?|"
                   r"poach(ed|ing|ers)?|venom(ous)?|poison(ous)?|war|victims?)\b|ផុតពូជ|ស្លាប់|គ្រោះថ្នាក់|រងគ្រោះ|សង្គ្រាម|សម្លាប់", re.I)
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
SURPRISE = 2.5  # seconds a surprised face lasts at most
ANSWER = 12     # seconds after a question in which a surprise is its answer
APART = 1.0     # seconds between two emphasised words


def value_at(cues: list[dict], t: float, default: str) -> str:
    return next((c["value"] for c in cues if c["start"] <= t < c["end"]), default)


def _big_number(text: str) -> bool:
    """A number worth a surprised face: 100 or more, but not a year."""
    for n in NUMBER.findall(text):
        value = float(n.replace(",", ""))
        if value >= 100 and not ("," not in n and "." not in n and 1000 <= value <= 2100):
            return True
    return False


def events(scenes: list[tuple]) -> list[dict]:
    """What the script gives the host to react to. scenes: (start in the video, its words, the words its script marks as
    hits, its caption keywords if any). Questions are curious, big numbers and hit words surprised, danger and death
    serious, and the hook opens curious; the first that fits a moment wins, so they come in that order. The first surprise
    after a question is its answer: a reveal. Then the emphasised words, which change no face."""
    from ..pacing import _edge, impacts

    asked, wow, grave, hook, stressed = [], [], [], [], []
    question = None  # when the last one without an answer yet ended
    for n, (at, words, marked, *keywords) in enumerate(scenes):
        strong = {_edge(w).lower() for w in [*marked, *(keywords[0] if keywords else [])]} - {""}
        sentence: list = []
        for k, word in enumerate(words):
            sentence.append(word)
            if not SENTENCE_END.search(word.text.strip()) and k < len(words) - 1:
                continue
            text = "".join(w.text + ("" if w.glue else " ") for w in sentence).strip()
            start, end = at + sentence[0].start, at + word.end + 0.2

            def event(kind: str, value: str, reason: str, a: float = start, b: float = end) -> dict:
                return {"type": kind, "start": round(max(a - 0.1, 0), 3), "end": round(b, 3), "at": round(a, 3),
                        "source": "script", "reason": reason, "value": value}

            hits = {*impacts(sentence, marked), *(w.start for w in sentence if _big_number(w.text))}
            if QUESTION.search(text):
                asked.append(event("question", "curious", text[:60]))
                question = end
            elif grim := GRAVE.search(text):
                grave.append(event("serious", "serious", grim.group()))
            elif hits:
                first = at + min(hits)
                said = next((w.text for w in sentence if w.start >= min(hits) - 0.01), "")  # impacts() rounds its times
                kind = "reveal" if question is not None and first - question < ANSWER else "surprise"
                question = None
                wow.append(event(kind, "surprised", said, first, min(max(end, first + 1), first + SURPRISE)))
            elif n == 0 and not hook and sentence[0] is words[0]:
                hook.append(event("hook", "curious", "the opening line"))
            for w in sentence:
                if ((_edge(w.text).lower() in strong or _big_number(w.text))
                        and (not stressed or at + w.start - stressed[-1]["at"] >= APART)):
                    stressed.append({"type": "emphasis", "start": round(at + w.start, 3), "end": round(at + w.end, 3),
                                     "at": round(at + w.start, 3), "source": "script", "reason": w.text})
            sentence = []
    return asked + grave + wow + hook + stressed


def expressions(scenes: list[tuple]) -> list[dict]:
    """Only the faces of events(): [{"start", "end", "value"}] in seconds, the first that fits a moment wins."""
    return [{k: e[k] for k in ("start", "end", "value")} for e in events(scenes) if "value" in e]


def beats(volume) -> list[tuple[int, int, bool]]:
    """Every phrase, long ones split about every 2 s: (first frame, end frame, it starts a phrase)."""
    import numpy as np

    talking = np.convolve(volume > 0.07, np.ones(9), mode="same") > 0
    out, f, total = [], 0, len(volume)
    while f < total:
        if not talking[f]:
            f += 1
            continue
        end = f
        while end < total and talking[end]:
            end += 1
        cuts = np.linspace(f, end, max(1, round((end - f) / (2 * FPS))) + 1).astype(int)
        out += [(int(a), int(b), i == 0) for i, (a, b) in enumerate(zip(cuts, cuts[1:]))]
        f = end
    return out


def heard(volume) -> list[dict]:
    """What the voice alone gives: where phrases start and end, the silences between them, and each beat's loudest
    moment (what a video without word timings, or a sentence without a marked word, gestures on)."""
    out: list[dict] = []

    def add(kind: str, start: int, end: int, at: int, reason: str) -> None:
        out.append({"type": kind, "start": round(start / FPS, 3), "end": round(end / FPS, 3), "at": round(at / FPS, 3),
                    "source": "voice", "reason": reason})

    quiet = 0  # where the silence before this phrase began
    parts = beats(volume)
    for i, (start, end, first) in enumerate(parts):
        if first:
            if start > quiet:
                add("idle", quiet, start, quiet, "silence")
            add("phrase_start", start, min(end, start + 6), start, "speech starts")
        add("emphasis", start, end, start + int(volume[start:end].argmax()), "loudest moment")
        if i + 1 == len(parts) or parts[i + 1][2]:
            add("phrase_end", max(start, end - 6), end, end, "speech stops")
            quiet = end
    if quiet < len(volume):
        add("idle", quiet, len(volume), quiet, "silence")
    return out
