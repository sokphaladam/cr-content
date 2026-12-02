"""Visual continuity: a local CLIP model (no AI credit) looks at a few frames of every scene and finds where the story
switches species, setting or look unexpectedly, shows the same shot twice, or holds one shot size too long. Used by
the Preview Inspector's full check (quality_preview.py).

Each scene's subject comes from its footage query ("clownfish swimming coral" -> "clownfish") or a plan's subject.
Findings are hints, never failures: CLIP can mistake look-alike animals, and a cut to another place can be on purpose."""
from __future__ import annotations

import hashlib
import io
import re
import subprocess
import threading
from pathlib import Path

from .config import ROOT

REPO = "openai/clip-vit-base-patch16"  # ~600 MB, fits next to the other local models on a 12 GB GPU
CACHE = ROOT / "cache" / "clip"
SPECIES_TOP, SPECIES_OWN = 0.6, 0.15  # flag when another subject is this sure and the scene's own this unsure
ENV_SURE = 0.6  # both scenes this sure of their setting
LOOK_OFF = 0.72  # cosine to the rest of its subject's run below this: looks like a different animal/person
SAME_SHOT = 0.97  # cosine between two scenes' pictures at or above this: the viewer sees the same shot twice
SAME_SIZE_RUN = 5  # this many scenes in a row at one shot size: a monotonous stretch
SIZES = {"close-up": "a close-up photo of an animal", "extreme close-up": "an extreme close-up photo of a detail",
         "medium shot": "a medium shot of an animal", "wide shot": "a wide shot of a landscape or seascape",
         "aerial shot": "an aerial view from above"}
# settings that can follow each other without it being a jump (one dive along a reef); anything else is a jump
ENVS = {"a coral reef": "shallow sea", "a sandy sea floor": "shallow sea", "a kelp forest": "shallow sea",
        "a rocky reef": "shallow sea", "the open ocean": "open water", "the deep sea in darkness": "deep sea",
        "an aquarium tank": "aquarium", "a rocky shore": "coast", "a beach": "coast", "a forest": "forest",
        "a jungle": "forest", "a desert": "desert", "a grassland savanna": "grassland", "arctic ice and snow": "polar",
        "a river or lake": "fresh water", "a cave": "cave", "a city street": "city", "a building interior": "indoors",
        "a laboratory": "indoors", "a map or diagram": "graphic", "a museum display": "indoors"}

_model = None
_lock = threading.Lock()


def _load():
    global _model
    with _lock:
        if _model is None:
            import torch
            from transformers import CLIPModel, CLIPProcessor

            local = ROOT / "models" / REPO.split("/")[-1]
            if not any(local.glob("*.bin")) and not any(local.glob("*.safetensors")):
                from huggingface_hub import snapshot_download
                snapshot_download(REPO, local_dir=local, allow_patterns=["*.json", "*.txt", "pytorch_model.bin"])
            dev = "cuda" if torch.cuda.is_available() else "cpu"
            model = CLIPModel.from_pretrained(local).to(dev).eval()
            _model = (model.half() if dev == "cuda" else model, CLIPProcessor.from_pretrained(local), dev)
    return _model


def _unit(x):
    import torch
    x = getattr(x, "pooler_output", x)  # transformers 5 wraps the projected features
    return torch.nn.functional.normalize(x.float(), dim=-1)


def _frame(f: Path, t: float):
    from PIL import Image
    out = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", *(["-ss", f"{t:.2f}"] if t else []), "-i", str(f),
                          "-frames:v", "1", "-vf", "scale=336:-2", "-f", "image2pipe", "-c:v", "png", "-"],
                         capture_output=True, stdin=subprocess.DEVNULL, timeout=60).stdout
    if not out and t:  # past a short clip's end
        return _frame(f, 0)
    return Image.open(io.BytesIO(out)).convert("RGB") if out else None


