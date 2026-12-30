"""A Short's text layer (ASS, 1080x1920), all of it inside the safe zone: nothing in the bottom 20% (the title,
caption and music line the apps draw) or the right 15% (like / comment / share), nor the top 8% (the app's header);
highlights.settings.SAFE holds those edges.

- the hook: beat 1's On-screen Text on a white card (captions._hook_events) from the very first frame
- labels: every other beat's On-screen Text, at the top, white on a dark card
- captions: the voiceover word by word from its real word timings, big and bold, white with a thick black outline,
  the word being spoken in amber, numbers in sky blue (the Classic look); a few words at a time, broken at sentence ends, shrunk to fit the safe width
English and Khmer both work: each language has its own fonts (longform.video._fonts) and libass shapes Khmer with
HarfBuzz (finalize uses shaping=complex). Emoji in the sheet's text are drawn by finalize (emoji.py).
"""
from ..captions import _balance, _case, _esc, _hook_events, _rounded, _text_width, _ts, _words, khmer_groups, BREAK
from ..config import HEIGHT, LANGS, WIDTH
from ..highlights.settings import SAFE  # not from covers: that needs NumPy, which the installed app may lack
from ..longform.parse import Script
from ..longform.timing import Timeline
from ..longform.video import _fonts
from ..tts import Word

TOP, BOTTOM = round(HEIGHT * SAFE["top"]), round(HEIGHT * SAFE["bottom"])
# centred on the screen (centring between the safe edges sits ~50 px left and looks off), so the text may reach as
# far left of the centre as the right 15% lets it go right: 756 px wide, the same margin on both sides
CX = WIDTH // 2
TEXT_W = 2 * (round(WIDTH * SAFE["right"]) - CX)
LEFT, RIGHT = CX - TEXT_W // 2, CX + TEXT_W // 2
HOOK_PX, LABEL_PX, CAPTION_PX = 92, 76, 100
CAPTION_Y = round(HEIGHT * 0.64)     # the caption's middle: under the animal, well above the bottom 20%
LABEL_TOP = TOP + 40
YELLOW, WHITE, BLACK = "&H0000D4FF&", "&H00FFFFFF&", "&H00000000&"
# the Classic look's palette (ASS colours are &H00BBGGRR&): text #F8FAFC, spoken word #FACC15, keyword #38BDF8
SLATE, AMBER, SKY = "&H00FCFAF8&", "&H0015CCFA&", "&H00F8BD38&"
SENTENCE_END = (".", "!", "?", "…", "—", ":", ";")
# caption looks (edit.py picks one per Short): the spoken word's colour, the others' colour, the keywords' colour
# (key_words; none without "key"), size, outline and how hard a group's first word pops in
STYLES = {
    "classic": {"label": "Classic", "hi": AMBER, "base": SLATE, "key": SKY, "px": CAPTION_PX, "bord": 7, "edge": BLACK,
                "pop": (82, 106)},
    "pop": {"label": "Pop", "hi": "&H009B30FF&", "base": WHITE, "px": 112, "bord": 8, "edge": BLACK, "pop": (60, 118)},
    "neon": {"label": "Neon", "hi": "&H00FFE500&", "base": WHITE, "px": 96, "bord": 6, "edge": "&H00601A00&", "pop": (90, 104)},
    "minimal": {"label": "Minimal", "hi": WHITE, "base": "&H00C8C8C8&", "px": 84, "bord": 5, "edge": BLACK, "pop": (96, 100)},
    "bold": {"label": "Bold green", "hi": "&H0040FF5A&", "base": WHITE, "px": 118, "bord": 9, "edge": BLACK, "pop": (70, 112)},
    "fire": {"label": "Fire", "hi": "&H00148CFF&", "base": "&H00D8F4FF&", "px": 106, "bord": 7, "edge": "&H00101040&", "pop": (76, 110)},
    "doc": {"label": "Documentary", "hi": "&H0090E0F0&", "base": WHITE, "px": 78, "bord": 4, "edge": "&H00202020&", "pop": (100, 100)},
}


