"""Cut source.png into the raven's layers: python build.py
The lower beak turns around the corner of the mouth; the eye is painted. Coordinates are for this picture only."""
import json
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).parent
N = 1080
raw = cv2.resize(cv2.imread(str(HERE / "source.png")), (N, N), interpolation=cv2.INTER_AREA).astype(np.float32)
Y, X = np.mgrid[0:N, 0:N].astype(np.float32)
EYE, EYE_R = (479, 137), (27, 28)
CORNER, TIP = (491, 186), (624, 207)  # of the mouth: where the lower beak turns, and where it ends
# the lower edge of the upper beak, from the corner to the tip; and the lower beak's outline
RIM = ((487, 178), (505, 177), (522, 176), (542, 177), (560, 181), (580, 189), (604, 200), (626, 209))
LOWER = ((494, 197), (504, 190), (515, 185), (535, 183), (555, 183), (570, 185), (586, 190), (604, 199), (623, 208),
         (616, 213), (607, 218), (597, 230), (586, 238), (565, 242), (545, 233), (525, 220), (508, 208))
# each wing with the cape over it: from under the shoulder, down along the body, round the outside
WINGS = {"left": (((420, 440), (412, 497), (396, 530), (389, 600), (383, 690), (376, 830), (330, 900), (120, 930), (120, 780),
                   (285, 440), (350, 405)), (395, 440)),
         "right": (((675, 440), (676, 510), (680, 600), (688, 690), (690, 760), (690, 830), (760, 830), (960, 790), (960, 660),
                    (760, 430), (715, 400)), (700, 455))}
# the cape that stays on the shoulders ends here (its lines are extended upwards): (outer end, inner end)
CUTS = (((300, 440), (425, 497)), ((748, 425), (672, 512)))
RIG = {"neck": (520, 330), "face": (540, 160, 110, 95), "left": WINGS["left"][1], "right": WINGS["right"][1],
       "reach": (0.2, 0.42), "limits": {"turn": 16, "left": 115, "right": 130}}  # its wings are half raised already, and the left one would leave the picture
MOUTHS = {"A": -3, "X": 0, "B": 5, "C": 12, "D": 20, "E": 14, "F": 8}  # degrees the lower beak opens


