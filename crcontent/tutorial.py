"""Tutorial style packs: point at what changes in a screen recording (or any how-to clip).

Each scene's video is sampled a few times a second (OpenCV, local, free). Where a small part of the picture changes
(a click, a menu opening, a field filling in) that's a step: the app marks it just before it happens. A big change
(a new screen, a scroll, a cut) is not a step and gets nothing. What the mark is depends on the detail's size: a tiny
one is zoomed into (the frame freezes and zooms, TutZoom), a wide or tall one (a row, a field, a toolbar) gets a box,
the rest a circle or an arrow in turn (TutMark). Labels count the steps.

Same contract as style_packs.propose: nothing is applied here; the editor shows the proposals per scene and applies
the ticked ones as clips with origin "pack". Positions are fractions of the rendered frame: the detail's place in the
clip, mapped through the scene's layout (fill crops, fit letterboxes).
"""
from pathlib import Path

from . import edit_director as ed
from .config import ROOT

PACKS = {
    "tutorial_clean": {"label": "Tutorial Clean", "accent": "#3B82F6", "look": "clean"},
    "tutorial_marker": {"label": "Tutorial Marker", "accent": "#EF2B2B", "look": "marker"},
}
STEP_FPS = 4          # samples a second
DIFF = 28             # grey-level change that counts (0-255)
MIN_SHARE = 0.0015    # less of the picture than this changing is noise (a cursor, compression)
MAX_SHARE = 0.25      # more is a new screen or a scroll, not a step
TINY = 0.012          # a detail smaller than this share of the frame is zoomed into
GAP = 2.6             # seconds between two marks
LEAD = 0.35           # the mark is on screen this long before the change
MARK_SEC, ZOOM_SEC = 2.2, 2.4


def find_steps(video: Path, start: float = 0.0, seconds: float = 1e9) -> tuple[list[dict], tuple[int, int]]:
    """The changes in video[start, start + seconds]: [{t (seconds into the clip), x, y, w, h (fractions of the clip,
    the box's centre and size), share}], and the clip's (width, height)."""
    import cv2

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return [], (0, 0)
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    end = min(start + seconds, (cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0) / (cap.get(cv2.CAP_PROP_FPS) or 30) or 1e9)
    small = (320, max(1, round(320 * H / max(W, 1))))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
    out, prev, t = [], None, start
    while t <= end:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            break
        grey = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(frame, small), cv2.COLOR_BGR2GRAY), (3, 3), 0)
        if prev is not None:
            mask = cv2.dilate((cv2.absdiff(grey, prev) > DIFF).astype("uint8"), kernel)
            share = float(mask.mean())
            if MIN_SHARE <= share <= MAX_SHARE:
                n, _, stats, _ = cv2.connectedComponentsWithStats(mask)
                if n > 1:  # the biggest changed patch is the step; the rest is cursor and noise
                    x, y, w, h, _ = stats[1 + int(stats[1:, 4].argmax())]
                    sw, sh = small
                    out.append({"t": round(t, 2), "x": (x + w / 2) / sw, "y": (y + h / 2) / sh, "w": w / sw, "h": h / sh,
                                "share": share})
        prev, t = grey, t + 1 / STEP_FPS
    cap.release()
    return out, (W, H)


def to_frame(x: float, y: float, w: float, h: float, clip: tuple[int, int], frame: tuple[int, int], layout: str):
    """A box in the clip (fractions) -> the same box in the rendered frame, or None when the crop cuts it off.
    shortcut: ignores a fill crop's subject focus (render._cover's `focus`), centre crop assumed; fine for recordings."""
    (cw, ch), (fw, fh) = clip, frame
    s = (max if layout == "fill" else min)(fw / cw, fh / ch)
    ox, oy = (fw - cw * s) / 2, (fh - ch * s) / 2
    fx, fy = (x * cw * s + ox) / fw, (y * ch * s + oy) / fh
    if not (0.03 < fx < 0.97 and 0.03 < fy < 0.97):
        return None
    return fx, fy, w * cw * s / fw, h * ch * s / fh