def groups(words: list[Word], n: int) -> list[list[Word]]:
    """The words in caption groups of up to `n`, a new group after each sentence end (or a comma once the group has
    two words), so a caption never runs across two sentences."""
    out: list[list[Word]] = [[]]
    for w in words:
        out[-1].append(w)
        t = w.text.rstrip("\"'”’)")
        if len(out[-1]) >= n or t.endswith(SENTENCE_END) or (t.endswith(",") and len(out[-1]) >= 2):
            out.append([])
    return [g for g in out if g]


def _fit(text: str, family: str, px: int, lang: str, width: float, lines: int = 2,
         words: list[str] | None = None) -> tuple[list[str], int]:
    """`text` balanced over at most `lines` rows at the biggest size from `px` down that fits `width`; `words`: its
    words already split (captions._words form), else split here."""
    words = words or _words(text, lang)
    for size in [px, *(round(px * f) for f in (0.9, 0.8, 0.7, 0.6))]:
        for n in range(1, min(lines, len(words)) + 1):
            rows = _balance(words, n, lambda t, s=size: _text_width(t, family, s, lang))
            if max(_text_width(r, family, size, lang) for r in rows) <= width:
                return rows, size
    # nothing fits at the smallest step: down to whatever size keeps the widest row inside
    widest = max(_text_width(r, family, size, lang) for r in rows)
    return rows, int(size * width / widest)


def label_events(text: str, start: float, end: float, family: str, lang: str) -> list[str]:
    """A beat's On-screen Text at the top: white words on a dark rounded card, fading in and out."""
    pad_x, pad_y = round(LABEL_PX * 0.45), round(LABEL_PX * 0.28)
    rows, size = _fit(text, family, LABEL_PX, lang, RIGHT - LEFT - 2 * pad_x)
    w = max(_text_width(r, family, size, lang) for r in rows) + 2 * pad_x
    h = len(rows) * size * 1.12 + 2 * pad_y
    cy = round(LABEL_TOP + h / 2)
    fade = r"\fad(120,120)"
    return [f"Dialogue: 2,{_ts(start)},{_ts(end)},Label,,0,0,0,,{{\\an5\\pos({CX},{cy}){fade}\\bord0\\shad0"
            f"\\1c&H141414&\\1a&H28&\\p1}}{_rounded(w, h, size * 0.25)}",
            f"Dialogue: 3,{_ts(start)},{_ts(end)},Label,,0,0,0,,{{\\an5\\pos({CX},{cy}){fade}\\fs{size}\\q2}}"
            + r"\N".join(_esc(r) for r in rows)]


def key_words(words: list[Word]) -> set[int]:
    """id() of the words a look's keyword colour picks out: the numbers the voice says and their unit ("400 YEARS"),
    the same ones the fact pop-ups catch (graphics.facts)."""
    from .graphics import facts

    spans = [(s, e) for s, e, *_ in facts(words)]
    return {id(w) for w in words if any(s <= w.start and w.end <= e for s, e in spans)}


