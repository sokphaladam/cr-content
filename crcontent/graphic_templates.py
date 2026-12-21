"""The timeline's motion-graphics templates (attention roadmap M5): typed, versioned definitions of the Remotion
compositions in remotion/src, the checks every graphic clip's props go through, and preview frames.

A template lists its fields (type, default, limits). Every placeable template also takes the shared placement
fields (remotion/src/Placed.tsx): position, scale, rotation, opacity, entry and exit. `validate` fills defaults and
reports what's wrong in plain words; the render leaves an invalid graphic out and says so, the editor shows the
errors next to the field. The editor's inspector is built from the same definitions (GET /api/timeline/catalog).
"""
import hashlib
import json
import re
import subprocess
import threading
from pathlib import Path

from .config import CACHE_DIR

ENTERS = ["none", "fade", "pop", "slide_up", "slide_left", "wipe"]  # remotion/src/Placed.tsx
ACCENT = "#FACC15"
FPS = 30
HEX = re.compile(r"#[0-9A-Fa-f]{6}")


def _f(key, kind, default, label="", **limits) -> dict:
    return {"key": key, "type": kind, "default": default, "label": label or key.replace("_", " ").capitalize(), **limits}


# Khmer marks drawn above or below a letter (a coeng + its subscript, vowel signs, diacritics) take no room on the
# line: a text's length is what you see (as captions._thumb_width measures a cover), so Khmer gets the same room
STACKED = re.compile("\u17D2.|[\u17B7-\u17BD\u17C6-\u17D1\u17DD\u200B]")


def shown_len(text: str) -> int:
    return len(STACKED.sub("", text))


def _text(key, default, max_len, label="", required=False, group="content"):
    return _f(key, "text", default, label, max_len=max_len, required=required, group=group)


def _num(key, default, lo, hi, label="", step=None, group="content"):
    return _f(key, "number", default, label, min=lo, max=hi, step=step, group=group)


def _choice(key, default, options, label="", group="content"):
    return _f(key, "choice", default, label, options=options, group=group)


def _color(key="accent", default=ACCENT, label="Accent colour"):
    return _f(key, "color", default, label, group="style")


def _paper() -> list[dict]:
    return [_color(), _color("paper", "#F4F1EA", "Paper colour")]


def _history() -> list[dict]:
    return [_color(default="#B99A60"), _color("paper", "#EDE3CC", "Paper colour")]


def _tut() -> list[dict]:
    return [_num("spot_x", 0.5, 0, 1, "Detail across", 0.01), _num("spot_y", 0.4, 0, 1, "Detail down", 0.01),
            _num("box_w", 0.2, 0.02, 1, "Detail width", 0.01), _num("box_h", 0.08, 0.02, 1, "Detail height", 0.01),
            _text("label", "", 32, "Label"), _choice("look", "clean", ["clean", "marker"], "Look", "style"), _color(),
            _choice("enter", "none", ENTERS, "Comes in", "motion"), _choice("exit", "fade", ENTERS, "Goes out", "motion")]


def placement(x=0.5, y=0.5, enter="pop", exit="fade") -> list[dict]:
    # at_x / at_y, not x / y: Fact has its own y (px, Shorts mode sets it)
    return [_num("at_x", x, 0, 1, "Across", 0.01, "position"), _num("at_y", y, 0, 1, "Down", 0.01, "position"),
            _num("scale", 1, 0.2, 3, "Scale", 0.05, "position"), _num("rotation", 0, -180, 180, "Rotation", 1, "position"),
            _num("opacity", 1, 0, 1, "Opacity", 0.05, "position"),
            _choice("enter", enter, ENTERS, "Comes in", "motion"), _choice("exit", exit, ENTERS, "Goes out", "motion")]


def _t(label, description, seconds, fields, version=1, fixed=None, place=None):
    return {"version": version, "label": label, "description": description, "seconds": seconds,
            "fields": fields + (placement(**place) if place is not None else []), "fixed": fixed or {}}


