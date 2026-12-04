"""Pacing for shorts: where the picture hits (impacts on the punchy words, one in the hook) and where it cuts to a new
framing, so something changes on screen every 1-2 seconds instead of one picture sitting there for 8."""
import re
import unicodedata

# words that land with a hit: a zoom punch, a shake and a flash (plus a sound on the bigger ones)
IMPACT_WORDS = re.compile(
    r"^(fast(er|est)?|quick(er|est|ly)?|instant(ly)?|boil(s|ed|ing)?|flash(es)?|smash(es|ed|ing)?|crack(s|ed|ing)?|"
    r"punch(es|ed|ing)?|hit(s|ting)?|strik(e|es|ing)|struck|explod(e|es|ed|ing)|explosion|boom|bang|slam(s|med)?|"
    r"crash(es|ed)?|break(s|ing)?|broke|shatter(s|ed|ing)?|snap(s|ped)?|burst(s)?|blast(s|ed)?|kill(s|ed)?|deadly|"
    r"kick(s|ed)?|bite(s)?|zap(s|ped)?|pow|bam|whack(s|ed)?|destroy(s|ed)?|rip(s|ped)?|tear(s)?|launch(es|ed)?|"
    r"supersonic|lightning|bullet|shock(s|ed|wave)?)$", re.I)
HOOK_BY = 2.0  # the hook's hit lands within the first 2 seconds
HOOK_FALLBACK = 0.6  # ...here, when no punchy word is spoken in time
IMPACT_GAP = 1.2  # seconds between two hits in one scene
MAX_IMPACTS = 2  # per scene (more is noise)

# how a hit looks (Scene.hit_style): zoom punch, shake (x the base amount), white flash, colour split (px at 1080
# wide) and shockwave ring strength. fx.render_shot draws them all on photos; render._pace_filter draws the zoom,
# shake and flash on video clips. lib/pacing.ts mirrors this table for the live preview.
HIT_STYLES: dict[str, dict] = {
    "punch": {"label": "Punch", "zoom": 0.07, "shake": 1.0, "flash": 0.92, "split": 14, "ring": 0.7},
    "soft": {"label": "Soft push", "zoom": 0.04, "shake": 0.0, "flash": 0.0, "split": 0, "ring": 0.0},
    "flash": {"label": "White flash", "zoom": 0.025, "shake": 0.0, "flash": 0.92, "split": 0, "ring": 0.0},
    "shake": {"label": "Shake", "zoom": 0.02, "shake": 1.8, "flash": 0.0, "split": 0, "ring": 0.0},
    "glitch": {"label": "Glitch", "zoom": 0.05, "shake": 1.3, "flash": 0.0, "split": 40, "ring": 0.0},
    "shockwave": {"label": "Shockwave", "zoom": 0.05, "shake": 0.0, "flash": 0.25, "split": 0, "ring": 1.0},
    "none": {"label": "No hit", "zoom": 0.0, "shake": 0.0, "flash": 0.0, "split": 0, "ring": 0.0},
}


def hit_style(name: str) -> dict:
    """A scene's hit look; "" or an unknown name = the punch every video had before styles."""
    return HIT_STYLES.get(name) or HIT_STYLES["punch"]
CUT_EVERY = 1.8  # a new framing at least this often on a held picture
CUT_CLEAR = 0.45  # no cut this close to a hit (the hit is the change)
SOUND_GAP = 3.0  # hits with a sound effect are at least this far apart (the rest are visual only)
MAX_SOUNDS = 4


# Rhythm between scenes: the silence after each line (config.SCENE_PAD_SEC was one fixed 0.25 s). Fast out of the
# hook and through the build, a beat longer where a point has to land: a question hanging, a number, a reveal.
# lib/pacing.ts scenePad mirrors this for the live preview.
PAD_HOOK = 0.12   # out of the opening line: keep the momentum
PAD_FLOW = 0.2    # an ordinary line
PAD_LAND = 0.5    # after a question, a number or a reveal: let it land
PAD_END = 0.25    # the last line (a loop or the end card follows)
QUESTION = re.compile(r"[?？]['\"”’)]*\s*$")
NUMBER = re.compile(r"[0-9០-៩]")
REVEAL = re.compile(r"\b(actually|turns out|in fact|the (real )?reason|that'?s why|the truth|secret|here'?s the "
                    r"(thing|twist|catch)|no one knows|nobody knows|which means|it'?s not)\b", re.I)


def scene_pad(narration: str, index: int, count: int) -> float:
    """Seconds of silence after scene `index` (of `count`) before the next one starts."""
    text = narration.strip()
    if not text:
        return 0.0  # a silent beat has its own length
    if index >= count - 1:
        return PAD_END
    if index == 0:
        return PAD_HOOK
    if QUESTION.search(text) or NUMBER.search(text) or REVEAL.search(text):
        return PAD_LAND
    return PAD_FLOW


def _edge(text: str) -> str:
    """voiceover.keyword() without the lowercasing: punctuation and symbols off the ends, Khmer vowel signs kept."""
    edge = lambda c: unicodedata.category(c)[0] in "PSZ"
    start, end = 0, len(text)
    while start < end and edge(text[start]):
        start += 1
    while end > start and edge(text[end - 1]):
        end -= 1
    return text[start:end]


def _clean(word: str) -> str:
    return re.sub(r"[^\w']", "", word).lower()


MAX_KEYWORDS = 2  # per scene: an accent, not a second highlight colour on every line
_FILLER = {"the", "a", "an", "and", "or", "but", "of", "to", "in", "on", "at", "for", "with", "is", "are", "was",
           "were", "it", "its", "this", "that", "these", "those", "they", "their", "you", "your", "we", "our", "i",
           "he", "she", "his", "her", "them", "can", "has", "have", "had", "be", "been", "from", "by", "as", "so",
           "just", "very", "than", "then", "when", "what", "why", "how", "if", "not", "no", "do", "does", "did"}