def pick_marks(steps: list[dict], gap: float = GAP) -> list[dict]:
    """The clearest step in each stretch of `gap` seconds: a burst of changes (a menu animating open) is one step."""
    keep: list[dict] = []
    for s in sorted(steps, key=lambda s: -s["share"]):
        if all(abs(s["t"] - k["t"]) >= gap for k in keep):
            keep.append(s)
    return sorted(keep, key=lambda s: s["t"])


def shape_for(w: float, h: float, k: int) -> str:
    if w * h < TINY:
        return "zoom"
    if w > 2.5 * h or h > 2.5 * w:
        return "box"
    return ("circle", "arrow")[k % 2]


def propose(script, lengths: list[float], pack: str = "tutorial_clean", wide: bool = False,
            status=lambda text, frac=None: None) -> dict:
    # wide: a 16:9 frame (a long video, or a Short of landscape uploads: pipeline.script_aspect)
    """{beats, decisions, gaps, notes} in style_packs.propose's shape: one row per scene, a mark per step found."""
    look = PACKS[pack]
    frame = (1920, 1080) if wide else (1080, 1920)
    lengths = [*lengths, *[0.0] * len(script.scenes)][: len(script.scenes)]
    if not sum(lengths):
        return {"beats": [], "decisions": [], "gaps": [], "notes": ["Make the voiceover first: the marks are timed on it."]}
    taken = [(c.start, c.start + c.duration) for c in script.clips if c.track == "graphics" and c.origin != "pack"]
    rows, decisions, step, s0 = [], [], 0, 0.0
    for i, (sc, L) in enumerate(zip(script.scenes, lengths)):
        status(f"Scanning scene {i + 1} of {len(lengths)}'s video for steps", i / len(lengths))
        row = {"scene": i, "phase": "", "role": "steps", "tension": 0, "source": "video", "gets": "", "skipped": ""}
        rows.append(row)
        video = ROOT / sc.media if sc.media else None
        if not video or not video.is_file() or video.suffix.lower() not in {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}:
            row["skipped"] = "no video clip chosen for this scene"
        elif sc.layout == "split":
            row["skipped"] = "a split layout: marks only follow a full-frame clip"
        else:
            speed = sc.speed or 1
            steps, clip = find_steps(video, sc.media_start, L * speed)
            got, cropped = [], 0
            for st in pick_marks(steps):
                at = s0 + (st["t"] - sc.media_start) / speed - LEAD
                box = to_frame(st["x"], st["y"], st["w"], st["h"], clip, frame, sc.layout)
                if box is None:
                    cropped += 1
                    continue
                shape = shape_for(box[2], box[3], len(got))
                sec = ZOOM_SEC if shape == "zoom" else MARK_SEC
                at = max(s0, at)
                if at + 1 > s0 + L or any(a < at + sec and at < b for a, b in taken):
                    continue
                step += 1
                props = {"spot_x": round(box[0], 3), "spot_y": round(box[1], 3), "box_w": round(box[2], 3),
                         "box_h": round(box[3], 3), "label": f"Step {step}", "look": look["look"], "accent": look["accent"]}
                d = (ed._graphic("TutZoom", at, min(sec, s0 + L - at), props, i, "A small detail changes here: zoom in on it.")
                     if shape == "zoom" else
                     ed._graphic("TutMark", at, min(sec, s0 + L - at), {**props, "shape": shape}, i,
                                 f"The picture changes here: a {shape} points it out."))
                if d:
                    decisions.append(d)
                    taken.append((at, at + sec))
                    got.append(shape)
            row["gets"] = ", ".join(f"{got.count(s)} {s}{'s' if got.count(s) > 1 else ''}" for s in dict.fromkeys(got))
            if not got:
                row["skipped"] = ("the steps are outside the cropped frame: try the Fit layout" if cropped
                                  else "nothing small changes on screen here")
        s0 += L
    for k, d in enumerate(decisions):
        d["id"] = f"p{k + 1}"
    return {"beats": rows, "decisions": decisions, "gaps": [],
            "notes": ["Screen recordings read best with the Fit layout: the whole screen stays in the frame."]}