TEMPLATES = {
    "KineticTitle": _t("Kinetic title", "A short hook or section headline, its words punching in one by one.", 2.5, [
        _text("text", "WAIT FOR IT", 60, "Text", required=True), _choice("style", "bold", ["bold", "box", "outline"], "Style"),
        _color()], place={"y": 0.24, "enter": "none", "exit": "fade"}),
    "Fact": _t("Fact / statistic", "A number counting up with its unit: the figure the voice says.", 2.5, [
        _text("shown", "3", 16, "Number", required=True), _text("unit", "hearts", 24, "Unit"), _color()],
        fixed={"y": 960}, place={"y": 0.3, "enter": "none", "exit": "none"}),
    "Callout": _t("Callout", "A circle, arrow or box that draws itself around a detail, with a label.", 2.5, [
        _choice("shape", "circle", ["circle", "arrow", "box"], "Shape"), _text("label", "LOOK HERE", 32, "Label"),
        _num("size", 180, 60, 450, "Size", 5), _color()], place={"y": 0.45, "enter": "none", "exit": "fade"}),
    "LowerThird": _t("Lower third", "The subject, species or place, with a short line under it.", 3, [
        _text("title", "Common octopus", 32, "Title", required=True), _text("subtitle", "Octopus vulgaris", 48, "Line under it"),
        _color()], version=3, place={"y": 0.61, "enter": "slide_left", "exit": "fade"}),  # 2: the pill above the captions; 3: on the headline's left edge
    "Spotlight": _t("Freeze-frame spotlight", "The picture holds still and dims around the subject, to point it out.", 2, [
        _num("spot_x", 0.5, 0, 1, "Subject across", 0.01), _num("spot_y", 0.45, 0, 1, "Subject down", 0.01),
        _num("radius", 0.22, 0.05, 0.5, "Spot size", 0.01), _num("dim", 0.7, 0, 0.95, "Darken", 0.05),
        _text("label", "", 32, "Label"), _choice("freeze", "yes", ["yes", "no"], "Freeze the picture"), _color(),
        _choice("enter", "fade", ENTERS, "Comes in", "motion"), _choice("exit", "fade", ENTERS, "Goes out", "motion")]),
    "SplitCompare": _t("Split comparison", "Two subjects, sizes, actions or states side by side.", 3, [
        _text("title", "", 40, "Title"), _text("left_label", "Octopus", 24, "Left", required=True),
        _text("left_value", "3", 16, "Left value"), _text("right_label", "Human", 24, "Right", required=True),
        _text("right_value", "1", 16, "Right value"), _color()], place={"y": 0.42, "enter": "none", "exit": "fade"}),
    "Process": _t("Process / steps", "Up to five steps in order, one after another (separate them with ;).", 3.5, [
        _text("title", "How it works", 40, "Title"), _text("steps", "Bend the wire; Hook the food; Pull it out", 240, "Steps", required=True),
        _color()], place={"y": 0.45, "enter": "none", "exit": "fade"}),
    "MapZoom": _t("Map / location", "A globe that turns to a place and dives in, its name labelled.", 3.2, [
        _text("place", "Iceland", 32, "Place", required=True), _num("lat", 64.9, -90, 90, "Latitude", 0.1),
        _num("lon", -19.0, -180, 180, "Longitude", 0.1), _choice("zoom", "country", ["world", "continent", "country", "region", "city"], "Zoom")],
        place={"enter": "none", "exit": "none"}),
    "HistoryMap": _t("History map", "Dated places, a route between them and, only with its source, a historical region.", 4.5, [
        _text("title", "Angkor", 32, "Label", required=True), _text("period", "c. 1200 CE", 24, "Period / date"),
        _text("markers", "Angkor Thom @ 13.44, 103.86; Phnom Kulen @ 13.56, 104.11", 400, "Places (name @ lat, lon; ...)", required=True),
        _choice("route", "none", ["none", "through_the_places"], "Route"),
        _choice("zoom", "region", ["continent", "country", "region", "city"], "Zoom (one place; several are fitted)"),
        _text("map_source", "Natural Earth (modern borders)", 80, "Base map credit"),
        _text("region_geojson", "", 20000, "Region shape (GeoJSON, from a source)"),
        _text("region_source", "", 300, "Region source (link)"), _text("region_dates", "", 40, "Region date range"),
        _color()], place={"enter": "none", "exit": "none"}),
    "Timeline": _t("Timeline", "Up to five dated events in order (date: what happened; ...), with their source.", 4, [
        _text("title", "", 40, "Title"), _text("events", "802: Jayavarman II crowned; 1113: Angkor Wat begun", 300, "Events (date: what; ...)", required=True),
        _text("source", "", 80, "Source"), _color(default="#B99A60")], place={"y": 0.42, "enter": "none", "exit": "fade"}),
    "DocumentExcerpt": _t("Document excerpt", "A short passage quoted from a document, with who wrote it and when.", 4, [
        _text("quote", "The walls are of stone, and very high.", 200, "Quoted passage", required=True),
        _text("source", "Zhou Daguan, The Customs of Cambodia", 80, "Source (author, title)", required=True),
        _text("date", "1297", 24, "Date"), _color(default="#B99A60")], place={"y": 0.42, "enter": "fade", "exit": "fade"}),
    # what the picture is (visual intelligence plan 2.2): archive, museum, context, illustrative; never a source it doesn't have
    "SourceLabel": _t("Source label", "Says what the picture is and where it's from: ARCHIVE, CONTEXT FOOTAGE, ILLUSTRATIVE...", 3, [
        _text("kind", "ARCHIVE", 24, "Label", required=True), _text("source", "", 80, "Source"),
        # just above History's captions (y 0.70), clear of a two-line scene headline at the top
        _color(default="#B99A60")], place={"y": 0.61, "enter": "fade", "exit": "fade"}),
    "Newspaper": _t("Newspaper clipping", "A headline from a real newspaper, with its masthead, date and source.", 4, [
        _text("masthead", "The Daily Chronicle", 40, "Newspaper", required=True), _text("date", "", 30, "Date"),
        _text("headline", "Headline as printed", 90, "Headline", required=True), _text("deck", "", 140, "Line under it"),
        _text("source", "Where you found it", 80, "Source (archive, link)", required=True), _color(default="#B99A60")],
        place={"y": 0.42, "enter": "fade", "exit": "fade"}),
    "SizeCompare": _t("Size comparison", "The subject's length next to a person (or a phone, under 40 cm).", 3.4, [
        _num("metres", 1.0, 0.005, 100, "Length (m)", 0.01), _text("shown", "1", 12, "As said", required=True),
        _text("unit", "metre", 16, "Unit")], fixed={"photo": ""}, place={"enter": "none", "exit": "none"}),
    # a whole-frame closing card over the footage (the Canva animal template); covers the captions' band, so give it
    # a stretch without narration, or the end
    "WildlifePoster": _t("Wildlife poster", "Torn paper over the footage, a badge, a huge headline, leaves and a line under it.", 4.5, [
        _text("badge", "Protect our", 24, "Badge"), _text("headline", "Wildlife", 16, "Headline", required=True),
        _text("body", "", 120, "Line under it"), _text("footer", "", 40, "Footer (handle, link)"), _color(),
        _color("paper", "#F4F1EA", "Paper colour")], place={"enter": "none", "exit": "fade"}),
    # the Wildlife Poster style pack's beat graphics (remotion/src/Paper.tsx, style_packs.py); props named as the
    # classic templates' (Fact, LowerThird, SplitCompare) so a script's Graphic: line maps straight onto them
    "PaperHook": _t("Paper hook", "Two torn rips, the subject's badge and the headline, in the top half.", 4, [
        _text("badge", "Cuttlefish", 24, "Badge"), _text("headline", "Faster than a blink", 60, "Headline", required=True),
        *_paper()], place={"enter": "none", "exit": "fade"}),
    "PaperQuestion": _t("Paper question", "The viewer's question on a torn paper note, with a ? sticker.", 3.5, [
        _text("question", "How does it change colour?", 110, "Question", required=True), *_paper()],
        place={"y": 0.3, "enter": "none", "exit": "fade"}),
    "PaperTag": _t("Paper species tag", "The subject's name (and Latin name) on a paper tag, with a leaf.", 3, [
        _text("title", "Common cuttlefish", 32, "Name", required=True), _text("subtitle", "Sepia officinalis", 48, "Line under it"),
        *_paper()], place={"y": 0.58, "enter": "none", "exit": "fade"}),
    "PaperBanner": _t("Paper banner", "What's at stake, in a few words, on a torn banner with a red marker line.", 3, [
        _text("text", "Seen = eaten", 28, "Text", required=True), *_paper()], place={"y": 0.32, "enter": "none", "exit": "fade"}),
    "PaperFact": _t("Paper fact sticker", "The number the voice says, on a torn paper sticker.", 3, [
        _text("shown", "0.2 s", 16, "Number", required=True), _text("unit", "to change colour", 24, "Unit"),
        _text("label", "", 40, "Line above"), _text("note", "", 40, "Note under it"), *_paper()],
        place={"y": 0.3, "enter": "none", "exit": "fade"}),
    "PaperSteps": _t("Paper steps card", "Up to five steps on a paper card; a title like \"4 retina layers | Humans: 1\" heads it.", 3.5, [
        _text("title", "", 60, "Title (side note after |)"), _text("steps", "Bend the wire; Hook the food; Pull it out", 240, "Steps", required=True),
        *_paper()], place={"y": 0.4, "enter": "none", "exit": "fade"}),
    "PaperMarker": _t("Marker circle", "A marker circle drawn round a detail, with a handwritten pointer.", 3, [
        _text("label", "watch the skin!", 28, "Label"), _num("spot_x", 0.5, 0, 1, "Detail across", 0.01),
        _num("spot_y", 0.4, 0, 1, "Detail down", 0.01), _num("size", 170, 60, 400, "Size", 5), *_paper()],
        place={"enter": "none", "exit": "fade"}),
    "PaperCompare": _t("Paper comparison", "Two things side by side on paper cards.", 3.5, [
        _text("title", "", 40, "Title"), _text("left_label", "Human eye", 24, "Left", required=True),
        _text("left_value", "3", 16, "Left value"), _text("right_label", "Cuttlefish", 24, "Right", required=True),
        _text("right_value", "1", 16, "Right value"), *_paper()], place={"y": 0.32, "enter": "none", "exit": "fade"}),
    "PaperClue": _t("Paper clue", "A small clue tag in the top corner: part of the answer.", 3, [
        _text("label", "Clue 1", 20, "Label"), _text("text", "Its skin can sense light", 60, "Clue", required=True), *_paper()],
        place={"enter": "none", "exit": "fade"}),
    "PaperAnswer": _t("Answered stamp", "A stamp slams down over the answer to the hook's question.", 3.5, [
        _text("stamp", "Answered", 16, "Stamp", required=True), _text("answer", "Its skin senses light", 80, "Answer"), *_paper()],
        place={"y": 0.32, "enter": "none", "exit": "fade"}),
    "PaperRip": _t("Paper rip", "A torn band sweeps across the cut into the next scene.", 0.8, [*_paper()],
        place={"enter": "none", "exit": "none"}),
    # the History Paper style pack (remotion/src/HistoryPaper.tsx): the Canva history pages in Hidden History Files'
    # palette; it uses PaperMarker and PaperRip in gold and parchment too
    "HistHook": _t("History hook page", "A case-file page with the title and a line drawing, that tears open onto the footage.", 4, [
        _text("header", "Dec 1900 · Flannan Isles", 40, "Date · place"), _text("headline", "The Lighthouse That Went Dark", 70, "Title", required=True),
        _text("tagline", "three men, gone", 40, "Handwritten line"), _text("stamp", "Case open", 24, "Stamp"),
        _text("drawing", "", 40, "Line drawing (file)"), *_history()], place={"enter": "none", "exit": "none"}),
    "HistQuestion": _t("History question", "The open question on a taped parchment note, with a ? seal.", 3.5, [
        _text("question", "Why was the clock stopped?", 110, "Question", required=True), *_history()],
        place={"y": 0.3, "enter": "none", "exit": "fade"}),
    "HistTag": _t("Place and date tag", "The place and the date on a parchment tag with a gold edge.", 3, [
        _text("title", "Eilean Mor", 32, "Place", required=True), _text("subtitle", "Flannan Isles · 1899", 48, "Region · date"),
        *_history()], place={"y": 0.58, "enter": "none", "exit": "fade"}),
    "HistBanner": _t("Red band", "What's at stake, in a few words, on a red band across the frame.", 3, [
        _text("text", "No signal for 11 days", 32, "Text", required=True), *_history()], place={"y": 0.32, "enter": "none", "exit": "fade"}),
    "HistEvidence": _t("Evidence card", "A figure the voice says on a file card, with its source (required).", 3.5, [
        _text("shown", "11", 16, "Figure", required=True), _text("unit", "days without a light", 32, "Unit"),
        _text("source", "Source needed", 80, "Source", required=True), *_history()], place={"y": 0.3, "enter": "none", "exit": "fade"}),
    "HistCompare": _t("Legend vs record", "Two things side by side on paper cards: the legend and the record.", 3.5, [
        _text("title", "", 40, "Title"), _text("left_label", "The legend", 24, "Left", required=True),
        _text("left_value", "", 60, "Left text"), _text("right_label", "The record", 24, "Right", required=True),
        _text("right_value", "", 60, "Right text"), *_history()], place={"y": 0.32, "enter": "none", "exit": "fade"}),
    "HistClue": _t("Evidence tag", "A small evidence tag in the top corner: part of the answer.", 3, [
        _text("label", "Evidence 1", 20, "Label"), _text("text", "One coat still hung inside", 60, "Text", required=True), *_history()],
        place={"enter": "none", "exit": "fade"}),
    "HistVerdict": _t("Verdict seal", "A red seal says how sure the answer is, the answer under it.", 3.5, [
        _choice("verdict", "Most likely", ["Solved", "Most likely", "Still unsolved", "Theory"], "How sure"),
        _text("answer", "A huge wave swept them away", 90, "Answer"), *_history()], place={"y": 0.4, "enter": "none", "exit": "fade"}),
    "HistEndCard": _t("History end card", "The case-file page on gold paper as the closing card; captions step aside.", 4.5, [
        _text("headline", "Discover the Files History Forgot", 70, "Title", required=True), _text("tagline", "follow for more", 40, "Handwritten line"),
        _text("handle", "", 40, "Handle"), _text("drawing", "", 40, "Line drawing (file)"), *_history()],
        place={"enter": "none", "exit": "none"}),
    # the tutorial packs (tutorial.py, remotion/src/Tutorial.tsx): placed on the detail a screen recording changes,
    # in fractions of the real frame; no shared placement (they sit where the detail is)
    "TutMark": _t("Tutorial mark", "A circle, box or arrow drawn on a detail of the recording, with a step label.", 2.2, _tut() + [
        _choice("shape", "circle", ["circle", "box", "arrow"], "Shape")]),
    "TutZoom": _t("Tutorial zoom", "The picture freezes and zooms into a detail, ringed, then zooms back out.", 2.4, _tut() + [
        _num("zoom", 2.2, 1.2, 4, "Zoom", 0.1)]),
}


