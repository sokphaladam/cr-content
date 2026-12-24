"""A channel's look for its long videos: the on-screen text the render burns in (design board "Long Video Channel
Packages"). A long video whose channel (meta.json channel_profile_id) has a package gets its opening title, chapter
cards, chapter label, lower thirds, captions and end card; any other keeps video.text_ass as it always was.

Sizes are written at 1080p and scaled to the render's height. Colours come from the channel profile's palette.
"""
import json
from pathlib import Path

from .. import profiles

PACKAGES = {
    "wildlife_facts": {
        "style": "field",                                   # Field Guide: lively, viewfinder corners, outlined numerals
        "title_font": ("Anton", "Anton-Regular.ttf"), "body_font": ("Inter", "Inter-Medium.ttf"),
        "extra_fonts": ["Inter-Bold.ttf"],
        "accent": "#FFC857", "text": "#F8FAFC", "headline": "#F8FAFC", "ground": "#101722",
        "label": "A WILDLIFE FACTS DOCUMENTARY", "chapter": "CHAPTER", "of": "OF", "chapters": "CHAPTERS",
        "end_label": "KEEP EXPLORING", "end_title": "MORE FROM WILDLIFE FACTS", "thanks": "THANKS FOR WATCHING",
        "title_seconds": 5.0, "card_seconds": 2.5, "fade": 300,
    },
    "hidden_history_files": {
        "style": "case",                                    # Case File: measured, brass document frame, file numbers
        "title_font": ("Cinzel", "Cinzel-Bold.ttf"), "body_font": ("Inter", "Inter-Medium.ttf"),
        "extra_fonts": ["Inter-Bold.ttf"],
        "accent": "#B99A60", "text": "#D6C9AC", "headline": "#F0E8D8", "ground": "#101419",
        "label": "HIDDEN HISTORY FILES", "chapter": "FILE", "of": "OF", "chapters": "FILES",
        "end_label": "HIDDEN HISTORY FILES", "end_title": "The Files Continue", "thanks": "Case Closed. For Now.",
        "title_seconds": 6.0, "card_seconds": 3.0, "fade": 600, "look": "film",
    },
}
# the same looks for a Khmer video: its words here, its fonts from the channel profile (look())
KHMER = {
    "wildlife_facts": {
        "label": "ភាពយន្តឯកសារ WILDLIFE FACTS", "chapter": "ជំពូកទី", "of": "នៃ", "chapters": "ជំពូក",
        "end_label": "បន្តស្វែងយល់", "end_title": "វីដេអូបន្ថែមពី WILDLIFE FACTS", "thanks": "អរគុណសម្រាប់ការទស្សនា",
    },
    "hidden_history_files": {
        "chapter": "ឯកសារទី", "of": "នៃ", "chapters": "ឯកសារ",
        "end_title": "រឿងរ៉ាវនៅមានបន្ត", "thanks": "បិទសំណុំរឿង ត្រឹមនេះសិន",
    },
}
KHMER_LABEL = 1.4  # its small labels are set larger: Khmer's stacked letters are unreadable at 22-24 px
KHMER_LINE = 1.5  # a Khmer line's height in ems: room for the vowels above and the subscripts under it
END_CARDS = ("two", "one", "subscribe")  # what the end screen leaves room for (YouTube adds the clickable elements)
END_SECONDS = 15.0                       # YouTube end screens are 5-20 s


def channel_of(job: Path) -> str:
    """The long video's channel profile id ("" for none, or a video made before profiles)."""
    try:
        return json.loads((Path(job) / "meta.json").read_text(encoding="utf-8")).get("channel_profile_id", "")
    except (OSError, ValueError):
        return ""


def package(job: Path, lang: str = "en") -> dict | None:
    """The channel's package with its display name, or None (the general look)."""
    return look(channel_of(job), lang)


