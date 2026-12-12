"""Retention and promise checks for a Script to Video script, before anything is voiced or rendered.

What lost viewers on "How Sea Creatures Cheat Death in Disgusting Ways" (8:07, viewers left at 1:40 on average):
- a 30 s intro before the first animal
- the title promised "disgusting", the opening showed clownfish; the gross part (sea cucumber) came at 5:05
- the on-video title card ("... Impossible Ways") and the YouTube title ("... Disgusting Ways") disagreed
- the strongest idea (the immortal jellyfish) was last and never teased up front
- one chapter (octopus) ran far longer than the rest
Each of those is a check here. check() returns findings; make_storyboard logs them and writes retention-check.txt.

    python make.py --retention-check scripts/my-documentary.md
"""
import re
from dataclasses import dataclass
from statistics import median

INTRO_OK, INTRO_MAX = 15.0, 25.0    # seconds before the first chapter
OPENING = 30.0                      # the window a title's promise has to show up in
COLD_OPEN_WORDS = 3                 # words the first 15 s share with a chapter to count as its cold open
LONG_CHAPTER = 1.6                  # x the median chapter length
LATE = 0.4                          # share of the runtime after which the strongest chapter counts as buried
SMALL_CHANNEL_MAX = 8 * 60

STOP = set("""a an and are as at be by can do does for from has have how i in into is it its it's of on or our so
than that the their them these they this those to was we what when where which who why will with you your
animal animals creature creatures sea ocean oceans ocean's way ways thing things most more ever really video
one two three four five six seven eight nine ten top mechanism mechanisms fact facts secret secrets
reason reasons trick tricks thing""".split())
# a word in a title is kept by anything that delivers it, not only by the word itself
DELIVERS = {
    "disgust": "gross slime slimy mucus ooze guts gut organs intestine vomit puke rot rotten poop spew eviscerat".split(),
    "gross": "disgust slime slimy mucus ooze guts organs intestine vomit puke rot poop".split(),
    "death": "die dies dying dead death kill killed immortal survive survives never".split(),
    "die": "dies dying dead death kill immortal".split(),
    "immortal": "never dies forever young again ageless death".split(),
    "deadly": "venom venomous poison toxic kill killed lethal deadliest".split(),
    "impossible": "unbelievable incredible shouldn't impossible".split(),
    "weird": "strange bizarre weirdest odd".split(),
    "cheat": "survive survives survival escape escapes trick tricks regrow regrows immortal never".split(),
    "survive": "survival survives escape regrow immortal never".split(),
    "survival": "survive survives escape regrow immortal never".split(),
    "unbelievable": "impossible incredible shouldn't".split(),
}
INTENSE = set("""die dies dying dead death kill killed immortal forever guts gut organs intestine intestines slime
mucus ooze poison venom venomous toxic lethal explode burst eaten eats inside brain blood regrow clone choke choking
paralyze paralyzed drug drugs never record impossible""".split())
NEXT = re.compile(r"^\s*(?:up\s+)?next\s*[:\-–—]\s*(.+)$", re.I)
EDGE = re.compile(r"^(intro|introduction|outro|end|ending|recap|credits|cold open)\b", re.I)


@dataclass
class Finding:
    level: str      # bad | warn | ok
    check: str
    message: str
    fix: str = ""


def stem(word: str) -> str:
    w = re.sub(r"[^a-z]", "", word.lower())
    for suffix in ("ingly", "ing", "edly", "ed", "ies", "es", "s", "ly"):
        if len(w) - len(suffix) >= 4 and w.endswith(suffix):
            return w[: -len(suffix)]
    return w


def promise_words(title: str) -> list[str]:
    """The words a title promises ('Disgusting Ways' -> ['disgust']), stemmed, in order, without filler."""
    out = []
    for w in re.findall(r"[A-Za-z']+", title or ""):
        s = stem(w)
        if w.lower() not in STOP and s not in STOP and len(s) >= 3 and s not in out:
            out.append(s)
    return out


def _stems(text: str) -> set[str]:
    return {stem(w) for w in re.findall(r"[A-Za-z']+", text or "")}


def delivers(word: str, text: str) -> bool:
    words = _stems(text)
    return word in words or any(stem(x) in words for x in DELIVERS.get(word, ()))


def _starts(script, tl) -> list[float]:
    if tl is not None and len(tl.slots) == len(script.scenes):
        return [s.start for s in tl.slots]
    return [s.planned for s in script.scenes]


