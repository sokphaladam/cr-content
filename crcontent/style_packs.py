"""Style packs: one look applied to a whole Short, each scene's graphic picked by its story beat.

A pack maps each beat role from the Director Plan to one of its paper graphics: "wildlife_poster" (the Canva animal
template, remotion/src/Paper.tsx) and "history_paper" (the Canva history pages in Hidden History Files' palette,
HistoryPaper.tsx, with a line drawing of the topic from drawings.py and a figure only with its source), filled from the scene's own words: its on-screen line, the viewer's
question, the number the voice says, the answer. Without a plan the beats are guessed from position (free; no AI):
the first scene is the hook, the second the question, the last the payoff, the rest tension.

Rules: at most one graphic per scene (a high-tension cut adds a rip), the same graphic not again within
edit_director.SAME_TEMPLATE_GAP seconds, nothing over the captions except the end card, and a script's own
Graphic: line wins (redrawn in the pack's look). Nothing is applied here: the editor shows the proposals and applies
the ticked ones as clips with origin "pack", replaced when the pack is applied again.
"""
import re
import time
from pathlib import Path

from . import edit_director as ed
from .sound_director import _scene_index

# each pack: its look and the graphic for each kind of beat; "of": a script Graphic: line's classic template -> the
# pack's version (same props). History draws a figure only with its source, so its Fact lines stay classic.
PACKS = {
    "wildlife_poster": {"label": "Wildlife Poster", "accent": "#FACC15", "paper": "#F4F1EA",
                        "question": "PaperQuestion", "banner": "PaperBanner", "clue": "PaperClue", "answer": "PaperAnswer",
                        "end": "WildlifePoster",
                        "of": {"Fact": "PaperFact", "LowerThird": "PaperTag", "SplitCompare": "PaperCompare", "Process": "PaperSteps"}},
    "history_paper": {"label": "History Paper", "accent": "#B99A60", "paper": "#EDE3CC",
                      "question": "HistQuestion", "banner": "HistBanner", "clue": "HistClue", "answer": "HistVerdict",
                      "end": "HistEndCard",
                      "of": {"LowerThird": "HistTag", "SplitCompare": "HistCompare"}},
}
UNSOLVED = re.compile(r"no one knows|nobody knows|unknown|unsolved|never (?:been )?(?:found|solved|explained)|mystery (?:remains|endures)"
                      r"|គ្មាននរណាដឹង|គ្មានអ្នកណាដឹង|មិនទាន់(?:មាន)?(?:ចម្លើយ|ដឹង|ដោះស្រាយ)", re.I)
HIGH = 70                 # tension from which the cut into the next scene tears
RIP_SEC = 0.8
POSTER_SEC = 4.5
CALM = {"explanation", "relief", "complication", "delayed_reveal", "callback"}
QUESTION = re.compile(r"[^.?!។]*\?")  # ។: the Khmer full stop ends a sentence too
KHMER = re.compile(r"[\u1780-\u17FF]")


def _first_sentence(text: str, n: int) -> str:
    s = re.split(r"(?<=[.!?។])\s", text.strip(), maxsplit=1)[0].rstrip(".!។")
    return ed._fit(s, n)


# a script's "Beat:" line (the routines write one per scene): the role, or a plain alias, and the phase it belongs to
PHASE_OF = {**dict.fromkeys(("pattern_interrupt", "curiosity_gap", "context"), "setup"),
            **dict.fromkeys(("stakes", "evidence", "escalation", "complication", "contrast", "relief", "mini_payoff",
                             "delayed_reveal"), "tension"),
            **dict.fromkeys(("final_payoff", "explanation", "callback"), "payoff")}
ALIASES = {"hook": "pattern_interrupt", "question": "curiosity_gap", "payoff": "final_payoff", "reveal": "final_payoff",
           "answer": "final_payoff", "clue": "mini_payoff"}


