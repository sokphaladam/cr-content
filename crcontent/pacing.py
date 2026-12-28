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


# Khmer words too common to colour (pronouns, "is", "and", "of", negation, direction and time particles)
_KM_FILLER = {"វា", "នេះ", "នោះ", "គឺ", "ជា", "គឺជា", "និង", "ដែល", "មាន", "ទេ", "មិន", "ដោយ", "ឲ្យ", "អោយ", "ក្នុង",
              "របស់", "នៅ", "ពី", "ទៅ", "មក", "ហើយ", "តែ", "ក៏", "បាន", "ជាមួយ", "ទាំង", "ទាំងនោះ", "ទាំងនេះ", "ណាស់",
              "ផង", "ដែរ", "យ៉ាង", "ពេល", "គេ", "យើង", "ខ្ញុំ", "អ្នក", "ពួក", "ពួកវា", "ឬ", "ប៉ុន្តែ", "ព្រោះ", "បើ",
              "នឹង", "កំពុង", "ត្រូវ", "ចំពោះ", "ដល់", "ទៀត", "ច្រើន", "មួយ", "ស៊ី", "សម្រាប់", "ដើម្បី",
              "ពីព្រោះ", "រួច", "ទើប", "ឡើង", "ចេញ", "ចូល", "ជិត", "ក្រោម", "លើ", "គ្រប់", "ខ្លួន", "សត្វ", "ការ", "ដែលមាន"}


def _is_khmer(text: str) -> bool:
    return any("\u1780" <= c <= "\u17ff" for c in text)


def auto_keywords(narration: str, subject: str = "", marked: list[str] = ()) -> list[str]:
    """Words of the narration worth the captions' keyword colour, best first, at most MAX_KEYWORDS: numbers (with a
    unit after them), the script's hit words, punchy words, names (a capital mid-sentence), then the scene's subject
    (words of its English `subject`, the visual query, that are spoken). Lowercase, as Scene.keywords stores them."""
    raw = narration.split()  # space-separated like the captions' words
    khmer = _is_khmer(narration)
    if khmer:  # Khmer captions show words (tts.split_khmer), not the space-separated phrases
        from .tts import khmer_words

        raw = [t for phrase in raw for t in khmer_words(phrase)]
    words = [_edge(w) for w in raw]
    subj = {_edge(w).lower() for w in subject.split()} - _FILLER
    hits = {_edge(w).lower() for w in marked}
    picks: list[tuple[int, int, str]] = []  # (rank, position, word)
    for k, w in enumerate(words):
        low = w.lower()
        if not w or low in _FILLER or w in _KM_FILLER or len(w) < 2 and not w.isdigit():
            continue
        sentence_start = k == 0 or raw[k - 1].rstrip("\"'”’)").endswith((".", "!", "?", "…", ":"))
        if any(c.isdigit() for c in w):
            picks.append((0, k, low))
            nxt = words[k + 1] if k + 1 < len(words) else ""
            if (any(c.isalpha() for c in nxt) and not any(c.isdigit() for c in nxt) and nxt.lower() not in _FILLER
                    and nxt not in _KM_FILLER):
                picks.append((0, k + 1, nxt.lower()))  # "400 YEARS"
        elif low in hits:
            picks.append((1, k, low))
        elif IMPACT_WORDS.match(low):
            picks.append((2, k, low))
        elif w[0].isupper() and not sentence_start:
            picks.append((3, k, low))
        elif low in subj:
            picks.append((4, k, low))
    if khmer and not picks:
        # Khmer has no capitals and the subject is in English: the word the scene keeps coming back to (ជើង, legs),
        # else its longest content word (នេះគឺជាកន្ដ្រាំង -> កន្ដ្រាំង); one only, so it stays an accent
        content = [(k, w) for k, w in enumerate(words) if len(w) >= 4 and w not in _KM_FILLER
                   and not any(c.isdigit() for c in w)]
        if content:
            seen = [w for _, w in content]
            k, w = max(content, key=lambda kw: (seen.count(kw[1]), len(kw[1]), -kw[0]))
            picks.append((5, k, w.lower()))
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


CLEAN_CUT_EVERY = 1.5  # a clean edit re-frames this many times less often


def scene_edit(words: list, scene, length: float, motion: str, first: bool, still: bool, cutaways: bool
               ) -> tuple[list[float], list[float], list[float], str]:
    """(hits, re-framing cuts, hits that get a sound, hit look) of a scene, for the render and its previews.
    `motion` (VideoScript.motion): "" = punchy; "clean" = punchy words get a soft push only (no flash, shake or
    forced hook hit), and only the words the script marks are heard; "measured" = every scene calm."""
    clean = motion == "clean"
    calm = scene.calm in ("auto", "on") or (motion == "measured" and scene.calm != "off")
    hits = impacts(words, scene.impacts, length, hook=first and not clean, auto=not calm)
    heard = impacts(words, scene.impacts, length, auto=False) if clean else hits
    if scene.hit_style == "none":  # "no hit": no hit sound either
        heard = []
    slower = 1.8 if calm else CLEAN_CUT_EVERY if clean else 1
    reframes = [] if cutaways else cuts(length, hits, (CUT_EVERY if still else 2.6) * slower)
    return hits, reframes, heard, scene.hit_style or ("soft" if clean else "")


def sound_times(hits: list[float]) -> list[float]:
    """Of all the video's hits (seconds from its start), the ones that also get a sound effect: the hook's, then
    others SOUND_GAP apart, MAX_SOUNDS in all (a boom on every word would be noise)."""
    out: list[float] = []
    for t in sorted(hits):
        if not out or t - out[-1] >= SOUND_GAP:
            out.append(t)
    return out[:MAX_SOUNDS]