FREEZES = {"Spotlight", "TutZoom"}  # graphics drawn over the frame where they start, frozen (timeline.graphic_clips)
# whole-frame cards that cover the caption band: no captions while one is on screen (pipeline, LivePreview.tsx)
FULL_CARDS = {"WildlifePoster", "HistEndCard"}
# graphics that draw the scene's headline themselves (and full cards): the captions' headline steps aside
OWN_HEADLINE = FULL_CARDS | {"PaperHook", "HistHook", "PaperSteps"}  # the steps card carries the scene's on-screen line


def card_windows(script, kinds: set[str] = FULL_CARDS) -> list[tuple[float, float]]:
    """(start, end) of every graphic of `kinds` the render draws (none when the graphics lane is off)."""
    lane = script.track("graphics")
    if lane.hidden or lane.mute:
        return []
    return [(c.start, c.start + c.duration) for c in script.clips if c.track == "graphics" and c.template in kinds]


def defaults(template: str) -> dict:
    return {f["key"]: f["default"] for f in TEMPLATES[template]["fields"]}


def validate(template: str, props: dict, version: int = 0) -> tuple[dict, list[str]]:
    """(props with defaults filled in, problems in plain words). Unknown keys are dropped; nothing is clamped."""
    t = TEMPLATES.get(template)
    if not t:
        return {}, [f"Unknown template '{template}'."]
    if version > t["version"]:
        return {}, [f"This {t['label']} was made by a newer version of the app (v{version}). Update the app."]
    out, errors = {}, []
    for f in t["fields"]:
        k, label, v = f["key"], f["label"], props.get(f["key"], f["default"])
        if f["type"] == "number":
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    errors.append(f"{label}: not a number.")
                    continue
            if not f["min"] <= v <= f["max"]:
                errors.append(f"{label}: {v:g} is outside {f['min']:g}-{f['max']:g}.")
        elif f["type"] == "choice":
            if v not in f["options"]:
                errors.append(f"{label}: '{v}' isn't one of {', '.join(f['options'])}.")
        elif f["type"] == "color":
            if not isinstance(v, str) or not HEX.fullmatch(v):
                errors.append(f"{label}: '{v}' isn't a colour like #FACC15.")
        else:
            v = "" if v is None else str(v)
            if f.get("required") and not v.strip():
                errors.append(f"{label} is empty.")
            elif shown_len(v) > f["max_len"]:
                errors.append(f"{label}: {shown_len(v)} characters, at most {f['max_len']}.")
        out[k] = v
    if template == "HistoryMap" and not errors:
        derived, errors = history_map(out)
        return {**out, **derived}, errors
    return {**out, **t["fixed"], **_derived(template, out), **_home(t)}, errors


