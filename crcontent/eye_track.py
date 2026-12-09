"""Eye tracking for fill crops: the crop follows the subject through a shot (subject tracking), and each shot opens
with its subject where the last shot left the viewer's eye, easing to its own framing (eye trace across the cut).

Local and free: OpenCV template matching, seeded by Gemini's focus point when the clip has one, else a face, else
the saliency peak (highlights.covers._subject)."""
from __future__ import annotations

from pathlib import Path

STEP = 0.5        # seconds between tracked samples
EASE = 0.8        # seconds an eye-trace opening takes to settle into the shot's own framing
WIDTH = 320       # frames are tracked at this width
MIN_MATCH = 0.5   # a weaker template match counts as lost: the crop holds still
STILL = 0.03      # moves smaller than this (fraction of the picture) are jitter, not the subject moving


def track(path: Path, start: float, length: float, speed: float = 1.0,
          anchor: tuple[float, float] | None = None) -> list[tuple[float, float, float]]:
    """[(t, x, y)]: where the subject is (fractions of the source picture) t seconds into the shot; [] when the
    clip can't be read. `anchor`: where it is (fractions), else found on the shot's first frame."""
    try:
        import cv2
    except ImportError:
        return []
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return []
    frames = []
    times = [k * STEP for k in range(int(length / STEP) + 1)]
    if length - times[-1] > 0.05:
        times.append(length)
    try:
        for t in times:
            cap.set(cv2.CAP_PROP_POS_MSEC, (start + t * speed) * 1000)
            ok, bgr = cap.read()
            if not ok:
                break  # past the clip's end (a looped clip): the last place holds
            h, w = bgr.shape[:2]
            frames.append((t, cv2.cvtColor(cv2.resize(bgr, (WIDTH, round(h * WIDTH / w))), cv2.COLOR_BGR2GRAY)))
    finally:
        cap.release()
    if not frames:
        return []
    gray = frames[0][1]
    h, w = gray.shape
    if anchor is None:
        from .highlights.covers import _subject
        from .highlights.visual import faces

        found = faces(gray)
        anchor = _subject(gray, found[0] if found else None)
    # shortcut: the anchor (Gemini looks at one frame of the whole file) is taken to hold on the shot's first frame;
    # upgrade to a detector per sample if tracking starts on the wrong thing too often
    half = max(w // 12, 8)
    x, y = anchor[0] * w, anchor[1] * h

    def patch(g, cx, cy):
        cx, cy = int(min(max(cx, half), w - half)), int(min(max(cy, half), h - half))
        return g[cy - half:cy + half, cx - half:cx + half]

    template, raw = patch(gray, x, y), [(0.0, x, y)]
    reach = w // 5
    for t, g in frames[1:]:
        x0, y0 = int(max(x - half - reach, 0)), int(max(y - half - reach, 0))
        area = g[y0:int(min(y + half + reach, h)), x0:int(min(x + half + reach, w))]
        if area.shape[0] > template.shape[0] and area.shape[1] > template.shape[1]:
            _, score, _, (mx, my) = cv2.minMaxLoc(cv2.matchTemplate(area, template, cv2.TM_CCOEFF_NORMED))
            if score >= MIN_MATCH:
                x, y = x0 + mx + half, y0 + my + half
                template = patch(g, x, y)  # follow the subject as it turns and changes shape
        raw.append((t, x, y))
    return smooth([(t, min(max(px / w, 0.0), 1.0), min(max(py / h, 0.0), 1.0)) for t, px, py in raw])


def smooth(points: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    """A 3-sample average, then small moves held still, so the crop glides instead of jittering."""
    # a centred average (one-sided at the ends would lag a moving subject, so the last point stays as found)
    avg = [(t, *(sum(p[i] for p in points[k - 1:k + 2]) / 3 for i in (1, 2))) if 0 < k < len(points) - 1
           else points[k] for k, (t, _, _) in enumerate(points)]
    out = [points[0]]  # the first stays exact: a Short's loop tail ends on the hook's untracked first frame
    for t, x, y in avg[1:]:
        _, lx, ly = out[-1]
        out.append((t, x if abs(x - lx) > STILL else lx, y if abs(y - ly) > STILL else ly))
    return out


def framing(points: list[tuple[float, float, float]], src: tuple[int, int], size: tuple[int, int],
            enter: tuple[float, float] | None = None) -> tuple[list[tuple[float, float, float]], tuple[float, float]]:
    """(crop centres [(t, x, y)] as fractions of the source, where the subject ends on screen as fractions of the
    frame) for a cover crop of `src` into `size` that keeps the subject centred, kept inside the picture. `enter`:
    where the eye was at the end of the last shot: the shot opens with its subject there and eases to centre."""
    s = max(size[0] / src[0], size[1] / src[1])
    scaled = (src[0] * s, src[1] * s)
    crops, screen = [], (0.5, 0.5)
    for t, *subject in points:
        k = min(t / EASE, 1.0) if enter else 1.0
        centre, on_screen = [], []
        for n, f, frame, e in zip(scaled, subject, size, enter or (0.5, 0.5)):
            aim = e * (1 - k) + 0.5 * k
            crop = min(max(n * f - aim * frame, 0.0), n - frame)
            centre.append((crop + frame / 2) / n)
            on_screen.append((n * f - crop) / frame)
        crops.append((t, *centre))
        screen = (round(on_screen[0], 3), round(on_screen[1], 3))
    return crops, screen


def expr(points: list[tuple[float, float, float]], axis: int) -> str:
    """An ffmpeg expression in t: the points' value on `axis` (1 = x, 2 = y), straight lines between them."""
    out = f"{points[-1][axis]:.4f}"
    for a, b in reversed(list(zip(points, points[1:]))):
        out = (f"if(lt(t,{b[0]:.3f}),{a[axis]:.4f}+{b[axis] - a[axis]:.4f}*(t-{a[0]:.3f})/{b[0] - a[0]:.3f},"
               f"{out})")
    return out
