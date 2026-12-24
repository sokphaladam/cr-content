"""Cut source.png into the avatar's layers: python build.py
The beak shapes move the artwork's own jaw and chin feathers; the eyes get painted lids. Coordinates are for this picture only."""
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).parent
N = 1080
img = cv2.resize(cv2.imread(str(HERE / "source.png")), (N, N), interpolation=cv2.INTER_AREA).astype(np.float32)
Y, X = np.mgrid[0:N, 0:N].astype(np.float32)
# left and right eyeball: centre, radii
EYES = ((367, 400, 64, 70), (735, 417, 65, 70))
# top edge of the lower beak
LIP_X, LIP_Y = (410, 430, 450, 480, 510, 530, 570, 600, 640, 660, 680, 690), (518, 508, 498, 490, 482, 480, 480, 481, 494, 507, 527, 538)
# how far the jaw drops in px, and the half-width of the opening
MOUTHS = {"A": (-20, 138), "X": (-11, 138), "B": (12, 138), "C": (36, 138), "D": (66, 138), "E": (44, 112), "F": (32, 84)}


def smooth(a, b, v):
    t = np.clip((v - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def save(name, bgr, alpha):
    out = np.dstack([np.clip(bgr, 0, 255), np.clip(alpha, 0, 1) * 255]).round().astype(np.uint8)
    cv2.imwrite(str(HERE / name), out)


def mix(a, b, t):
    return a + (b - a) * (t[..., None] if t.ndim == 2 else t)


def cutout():
    """Alpha of the bird: grabCut, then a guided filter along the outline so feather tips stay soft."""
    mask = np.full((N, N), cv2.GC_PR_FGD, np.uint8)
    mask[:70], mask[:600, :200], mask[:600, 885:] = cv2.GC_BGD, cv2.GC_BGD, cv2.GC_BGD
    mask[(X < 25) & (Y < 950)] = mask[(X > 1062) & (Y < 800)] = cv2.GC_BGD
    cv2.ellipse(mask, (548, 440), (290, 310), 0, 0, 360, cv2.GC_FGD, -1)
    cv2.rectangle(mask, (260, 800), (900, N), cv2.GC_FGD, -1)
    cv2.grabCut(img.astype(np.uint8), mask, None, np.zeros((1, 65)), np.zeros((1, 65)), 6, cv2.GC_INIT_WITH_MASK)
    fg = ((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(fg)
    fg = (labels == 1 + stats[1:, cv2.CC_STAT_AREA].argmax()).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)).astype(np.float32)
    guide, box = cv2.cvtColor(img / 255, cv2.COLOR_BGR2GRAY), lambda v: cv2.blur(v, (13, 13))
    mg, mf = box(guide), box(fg)
    a = (box(guide * fg) - mg * mf) / (box(guide * guide) - mg * mg + 1e-4)
    soft = box(a) * guide + box(mf - a * mg)
    return smooth(0.12, 0.9, soft)


def mouth(drop, half):
    lip = np.interp(np.arange(N), LIP_X, LIP_Y).astype(np.float32)
    open_ = drop * np.clip(1 - ((np.arange(N) - 551) / half) ** 2, 0, 1) ** 0.75
    open_ = cv2.GaussianBlur(open_[None].astype(np.float32), (0, 0), 3)[0]
    src = np.empty((N, N), np.float32)
    ys = np.arange(N, dtype=np.float32)
    for x in range(N):  # everything under the lip moves down with the jaw, fading out before the scarf
        shift = open_[x] * (1 - smooth(lip[x] + 65, 745, ys))
        src[:, x] = np.interp(ys, ys + shift, ys)
    jaw = cv2.remap(img, X, src, cv2.INTER_CUBIC)
    top = lip + open_
    below = np.clip(Y - top + 0.5, 0, 1)
    gap = np.maximum(top - lip, 1)
    depth = np.clip((Y - lip) / gap, 0, 1)
    inside = mix(np.array([14, 10, 26], np.float32), np.array([48, 38, 120], np.float32), depth ** 1.5)
    tongue = 1 - smooth(0.75, 1.05, np.hypot((X - 551) / (half * 0.5), (Y - (480 + drop * 1.05)) / max(drop * 0.6, 1)))
    inside = mix(inside, np.array([92, 88, 196], np.float32) * (0.65 + 0.35 * (1 - depth[..., None])), tongue * 0.85)
    upper = mix(img, inside, np.clip(Y - lip + 0.5, 0, 1) * (open_ > 0.5))
    area = smooth(375, 400, X) * (1 - smooth(700, 725, X)) * smooth(425, 450, Y) * (1 - smooth(745, 760, Y))
    return mix(upper, jaw, below), area


def face(left, right):
    """Each eye: (zoom, how much the upper lid covers 0..1, tilt: + lowers the inner corner)."""
    out, area = img.copy(), np.zeros((N, N), np.float32)
    # the right eye has no bright reflection: give it the left one's
    patch = np.roll(img, (15, 368), (0, 1))
    spot = smooth(150, 215, patch.min(-1)) * (np.hypot((X - 722) / 24, (Y - 390) / 28) < 1)
    out = mix(out, patch, spot)
    for (cx, cy, rx, ry), (zoom, cover, tilt), inner in zip(EYES, (left, right), (1, -1)):
        r = np.hypot((X - cx) / rx, (Y - cy) / ry)
        k = 1 + (1 / zoom - 1) * (1 - smooth(1.0, 1.45, r))
        out = cv2.remap(out, cx + (X - cx) * k, cy + (Y - cy) * k, cv2.INTER_CUBIC)
        area = np.maximum(area, 1 - smooth(1.4, 1.6, r))
        if cover:
            u, v = (X - cx) / rx, (Y - cy) / ry
            ball = 1 - smooth(1.0, 1.05, np.hypot(u, v) / zoom)
            edge = -1.05 + 2.1 * cover + (cover - 0.35) * 0.35 * (1 - u * u) + tilt * u * inner
            lid = ball * (1 - smooth(edge - 0.015, edge + 0.015, v))
            shadow = ball * np.exp(-np.clip(v - edge, 0, None) * 5) * 0.6
            light = 62 + 62 * np.exp(-((v + 0.35) ** 2 / 0.16 + (u + 0.25) ** 2 / 0.5)) - 26 * u * u
            light = light - 34 * np.exp(-((v - edge) / 0.05) ** 2) + 26 * np.exp(-((v - edge + 0.12) / 0.05) ** 2)
            out = mix(out, np.zeros(3, np.float32), shadow)
            out = mix(out, light[..., None] * np.array([1.03, 1.0, 0.99], np.float32), lid)
            if cover > 0.8:  # shut: the lower lid meets it
                low = ball * smooth(edge - 0.015, edge + 0.015, v)
                out = mix(out, (58 + 22 * (v - edge))[..., None] * np.ones(3, np.float32), low)
                out = mix(out, np.full(3, 14, np.float32), ball * np.exp(-((v - edge) / 0.035) ** 2))
    return out, area


def main():
    alpha = cutout()
    hsv = cv2.cvtColor(img.astype(np.uint8), cv2.COLOR_BGR2HSV)
    scarf = ((hsv[..., 0] < 18) & (hsv[..., 1] > 130) & (hsv[..., 2] > 60) & (Y > 600)).astype(np.uint8)
    scarf = cv2.morphologyEx(scarf, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    top = np.where(scarf.any(0), scarf.argmax(0), 640).astype(np.float32)
    top = cv2.GaussianBlur(cv2.medianBlur(top[None], 5), (0, 0), 2)[0]
    # the head ends just above the scarf; the body keeps a strip of neck behind it, so a raised head shows no gap
    save("head.png", img, alpha * (1 - smooth(top - 16, top - 3, Y)))
    save("body.png", img, alpha * smooth(top - 62, top - 40, Y))
    for name, (drop, half) in MOUTHS.items():
        save(f"mouth/{name}.png", *mouth(drop, half))
    for name, eyes in {"neutral": ((1, .13, 0), (1, .13, 0)), "blink": ((1, .84, 0), (1, .84, 0)),
                       "curious": ((1, .27, 0), (1.1, 0, 0)), "surprised": ((1.16, 0, 0), (1.16, 0, 0)),
                       "serious": ((1, .3, .2), (1, .3, .2))}.items():
        save(f"face/{name}.png", *face(*eyes))


if __name__ == "__main__":
    main()