def look(channel: str, lang: str = "en") -> dict | None:
    """`channel`'s package for a video in `lang`: a Khmer one gets Khmer words and the profile's Khmer fonts."""
    found = PACKAGES.get(channel)
    if found is None:
        return None
    profile = profiles.PROFILES.get(channel)
    pkg = {**found, "id": channel, "name": profile.display_name if profile else channel, "lang": lang}
    if lang != "km":
        return pkg
    (body, title) = khmer_fonts(channel)
    return {**pkg, **KHMER.get(channel, {}), "title_font": title, "body_font": body, "extra_fonts": [body[1]]}


def khmer_fonts(channel: str) -> tuple[tuple[str, str], tuple[str, str]]:
    """((family, file) for text, (family, file) for titles): the first Khmer faces of the channel's profile this
    computer has, else the language's own font."""
    from ..config import LANGS
    from ..styles import FONTS

    style = profiles.theme_captions(profiles.PROFILES.get(channel), "km")
    own = (LANGS["km"].font_name, LANGS["km"].font_file)
    body = (style.font, FONTS["km"][style.font]) if style.font in FONTS["km"] else own
    return body, (style.headline_font, FONTS["km"][style.headline_font]) if style.headline_font in FONTS["km"] else body


def _em(file: str) -> float:
    """An ASS font size over the font's em (libass sizes a font by its ascent + descent)."""
    from PIL import ImageFont

    from ..styles import font_path

    path = font_path(file)
    return sum(ImageFont.truetype(str(path), 200).getmetrics()) / 200 if path else 1.2


def metrics(pkg: dict) -> dict[str, float]:
    """How the package's sizes (set for its Latin fonts) draw in its own fonts: title_grow / body_grow multiply an ASS
    size so Khmer letters aren't smaller than the Latin ones, title_lead is a title line's height over its size, and
    *_scale turns a size into CSS px and title_line into a CSS line height (the editor's preview)."""
    title, body = _em(pkg["title_font"][1]), _em(pkg["body_font"][1])
    grow_t = grow_b = lead = 1.0
    if pkg.get("lang") == "km":
        latin = PACKAGES[pkg["id"]]
        grow_t, grow_b = max(1.0, title / _em(latin["title_font"][1])), max(1.0, body / _em(latin["body_font"][1]))
        lead = max(1.0, KHMER_LINE / title)
    return {"title_grow": grow_t, "body_grow": grow_b, "title_lead": lead,
            "title_scale": round(grow_t / title, 4), "body_scale": round(grow_b / body, 4), "title_line": round(lead * title, 3),
            "label_scale": round(grow_b * (KHMER_LABEL if pkg.get("lang") == "km" else 1.0) / body, 4),
            "label_grow": grow_b * (KHMER_LABEL if pkg.get("lang") == "km" else 1.0)}


def graphics_house(pkg: dict) -> dict:
    """The editor's graphics in the package's look (graphic_templates.house's keys), so they match the video's own
    text: its fonts and colours on clean panels, square for a Case File, round for a Field Guide."""
    from ..shorts.motion import font_url
    from ..styles import font_path

    return {"font": font_url(font_path(pkg["body_font"][1])), "look": "square" if pkg["style"] == "case" else "round",
            "title_font": font_url(font_path(pkg["title_font"][1])), "tag_font": font_url(font_path(pkg["extra_fonts"][0])),
            "ink": pkg["text"], "tag_color": pkg["accent"], "ground": pkg["ground"], "headline": pkg["headline"],
            "lang": pkg.get("lang", "en")}


def theme(job: Path, lang: str = "en") -> dict:
    """The channel's colours for the cards the app draws (profiles.card_theme), and its fonts for a Khmer video's;
    {} = the general cards."""
    colours = profiles.card_theme(profiles.PROFILES.get(channel_of(job)))
    return {**colours, "fonts": khmer_fonts(channel_of(job))} if colours and lang == "km" else colours


def end_layout(cfg: dict, channel: str) -> str:
    """longform.json render.end_cards {channel id: two | one | subscribe}; two when unset."""
    value = (cfg["render"].get("end_cards") or {}).get(channel, "two")
    return value if value in END_CARDS else "two"


def _c(hex_colour: str) -> str:
    """#RRGGBB as an ASS colour (&HBBGGRR&)."""
    h = hex_colour.lstrip("#")
    return f"&H{h[4:6]}{h[2:4]}{h[0:2]}&".upper()