def auto_keywords(narration: str, subject: str = "", marked: list[str] = ()) -> list[str]:
    """Words of the narration worth the captions' keyword colour, best first, at most MAX_KEYWORDS: numbers (with a
    unit after them), the script's hit words, punchy words, names (a capital mid-sentence), then the scene's subject
    (words of its English `subject`, the visual query, that are spoken). Lowercase, as Scene.keywords stores them."""
    raw = narration.split()  # space-separated like the captions' words (Khmer phrases too)
    words = [_edge(w) for w in raw]
    subj = {_edge(w).lower() for w in subject.split()} - _FILLER
    hits = {_edge(w).lower() for w in marked}
    picks: list[tuple[int, int, str]] = []  # (rank, position, word)
    for k, w in enumerate(words):
        low = w.lower()
        if not w or low in _FILLER or len(w) < 2 and not w.isdigit():
            continue
        sentence_start = k == 0 or raw[k - 1].rstrip("\"'”’)").endswith((".", "!", "?", "…", ":"))
        if any(c.isdigit() for c in w):
            picks.append((0, k, low))
            nxt = words[k + 1] if k + 1 < len(words) else ""
            if any(c.isalpha() for c in nxt) and not any(c.isdigit() for c in nxt) and nxt.lower() not in _FILLER:
                picks.append((0, k + 1, nxt.lower()))  # "400 YEARS"
        elif low in hits:
            picks.append((1, k, low))
        elif IMPACT_WORDS.match(low):
            picks.append((2, k, low))
        elif w[0].isupper() and not sentence_start:
            picks.append((3, k, low))
        elif low in subj:
            picks.append((4, k, low))
    out = []
    for _, _, w in sorted(picks):
        if w not in out:
            out.append(w)
    return out[:MAX_KEYWORDS]


def impacts(words: list, marked: list[str] | None = None, length: float = 0.0, hook: bool = False,
            auto: bool = True) -> list[float]:
    """Seconds (from the scene's start) to hit: the punchy words (IMPACT_WORDS, plus `marked`, the words the script
    marked), at most MAX_IMPACTS, IMPACT_GAP apart. The hook scene always gets one within HOOK_BY seconds.
    auto=False (a calm scene): only the marked words, no punchy-word or hook hits."""
    marked_set = {_clean(w) for w in marked or [] if w.strip()}
    hits: list[float] = []
    for w in words:
        word = _clean(w.text)
        if word and (word in marked_set or (auto and IMPACT_WORDS.match(word))):
            t = round(max(w.start, 0.0), 2)
            if not hits or t - hits[-1] >= IMPACT_GAP:
                hits.append(t)
    hits = hits[:MAX_IMPACTS]
    if hook and auto and not any(t <= HOOK_BY for t in hits):
        early = HOOK_FALLBACK if length <= 0 else min(HOOK_FALLBACK, length / 3)
        hits = [early] + [t for t in hits if t - early >= IMPACT_GAP][:MAX_IMPACTS - 1]
    return [t for t in hits if length <= 0 or t < length - 0.15]


def cuts(length: float, hits: list[float], every: float = CUT_EVERY) -> list[float]:
    """Seconds (from the scene's start) to cut to a new framing of the same shot, so no framing is held longer
    than about `every` seconds. Hits count as changes, so the cuts fill the gaps between them."""
    changes = sorted({0.0, *hits, length})
    out: list[float] = []
    for a, b in zip(changes, changes[1:]):
        n = int((b - a) // every)  # cuts needed to keep each piece under `every`
        for k in range(1, n + 1):
            t = round(a + (b - a) * k / (n + 1), 2)
            if all(abs(t - h) >= CUT_CLEAR for h in hits) and CUT_CLEAR <= t <= length - CUT_CLEAR:
                out.append(t)
    return out


BEAT_SNAP = 0.22  # a re-framing cut moves onto a music beat this close to it
MIN_SHOT = 0.6    # ...but never so close to another cut that a framing flashes by


def snap_to_beats(cuts: list[float], hits: list[float], beats: list[float], length: float,
                  window: float = BEAT_SNAP) -> list[float]:
    """The re-framing `cuts` (seconds into a scene) moved onto the music's `beats` (same clock) when one is within
    `window`, so the edit lands with the track. A cut stays put when the nearest beat would bring it too close to a hit
    (CUT_CLEAR: the hit is the change), the scene's ends, or the cut before it (MIN_SHOT). Hits stay on their words."""
    out: list[float] = []
    for c in cuts:
        near = min(beats, key=lambda b: abs(b - c), default=None)
        t = c
        if near is not None and abs(near - c) <= window:
            ok = (CUT_CLEAR <= near <= length - CUT_CLEAR and all(abs(near - h) >= CUT_CLEAR for h in hits)
                  and (not out or near - out[-1] >= MIN_SHOT))
            t = round(near, 2) if ok else c
        if not out or t - out[-1] >= MIN_SHOT:
            out.append(t)
    return out


def sound_times(hits: list[float]) -> list[float]:
    """Of all the video's hits (seconds from its start), the ones that also get a sound effect: the hook's, then
    others SOUND_GAP apart, MAX_SOUNDS in all (a boom on every word would be noise)."""
    out: list[float] = []
    for t in sorted(hits):
        if not out or t - out[-1] >= SOUND_GAP:
            out.append(t)
    return out[:MAX_SOUNDS]