def embed(f: Path, start: float, length: float, still: bool):
    """The scene's picture as one CLIP vector (2 frames averaged, 30% and 70% through it), cached by file+window.
    None when nothing could be decoded."""
    import numpy as np
    import torch
    key = hashlib.sha1(f"{f.resolve()}|{f.stat().st_mtime_ns}|{start:.2f}|{length:.2f}|{REPO}".encode()).hexdigest()[:16]
    cached = CACHE / f"{key}.npy"
    if cached.exists():
        return torch.from_numpy(np.load(cached))
    times = [0.0] if still else [start + length * 0.3, start + length * 0.7]
    pics = [p for p in (_frame(f, t) for t in times) if p is not None]
    if not pics:
        return None
    model, proc, dev = _load()
    with torch.no_grad():
        v = _unit(model.get_image_features(**proc(images=pics, return_tensors="pt").to(dev)))
    v = torch.nn.functional.normalize(v.mean(0), dim=-1).cpu()
    CACHE.mkdir(parents=True, exist_ok=True)
    np.save(cached, v.numpy())
    return v


def _texts(labels: list[str]):
    import torch
    model, proc, dev = _load()
    with torch.no_grad():
        return _unit(model.get_text_features(**proc(text=labels, return_tensors="pt", padding=True).to(dev))).cpu()


# words before a subject ("two anemonefish", "a close up of a clownfish") and words that end it ("... in coral")
_LEAD = set("a an the one two three four five six seven some many several small large close up extreme wide shot "
            "aerial view underwater footage of".split())
_STOPS = set("in on at among through with near under over from into onto across along beside then and or of "
             "inside behind above below against while as".split())
_GENERIC = set("sea ocean reef coral giant baby young adult wild big tiny deep blue green red water".split())


def subjects(queries: list[str], given: list[str] | None = None) -> list[str]:
    """Each scene's subject: the plan's when set, else the start of its footage query (a search like "clownfish
    swimming coral" or a long Visual line like "Two anemonefish among anemone tentacles, then ...") cut before the
    first action or place word, and shortened to the start another scene shares ("sea cucumber giant" ->
    "sea cucumber"); a phrase no other scene shares keeps its last 3 words ("spiky sea cucumber")."""
    given = given or [""] * len(queries)
    words = []
    for q in queries:
        w = re.findall(r"[a-z]+", q.lower().split(",")[0])
        while len(w) > 1 and w[0] in _LEAD:
            w = w[1:]
        cut = next((k for k, x in enumerate(w) if k and (x in _STOPS or re.search(r"(ing|ed)$", x))), len(w))
        words.append(w[:cut] or w[:1])
    out = []
    for g, w in zip(given, words):
        n = next((n for n in range(len(w), 0, -1) if w[n - 1] not in _GENERIC
                  and sum(x[:n] == w[:n] for x in words) >= 2), 0)
        out.append(g.strip().lower() or " ".join(w[:n] if n else w[-3:]))
    return out


def head(subject: str) -> str:
    """The subject's last word, singular, so "immortal jellyfish" and "jellyfish", "sea cucumbers" and "sea cucumber"
    count as one animal."""
    w = subject.split()[-1] if subject else ""
    return w[:-1] if w.endswith("s") and not w.endswith(("ss", "us")) and len(w) > 3 else w  # cucumbers, not octopus