def parse_beat(line: str) -> dict | None:
    """"question 60 | Why was the clock stopped?" -> {phase, beat_role, tension, viewer_question}; None when the role
    isn't one the app knows. The tension (0-100) and the question are optional."""
    head, _, question = line.partition("|")
    words = re.findall(r"[a-z]+|\d+", head.lower())
    num = next((int(w) for w in words if w.isdigit()), None)
    role = "_".join(w for w in words if not w.isdigit())
    role = ALIASES.get(role, role)
    if role not in PHASE_OF:
        return None
    return {"phase": PHASE_OF[role], "beat_role": role, "tension": min(100, num) if num is not None else None,
            "viewer_question": question.strip()}


def pack_name(text: str) -> str:
    """A "Style:" line's value as a PACKS key ("History Paper", "history_paper"); "" when it names none."""
    key = re.sub(r"[^a-z]+", "_", text.lower()).strip("_")
    return key if key in PACKS else ""


def _source(plan, pscene) -> str:
    """Where a scene's picture is from, when it's the real thing from an archive (edit_director.source_label)."""
    for shot in plan.shots if plan and pscene else []:
        if shot.scene_id == pscene.id and (found := ed.source_label(shot)) and found[0]["kind"] in ed.CREDIT.values():
            return found[0]["source"]
    return ""


def guess_beats(n: int, narrations: list[str]) -> list[dict]:
    """Beats from position alone, for a script without a Director Plan."""
    out = []
    for i in range(n):
        if i == 0:
            b = ("setup", "pattern_interrupt", 55)
        elif i == n - 1:
            b = ("payoff", "final_payoff", 70)
        elif i == 1 and n >= 4:
            b = ("setup", "curiosity_gap", 60)
        else:
            b = ("tension", "evidence" if ed.NUMBER.search(narrations[i]) else "escalation", min(90, 60 + 10 * i))
        out.append({"phase": b[0], "role": b[1], "tension": b[2], "question": "", "source": "guess"})
    return out


def beats(script, plan) -> list[dict]:
    """Each scene's {phase, role, tension, question, source}: the plan's where it has them, else guessed."""
    matched = _scene_index(script, plan)
    guessed = guess_beats(len(script.scenes), [s.narration for s in script.scenes])
    loops = {lp.id: lp.question for lp in plan.story.loops} if plan else {}
    out = []
    for i, g in enumerate(guessed):
        p = matched.get(i)
        if p and p.phase and p.beat_role:
            q = p.viewer_question or next((loops[x] for x in p.opens if loops.get(x)), "")
            out.append({"phase": p.phase, "role": p.beat_role, "tension": p.tension if p.tension is not None else g["tension"],
                        "question": q, "source": "plan"})
        else:
            out.append(g)
    return out


def subject_photo(script, name: str):
    """The video's own photo of its subject, for the line drawing to copy: the first scene picture whose footage
    or line names it, else the first scene picture. None when no scene has a picture (only video)."""
    from .config import ROOT
    from .visuals import IMAGE_EXTS

    word = name.strip().lower()  # the whole name: "man" alone would match any "... man" story
    pics = [(sc, ROOT / sc.media) for sc in script.scenes if sc.media and Path(sc.media).suffix.lower() in IMAGE_EXTS]
    pics = [(sc, p) for sc, p in pics if p.is_file()]
    named = [p for sc, p in pics if word and word in f"{sc.visual_query} {sc.narration}".lower()]
    return (named or [p for _, p in pics] or [None])[0]


DRAWING_PART = 0.9  # how much of the progress bar the line drawing takes: the scenes after it are instant


def drawing_status(status, clock=time.monotonic):
    """(log, step) for drawings.make that tell `status` what the generator is doing: loading, then each step with
    the time left (measured from the first step on, so the model's loading time doesn't count)."""
    started = None

    def log(line: str) -> None:
        print(line)
        text = line.strip().rstrip(".…")
        if text.startswith(("loading", "moving", "downloading")):
            status(f"Line drawing: {text}…")

    def step(phase: str, done: int, total: int) -> None:
        nonlocal started
        if started is None:
            started = clock()
        left = ""
        if 1 < done < total:
            sec = (clock() - started) / (done - 1) * (total - done)
            amount = f"{round(sec / 60)} min" if sec >= 90 else f"{max(round(sec), 1)} s"
            left = f" · about {amount} left"
        status(f"Line drawing: step {done} of {total}{left}", done / total * DRAWING_PART)

    return log, step