def _home(t: dict) -> dict:
    """The template's default Across / Down: a long video's 16:9 design (remotion Wide.tsx) sits at its natural place
    there and moves by how far the graphic's own are from them."""
    d = {f["key"]: f["default"] for f in t["fields"] if f["key"] in ("at_x", "at_y")}
    return {"home": [d["at_x"], d["at_y"]]} if len(d) == 2 else {}


MARKER = re.compile(r"^(.+?)@\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)$")
SHAPES = ("Polygon", "MultiPolygon")


def history_map(props: dict) -> tuple[dict, list[str]]:
    """({points, region}, problems). A region is drawn only with its source link and date range: no geometry
    without a source (spec 8.2). Without a region the map honestly shows the places and route only."""
    points, errors = [], []
    for part in filter(None, (p.strip() for p in props["markers"].split(";"))):
        m = MARKER.match(part)
        if not m:
            errors.append(f"Places: '{part}' isn't 'name @ latitude, longitude'.")
            continue
        lat, lon = float(m.group(2)), float(m.group(3))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            errors.append(f"Places: {m.group(1).strip()} has no such latitude/longitude ({lat:g}, {lon:g}).")
        points.append({"label": m.group(1).strip(), "lat": lat, "lon": lon})
    if len(points) > 8:
        errors.append(f"Places: {len(points)} places, at most 8 (they must stay readable).")
    if props["route"] != "none" and len(points) < 2:
        errors.append("Route: it needs at least two places.")
    region = None
    if props["region_geojson"].strip():
        try:
            g = json.loads(props["region_geojson"])
            g = g.get("geometry", g) if g.get("type") == "Feature" else g
            if g.get("type") == "FeatureCollection":
                g = {"type": "GeometryCollection", "geometries": [f.get("geometry") or {} for f in g.get("features") or []]}
            shapes = g.get("geometries", [g]) if g.get("type") == "GeometryCollection" else [g]
            if not shapes or any(s.get("type") not in SHAPES or not s.get("coordinates") for s in shapes):
                errors.append("Region shape: only Polygon / MultiPolygon shapes can be drawn.")
            else:
                region = g
        except (ValueError, AttributeError):
            errors.append("Region shape: not valid GeoJSON.")
        if not re.match(r"https?://\S+$", props["region_source"].strip()):
            errors.append("Region source: a region needs the link to the source its shape comes from.")
        if not props["region_dates"].strip():
            errors.append("Region date range: say which years this shape shows.")
    return {"points": points, "region": region}, errors