def find(shots: list[dict]) -> list[dict]:
    """shots: [{scene, file, start, length, still, query, subject?}] in story order. Returns findings
    [{kind: species|setting|look|repeat|variety, scene, other?, ...}] (scene = 0-based index of the scene to look at)."""
    import torch
    vecs = [(s, embed(Path(s["file"]), s["start"], s["length"], s["still"])) for s in shots]
    vecs = [(s, v) for s, v in vecs if v is not None]
    if not vecs:
        return []
    shots = [s for s, _ in vecs]
    img = torch.stack([v for _, v in vecs])
    subs = subjects([s["query"] for s in shots], [s.get("subject", "") for s in shots])
    heads = [head(x) for x in subs]
    out: list[dict] = []

    # species: the picture looks like another of the story's subjects, not its own
    # only animals the story comes back to (2+ scenes): a one-off ("coral reef full", "anemonefish") is no subject
    from collections import Counter
    common = Counter(subs).most_common()  # each head's name: the one its scenes use most
    names = sorted({h: next(x for x, _ in common if head(x) == h) for h, n in Counter(heads).items() if n >= 2}.items())
    if len(names) >= 2:
        p = (100 * img @ _texts([f"a photo of a {n}" for _, n in names]).T).softmax(-1)
        idx = [h for h, _ in names]
        for k, s in enumerate(shots):
            if heads[k] not in idx:
                continue
            top = int(p[k].argmax())
            own = float(p[k, idx.index(heads[k])])
            if idx[top] != heads[k] and float(p[k, top]) >= SPECIES_TOP and own <= SPECIES_OWN:
                out.append({"kind": "species", "scene": s["scene"], "expected": dict(names)[heads[k]],
                            "seen": names[top][1], "sure": round(float(p[k, top]), 2)})

    # setting: same subject, consecutive scenes, a confident jump between kinds of place (reef -> aquarium)
    labels = list(ENVS)
    e = (100 * img @ _texts([f"a photo taken in {x}" for x in labels]).T).softmax(-1)
    best = [(labels[int(r.argmax())], float(r.max())) for r in e]
    for k in range(1, len(shots)):
        (a, pa), (b, pb) = best[k - 1], best[k]
        if heads[k] == heads[k - 1] and ENVS[a] != ENVS[b] and min(pa, pb) >= ENV_SURE:
            out.append({"kind": "setting", "scene": shots[k]["scene"], "other": shots[k - 1]["scene"],
                        "before": a, "after": b, "subject": subs[k]})

    # look: within a run of 3+ scenes on one subject, a scene unlike the rest of the run
    k = 0
    while k < len(shots):
        end = k
        while end + 1 < len(shots) and heads[end + 1] == heads[k]:
            end += 1
        if end - k >= 2:
            run = img[k:end + 1]
            total = run.sum(0)
            for j in range(len(run)):
                rest = torch.nn.functional.normalize(total - run[j], dim=-1)
                if float(run[j] @ rest) < LOOK_OFF:
                    out.append({"kind": "look", "scene": shots[k + j]["scene"], "subject": subs[k],
                                "sim": round(float(run[j] @ rest), 2)})
        k = end + 1

    # repeat: a later scene that looks like an earlier one (a different file: the same file is media.repeat's)
    sim = img @ img.T
    for b in range(1, len(shots)):
        a = int(sim[b, :b].argmax())
        if float(sim[b, a]) >= SAME_SHOT and shots[a]["file"] != shots[b]["file"]:
            out.append({"kind": "repeat", "scene": shots[b]["scene"], "other": shots[a]["scene"],
                        "sim": round(float(sim[b, a]), 3), "subject": subs[b]})

    # variety: a long run at one shot size; suggest the size the run is missing
    names = list(SIZES)
    sizes = [names[int(r.argmax())] for r in img @ _texts(list(SIZES.values())).T]
    k = 0
    while k < len(shots):
        end = k
        while end + 1 < len(shots) and sizes[end + 1] == sizes[k]:
            end += 1
        if end - k + 1 >= SAME_SIZE_RUN:
            want = "close-up" if sizes[k] in ("wide shot", "aerial shot", "medium shot") else "wide shot"
            alt = "wide shot" if want == "close-up" and sizes[k] == "medium shot" else ""
            out.append({"kind": "variety", "scene": shots[k]["scene"], "last": shots[end]["scene"], "size": sizes[k],
                        "suggest": want + (f" or {alt}" if alt else ""), "subject": subs[k]})
        k = end + 1
    return out
