"""Cut source.png into the avatar's layers: python build.py
The beak shapes move the artwork's own lower beak; the eyes get painted lids. Coordinates are for this picture only."""
import json
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).parent
N = 1080
img = cv2.resize(cv2.imread(str(HERE / "source.png")), (N, N), interpolation=cv2.INTER_AREA).astype(np.float32)
Y, X = np.mgrid[0:N, 0:N].astype(np.float32)
# outlines of the left and right eye
EYES = (((462, 200), (455, 187), (440, 183), (420, 188), (405, 202), (397, 228), (396, 248), (403, 258), (415, 259),
         (435, 252), (452, 238), (461, 220)),
        ((603, 208), (608, 192), (618, 184), (632, 185), (648, 196), (661, 215), (668, 236), (667, 252), (658, 258),
         (642, 252), (622, 243), (607, 228)))
# top edge of the lower beak
LIP_X = (441, 450, 465, 480, 500, 515, 527, 540, 555, 575, 600, 620)
LIP_Y = (290, 287, 281, 277, 276, 282, 288, 282, 277, 275, 278, 284)
CX = 531
# each wing: where it meets the belly, then round the outside; and the shoulder it swings from
WINGS = {"left": (((366, 470), (356, 505), (345, 540), (331, 565), (327, 600), (329, 650), (331, 700), (325, 735),
                   (313, 780), (300, 815), (225, 815), (225, 455)), (348, 496)),
         "right": (((702, 470), (709, 495), (722, 522), (738, 560), (750, 590), (755, 625), (757, 665), (755, 695),
                    (745, 735), (736, 765), (728, 790), (728, 830), (855, 830), (855, 455)), (722, 496))}
# what avatar.py needs to move the parts: neck pivot, middle and spread of the face, shoulders
RIG = {"neck": (535, 430), "face": (531, 245, 150, 120), "left": WINGS["left"][1], "right": WINGS["right"][1],
       "limits": {"left": 140, "right": 140}}  # further, a wing crosses its face
# how far the lower beak drops in px, and the half-width of the opening
MOUTHS = {"A": (-3, 90), "X": (0, 90), "B": (9, 90), "C": (25, 90), "D": (46, 90), "E": (30, 82), "F": (19, 72)}