def _derived(template: str, props: dict) -> dict:
    """Props the composition needs that follow from the others."""
    if template == "Fact":  # it counts up when the number is a whole one
        digits = str(props.get("shown", "")).replace(",", "")
        return {"value": int(digits) if digits.isdigit() else None, "unit": u if len(u := str(props.get("unit", ""))) <= 3 else u.upper()}  # "nm" (nanometres) isn't "NM" (nautical miles)
    if template == "Spotlight":
        return {"photo": ""}
    if "drawing" in props:  # the history pages' line drawing (drawings.py), by name in the props
        from . import drawings
        return {"drawing_url": drawings.url(str(props["drawing"]))}
    return {}


def preview_frame(template: str, seconds: float) -> int:
    """The frame a preview shows: everything in (titles, steps, the map zoomed), just before the exit starts
    (Placed.tsx and the templates take 7 frames to go out)."""
    return max(0, round(FPS * seconds) - 9)


# ---------- preview frames (remotion/still.mjs) ----------

STILLS = CACHE_DIR / "graphics"
_lock = threading.Lock()


def _bundle_dir(project: Path) -> Path:
    """The desktop app's prebuilt bundle, else src/ bundled once into the cache (again when the source changes)."""
    if (project / "bundle" / "index.html").is_file():
        return project / "bundle"
    h = hashlib.sha1()
    for f in sorted((project / "src").glob("*")):
        h.update(f.name.encode() + f.read_bytes())
    return CACHE_DIR / "remotion-bundle" / h.hexdigest()[:12]