def caption_events(words: list[Word], at: float, family: str, lang: str, n: int, until: float,
                   look: dict = STYLES["classic"], y: int = CAPTION_Y) -> list[str]:
    """The voiceover's words (times relative to `at`, the beat's start) as captions; the last group stays up to
    `until` at most."""
    out = []
    keys = key_words(words) if look.get("key") else set()
    gs = khmer_groups(words) if lang == "km" else groups(words, n)
    for gi, g in enumerate(gs):
        g_end = gs[gi + 1][0].start if gi + 1 < len(gs) else min(g[-1].end + 0.3, until - at)
        texts = [_esc(_case(w.text, "upper", lang)) for w in g]
        rows, size = _fit(" ".join(texts), family, look["px"], lang, RIGHT - LEFT,
                          words=[t + (BREAK if w.glue else "") for t, w in zip(texts, g)])
        # each row is drawn as its words, so the spoken one can be coloured; rows were balanced on the plain text
        # (counted by letters: Khmer rows have no spaces between a phrase's words)
        per_row, k = [], 0
        for r in rows:
            idx, letters = [], len(r.replace(" ", ""))
            while k < len(texts) and letters > 0:
                letters -= len(texts[k].replace(" ", ""))
                idx.append(k)
                k += 1
            per_row.append(idx)
        for wi, w in enumerate(g):
            s = at + w.start
            e = at + (g[wi + 1].start if wi + 1 < len(g) else g_end)
            if e <= s:
                continue
            lo, hi = look["pop"]
            pop = (rf"\fscx{lo}\fscy{lo}\t(0,80,0.7,\fscx{hi}\fscy{hi})\t(80,130,\fscx100\fscy100)"
                   if wi == 0 and lo != hi else "")
            colour = [look["hi"] if j == wi else look["key"] if id(g[j]) in keys else look["base"]
                      for j in range(len(g))]
            body = r"\N".join("".join(("" if j == idx[0] or g[j - 1].glue else " ") + f"{{\\1c{colour[j]}}}{texts[j]}"
                                       for j in idx) for idx in per_row)
            out.append(f"Dialogue: 1,{_ts(s)},{_ts(e)},Caption,,0,0,0,,{{\\an5\\pos({CX},{y})\\fs{size}"
                       f"{pop}}}{body}")
    return out


def build(script: Script, tl: Timeline, voices: dict[int, list[Word]], style: str = "classic",
          graphics: tuple[str, ...] | list[str] = (), size: float = 1.0, y: float | None = None,
          focus: list | None = None, busy=()) -> str:
    """The whole text layer: hook, labels and captions for every beat; `style` is a key of STYLES, `size` scales the
    captions and `y` places their middle (a share of the height; None: CAPTION_Y). `focus`: each beat's subject point
    (for the callout graphic). `busy`: (start, end) spans a Remotion graphic covers: no fact pop-up there."""
    look = dict(STYLES.get(style, STYLES["classic"]))
    look["px"] = round(look["px"] * size)
    cap_y = CAPTION_Y if y is None else round(HEIGHT * y)
    lang = script.lang
    profile = LANGS.get(lang, LANGS["en"])
    (body, _), (title, _) = _fonts(lang)
    heavy = body if lang == "km" else title  # Khmer's title face (Muol) is decorative: captions use the body face
    n = profile.words_per_caption if lang == "km" else 3
    events: list[str] = []
    for i, (scene, slot) in enumerate(zip(script.scenes, tl.slots)):
        if scene.text and i == 0:
            events += _hook_events(_esc(_case(scene.text, "upper", lang)), 0.0, slot.end, LABEL_TOP, heavy,
                                   HOOK_PX, lang, left=LEFT, right=RIGHT)
        elif scene.text:
            events += label_events(scene.text, slot.start + 0.05, slot.end - 0.05, heavy, lang)
        words = voices.get(scene.n) or []
        if words:
            events += caption_events(words, slot.start, heavy, lang, n, slot.end, look, cap_y)
    if graphics:
        from . import graphics as gfx

        events = gfx.events(graphics, tl, voices, script, focus, heavy, lang, busy) + events
    styles = [
        f"Style: Hook,{heavy},{HOOK_PX},&H00141414&,&H00141414&,&H00FFFFFF&,&H00FFFFFF&,-1,0,0,0,100,100,0,0,1,0,0,"
        "8,0,0,0,1",
        f"Style: Label,{heavy},{LABEL_PX},{WHITE},{WHITE},{BLACK},{BLACK},-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1",
        # thick outline + soft shadow: readable on any footage
        f"Style: Caption,{heavy},{look['px']},{WHITE},{WHITE},{look['edge']},&H80000000&,-1,0,0,0,100,100,0,0,1,"
        f"{look['bord']},3,5,0,0,0,1",
    ]
    if graphics:
        from . import graphics as gfx

        styles.append(gfx.STYLE)
    return "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {WIDTH}", f"PlayResY: {HEIGHT}", "WrapStyle: 2",
        "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding", *styles, "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text", *events, ""])