def _total(script, tl, starts) -> float:
    if tl is not None and tl.slots:
        return tl.total
    gaps = [b - a for a, b in zip(starts, starts[1:]) if b > a]
    return starts[-1] + (median(gaps) if gaps else 8.0)


def chapters(script, tl=None) -> list[dict]:
    """[{name, start, end, first, last (scene indexes)}] for the video's content chapters (no intro/outro)."""
    starts = _starts(script, tl)
    total = _total(script, tl, starts)
    heads = [(i, s.name or s.text) for i, s in enumerate(script.scenes) if s.rank]
    if not heads:
        for c in script.chapters:
            if EDGE.match(c.title):
                continue
            i = next((k for k, s in enumerate(script.scenes) if s.planned >= c.planned - 0.5), None)
            if i is not None and all(i != h for h, _ in heads):
                heads.append((i, c.title))
    heads.sort()
    out = []
    for k, (i, name) in enumerate(heads):
        last = heads[k + 1][0] - 1 if k + 1 < len(heads) else len(script.scenes) - 1
        if k + 1 == len(heads):  # the last chapter stops at an outro/recap scene, if the script has one
            for j in range(i + 1, last + 1):
                if EDGE.match(script.scenes[j].text or "") or re.match(r"^(recap|thanks)", script.scenes[j].text, re.I):
                    last = j - 1
                    break
        end = starts[last + 1] if last + 1 < len(starts) else total
        out.append({"name": name.strip().title() if name.isupper() else name.strip(), "start": starts[i], "end": end,
                    "first": i, "last": last})
    return out


def _text(scene) -> str:
    return f"{scene.voiceover} {scene.text} {scene.visual}"


def _clock(s: float) -> str:
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


def upload_title(script) -> str:
    return script.title_options[0] if script.title_options else script.title


def thumbnail_words(script) -> str:
    quoted = [q for q in re.findall(r"[\"“]([^\"”]{2,40})[\"”]", script.thumbnail or "") if len(q.split()) <= 6]
    return quoted[-1] if quoted else ""