def propose(script, plan, lengths: list[float], pack: str = "wildlife_poster", end_card: bool = True,
            wide: bool = False, status=lambda text, frac=None: None) -> dict:
    """{beats: [{scene, phase, role, tension, source, gets, skipped}], decisions (EditPlan's shape), gaps, notes}.
    wide: a long (16:9) video: no hook page, rips or end card (it has its own intro, chapter cards and outro), and
    nothing over a chapter's title card."""
    look = PACKS[pack]
    lengths = [*lengths, *[0.0] * len(script.scenes)][: len(script.scenes)]
    starts = [sum(lengths[:i]) for i in range(len(lengths))]
    n = len(script.scenes)
    if not sum(lengths):
        return {"beats": [], "decisions": [], "gaps": [], "notes": ["Make the voiceover first: the graphics are timed on it."]}
    km = bool(KHMER.search(script.title + "".join(s.narration for s in script.scenes)))
    bs = beats(script, plan)
    matched = _scene_index(script, plan)
    if plan and km != bool(KHMER.search("".join(p.narration for p in plan.scenes))):
        for b in bs:  # a two-language draft's other language: the plan's questions are in the first one
            b["question"] = ""
    subject_full = (plan.continuity.subjects[0] if plan and plan.continuity.subjects else "").strip()
    subject = subject_full.split(",")[0].strip()
    name, _, latin = subject.partition("(")
    name, latin = name.strip(), latin.split(")")[0].strip()
    hist = pack == "history_paper"
    place_name = (plan.continuity.locations[0] if plan and plan.continuity.locations else "").split(",")[0].strip()
    period = next((sh.period for sh in plan.shots if sh.period), "") if plan else ""
    drawing = ""
    if hist:  # one line drawing of the topic for the hook page and the end card (local generator, free)
        from . import drawings
        status("Line drawing: waiting for the GPU…")
        log, step = drawing_status(status)
        drawing = drawings.make(subject_full or place_name or script.title, subject_photo(script, name), log=log, step=step)
    mine = [c for c in script.clips if c.track == "graphics" and c.origin != "pack"]
    taken = [(c.start, c.start + c.duration, c.template) for c in mine]
    if wide:  # a chapter's title card ("#3 SHARK") fills its scene's first seconds
        taken += [(starts[i], starts[i] + c, "card") for i, sc in enumerate(script.scenes) if (c := ed.card_seconds(sc.on_screen_text))]
        taken += ed.end_screen(sum(lengths))
        end_card = False
    decisions, rows, tagged = [], [], False

    def make(template, start, seconds, props, i, why):
        return ed._graphic(template, start, seconds, {"accent": look["accent"], "paper": look["paper"], **props}, i, why)

    def place(d: dict, i: int, row: dict) -> None:
        c = d["clip"]
        a, b, t = c["start"], c["start"] + c["duration"], c["template"]
        if any(x < b and a < y for x, y, _ in taken):
            row["skipped"] = "one of your graphics is already there"
        elif any(tt == t and abs(x - a) < ed.SAME_TEMPLATE_GAP for x, _, tt in taken):
            row["skipped"] = f"same graphic less than {ed.SAME_TEMPLATE_GAP} s after the last one"
        else:
            taken.append((a, b, t))
            decisions.append(d)

    for i, sc in enumerate(script.scenes):
        base = DRAWING_PART if hist else 0
        status(f"Picking scene {i + 1} of {n}'s graphic", base + (1 - base) * i / n)
        L, s0, b = lengths[i], starts[i], bs[i]
        row = {"scene": i, "phase": b["phase"], "role": b["role"], "tension": b["tension"], "source": b["source"],
               "gets": "", "skipped": ""}
        rows.append(row)
        if L < 1.5:
            row["skipped"] = "too short for a graphic"
            continue
        role, text, d = b["role"], sc.on_screen_text.strip(), {}
        last = i == n - 1
        spec = (p.graphic if (p := matched.get(i)) else "") or ""
        badge = ""
        if i == 0 and not wide and not hist and spec.split("|")[0].strip().lower() in ("label", "name", "subject"):
            # the opening's name label becomes the hook's badge: the hook headline still opens the video
            badge, spec = spec.partition("|")[2].strip(), ""
        g = lambda t, props, why, at=0.2, most=3.0: make(t, s0 + at, min(most, L - at), props, i, why)  # noqa: E731
        if spec:
            d = ed.script_graphic(spec, s0, L, i, None, make)
            if d and d["clip"]["template"] in look["of"]:  # redrawn in the pack's look
                t = look["of"][d["clip"]["template"]]
                props = {k: v for k, v in d["clip"]["props"].items() if k in {f["key"] for f in ed.gt.TEMPLATES[t]["fields"]}}
                top, _, line = (x.strip() for x in text.partition("|"))
                if t == "PaperSteps":  # the card carries the on-screen line ("រីទីន 4 ស្រទាប់ | មនុស្សមានតែ 1")
                    props["title"] = ed._fit(text, 60)
                elif t == "PaperFact" and text:  # "ក្រោមពន្លឺក្រហម | លោតខ្លីរាល់ដង": above and under the number
                    props |= {"label": ed._fit(top, 40), "note": ed._fit(line, 40)}
                d = make(t, d["clip"]["start"], d["clip"]["duration"], props, i, d["reason"])
        elif i == 0 and wide:
            row["skipped"] = "a long video opens with its own intro"
        elif i == 0 and hist:
            d = g("HistHook", {"header": ed._fit(" · ".join(x for x in (period, place_name) if x), 40),
                               "headline": ed._fit(text or script.title, 70), "tagline": "", "stamp": "បើក សំណុំរឿង" if km else "Case open", "drawing": drawing},
                  "The hook: the case-file page, torn open onto the footage after ~2 s.", at=0.0, most=4.0)
        elif i == 0:
            # the beat's question ("ហេតុអ្វីគ្មានសំណាញ់?") reads as the hook; else the on-screen title's main part
            head = b["question"] or text.rpartition("|")[2].strip() or script.title
            d = g("PaperHook", {"badge": ed._fit(badge or name or "", 32), "headline": ed._fit(head, 60)},
                  "The hook: the headline big in the top half, the captions stay free.", at=0.0, most=4.0)
        elif role == "curiosity_gap":
            q = b["question"] or (m.group(0).strip() if (m := QUESTION.search(sc.narration)) else "")
            d = g(look["question"], {"question": ed._fit(q, 110)}, "Opens the question the payoff must answer.", most=3.5) if q else {}
        elif role == "context" and not tagged and hist and place_name:
            d = g("HistTag", {"title": ed._fit(place_name, 32), "subtitle": ed._fit(period, 48)}, "Places the story: where and when, once.")
            tagged = bool(d)
        elif role == "context" and not tagged and not hist and name and not wide:  # long: chapter cards name each one
            d = g("PaperTag", {"title": ed._fit(name, 32), "subtitle": ed._fit(latin, 48)}, "Names the subject once, early.")
            tagged = bool(d)
        elif role in ("evidence", "stakes", "mini_payoff") and (m := ed.NUMBER.search(sc.narration)) and m.group(1).rstrip(".,") not in text:
            fact = {"shown": m.group(1).rstrip(".,")[:16], "unit": (m.group(2) or "")[:24]}
            if hist:  # a figure on screen only with where it's from
                src = _source(plan, matched.get(i))
                d = g("HistEvidence", {**fact, "source": src}, "A figure the voice says, with its source.") if src else {}
                if not src:
                    row["skipped"] = "the figure has no source in the plan, so no evidence card"
            else:
                d = g("PaperFact", fact, f"The number the voice says in this {role.replace('_', ' ')} beat, as evidence on screen.")
        elif role == "stakes" and text and len(text) <= 28:  # cut shorter it'd read "Its neighbours learn the"
            d = g(look["banner"], {"text": ed._fit(text, 28)}, "What's at stake, in a few words.")
        elif role == "escalation" and b["tension"] < HIGH:
            d = g("PaperMarker", {"label": ed._fit(text or ("មើលនេះ!" if km else "watch this!"), 28)}, "Points at the detail as the tension rises.")
        elif role == "mini_payoff":
            clue_n = 1 + sum(x["clip"]["template"] == look["clue"] for x in decisions)
            d = g(look["clue"], {"label": ("ភស្តុតាង" if km else "Evidence") if hist else f"តម្រុយទី {clue_n}" if km else f"Clue {clue_n}", "text": ed._fit(text or _first_sentence(sc.narration, 60), 60)}, "Answers part of the question, small.")
        elif role == "final_payoff" and not (last and end_card and L < POSTER_SEC + 2.5):
            answer = {"answer": ed._fit(text.partition("|")[0].strip() or _first_sentence(sc.narration, 80), 80)}
            if not hist:
                answer["stamp"] = "ចម្លើយ" if KHMER.search(sc.narration) else "Answer"
            if hist:  # never SOLVED on its own: the creator raises it when the research says so
                answer["verdict"] = "Still unsolved" if UNSOLVED.search(sc.narration) else "Most likely"
            d = g(look["answer"], answer,
                  "The answer to the hook's question, held long enough to read.",
                  most=min(3.5, L - POSTER_SEC - 0.4) if last and end_card else 3.5)  # done before the end card
        elif role in CALM:
            row["skipped"] = "a calm beat: the picture breathes"
        if d:
            row["gets"] = ed.gt.TEMPLATES[d["clip"]["template"]]["label"]
            place(d, i, row)
            if row["skipped"]:
                row["gets"] = ""
        # a high-tension cut tears into the next scene
        if not last and not wide and b["phase"] == "tension" and b["tension"] >= HIGH:
            rip = make("PaperRip", s0 + L - RIP_SEC / 2, RIP_SEC, {}, i, f"Tension {b['tension']}: the cut tears into the next scene.")
            if rip:
                decisions.append(rip)
                row["gets"] = (row["gets"] + " + rip" if row["gets"] else "Rip across the cut")
        if last and end_card:
            sec = min(POSTER_SEC, L)
            end = ({**({"headline": "ស្វែងយល់រឿងដែលប្រវត្តិសាស្ត្របំភ្លេច", "tagline": "តាមដានដើម្បីមើលបន្ថែម"} if km else
                       {"headline": "Discover the Files History Forgot", "tagline": "follow for more"}), "handle": "", "drawing": drawing}
                   if hist else {**({"badge": "ជួយការពារ", "headline": "សត្វព្រៃ", "footer": "តាមដានដើម្បីមើលបន្ថែម"}
                                    if KHMER.search(script.title + sc.narration) else
                                    {"badge": "Protect our", "headline": "Wildlife", "footer": "Follow for more"}),
                                 # the caption's closing question fills the space under the headline (captions are off)
                                 "body": ed._fit(qs[-1].strip(), 90) if (qs := QUESTION.findall(script.caption)) else ""})
            p = make(look["end"], s0 + L - sec, sec, end, i,
                     "The end card: the last seconds, captions step aside.")
            if p:
                decisions.append(p)
                row["gets"] = (row["gets"] + " + end card" if row["gets"] else "End-card poster")
    for k, d in enumerate(decisions):
        d["id"] = f"p{k + 1}"
    notes = [] if any(r["source"] == "plan" for r in rows) else [
        "No Director Plan beats: they're guessed from each scene's place. Plan the video for story-aware picks."]
    if hist and not drawing:
        notes.append("No line drawing: set up the local image generator's Flat 2D look in Settings to draw one per topic.")
    return {"beats": rows, "decisions": decisions, "gaps": [], "notes": notes}