def smooth(a, b, v):
    t = np.clip((v - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * (t[..., None] if t.ndim == 2 else t)


def shape(points, soft=0.8):
    big = np.zeros((N * 2, N * 2), np.uint8)
    cv2.fillPoly(big, [np.round(np.float32(points) * 2).astype(np.int32)], 255)
    return cv2.GaussianBlur(cv2.resize(big, (N, N), interpolation=cv2.INTER_AREA).astype(np.float32) / 255, (0, 0), soft)


def save(name, bgr, alpha):
    out = np.dstack([np.clip(bgr, 0, 255), np.clip(alpha, 0, 1) * 255]).round().astype(np.uint8)
    out[out[..., 3] == 0] = 0  # no hidden colours: ten times smaller files
    cv2.imwrite(str(HERE / name), out)


def cutout():
    """Alpha of the bird: it is dark or golden, the studio behind it is light and grey."""
    hsv = cv2.cvtColor(raw.astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.float32)
    sure = (hsv[..., 2] < 80) | ((hsv[..., 1] > 95) & (hsv[..., 0] < 28))
    mask = np.where(sure, cv2.GC_PR_FGD, cv2.GC_PR_BGD).astype(np.uint8)
    mask[cv2.erode(sure.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0] = cv2.GC_FGD
    mask[(cv2.dilate(sure.astype(np.uint8), np.ones((25, 25), np.uint8)) == 0)] = cv2.GC_BGD
    cv2.ellipse(mask, (520, 160), (95, 100), 0, 0, 360, cv2.GC_FGD, -1)
    cv2.grabCut(raw.astype(np.uint8), mask, None, np.zeros((1, 65)), np.zeros((1, 65)), 5, cv2.GC_INIT_WITH_MASK)
    fg = ((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)).astype(np.uint8)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(fg)
    fg = (labels == 1 + stats[1:, cv2.CC_STAT_AREA].argmax()).astype(np.uint8)
    holes, hl, hs, _ = cv2.connectedComponentsWithStats(1 - fg)
    for k in range(1, holes):  # specks inside the bird, not the light between its feathers and legs
        if hs[k, cv2.CC_STAT_AREA] < 250:
            fg[hl == k] = 1
    return smooth(0.25, 0.85, cv2.GaussianBlur(fg.astype(np.float32), (0, 0), 1.3))


def eye(zoom, cover, tilt, gaze=(0, 0)):
    """zoom; how much the upper lid covers 0..1; tilt: + lowers the side by the beak; `gaze`: px the pupil moves."""
    rx, ry = EYE_R[0] * zoom, EYE_R[1] * zoom
    u, v = (X - EYE[0]) / rx, (Y - EYE[1]) / ry
    r = np.hypot(u, v)
    disc = lambda size, soft=0.05: 1 - smooth(size - soft, size + soft, r)
    out = mix(img, np.float32((26, 20, 18)), disc(1.17, 0.08))
    iris = mix(np.float32((70, 190, 250)), np.float32((14, 84, 176)), smooth(0.25, 1.0, r))
    iris = iris * (0.78 + 0.32 * smooth(-0.9, 0.9, v))[..., None]  # lighter below, as light falls through it
    out = mix(out, iris, disc(0.98))
    p = np.hypot(X - EYE[0] - 4 - gaze[0], Y - EYE[1] - gaze[1]) / (EYE_R[0] * (0.5 if zoom <= 1.1 else 0.46) * zoom)
    out = mix(out, np.float32((12, 8, 8)), (1 - smooth(0.9, 1.05, p)) * disc(0.98))
    for dx, dy, size, power in ((-7, -9, 6.5, 1), (9, 10, 3, .55)):
        out = mix(out, np.float32((255, 252, 248)), (1 - smooth(0.75, 1.1, np.hypot(X - EYE[0] - dx, Y - EYE[1] - dy) / size)) * power)
    if cover:
        edge = -1.1 + 2.2 * cover + (cover - 0.3) * 0.4 * (1 - u * u) + tilt * u
        shut = cover > 0.6
        lid = disc(1.08) if shut else disc(1.08) * (1 - smooth(edge - 0.04, edge + 0.04, v))
        light = 62 + 40 * np.exp(-((v + 0.3) ** 2 / 0.25 + u * u / 0.5))
        out = mix(out, light[..., None] * np.float32((1.15, 1.0, 0.95)), lid)
        out = mix(out, np.full(3, 10, np.float32), disc(1.08) * np.exp(-((v - edge) / 0.07) ** 2))
    return out, 1 - smooth(1.35, 1.5, np.hypot((X - EYE[0]) / EYE_R[0], (Y - EYE[1]) / EYE_R[1]) / 1.12)


def mouth(angle):
    turn = cv2.getRotationMatrix2D(CORNER, -angle, 1)
    place = lambda pts: (np.float32(pts) @ turn[:, :2].T + turn[:, 2]).astype(np.float32)
    under = cv2.warpAffine(img, np.float32([[1, 0, 0], [0, 1, -62]]), (N, N))  # throat feathers where the beak was
    was = cv2.dilate(shape(LOWER), np.ones((7, 7), np.uint8))
    out = mix(img, under * 0.8, cv2.GaussianBlur(was, (0, 0), 1.5))
    beak = shape(LOWER, 0.7)
    moved = cv2.warpAffine(img, turn, (N, N), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    beak = cv2.warpAffine(beak, turn, (N, N))
    out = out * (1 - 0.45 * cv2.GaussianBlur(np.roll(beak, 9, 0), (0, 0), 6) * (1 - beak))[..., None]  # its shadow
    if angle > 0:
        edge = place(LOWER[:9])
        bow = (np.float32(RIM[-1]) + edge[-1]) / 2 - (22, 0)  # between the two tips the opening curves inwards
        gape = shape([*RIM, tuple(bow), *edge[::-1]])
        depth = np.clip(np.hypot(X - CORNER[0], Y - CORNER[1]) / 135, 0, 1)
        inside = mix(np.float32((16, 10, 38)), np.float32((44, 36, 120)), depth)
        a = np.deg2rad(angle * 0.72 + 9)
        along, across = (X - CORNER[0]) * np.cos(a) + (Y - CORNER[1]) * np.sin(a), (Y - CORNER[1]) * np.cos(a) - (X - CORNER[0]) * np.sin(a)
        tongue = 1 - smooth(0.85, 1.05, np.hypot((along - 58) / 44, across / max(angle * 0.55, 1)))
        out = mix(out, mix(inside, np.float32((96, 90, 205)), tongue * 0.9), gape)
    out = mix(out, moved * (1 - 0.006 * max(angle, 0)), beak)
    upper = shape([*RIM, (634, 190), (630, 165), (590, 160), (520, 165), (495, 170)], 0.7)
    out = mix(out, img, upper)
    area = shape([(484, 172), (560, 166), (632, 190), (633, 214), (626, 262), (590, 292), (540, 278), (500, 236), (482, 200)], 4)
    return out, area


alpha = cutout()
# a black bird on dark footage: lifted shadows, and a cool light along its outline
img = 255 * (raw / 255) ** 0.76
rim = np.clip(alpha - cv2.GaussianBlur(alpha, (0, 0), 7), 0, 1) * 1.3 * (1 - smooth(780, 860, Y))
img = np.clip(img + rim[..., None] * np.float32((150, 146, 118)), 0, 255)


def main():
    hsv = cv2.cvtColor(raw.astype(np.uint8), cv2.COLOR_BGR2HSV)
    cape = ((hsv[..., 0] < 20) & (hsv[..., 1] > 70) & (hsv[..., 2] > 28) & (Y > 255) & (Y < 525) & (X > 270)).astype(np.uint8)
    cape = cv2.morphologyEx(cape, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    cape = cv2.morphologyEx(cape, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    _, labels, stats, _ = cv2.connectedComponentsWithStats(cape)
    cape = (labels == 1 + stats[1:, cv2.CC_STAT_AREA].argmax()).astype(np.uint8)
    top = np.where(cape.any(0), cape.argmax(0), 300).astype(np.float32)
    top[:385], top[628:] = top[385], top[627]
    top = cv2.GaussianBlur(cv2.erode(cv2.medianBlur(top[None], 5), np.ones((1, 9), np.uint8)), (0, 0), 2)[0]
    stays = np.ones((N, N), np.float32)
    for sign, ((ax, ay), (bx, by)) in zip((1, -1), CUTS):  # above the cut, or on the body's side of it
        side = ((bx - ax) * (Y - ay) - (by - ay) * (X - ax)) / np.hypot(bx - ax, by - ay) * sign
        stays = np.minimum(stays, np.maximum(1 - smooth(-3, 3, side), smooth(bx - 3, bx + 3, X) if sign > 0 else 1 - smooth(bx - 3, bx + 3, X)))
    # the cape is drawn last, over the head and the wings; the neck is stretched down behind it
    save("front.png", img, alpha * cv2.GaussianBlur(cape.astype(np.float32), (0, 0), 1) * stays)
    own = 1 - smooth(621, 627, X) * smooth(262, 276, Y)  # right of the neck is the dark inside of the cape
    above = (1 - smooth(top - 6, top, Y)) * own
    tuck = np.where(Y > top - 12, np.clip(top - 12 - (Y - top + 12) * 0.5, 0, N), Y).astype(np.float32)
    under = (np.abs(X - 510) < 112) * (1 - smooth(top + 26, top + 34, Y)) * own
    save("head.png", cv2.remap(img, X, tuck, cv2.INTER_LINEAR), np.maximum(alpha * above, np.minimum(alpha, under)))
    wings = np.zeros((N, N), np.float32)
    for side, (outline, _) in WINGS.items():
        wing = shape(outline, 1.2)
        save(f"wing_{side}.png", img, alpha * wing)
        wings = np.maximum(wings, wing)
    hidden = (wings > 0.02).astype(np.uint8)
    # behind a raised wing its inner feathers are still there, in shadow, ending in a soft edge
    reach = cv2.distanceTransform(hidden, cv2.DIST_L2, 5)
    ragged = (34 + 5 * np.sin(Y / 31) + 3 * np.sin(Y / 13 + 1)) * ((X > 335) & (X < 745))
    shade = 1 - 0.5 * smooth(0, 30, reach)
    save("body.png", img * shade[..., None], alpha * np.maximum(smooth(top - 4, top + 4, Y), 1 - own) * (1 - smooth(ragged - 9, ragged + 1, reach)))
    for name, angle in MOUTHS.items():
        bgr, area = mouth(angle)
        save(f"mouth/{name}.png", bgr, np.minimum(area, alpha) * above)
    looks = {"neutral": (1, 0, 0), "curious": (1.13, 0, 0), "surprised": (1.24, 0, 0), "serious": (1, .3, .25)}
    for name, look in looks.items():
        for side, gaze in {"": (0, 0), "_left": (-13, 1), "_right": (7, 1), "_up": (0, -8)}.items():
            save(f"face/{name}{side}.png", *eye(*look, gaze))
    save("face/blink.png", *eye(1, .68, -.1))
    save("face/blink_half.png", *eye(1, .45, .05))
    (HERE / "rig.json").write_text(json.dumps(RIG), "utf-8")
    # the still the editor's preview shows
    from PIL import Image

    still = Image.open(HERE / "body.png").convert("RGBA")
    for name in ("head", "face/neutral", "mouth/X", "wing_left", "wing_right", "front"):
        still.alpha_composite(Image.open(HERE / f"{name}.png").convert("RGBA"))
    still.resize((720, 720)).save(HERE.parents[2] / "frontend" / "public" / "host-raven.webp", quality=88)


if __name__ == "__main__":
    main()