def _roman(n: int) -> str:
    out = ""
    for value, numeral in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"),
                           (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= value:
            out, n = out + numeral, n - value
    return out


def _lines(text: str, file: str, px: float, width: float, most: int = 3, lang: str = "en") -> tuple[list[str], float]:
    """`text` wrapped to `width` at `px` (smaller until it fits in `most` lines). Khmer breaks at its spaces (between
    phrases) when every phrase fits a line, else between words."""
    from ..captions import _join, _words
    from .video import _width

    while True:
        words = text.split()
        if lang == "km" and any(_width(w, file, px) > width for w in words):
            words = _words(text, lang)
        lines, line = [], []
        for word in words:
            if line and _width(_join([*line, word]), file, px) > width:
                lines.append(_join(line))
                line = []
            line.append(word)
        lines.append(_join(line))
        if px <= 30 or (len(lines) <= most and (lang != "km" or all(_width(ln, file, px) <= width for ln in lines))):
            return lines, px
        px -= 4


def package_ass(script, tl, cfg: dict, cue_list: list | None, carded: set[int], pkg: dict, layout: str) -> str:
    """The on-screen text as ASS in the channel's package (the counterpart of video.text_ass)."""
    from ..captions import _esc, _ts
    from .parse import stamp
    from .video import _box, _width

    rc = cfg["render"]
    W, H = int(rc["width"]), int(rc["height"])
    k = H / 1080
    total = tl.total
    case = pkg["style"] == "case"
    (title, title_file), (body, body_file) = pkg["title_font"], pkg["body_font"]
    accent, text_c, head_c, ground = _c(pkg["accent"]), _c(pkg["text"]), _c(pkg["headline"]), _c(pkg["ground"])
    fade = pkg["fade"]
    lang = pkg.get("lang", "en")
    km = lang == "km"
    m = metrics(pkg) if km else {"title_grow": 1.0, "body_grow": 1.0, "title_lead": 1.0, "label_grow": 1.0}
    grow, small, lead, tag_grow = m["title_grow"], m["body_grow"], m["title_lead"], m["label_grow"]
    events = []

    def ev(layer, s, e, style, body_text):
        if e > s:
            events.append(f"Dialogue: {layer},{_ts(s)},{_ts(e)},{style},,0,0,0,,{body_text}")

    def shape(layer, s, e, x, y, w, h, colour, alpha="00", extra=""):
        ev(layer, s, e, "Draw", f"{{\\an7\\pos({x:.0f},{y:.0f})\\1c{colour}\\1a&H{alpha}&\\bord0\\shad0"
                                f"\\fad({fade},{fade}){extra}\\p1}}{_box(0, 0, w, h)}")

    def frame(s, e):  # the Case File's brass document frame
        inset, t = 44 * k, max(round(2 * k), 1)
        for x, y, w, h in ((inset, inset, W - 2 * inset, t), (inset, H - inset - t, W - 2 * inset, t),
                           (inset, inset, t, H - 2 * inset), (W - inset - t, inset, t, H - 2 * inset)):
            shape(1, s, e, x, y, w, h, accent, "8C")

    def title_lines(s, e, x, y, lines, px, an=7, rise=0.0):
        """Title lines from the top (an 7, 8) or up from the bottom (an 1) at `y`. Khmer: a line at a time, spaced for
        its stacked vowels, which ASS's own line breaks can't do."""
        rows = [(y, "\\N".join(_esc(line) for line in lines))] if lead == 1 else [
            (y + px * lead * i if an > 3 else y - px * lead * (len(lines) - 1 - i), _esc(line)) for i, line in enumerate(lines)]
        for at, words in rows:
            pos = f"\\move({x:.0f},{at + rise:.0f},{x:.0f},{at:.0f},0,{fade})" if rise else f"\\pos({x:.0f},{at:.0f})"
            ev(2, s, e, "Title", f"{{\\an{an}{pos}\\fs{px:.0f}\\1c{head_c}\\fad({fade},{fade})}}{words}")

    def label(s, e, x, y, words, an=7, colour=None, px=24, track=0.26, layer=2):
        px, track = px * tag_grow, 0 if km else track  # letter spacing tears stacked Khmer letters apart
        ev(layer, s, e, "Bold", f"{{\\an{an}\\pos({x:.0f},{y:.0f})\\fs{px * k:.0f}\\fsp{px * k * track:.1f}"
                                 f"\\1c{colour or accent}\\fad({fade},{fade})}}{_esc(words)}")

    def tracked(words, px, track):
        """How wide a letter-spaced label draws (\fsp adds `px * track` after every character)."""
        px, track = px * tag_grow, 0 if km else track
        return _width(words, pkg["extra_fonts"][0], px * k) + len(words) * px * k * track

    def ruled_label(s, e, cx, y, words, px=22):
        """A label centred on `cx` with a hairline either side (Case File)."""
        half = tracked(words, px, 0.4) / 2
        label(s, e, cx, y, words, an=8, px=px, track=0.4)
        for x in (cx - half - 28 * k - 80 * k, cx + half + 28 * k):
            shape(1, s, e, x, y + px * tag_grow * k * 0.6, 80 * k, max(round(2 * k), 1), accent)

    def rule(s, e, x, y, w=144, h=6, delay=0):
        shape(1, s, e, x, y, w * k, h * k, accent,
              extra=f"\\fscx0\\t({delay},{delay + 400},\\fscx100)")

    end_start = max(total - END_SECONDS, 0.0) if total > 30 else total
    title_end = min(pkg["title_seconds"], total)

    # ---------- opening title ----------
    s, e = 0.3, title_end
    words = script.title.upper() if not case else script.title
    if case:
        shape(0, s, e, 0, 0, W, H, "&H000000&", "5A")
        frame(s, e)
        lines, px = _lines(words, title_file, 100 * k * grow, W - 480 * k, lang=lang)
        block = len(lines) * px * 1.12 * lead
        top = H / 2 - block / 2 + 20 * k
        ruled_label(s, e, W / 2, top - 70 * k, pkg["label"])
        title_lines(s, e, W / 2, top, lines, px, an=8)
    else:
        shape(0, s, e, 0, H * 0.4, W, H * 0.6, ground, "50", extra=f"\\blur{90 * k:.0f}")
        c, t, inset = 52 * k, 4 * k, 56 * k
        for x, y, w, h in ((inset, inset, c, t), (inset, inset, t, c), (W - inset - c, inset, c, t),
                           (W - inset - t, inset, t, c), (inset, H - inset - t, c, t), (inset, H - inset - c, t, c),
                           (W - inset - c, H - inset - t, c, t), (W - inset - t, H - inset - c, t, c)):
            shape(1, s, e, x, y, w, h, "&HFFFFFF&", "4D")
        label(s, e, 112 * k, 84 * k, pkg["name"].upper(), px=22, track=0.28, colour=text_c)
        ranked = sum(1 for sc in script.scenes if sc.rank)
        label(s, e, W - 112 * k, 84 * k, stamp(total) + (f" · {ranked} {pkg['chapters']}" if ranked else ""), an=9, px=22,
              track=0.2, colour=text_c)
        lines, px = _lines(words, title_file, 124 * k * grow, W * 0.66, lang=lang)
        rule_y = H - 112 * k - 6 * k
        title_bottom = rule_y - 28 * k
        title_lines(s, e, 112 * k, title_bottom, lines, px, an=1, rise=24 * k)
        label(s, e, 112 * k, title_bottom - len(lines) * px * 1.02 * lead - 20 * k, pkg["label"], an=1)
        rule(s, e, 112 * k, rule_y, delay=fade)

    # ---------- chapter cards, chapter label, lower thirds ----------
    ranks = [sc.n for sc in script.scenes if sc.rank]
    chapters = sorted(tl.chapters, key=lambda ch: ch["at"])

    def chapter_at(t):
        before = [ch for ch in chapters if ch["at"] <= t + 0.01]
        return before[-1]["title"] if before else ""

    bug = []  # (start, end, chapter) spans of scenes that show the chapter label
    for scene, slot in zip(script.scenes, tl.slots):
        if scene.rank:
            s = slot.start + 0.15
            e = min(s + min(pkg["card_seconds"], slot.length - 0.2), end_start)
            name = scene.name.upper() if not case else scene.name.title()
            index = ranks.index(scene.n) + 1
            if case:
                shape(0, s, e, 0, 0, W, H, "&H000000&", "4D")
                frame(s, e)
                ev(1, s, e, "Title", f"{{\\an6\\pos({W - 140 * k:.0f},{H / 2:.0f})\\fs{520 * k:.0f}\\1c{accent}"
                                     f"\\1a&HC7&\\fad({fade},{fade})}}{_roman(scene.rank)}")
                lines, px = _lines(name, title_file, 104 * k * grow, 1120 * k, most=2, lang=lang)
                block = 24 * k + 32 * k + len(lines) * px * 1.1 * lead
                top = H / 2 - block / 2
                tag = f"{pkg['chapter']} {scene.rank:02d}"
                label(s, e, 144 * k, top, tag, track=0.36)
                rule(s, e, 144 * k + tracked(tag, 24, 0.36) + 28 * k, top + 12 * k * tag_grow, w=112, h=2)
                title_lines(s, e, 144 * k, top + 56 * k, lines, px)
            else:
                shape(0, s, e, 0, 0, W, H, ground, "73")
                shape(0, s, e, -W * 0.2, 0, W * 0.75, H, ground, "40", extra=f"\\blur{200 * k:.0f}")
                numeral = f"{scene.rank:02d}"
                nx = 112 * k
                ev(1, s, e, "Title", f"{{\\an4\\pos({nx:.0f},{H / 2:.0f})\\fs{440 * k:.0f}\\1a&HFF&\\3c{accent}"
                                     f"\\bord{4 * k:.1f}\\shad0\\fad({fade},{fade})\\fscx106\\fscy106"
                                     f"\\t(0,450,\\fscx100\\fscy100)}}{numeral}")
                bx = nx + _width(numeral, title_file, 440 * k) + 56 * k
                lines, px = _lines(name, title_file, 128 * k * grow, W - bx - 112 * k, most=2, lang=lang)
                block = 24 * k + 24 * k + len(lines) * px * 0.98 * lead + 24 * k + 6 * k
                top = H / 2 - block / 2
                label(s, e, bx, top, f"{pkg['chapter']} {index} {pkg['of']} {len(ranks)}")
                title_lines(s, e, bx, top + 48 * k, lines, px)
                rule(s, e, bx, top + 48 * k + len(lines) * px * 0.98 * lead + 24 * k, delay=fade)
                gap, left = 12 * k, 112 * k
                seg = (W - 2 * left - gap * (len(ranks) - 1)) / len(ranks)
                for j in range(len(ranks)):
                    colour, alpha = (accent, "00") if j == index - 1 else ("&HFFFFFF&", "4D" if j < index - 1 else "B3")
                    shape(1, s, e, left + j * (seg + gap), H - 80 * k, seg, 6 * k, colour, alpha)
            continue
        if slot.start >= end_start:
            continue
        here = chapter_at(slot.start)
        if bug and bug[-1][2] == here and abs(bug[-1][1] - slot.start) < 0.05:
            bug[-1] = (bug[-1][0], slot.end, here)
        else:
            bug.append((slot.start, slot.end, here))
        if not scene.text or scene.n in carded:
            continue
        s = max(slot.start + min(0.45, slot.length * 0.1), title_end + 0.3 if slot.start < title_end else 0)
        e = min(s + max(min(float(rc["lower_third_seconds"]), slot.end - s - 0.3), 1.2), end_start)
        if e - s < 1.0:
            continue
        bottom = H - (264 if cue_list else 200) * k
        line, px = _esc(scene.text), (52 * grow if case else 56 * small) * k
        font = title_file if case else pkg["extra_fonts"][0]
        while _width(scene.text, font, px) > W * 0.6 and px > 30:
            px -= 2
        shape(0, s, e, 0, H - 520 * k, W, 520 * k, ground, "73", extra=f"\\blur{120 * k:.0f}")
        if case:
            shape(1, s, e, 112 * k, bottom - px * 1.2 - 24 * k, 80 * k, max(round(2 * k), 1), accent)
            ev(2, s, e, "Title", f"{{\\an1\\pos({112 * k:.0f},{bottom:.0f})\\fs{px:.0f}\\1c{head_c}"
                                 f"\\fad({fade},{fade})}}{line}")
        else:
            ev(2, s, e, "Bold", f"{{\\an1\\move({112 * k:.0f},{bottom + 24 * k:.0f},{112 * k:.0f},{bottom:.0f},0,"
                                f"{fade})\\fs{px:.0f}\\1c{text_c}\\fad({fade},{fade})}}{line}")
            rule(s, e, 112 * k, bottom + 20 * k, w=96, h=4, delay=fade)

    for s, e, here in bug:
        s, e = max(s, title_end), min(e, end_start)
        if not here or e - s < 1.0:
            continue
        an, x = (9, W - 80 * k) if case else (7, 80 * k)
        ev(2, s, e, "Bold", f"{{\\an{an}\\pos({x:.0f},{64 * k:.0f})\\fs{22 * k * tag_grow:.0f}\\fsp{0 if km else 22 * k * 0.24:.1f}"
                            f"\\fad({fade},{fade})}}{{\\1c{accent}}}{_esc(here.upper())}{{\\1c{text_c}\\1a&H33&}}"
                            f"   —   {_esc(pkg['name'].upper())}")

    # ---------- end card (nothing drawn where YouTube puts its elements) ----------
    if end_start < total:
        s, e = end_start, total
        shape(0, s, e, 0, 0, W, H, ground, "38")
        thanks = layout == "subscribe"
        if case:
            frame(s, e)
            words = pkg["thanks"] if thanks else pkg["end_title"]
            px = (96 if thanks else 80) * k * grow
            y = H * 0.36 if thanks else 160 * k
            ruled_label(s, e, W / 2, y - 64 * k, pkg["end_label"])
            ev(2, s, e, "Title", f"{{\\an8\\pos({W / 2:.0f},{y:.0f})\\fs{px:.0f}\\1c{head_c}\\fad({fade},{fade})}}"
                                 f"{_esc(words)}")
        elif thanks:
            y = H * 0.34
            label(s, e, W / 2, y - 48 * k, pkg["name"].upper(), an=8)
            ev(2, s, e, "Title", f"{{\\an8\\pos({W / 2:.0f},{y:.0f})\\fs{116 * k * grow:.0f}\\1c{head_c}\\fad({fade},{fade})}}"
                                 f"{_esc(pkg['thanks'])}")
            rule(s, e, W / 2 - 72 * k, y + (20 + 116 * grow) * k, delay=fade)
        else:
            label(s, e, 112 * k, 112 * k, pkg["end_label"])
            ev(2, s, e, "Title", f"{{\\an7\\pos({112 * k:.0f},{156 * k:.0f})\\fs{92 * k * grow:.0f}\\1c{head_c}"
                                 f"\\fad({fade},{fade})}}{_esc(pkg['end_title'])}")
            rule(s, e, 112 * k, 156 * k + 92 * k * grow + 20 * k, delay=fade)

    cap = round(44 * k * small)
    for s, e, t in cue_list or []:
        # a Khmer phrase has no spaces to wrap at and can be wider than the frame
        rows = _lines(t, body_file, cap, W - 320 * k, most=2, lang=lang)[0] if km else [t]
        ev(3, s, e, "Caption", "\\N".join(_esc(r) for r in rows))

    styles = [
        f"Style: Title,{title},60,{head_c},&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,0,3,7,0,0,0,1",
        f"Style: Bold,{body},40,{text_c},&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,0,2,7,0,0,0,1",
        f"Style: Draw,{body},10,&H00000000,&H00000000,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1",
        f"Style: Caption,{body},{cap},{head_c},&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,100,100,0,0,1,"
        f"{3 * k:.1f},1,2,{round(160 * k)},{round(160 * k)},{round(48 * k)},1",
    ]
    return "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2",
        "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding", *styles, "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text", *events, ""])