def smooth(a, b, v):
    t = np.clip((v - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def save(name, bgr, alpha):
    out = np.dstack([np.clip(bgr, 0, 255), np.clip(alpha, 0, 1) * 255]).round().astype(np.uint8)
    out[out[..., 3] == 0] = 0  # no hidden colours: ten times smaller files
    cv2.imwrite(str(HERE / name), out)


def mix(a, b, t):
    return a + (b - a) * (t[..., None] if t.ndim == 2 else t)


def orange():
    hsv = cv2.cvtColor(img.astype(np.uint8), cv2.COLOR_BGR2HSV)
    return (hsv[..., 0] < 18) & (hsv[..., 1] > 130) & (hsv[..., 2] > 70)


def cutout():
    """Alpha of the bird: grabCut, then a guided filter along the outline so feather tips stay soft."""
    mask = np.full((N, N), cv2.GC_PR_BGD, np.uint8)
    mask[40:900, 250:830] = cv2.GC_PR_FGD
    mask[:35], mask[1030:], mask[:, :235], mask[:, 840:] = (cv2.GC_BGD,) * 4
    cv2.ellipse(mask, (535, 270), (165, 135), 0, 0, 360, cv2.GC_FGD, -1)
    cv2.ellipse(mask, (540, 640), (180, 210), 0, 0, 360, cv2.GC_FGD, -1)
    mask[orange()] = cv2.GC_FGD
    cv2.grabCut(img.astype(np.uint8), mask, None, np.zeros((1, 65)), np.zeros((1, 65)), 8, cv2.GC_INIT_WITH_MASK)
    fg = ((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)).astype(np.uint8)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(fg)
    fg = (labels == 1 + stats[1:, cv2.CC_STAT_AREA].argmax()).astype(np.uint8)
    outline, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    fg = cv2.drawContours(fg, outline, -1, 1, -1)  # no see-through holes between feathers
    core = cv2.GaussianBlur(cv2.erode(fg, np.ones((9, 9), np.uint8)).astype(np.float32), (0, 0), 1.5)
    fg = fg.astype(np.float32)
    guide, box = cv2.cvtColor(img / 255, cv2.COLOR_BGR2GRAY), lambda v: cv2.blur(v, (9, 9))
    mg, mf = box(guide), box(fg)
    a = (box(guide * fg) - mg * mf) / (box(guide * guide) - mg * mg + 1e-4)
    return np.maximum(core, smooth(0.12, 0.9, box(a) * guide + box(mf - a * mg)))


def mouth(drop, half):
    cols = np.arange(N)
    lip = np.interp(cols, LIP_X, LIP_Y).astype(np.float32)
    lip = cv2.GaussianBlur(lip[None], (0, 0), 2)[0]
    open_ = drop * np.clip(1 - ((cols - CX) / half) ** 2, 0, 1) ** 0.7
    open_ = cv2.GaussianBlur(open_[None].astype(np.float32), (0, 0), 2)[0]
    src = np.empty((N, N), np.float32)
    ys = np.arange(N, dtype=np.float32)
    for x in cols:  # everything under the lip moves down with the beak, fading out before the scarf
        src[:, x] = np.interp(ys, ys + open_[x] * (1 - smooth(338, 424, ys)), ys)
    jaw = cv2.remap(img, X, src, cv2.INTER_CUBIC)
    top = lip + open_
    depth = np.clip((Y - lip) / np.maximum(open_, 1), 0, 1)
    inside = mix(np.array([14, 8, 34], np.float32), np.array([40, 30, 118], np.float32), depth ** 1.4)
    tongue = 1 - smooth(0.75, 1.05, np.hypot((X - CX) / (half * 0.5), (Y - (280 + drop * 1.1)) / max(drop * 0.55, 1)))
    inside = mix(inside, np.array([98, 92, 210], np.float32) * (1 - 0.35 * depth[..., None]), tongue * 0.9)
    upper = mix(img, inside, np.clip(Y - lip + 0.5, 0, 1) * (open_ > 0.5))
    area = smooth(424, 436, X) * (1 - smooth(626, 638, X)) * smooth(262, 272, Y) * (1 - smooth(424, 432, Y))
    return mix(upper, jaw, np.clip(Y - top + 0.5, 0, 1)), area


def face(left, right, gaze=(0, 0)):
    """Each eye: (zoom, how much the upper lid covers 0..1, tilt: + lowers the inner corner). `gaze`: px the irises move."""
    out, area = img.copy(), np.zeros((N, N), np.float32)
    for outline, (zoom, cover, tilt), inner in zip(EYES, (left, right), (1, -1)):
        pts = np.array(outline, np.float32)
        cx, cy = (pts.min(0) + pts.max(0)) / 2
        rx, ry = (pts.max(0) - pts.min(0)) / 2
        u, v = (X - cx) / rx, (Y - cy) / ry
        r = np.hypot(u, v)
        inside = np.zeros((N, N), np.uint8)
        cv2.fillPoly(inside, [pts.astype(np.int32)], 1)
        w = smooth(0, 17, cv2.distanceTransform(inside, cv2.DIST_L2, 5))  # the eye's rim stays where it is
        out = cv2.remap(out, X - gaze[0] * w, Y - gaze[1] * w, cv2.INTER_CUBIC)
        k = 1 + (1 / zoom - 1) * (1 - smooth(1.0, 1.5, r))
        out = cv2.remap(out, cx + (X - cx) * k, cy + (Y - cy) * k, cv2.INTER_CUBIC)
        # inside the beak the picture belongs to the mouth layer
        area = np.maximum(area, (1 - smooth(1.45, 1.6, r)) * (1 - smooth(262, 272, Y) * (np.abs(X - CX) < 100)))
        if not cover:
            continue
        ball = np.zeros((N * 4, N * 4), np.uint8)
        cv2.fillPoly(ball, [np.round((pts - (cx, cy)) * 1.05 * 4 + (cx * 4, cy * 4)).astype(np.int32)], 255)
        ball = cv2.GaussianBlur(cv2.resize(ball, (N, N), interpolation=cv2.INTER_AREA).astype(np.float32) / 255, (0, 0), 0.8)
        edge = -1.05 + 2.1 * cover + (cover - 0.3) * 0.4 * (1 - u * u) + tilt * u * inner
        shut = cover > 0.6
        lid = ball if shut else ball * (1 - smooth(edge - 0.03, edge + 0.03, v))
        light = 58 + 46 * np.exp(-((v + 0.3) ** 2 / 0.25 + u * u / 0.5)) - 10 * u * u
        out = mix(out, np.zeros(3, np.float32), ball * np.exp(-np.clip(v - edge, 0, None) * 5) * 0.55)
        out = mix(out, light[..., None] * np.array([1.18, 1.0, 0.92], np.float32), lid)
        out = mix(out, np.full(3, 12, np.float32), ball * np.exp(-((v - edge) / 0.06) ** 2) * (1 if shut else 0.8))
    return out, area


def main():
    alpha = cutout()
    hsv = cv2.cvtColor(img.astype(np.uint8), cv2.COLOR_BGR2HSV)  # looser than orange(): the scarf's dark edge counts
    scarf = ((hsv[..., 0] < 22) & (hsv[..., 1] > 85) & (hsv[..., 2] > 45) & (Y > 392) & (Y < 890)).astype(np.uint8)
    scarf = cv2.morphologyEx(scarf, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    scarf = cv2.morphologyEx(scarf, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    knot = scarf * (Y < 560)
    top = np.where(knot.any(0), knot.argmax(0), 450).astype(np.float32)
    top = cv2.erode(cv2.medianBlur(top[None], 5), np.ones((1, 13), np.uint8))  # the highest scarf point nearby
    top = cv2.GaussianBlur(top, (0, 0), 2)[0]
    # the scarf is drawn last, over the head and the wings; the head's dark neck is stretched down behind it
    save("front.png", img, alpha * cv2.GaussianBlur(scarf.astype(np.float32), (0, 0), 1))
    above = 1 - smooth(top - 10, top - 2, Y)
    tuck = np.clip(top - 14 - np.clip(Y - top + 14, 0, None) * 0.5, 0, N)
    neck = cv2.remap(img, X, np.where(Y > top - 14, tuck, Y).astype(np.float32), cv2.INTER_LINEAR)
    under = (np.abs(X - 535) < 150) * (1 - smooth(top + 22, top + 30, Y))
    save("head.png", neck, np.maximum(alpha * above, np.minimum(alpha, under)))
    wings = np.zeros((N, N), np.float32)
    for side, (outline, _) in WINGS.items():
        shape = np.zeros((N, N), np.uint8)
        cv2.fillPoly(shape, [np.array(outline, np.int32)], 255)
        shape = cv2.GaussianBlur(shape.astype(np.float32) / 255, (0, 0), 1)
        save(f"wing_{side}.png", img, alpha * shape * (1 - cv2.dilate(scarf, np.ones((3, 3), np.uint8))))
        wings = np.maximum(wings, shape)
    # behind the wings the belly goes on a little, painted from its edge
    hidden = (wings > 0.02).astype(np.uint8)
    belly = cv2.inpaint(np.clip(img, 0, 255).astype(np.uint8), cv2.dilate(hidden, np.ones((7, 7), np.uint8))
                        & (1 - scarf), 5, cv2.INPAINT_TELEA).astype(np.float32)
    belly = mix(img, belly, cv2.GaussianBlur(cv2.dilate(hidden, np.ones((5, 5), np.uint8)).astype(np.float32), (0, 0), 1))
    reach = cv2.distanceTransform(hidden, cv2.DIST_L2, 5)
    save("body.png", belly, alpha * smooth(top - 34, top - 24, Y) * (1 - smooth(7, 10, reach)))
    for name, (drop, half) in MOUTHS.items():
        bgr, area = mouth(drop, half)
        save(f"mouth/{name}.png", bgr, area * above)
    looks = {"neutral": ((1, 0, 0),) * 2, "curious": ((1, 0, 0), (1.2, 0, 0)), "surprised": ((1.2, 0, 0),) * 2,
             "serious": ((1, .27, .22),) * 2}
    for name, eyes in looks.items():
        for look, gaze in {"": (0, 0), "_left": (-10, 1), "_right": (8, 1), "_up": (-2, -6)}.items():
            save(f"face/{name}{look}.png", *face(*eyes, gaze))
    save("face/blink.png", *face(*((1, .68, -.3),) * 2))
    save("face/blink_half.png", *face(*((1, .42, -.12),) * 2))
    (HERE / "rig.json").write_text(json.dumps(RIG), "utf-8")
    # the still the editor's preview shows
    from PIL import Image

    still = Image.open(HERE / "body.png").convert("RGBA")
    for name in ("head", "face/neutral", "mouth/X", "wing_left", "wing_right", "front"):
        still.alpha_composite(Image.open(HERE / f"{name}.png").convert("RGBA"))
    still.resize((720, 720)).save(HERE.parents[2] / "frontend" / "public" / "host-jackdaw.webp", quality=88)


if __name__ == "__main__":
    main()