LOOKS = {"kicker": "round", "rule": "square"}  # a channel's clean headline style -> its graphics' look


def house(style, lang: str, fallback_file: str = "") -> dict:
    """What every graphic of a project draws with besides its own props: the caption font (a data: URL; the
    language's `fallback_file` when the project has none) and, for a channel's clean look (the approved mockups),
    `look` ("round": Wildlife Facts, "square": Hidden History Files), the headline font and the caption text and
    keyword colours. A General project gets no look: its graphics draw as they always have."""
    from .shorts import motion
    from .styles import FONTS, font_path

    fonts = FONTS.get(lang, FONTS["en"])
    body = fonts.get(style.font, "") if style.font else fallback_file
    out = {"font": motion.font_url(font_path(body) if body else None)}
    if look := LOOKS.get(style.headline_style, ""):
        head = fonts.get(style.headline_font, "")
        tag = fonts.get(style.emphasis_font, "") if look == "square" else ""  # History's tags: its condensed face
        out |= {"tag_font": motion.font_url(font_path(tag))} if tag else {}
        out |= {"look": look, "title_font": motion.font_url(font_path(head) if head else None), "ink": style.color,
                "tag_color": style.keyword, "lang": lang}  # lang: no letter spacing, taller lines for Khmer
    return out


def still_key(template: str, props: dict, seconds: float, house: dict | None = None) -> str:
    from .shorts import motion

    v = TEMPLATES[template]["version"] if template in TEMPLATES else 0
    # the bundle's name changes with the Remotion source: a redesigned template gets new previews, not cached old ones
    bundle = _bundle_dir(motion.PROJECT)
    design = bundle.name
    if design == "bundle":  # the desktop app's prebuilt one keeps its name: an app update changes its date instead
        design += str((bundle / "index.html").stat().st_mtime_ns)
    return hashlib.sha1(json.dumps([template, v, props, round(seconds, 2), house or {}, design], sort_keys=True).encode()).hexdigest()[:20]


