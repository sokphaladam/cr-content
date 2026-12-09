"""
Crow funeral thumbnail - generated free on your own GPU with local ComfyUI (SDXL base).

Usage (Windows):  double-click make_thumbnail.bat
  or:  D:\\Workplace\\ComfyUI\\venv\\Scripts\\python.exe make_thumbnail.py
  overlay only (test with any picture):  python make_thumbnail.py --overlay-only some.jpg

Makes 4 vertical (1080x1920, Shorts) + 2 wide (1280x720, long-form/community) options
in .\\out\\ - pick your favourite.
"""
import json, os, random, sys, time, urllib.request, urllib.parse, uuid
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance

COMFY = os.environ.get("COMFY_URL", "http://127.0.0.1:8188")
CKPT = "sd_xl_base_1.0.safetensors"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")

# ---- thumbnail words: add a twist the title/voiceover doesn't say -------------
KICKER = "CROW FUNERALS"
LINE1 = "THEY'RE NOT"
LINE2 = "GRIEVING."           # yellow
SUB = "They're memorising who did it."

YELLOW = (245, 197, 66)
WHITE = (255, 255, 255)

POSITIVE = (
    "dramatic wildlife photograph, a group of black American crows standing in a circle "
    "around a dead crow lying on autumn leaves on the forest floor, one large crow in the "
    "foreground staring directly into the camera with a sharp glossy eye, intense "
    "intelligent gaze, moody overcast light, dark green and amber tones, shallow depth of "
    "field, cinematic, National Geographic style, ultra detailed feathers, 85mm lens"
)
NEGATIVE = (
    "text, watermark, logo, letters, cartoon, illustration, painting, blurry, lowres, "
    "deformed beak, extra legs, extra wings, mutated bird, duplicate heads, gore, blood"
)

JOBS = [  # (name, width, height, final size)
    ("vertical", 768, 1344, (1080, 1920), 4),
    ("wide", 1344, 768, (1280, 720), 2),
]