def check(script, tl=None) -> list[Finding]:
    out: list[Finding] = []
    starts = _starts(script, tl)
    total = _total(script, tl, starts)
    chs = chapters(script, tl)
    title = upload_title(script)
    promise = promise_words(title)
    opening_text = " ".join(_text(s) for s, t in zip(script.scenes, starts) if t < OPENING)

    # 1. intro length (a cold open that already shows a chapter's moment is the payoff first, not an intro)
    if chs:
        first = chs[0]["start"]
        hook = _stems(" ".join(_text(s) for s, t in zip(script.scenes, starts) if t < INTRO_OK)) - STOP
        cold = next((c for c in chs if len(hook & (_stems(" ".join(
            _text(s) for s in script.scenes[c["first"]:c["last"] + 1])) - STOP)) >= COLD_OPEN_WORDS), None)
        if first > INTRO_OK and cold is not None:
            out.append(Finding("ok", "intro", f"Cold open from {cold['name']}; the first chapter starts at "
                               f"{_clock(first)}."))
        elif first > INTRO_MAX:
            out.append(Finding("bad", "intro", f"The first chapter ({chs[0]['name']}) starts at {_clock(first)}.",
                               f"Get to it by 0:{int(INTRO_OK):02d}: open on its strongest shot and cut the setup."))
        elif first > INTRO_OK:
            out.append(Finding("warn", "intro", f"The first chapter starts at {_clock(first)}.",
                               f"Aim for 0:{int(INTRO_OK):02d} or sooner."))
        else:
            out.append(Finding("ok", "intro", f"The first chapter starts at {_clock(first)}."))

    # 2. does the opening deliver the title's promise?
    for word in promise:
        hit = next((t for s, t in zip(script.scenes, starts) if delivers(word, _text(s))), None)
        if hit is None:
            out.append(Finding("bad", "promise", f"The title promises \"{word}\" but no scene delivers it.",
                               "Change the title to what the video shows, or add that moment and open with it."))
        elif hit >= OPENING:
            out.append(Finding("warn", "promise", f"The title's \"{word}\" first shows up at {_clock(hit)}.",
                               f"Show or say it in the first {int(OPENING)} s, or viewers who clicked for it leave."))

    # 3. on-video title, upload title and thumbnail agree
    if script.title_options and script.title and script.title_options[0] != script.title:
        card, upload = promise_words(script.title), promise_words(title)
        only_card = [w for w in card if w not in upload]
        only_upload = [w for w in upload if w not in card]
        if only_card and only_upload:  # each promises something the other doesn't ("impossible" vs "disgusting")
            out.append(Finding("warn", "title", f"The title card says \"{script.title}\" but the upload title is "
                               f"\"{title}\" ({', '.join(only_card)} vs {', '.join(only_upload)}).",
                               "Use one promise in both."))
    thumb = thumbnail_words(script)
    if thumb:
        tw = set(promise_words(thumb))
        if tw and tw <= set(promise_words(title)):
            out.append(Finding("warn", "thumbnail", f"The thumbnail text \"{thumb}\" repeats the title.",
                               "Make it add something: a number, a twist or a question."))
        if len(thumb.split()) > 3:
            out.append(Finding("warn", "thumbnail", f"The thumbnail text has {len(thumb.split())} words.",
                               "Three or fewer, so it reads at phone size."))

    # 4. where the strongest chapter sits, and whether the opening teases it
    if len(chs) >= 3:
        def strength(c):
            text = " ".join(_text(s) for s in script.scenes[c["first"]:c["last"] + 1])
            words = _stems(text)
            return 2 * sum(delivers(w, text) for w in promise) + len(words & {stem(w) for w in INTENSE})
        scores = [strength(c) for c in chs]
        best = max(range(len(chs)), key=lambda k: (scores[k], -k))
        c = chs[best]
        teased = bool(_stems(c["name"]) & _stems(opening_text) - STOP)
        if best != 0 and not teased:
            where = "last" if best == len(chs) - 1 else f"at {_clock(c['start'])}"
            level = "bad" if c["start"] > total * LATE and best != len(chs) - 1 else "warn"
            out.append(Finding(level, "payoff", f"The strongest chapter, {c['name']}, comes {where} and the opening "
                               "never mentions it.",
                               f"Name {c['name']} in the first 15 s as what's coming, or open with it."))
        else:
            out.append(Finding("ok", "payoff", f"The strongest chapter, {c['name']}, is "
                               + ("first." if best == 0 else "teased in the opening.")))

    # 5. chapter balance
    if len(chs) >= 3:
        lengths = [c["end"] - c["start"] for c in chs]
        mid = median(lengths)
        for c, n in zip(chs, lengths):
            if mid and n > LONG_CHAPTER * mid:
                out.append(Finding("warn", "pacing", f"{c['name']} runs {_clock(n)}, {n / mid:.1f}x the usual "
                                   f"chapter ({_clock(mid)}).", f"Trim it toward {_clock(mid * 1.2)}."))

    # 6. "Next: ..." teasers point at the chapter that really comes next
    names = [(_stems(c["name"]) - STOP, k) for k, c in enumerate(chs)]
    for k, c in enumerate(chs):
        for s in script.scenes[c["first"]:c["last"] + 1]:
            m = NEXT.match(s.text or "")
            if not m:
                continue
            said = _stems(m.group(1)) - STOP
            points = [j for words, j in names if words and words <= said]
            if points and k + 1 not in points:
                target = chs[points[0]]["name"]
                after = chs[k + 1]["name"] if k + 1 < len(chs) else "the ending"
                out.append(Finding("bad", "teaser", f"Scene {s.n} says \"{s.text}\" but {after} comes next, not "
                                   f"{target}.", "Rewrite the teaser after reordering chapters."))

    # 7. length for a small channel
    if total > SMALL_CHANNEL_MAX:
        out.append(Finding("warn", "length", f"The video is about {_clock(total)}.",
                           f"Under {_clock(SMALL_CHANNEL_MAX)} is easier to hold while the channel is small: "
                           "drop the weakest chapter."))
    return out


def report(findings: list[Finding]) -> str:
    mark = {"bad": "✗", "warn": "!", "ok": "✓"}
    lines = []
    for f in findings:
        lines.append(f"{mark[f.level]} [{f.check}] {f.message}")
        if f.fix:
            lines.append(f"    → {f.fix}")
    bad = sum(f.level == "bad" for f in findings)
    warn = sum(f.level == "warn" for f in findings)
    lines.append(f"\n{bad} to fix, {warn} to consider.")
    return "\n".join(lines)