def render_stills(jobs: list[dict], house: dict | None = None, timeout: int = 300) -> dict[str, str]:
    """Preview PNGs for [{template, props (validated), seconds}], cached by everything that changes them.
    Returns {key: "" (made) or the reason it failed}; the PNG is STILLS/<key>.png. house: the project's (house())."""
    from .shorts import motion

    house = house or {}

    exe = motion.node()
    if not (motion.PROJECT / "node_modules").is_dir() or not exe:
        return {still_key(j["template"], j["props"], j["seconds"], house): "Remotion isn't installed (Node and `npm install`)" for j in jobs}
    STILLS.mkdir(parents=True, exist_ok=True)
    result, todo = {}, []
    for j in jobs:
        key = still_key(j["template"], j["props"], j["seconds"], house)
        if (STILLS / f"{key}.png").is_file():
            result[key] = ""
        elif key not in result:
            result[key] = "not made"
            todo.append({"id": j["template"], "frame": preview_frame(j["template"], j["seconds"]), "out": str(STILLS / f"{key}.png"),
                         "props": {**j["props"], **house, "seconds": j["seconds"]}, "key": key})
    if not todo:
        return result
    with _lock:  # one headless Chrome at a time
        spec = STILLS / f"jobs-{todo[0]['key']}.json"
        spec.write_text(json.dumps({"bundle": str(_bundle_dir(motion.PROJECT)), "stills": todo}), encoding="utf-8")
        try:
            out = subprocess.run([exe, str(motion.PROJECT / "still.mjs"), str(spec)], cwd=motion.PROJECT, stdin=subprocess.DEVNULL,
                                 capture_output=True, text=True, timeout=timeout)
            lines = out.stdout.splitlines()
            # the error line, not Node's closing "Node.js v22..." banner
            errs = [ln for ln in out.stderr.splitlines() if ln.strip() and not ln.startswith("Node.js v")]
            failed_all = out.returncode != 0 and (next((ln for ln in errs if "Error" in ln), errs[-1] if errs else "the renderer stopped").strip()[:200])
        except (OSError, subprocess.TimeoutExpired) as e:
            lines, failed_all = [], f"{type(e).__name__}"
        finally:
            spec.unlink(missing_ok=True)
    for t in todo:
        ok = (STILLS / f"{t['key']}.png").is_file()
        why = next((ln.split(t["out"], 1)[1].strip() for ln in lines if ln.startswith("failed ") and t["out"] in ln), "")
        result[t["key"]] = "" if ok else (why or failed_all or "no frame was made")
    return result