def font(size, bold=True):
    cands = [
        r"C:\Windows\Fonts\impact.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ] if bold else [
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for c in cands:
        if os.path.exists(c):
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


# ---------------------------------------------------------------- ComfyUI ----
def workflow(w, h, n, seed):
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": n}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": POSITIVE, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": NEGATIVE, "clip": ["4", 1]}},
        "3": {"class_type": "KSampler", "inputs": {
            "seed": seed, "steps": 30, "cfg": 6.5, "sampler_name": "dpmpp_2m",
            "scheduler": "karras", "denoise": 1.0,
            "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "crow_thumb", "images": ["8", 0]}},
    }


def api(path, data=None):
    req = urllib.request.Request(COMFY + path, data=json.dumps(data).encode() if data else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def generate(w, h, n):
    cid = str(uuid.uuid4())
    pid = json.loads(api("/prompt", {"prompt": workflow(w, h, n, random.randint(1, 2**31)), "client_id": cid}))["prompt_id"]
    print(f"  queued {w}x{h} x{n} ...", flush=True)
    while True:
        time.sleep(2)
        hist = json.loads(api(f"/history/{pid}"))
        if pid in hist:
            st = hist[pid].get("status", {})
            if st.get("status_str") == "error":
                raise RuntimeError(json.dumps(st, indent=1)[:2000])
            imgs = []
            for node in hist[pid]["outputs"].values():
                for im in node.get("images", []):
                    q = urllib.parse.urlencode(im)
                    with urllib.request.urlopen(f"{COMFY}/view?{q}") as r:
                        p = os.path.join(OUT, "raw_" + im["filename"])
                        open(p, "wb").write(r.read())
                        imgs.append(p)
            return imgs


# ---------------------------------------------------------------- overlay ----
def text_w(d, s, f):
    b = d.textbbox((0, 0), s, font=f)
    return b[2] - b[0], b[3] - b[1], b[1]


def fit(d, s, size, maxw, bold=True):
    while size > 20:
        f = font(size, bold)
        if text_w(d, s, f)[0] <= maxw:
            return f
        size -= 4
    return font(size, bold)


def shadow_text(base, xy, s, f, fill, blur=10, offset=6):
    sh = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((xy[0] + offset, xy[1] + offset), s, font=f, fill=(0, 0, 0, 220))
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    ImageDraw.Draw(base).text(xy, s, font=f, fill=fill, stroke_width=max(2, f.size // 28), stroke_fill=(0, 0, 0))


def overlay(src, size, dst):
    W, H = size
    im = Image.open(src).convert("RGB")
    # cover-crop to final size
    s = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    l, t = (im.width - W) // 2, (im.height - H) // 2
    im = im.crop((l, t, l + W, t + H))
    im = ImageEnhance.Contrast(im).enhance(1.12)
    im = ImageEnhance.Color(im).enhance(0.9).convert("RGBA")

    vertical = H > W
    # dark gradient where the text sits (top for vertical, left for wide)
    g = Image.new("L", (W, H), 0)
    gd = ImageDraw.Draw(g)
    if vertical:
        end = int(H * 0.42)
        for y in range(end):
            gd.line([(0, y), (W, y)], fill=int(215 * (1 - y / end) ** 1.3))
    else:
        end = int(W * 0.62)
        for x in range(end):
            gd.line([(x, 0), (x, H)], fill=int(225 * (1 - x / end) ** 1.2))
    im.alpha_composite(Image.merge("RGBA", (Image.new("L", (W, H), 0),) * 3 + (g,)))

    d = ImageDraw.Draw(im)
    pad = int(W * 0.07)
    maxw = (W - 2 * pad) if vertical else int(W * 0.55)
    x = pad
    y = int(H * 0.07) if vertical else int(H * 0.12)

    # kicker pill
    kf = font(int(H * (0.026 if vertical else 0.048)), bold=False)
    kw, kh, ko = text_w(d, KICKER, kf)
    px, py = int(kh * 0.6), int(kh * 0.38)
    d.rounded_rectangle([x, y, x + kw + 2 * px, y + kh + 2 * py], radius=8, fill=YELLOW)
    d.text((x + px, y + py - ko), KICKER, font=kf, fill=(20, 20, 20))
    y += kh + 2 * py + int(H * 0.018)

    big = int(H * (0.085 if vertical else 0.17))
    for line, col in ((LINE1, WHITE), (LINE2, YELLOW)):
        f = fit(d, line, big, maxw)
        _, lh, lo = text_w(d, line, f)
        shadow_text(im, (x, y - lo), line, f, col)
        y += lh + int(H * 0.012)

    y += int(H * 0.01)
    sf = fit(d, SUB, int(H * (0.03 if vertical else 0.055)), maxw, bold=False)
    shadow_text(im, (x, y - text_w(d, SUB, sf)[2]), SUB, sf, WHITE, blur=6, offset=3)

    im.convert("RGB").save(dst, quality=94)
    print("  saved", dst)


def main():
    os.makedirs(OUT, exist_ok=True)
    if len(sys.argv) > 2 and sys.argv[1] == "--overlay-only":
        for name, _, _, size, _ in JOBS:
            overlay(sys.argv[2], size, os.path.join(OUT, f"test_{name}.jpg"))
        return
    try:
        api("/system_stats")
    except Exception:
        sys.exit(f"ComfyUI isn't running at {COMFY}. Start it first (make_thumbnail.bat does this).")
    for name, w, h, size, n in JOBS:
        print(f"Generating {name} on GPU...")
        for i, p in enumerate(generate(w, h, n), 1):
            overlay(p, size, os.path.join(OUT, f"thumb_{name}_{i}.jpg"))
    print("\nDone. Pick one from:", OUT)


if __name__ == "__main__":
    main()
