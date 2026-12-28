"""Local AI scene art: Stable Diffusion XL on this computer's GPU (NVIDIA with CUDA, or an Apple Silicon Mac's GPU
through Metal), free after a one-time model download.

Each look uses its own SDXL model (downloaded the first time that look is used, ~7 GB, into <ROOT>/models):
anime (Animagine XL 4.0), cinematic (RealVisXL 5) and flat 2D motion-graphics (SDXL base). Pictures are drawn at
SDXL's native size for the frame's shape, then a second "hi-res" pass redraws them HIRES_SCALE x bigger so they stay crisp
at 1080p (fx.py moves the camera over them). Results are cached by prompt, look, size and seed.

Only one model sits on the GPU at a time; call unload() when a job is done so lyric timing (Whisper) has room.
"""
import hashlib
import os
import re
import threading
from pathlib import Path

from .config import CACHE_DIR, ROOT

MODELS_DIR = ROOT / "models"
GEN_CACHE = CACHE_DIR / "gen"
VAE_REPO = "madebyollin/sdxl-vae-fp16-fix"  # the stock SDXL VAE overflows (black images) in half precision
# IP-Adapter: a real photo of the video's subject steers every drawing of it, so the model draws a wombat that looks
# like the photo instead of guessing from a name it barely knows (~3.4 GB, downloaded the first time it's needed)
IP_REPO = "h94/IP-Adapter"
IP_WEIGHTS = "sdxl_models/ip-adapter-plus_sdxl_vit-h.safetensors"
IP_ENCODER = "models/image_encoder"
IP_SCALE = 0.5  # how much the photo counts against the prompt: higher copies the photo (and its realism) more
_DIFFUSERS_FILES = ["model_index.json", "scheduler/*", "tokenizer/*", "tokenizer_2/*", "text_encoder/*",
                    "text_encoder_2/*", "unet/*", "vae/*"]

# prompt: how a scene description is wrapped for that model (it was trained on that kind of caption)
STYLES: dict[str, dict] = {
    "anime": {
        "label": "Anime illustration",
        "repo": "cagliostrolab/animagine-xl-4.0",
        "variant": None,
        # quality tags first: the text encoder reads only ~75 tokens, and whatever comes after that is dropped
        "prefix": "masterpiece, high score, great score, absurdres, ",
        "suffix": ", anime screencap, cinematic lighting",
        # hand faults first: the text encoder reads only ~75 tokens, and the end of a long negative is dropped
        "negative": "lowres, bad anatomy, bad hands, mutated hands, poorly drawn hands, extra fingers, fused fingers, "
                    "missing finger, extra digits, fewer digits, long fingers, text, error, cropped, "
                    "worst quality, low quality, low score, bad score, average score, signature, watermark, "
                    "blurry, jpeg artifacts, logo, letters",
        "steps": 20, "cfg": 5.0, "scheduler": "euler_a",
    },
    "cinematic": {
        "label": "Cinematic realistic",
        "repo": "SG161222/RealVisXL_V5.0",
        "variant": "fp16",
        "prefix": "cinematic film still, ",
        "suffix": ", shot on 35mm, shallow depth of field, dramatic lighting, color graded, highly detailed, 8k",
        "negative": "(worst quality, low quality, illustration, 3d, 2d, painting, cartoons, sketch), bad hands, "
                    "mutated hands, extra fingers, fused fingers, missing fingers, text, watermark, "
                    "logo, letters, signature, deformed, disfigured, bad anatomy, extra limbs, blurry, open mouth",
        "steps": 20, "cfg": 4.5, "scheduler": "dpmpp_2m_karras",
    },
    "flat": {
        "label": "Flat 2D motion graphics",
        "repo": "stabilityai/stable-diffusion-xl-base-1.0",
        "variant": "fp16",
        "prefix": "flat vector illustration, ",
        "suffix": ", clean geometric shapes, bold limited color palette, smooth gradients, minimalist, motion graphics "
                  "style, dribbble, behance, high quality",
        "negative": "photo, photorealistic, 3d render, text, letters, watermark, logo, signature, noisy, blurry, "
                    "low quality, cluttered, messy lines",
        "steps": 20, "cfg": 7.0, "scheduler": "dpmpp_2m_karras",
    },
}

_lock = threading.RLock()
_pipe = None  # the loaded text-to-image pipeline
_pipe_style = ""
_idle: threading.Timer | None = None
IDLE_UNLOAD_SEC = 180
# unload() moves the model to system memory instead of dropping it: copying it back to the GPU takes a few seconds,
# reading 7 GB from disk again takes up to a minute on a hard drive. Dropped for good after PARK_SEC unused.
_parked = None
_parked_style = ""
_park_timer: threading.Timer | None = None
PARK_SEC = 900
HIRES_SCALE = 1.5  # ~25 s a picture on an RTX 3060 (was ~38 s before CFG_UNTIL), 7.8 GB of video memory at most
HIRES_STEPS = 16  # the hi-res pass runs strength x this many: 6 steps
# Classifier-free guidance doubles the work of every step, but only matters while the layout is forming: it is
# switched off for the rest of the steps (base pass, hi-res pass). Saves ~35% with no visible change.
CFG_UNTIL = (0.6, 0.4)


def device() -> str:
    """Where pictures are drawn: "cuda" (NVIDIA), "mps" (Apple Silicon), or "" when neither is usable."""
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
        if torch.backends.mps.is_available():
            return "mps"
    except Exception:
        pass
    return ""


def gpu_name() -> str:
    """The GPU's name, or "" when there is none (or torch isn't installed)."""
    dev = device()
    if dev == "cuda":
        import torch

        return torch.cuda.get_device_name(0)
    if dev == "mps":
        import subprocess

        try:  # "Apple M2"
            chip = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True,
                                  timeout=5).stdout.strip()
        except Exception:
            chip = ""
        return f"{chip or 'Apple Silicon'} GPU"
    return ""


def _empty_cache() -> None:
    import torch

    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    elif torch.backends.mps.is_available():
        torch.mps.empty_cache()


def installed() -> bool:
    """torch and diffusers can be imported (the desktop app needs its AI add-on for that, see addons.py)."""
    try:
        import diffusers  # noqa: F401
        import torch  # noqa: F401

        return True
    except ImportError:
        return False


def _model_dir(style: str) -> Path:
    return MODELS_DIR / STYLES[style]["repo"].split("/")[-1]


def downloaded(style: str) -> bool:
    """Every part's weights are on disk (folders and configs arrive first, so they prove nothing)."""
    root = _model_dir(style)
    if not (root / "model_index.json").exists():
        return False
    return all(any((root / part).glob("*.safetensors")) for part in ("unet", "text_encoder", "text_encoder_2", "vae"))


def _patterns(style: str) -> list[str]:
    """Which files of the model repo to fetch."""
    spec = STYLES[style]
    if spec["variant"]:  # only the half-precision weights (the repo also has full-precision ones), plus configs
        return ["model_index.json", "scheduler/*", "tokenizer/*", "tokenizer_2/*", "*/config.json",
                f"*/*.{spec['variant']}.safetensors"]
    return _DIFFUSERS_FILES


def _expected_bytes(style: str) -> int:
    """Total size of the files download() fetches, asked from Hugging Face once and remembered next to the model."""
    import fnmatch
    import json

    note = _model_dir(style) / ".download-size.json"
    try:
        return int(json.loads(note.read_text())["bytes"])
    except Exception:
        pass
    from huggingface_hub import HfApi

    patterns = _patterns(style)
    total = sum(getattr(f, "size", 0) or 0 for f in HfApi().list_repo_tree(STYLES[style]["repo"], recursive=True)
                if any(fnmatch.fnmatch(f.path, p) for p in patterns))
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(json.dumps({"bytes": total}))
    return total


# downloads running in this process: style -> {"transfer": bar, "files": bar} (tqdm bars fed by huggingface_hub)
_live: dict[str, dict] = {}


def _tracker(style: str):
    """A silent tqdm class for snapshot_download that keeps its bars in _live, so progress() can read the exact
    bytes received and the speed while they arrive (the files on disk only grow in big bursts)."""
    import io

    from tqdm.auto import tqdm

    bars = _live[style] = {}

    class Bar(tqdm):
        def __init__(self, *args, **kwargs):
            kwargs.pop("name", None)
            desc = str(kwargs.get("desc", ""))
            kwargs.update(file=io.StringIO(), disable=False, mininterval=0.2)
            super().__init__(*args, **kwargs)
            # huggingface_hub makes a network-bytes bar, a bytes-written bar (its total = what's left to fetch)
            # and a files bar
            kind = "transfer" if desc.startswith("Downloading") else "written" if desc.startswith("Reconstruct") else "files"
            bars[kind] = self

    return Bar


def _live_progress(style: str) -> dict | None:
    bars = _live.get(style)
    if not bars or "transfer" not in bars or "written" not in bars:
        return None
    transfer, written = bars["transfer"], bars["written"]
    try:
        expected = _expected_bytes(style)
    except Exception:
        expected = 0
    left = int(written.total or 0)  # bytes this run has to fetch; the rest was already on disk
    got = min(int(transfer.n), left) if left else int(transfer.n)
    total = max(expected, left)
    rate = transfer.format_dict.get("rate") or 0
    return {"done": total - left + got, "total": total, "active": True, "speed": int(rate),
            "eta": int((left - got) / rate) if rate and left > got else None}


def progress(style: str) -> dict | None:
    """How far a download has got: {"done", "total"} in bytes, whether it is moving, and (for a download this
    process runs) "speed" in bytes/s and "eta" in seconds. None when nothing has been fetched yet. Other
    downloads (another process) are measured from the files on disk, finished and partial (*.incomplete)."""
    import time

    live = _live_progress(style)
    if live:
        return live
    root = _model_dir(style)
    if not root.exists():
        return None
    done, active = 0, False
    for f in root.rglob("*"):
        if not f.is_file() or f.name.startswith(".download-size"):
            continue
        st = f.stat()
        if f.suffix == ".incomplete":
            done += st.st_size
            active = active or time.time() - st.st_mtime < 90
        elif ".cache" not in f.parts:
            done += st.st_size
    try:
        total = _expected_bytes(style)
    except Exception:  # offline: show what we have without a percentage
        total = 0
    return {"done": done, "total": max(total, done), "active": active}


def status() -> dict:
    """What the Settings page shows: is the GPU usable, which looks are downloaded, and download progress."""
    styles = {}
    for k, v in STYLES.items():
        ready = downloaded(k)
        styles[k] = {"label": v["label"], "downloaded": ready, "progress": None if ready else progress(k)}
    return {"installed": installed(), "gpu": gpu_name(), "styles": styles, "folder": str(MODELS_DIR)}


def download(style: str, log=print) -> Path:
    """Fetch a look's model (and the shared VAE) once; later calls return straight away."""
    from huggingface_hub import snapshot_download

    spec = STYLES[style]
    target = _model_dir(style)
    vae = MODELS_DIR / "sdxl-vae-fp16-fix"
    if not (vae / "config.json").exists():
        snapshot_download(VAE_REPO, local_dir=vae, allow_patterns=["config.json", "diffusion_pytorch_model.safetensors"])
    if not downloaded(style):
        log(f"      downloading the {spec['label'].lower()} model (about 7 GB, first time only)...")
        try:
            snapshot_download(spec["repo"], local_dir=target, allow_patterns=_patterns(style),
                              tqdm_class=_tracker(style))
        finally:
            _live.pop(style, None)
        log("      model downloaded")
    return target


def _ip_adapter(pipe, log=print) -> None:
    """Add IP-Adapter to a loaded pipeline (once; it stays with the model until it's dropped)."""
    if getattr(pipe, "image_encoder", None) is not None:
        return
    from huggingface_hub import snapshot_download

    root = MODELS_DIR / "IP-Adapter"
    if not (root / IP_WEIGHTS).exists() or not (root / IP_ENCODER / "model.safetensors").exists():
        log("      downloading IP-Adapter, which draws from a real photo (about 3.4 GB, first time only)...")
        snapshot_download(IP_REPO, local_dir=root, allow_patterns=[IP_WEIGHTS, f"{IP_ENCODER}/config.json",
                                                                   f"{IP_ENCODER}/model.safetensors"])
    log("      loading IP-Adapter")
    pipe.load_ip_adapter(str(root), subfolder=IP_WEIGHTS.split("/")[0], weight_name=IP_WEIGHTS.split("/")[-1],
                         image_encoder_folder=IP_ENCODER)


def _reference_image(path: Path):
    from PIL import Image

    with Image.open(path) as im:
        return im.convert("RGB")


def _scheduler(pipe, name: str):
    from diffusers import DPMSolverMultistepScheduler, EulerAncestralDiscreteScheduler

    if name == "euler_a":
        return EulerAncestralDiscreteScheduler.from_config(pipe.scheduler.config)
    return DPMSolverMultistepScheduler.from_config(pipe.scheduler.config, use_karras_sigmas=True,
                                                   algorithm_type="dpmsolver++")


def _release_whisper() -> None:
    """Take the word-timing model a voiceover left on the GPU off it: next to SDXL and IP-Adapter it doesn't fit in
    12 GB, and Windows then swaps video memory to system memory, which makes each step many times slower."""
    from . import align

    if align._model is not None:
        import gc

        align.release()
        gc.collect()
        _empty_cache()


def _load(style: str, log=print):
    global _pipe, _pipe_style, _parked, _parked_style
    _release_whisper()
    if _pipe is not None and _pipe_style == style:
        return _pipe
    import torch
    from diffusers import AutoencoderKL, StableDiffusionXLPipeline

    dev = device()
    if not dev:
        raise RuntimeError("AI scene art needs an NVIDIA GPU with CUDA or an Apple Silicon Mac (neither was found).")
    unload()
    spec = STYLES[style]
    if _parked is not None and _parked_style == style:
        log(f"      moving the {spec['label'].lower()} model back onto the GPU")
        pipe = _parked
        _parked, _parked_style = None, ""
        pipe.to(dev)
    else:
        drop_parked()  # another look: free its memory before reading this one
        path = download(style, log)
        log(f"      loading the {spec['label'].lower()} model onto the GPU")
        # CUDA: weights go straight from the files to the GPU, not through a full copy in system memory first.
        # A Mac's GPU shares system memory, so loading there and moving it over costs nothing extra.
        placed = {"device_map": "cuda"} if dev == "cuda" else {}
        vae = AutoencoderKL.from_pretrained(MODELS_DIR / "sdxl-vae-fp16-fix", torch_dtype=torch.float16, **placed)
        pipe = StableDiffusionXLPipeline.from_pretrained(
            path, vae=vae, torch_dtype=torch.float16, use_safetensors=True, **placed,
            **({"variant": spec["variant"]} if spec["variant"] else {}))
        if dev == "mps":
            pipe.to("mps")
            pipe.enable_attention_slicing()  # diffusers' advice for Macs: much less memory at a small cost in speed
        pipe.scheduler = _scheduler(pipe, spec["scheduler"])
        pipe.set_progress_bar_config(disable=True)
        pipe.vae.enable_tiling()  # the hi-res pass decodes ~1.2k x 1.8k images; tiles keep it inside 12 GB
    _pipe, _pipe_style = pipe, style
    return pipe


def unload() -> None:
    """Free the GPU. The model waits in system memory for PARK_SEC, so the next picture of that look starts fast."""
    global _pipe, _pipe_style, _idle, _parked, _parked_style, _park_timer
    with _lock:
        if _idle:
            _idle.cancel()
            _idle = None
        if _pipe is None:
            return
        pipe, style = _pipe, _pipe_style
        _pipe, _pipe_style = None, ""
        import gc

        try:
            if device() == "mps":
                raise MemoryError  # a Mac's GPU memory is system memory: parking would just hold on to it
            import logging

            # parked, never run on the CPU: diffusers' "float16 can't run on cpu" warning doesn't apply here
            quiet = logging.getLogger("diffusers.pipelines.pipeline_utils")
            level = quiet.level
            quiet.setLevel(logging.ERROR)
            try:
                pipe.to("cpu")
            finally:
                quiet.setLevel(level)
            _parked, _parked_style = pipe, style
            if _park_timer:
                _park_timer.cancel()
            _park_timer = threading.Timer(PARK_SEC, drop_parked)
            _park_timer.daemon = True
            _park_timer.start()
        except Exception:  # not enough system memory: just drop it
            _parked, _parked_style = None, ""
        del pipe
        gc.collect()
        _empty_cache()


def drop_parked() -> None:
    """Forget the model unload() kept in system memory."""
    global _parked, _parked_style, _park_timer
    with _lock:
        if _park_timer:
            _park_timer.cancel()
            _park_timer = None
        if _parked is None:
            return
        _parked, _parked_style = None, ""
        import gc

        gc.collect()


def unload_later(seconds: float = IDLE_UNLOAD_SEC) -> None:
    """Free the GPU once no picture has been drawn for `seconds` (drawing scene by scene keeps the model warm)."""
    global _idle
    if _idle:
        _idle.cancel()
    _idle = threading.Timer(seconds, unload)
    _idle.daemon = True
    _idle.start()


def default_seed(prompt: str) -> int:
    """The seed a prompt gets when none is chosen: the same prompt always gives the same picture."""
    return int(hashlib.sha1(prompt.strip().encode()).hexdigest()[:8], 16)


def base_size(size: tuple[int, int]) -> tuple[int, int]:
    """SDXL's native resolution for a frame shape (~1 megapixel, multiples of 64)."""
    W, H = size
    if W > H:
        return 1216, 832
    if W < H:
        return 832, 1216
    return 1024, 1024


_MALE = {"1boy", "2boys", "3boys", "multiple boys", "male focus", "mature male", "old man"}
_FEMALE = {"1girl", "2girls", "3girls", "multiple girls", "female focus", "mature female", "old woman"}


def _sexes(prompt: str) -> tuple[bool, bool]:
    tags = {t.strip().lower() for t in prompt.split(",")}
    return bool(tags & _MALE), bool(tags & _FEMALE)


_PEOPLE = re.compile(r"\b(\d+(girl|boy|other)s?|no humans|multiple (girls|boys|others)|solo|girls?|boys?|m[ae]n|wom[ae]n|"
                     r"person|people|human|child(ren)?|kids?|crowd|character|couple|family)\b", re.I)


def _no_people(prompt: str, style: str) -> bool:
    """An anime prompt that names no character: Animagine (trained on character art) puts a girl in it anyway, so
    it's drawn as "no humans" (an animal, a thing or a place: footage search words like "mantis shrimp strike")."""
    return style == "anime" and ("no humans" in prompt.lower() or not _PEOPLE.search(prompt))


# parts of a prompt that tell an editor what to deliver, not what to draw ("16:9 at high resolution", "a clean version
# with no title text"): the model can't follow them, they use up its ~75 tokens, and "title text" draws letters
_DELIVERY = re.compile(r"\b(title|text|clean version|editing|thumbnail|make it|so (?:you|i|we) can|wallpaper size)\b",
                       re.I)
# ...and the frame's shape and size: only these words come out of a part ("Wide 16:9 shot of two people on a roof" still
# is the picture; "16:9 at high resolution" has nothing left, so the whole part goes)
_SHAPE = re.compile(r"\b\d+\s*[:x]\s*\d+\b|\baspect ratio\b|\b(?:high |full |ultra )?resolution\b|\b\d+k\b|\buhd\b|"
                    r"\b(?:for |with )?(?:the |your |our )?(?:lyrics?|subtitles?|captions?|words|typography)\b", re.I)
_MAN = re.compile(r"\b(man|boy|guy|husband|boyfriend)\b", re.I)
_WOMAN = re.compile(r"\b(woman|girl|lady|wife|girlfriend)\b", re.I)


NO_LETTERS = "text, letters, words, typography, subtitles, captions, logo, watermark, signature, writing"

_TAGS_SYSTEM = """You turn an image description into Danbooru-style tags for Animagine XL 4.0 (an anime model that was
trained on tags, and ignores long sentences). Reply with ONE line of comma-separated lowercase tags, at most 45, the
most important first. Order: the people (1boy, 1girl, 2girls, no humans...), their traits, clothes and pose, the framing
the description implies (very wide shot, wide shot, from behind, from below, from side, close-up, upper body), the
setting and objects (rooftop, night, full moon, city, rain), the light and colours (moonlight, lavender sky, peach
clouds, soft lighting, pastel colors), then scenery. When the people are small in a wide scene keep them (1boy, 1girl,
silhouette, very wide shot, scenery). Never write sentences, quality tags, the words anime or masterpiece, or anything
about text, titles, lyrics or empty space for them."""


def looks_like_prose(prompt: str) -> bool:
    """A description written as sentences (long comma parts), not tags."""
    parts = [p for p in re.split(r"[,.;]\s*", prompt) if p.strip()]
    return bool(parts) and sum(len(p.split()) for p in parts) / len(parts) > 4.5


def anime_tags(prompt: str, log=print) -> str:
    """`prompt` as Danbooru-style tags for the anime model when it is written as sentences (Gemini; kept next to the
    pictures so a prompt is only converted once). The prompt itself when it is tags already, or Gemini isn't there."""
    prompt = prompt.strip()
    if not looks_like_prose(prompt):
        return prompt
    GEN_CACHE.mkdir(parents=True, exist_ok=True)
    note = GEN_CACHE / f"tags-{hashlib.sha1(prompt.encode()).hexdigest()[:16]}.txt"
    if note.exists():
        return note.read_text(encoding="utf-8").strip() or prompt
    try:
        import json

        from .config import LLM_MODEL
        from .script import make_client

        schema = {"type": "object", "properties": {"tags": {"type": "string"}}, "required": ["tags"],
                  "additionalProperties": False}
        response = make_client().beta.messages.create(
            model=LLM_MODEL, max_tokens=500, system=_TAGS_SYSTEM,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            messages=[{"role": "user", "content": prompt}])
        tags = json.loads(next(b.text for b in response.content if b.type == "text"))["tags"].strip().strip(",")
        if tags.count(",") < 3:
            return prompt
    except Exception as e:
        log(f"      ! couldn't write tags for the anime model ({type(e).__name__}): drawing from the sentence")
        return prompt
    note.write_text(tags, encoding="utf-8")
    return tags


def _tidy(prompt: str) -> str:
    """A prompt written as sentences, made drawable: the delivery instructions dropped (whole comma or sentence
    parts), and a man and a woman counted as "1boy, 1girl" (without the count Animagine draws one of them)."""
    parts = [p.strip() for p in re.split(r"[,.;]\s*|\s+and\s+(?=keep|make|so\b)", prompt) if p.strip()]
    kept = []
    for part in parts:
        if _DELIVERY.search(part):
            continue
        rest = " ".join(_SHAPE.sub(" ", part).split()).strip(" :-")
        if rest != part and len(re.findall(r"[a-z]+", rest, re.I)) <= 2:   # nothing left but "at high", "in"
            continue
        kept.append(rest)
    out = prompt if kept == parts else ", ".join(re.sub(r"^and\s+", "", p) for p in kept) or prompt
    if not re.search(r"\b\d+(girl|boy)s?\b", out, re.I) and _MAN.search(out) and _WOMAN.search(out):
        out = f"1boy, 1girl, {out}"
    return out


def full_prompt(prompt: str, style: str, legacy: bool = False) -> str:
    spec = STYLES[style]
    prompt = _tidy(prompt.strip()).rstrip(",")
    if _no_people(prompt, style) and "no humans" not in prompt.lower():
        prompt = f"no humans, {prompt}"
    male, female = _sexes(prompt)
    if style == "anime" and male and not female and "male focus" not in prompt.lower():
        # without it Animagine draws "1boy" with long or messy hair as a girl (and pastes any beard onto her)
        head, _, rest = prompt.partition(",")
        prompt = f"{head}, male focus,{rest}" if rest else f"{head}, male focus"
    if _flat(prompt, style):
        # a cover on a plain background: "simple/plain background" first (the text encoder drops whatever passes
        # ~75 tokens), the colour last (up front it leaks into the hair and clothes; the render repaints the
        # background to the exact colour anyway), and no "cinematic lighting", which pulls in a lit scene
        tags = [t.strip() for t in prompt.split(",")]
        back = [t for t in tags if t.lower().endswith("background")]
        if legacy:  # how covers drawn before 2026-10-17 evening were worded: every background tag first
            back = back[:1] + ["plain background"] + back[1:] if "plain background" not in back else back
            return f"{spec['prefix']}{', '.join(back + [t for t in tags if t not in back])}, anime illustration"
        plain = [t for t in back if t.lower() in ("simple background", "plain background")]
        plain += [] if "plain background" in (t.lower() for t in plain) else ["plain background"]
        colour = [t for t in back if t not in plain]
        return f"{spec['prefix']}{', '.join(plain + [t for t in tags if t not in back] + colour)}, anime illustration"
    return f"{spec['prefix']}{prompt}{spec['suffix']}"


def _flat(prompt: str, style: str) -> bool:
    """An anime picture on a plain background (a music video's cover picture)."""
    return style == "anime" and "simple background" in prompt.lower()


FLAT_NEGATIVE = ("scenery, outdoors, indoors, building, architecture, window, sky, detailed background, gradient "
                 "background, abstract background, multicolored background, patterned background, paint splatter, "
                 "splashes, border, frame, picture frame, panel, from below, foreshortening, reaching towards viewer")


def _sex_negative(prompt: str, style: str) -> str:
    """Keep an anime man from turning into a girl, and keep beards off women."""
    if style != "anime":
        return ""
    if _no_people(prompt, style):
        return "1girl, 1boy, human, humanoid, person, face, kemonomimi, anthropomorphic"
    male, female = _sexes(prompt)
    if male and not female:
        return "1girl, female, breasts, feminine, makeup, lipstick"
    if female and not male:
        return "facial hair, mustache, beard, stubble"
    return ""


def cache_file(prompt: str, style: str, size: tuple[int, int], seed: int, hires: bool = True, negative: str = "",
               reference: Path | None = None, legacy: bool = False) -> Path:
    """Where generate() keeps this picture (it may not be drawn yet)."""
    w, h = base_size(size)
    # the full prompt and hi-res scale are part of the key, so changing a look's wording draws new pictures
    ref = f"\nref {hashlib.sha1(reference.read_bytes()).hexdigest()[:12]} {IP_SCALE}" if reference else ""
    key = hashlib.sha1(f"{style}\n{w}x{h}\n{seed}\n{hires}{HIRES_SCALE}\n{negative}{_sex_negative(prompt, style)}{FLAT_NEGATIVE if _flat(prompt, style) else ''}\n"
                       f"{full_prompt(prompt.strip(), style, legacy)}{ref}"
                       .encode()).hexdigest()[:16]
    return GEN_CACHE / f"{style}-{key}.png"


def drawn(prompt: str, style: str, size: tuple[int, int], seed: int) -> Path | None:
    """The picture if generate() already drew it, else None (nothing is drawn)."""
    if style not in STYLES or not prompt.strip():
        return None
    for legacy in (False, True):  # a cover drawn under the old wording is still that picture
        out = cache_file(prompt, style, size, seed, legacy=legacy)
        if out.exists() and out.stat().st_size:
            return out
    return None


_CFG_INPUTS = ["prompt_embeds", "add_text_embeds", "add_time_ids"]


step_hook = None   # a caller that shows progress sets this: step_hook(phase, done, total), once per drawing step
_phase = "drawing"


def _report(done: int, total: int) -> None:
    hook = step_hook
    if hook:
        try:
            hook(_phase, done, total)
        except Exception:   # progress is only for show: it must never stop a picture
            pass


def _guidance_until(fraction: float, image_embeds: list):
    """A step callback that stops classifier-free guidance after `fraction` of the steps: from then on the UNet sees
    only the prompt half of the batch (diffusers' documented way to change guidance mid-run). `image_embeds`: the
    IP-Adapter inputs the pipeline uses (see _run), halved too since they aren't among the callback's tensors."""
    def callback(pipe, i, t, kw):
        _report(i + 1, pipe.num_timesteps)
        if i == int(pipe.num_timesteps * fraction):
            pipe._guidance_scale = 0.0
            for k in _CFG_INPUTS:
                kw[k] = kw[k].chunk(2)[-1]
            for embeds in image_embeds:
                embeds[:] = [e.chunk(2)[-1] for e in embeds]
        return kw

    return callback


def _run(pipe, guided: float, **kwargs):
    """pipe(**kwargs) with guidance switched off after `guided` of the steps; returns the picture."""
    image_embeds: list = []
    if kwargs.get("ip_adapter_image") is not None:  # keep hold of the list the pipeline loops over
        prepare = pipe.prepare_ip_adapter_image_embeds
        pipe.prepare_ip_adapter_image_embeds = lambda *a, **k: image_embeds.append(prepare(*a, **k)) or image_embeds[-1]
    try:
        return pipe(**kwargs, callback_on_step_end=_guidance_until(guided, image_embeds),
                    callback_on_step_end_tensor_inputs=_CFG_INPUTS).images[0]
    finally:
        pipe.__dict__.pop("prepare_ip_adapter_image_embeds", None)


def generate(prompt: str, style: str, size: tuple[int, int], seed: int | None = None, hires: bool = True,
             negative: str = "", reference: Path | None = None, log=print) -> Path:
    """One picture of `prompt` in a look from STYLES, shaped for a frame of `size` (it's cropped to fit later).

    `seed` fixes the result (the same seed and prompt give the same picture); None derives one from the prompt.
    `hires`: redraw HIRES_SCALE x bigger for detail (about twice as slow). Cached: the same request comes straight back.
    `reference`: a real photo of the subject for IP-Adapter to copy its look from.
    """
    if style not in STYLES:
        raise ValueError(f"Unknown art style {style!r}")
    prompt = prompt.strip()
    if not prompt:
        raise ValueError("Say what the picture should show.")
    w, h = base_size(size)
    if seed is None:
        seed = default_seed(prompt)
    out = cache_file(prompt, style, size, seed, hires, negative, reference)
    if out.exists() and out.stat().st_size:
        return out
    old = cache_file(prompt, style, size, seed, hires, negative, reference, legacy=True)
    if _flat(prompt, style) and old.exists() and old.stat().st_size:  # drawn under the old cover wording: keep it
        return old
    with _lock:
        import torch
        from diffusers import StableDiffusionXLImg2ImgPipeline
        from PIL import Image

        spec = STYLES[style]
        pipe = _load(style, log)
        if reference:
            _ip_adapter(pipe, log)
        ip = {}
        if getattr(pipe, "image_encoder", None) is not None:
            # once loaded, the model needs a photo every time: a blank one at no weight draws as without IP-Adapter
            pipe.set_ip_adapter_scale(IP_SCALE if reference else 0.0)
            ip = {"ip_adapter_image": _reference_image(reference) if reference else Image.new("RGB", (224, 224))}
        neg = ", ".join(x for x in (spec["negative"], _sex_negative(prompt, style), negative,
                                    FLAT_NEGATIVE if _flat(prompt, style) else "") if x)
        # on a Mac the seed's noise comes from the CPU: diffusers' advice, for the same picture every time
        generator = torch.Generator("cuda" if device() == "cuda" else "cpu").manual_seed(seed)
        global _phase
        _phase = "drawing"
        image = _run(pipe, CFG_UNTIL[0], prompt=full_prompt(prompt, style), negative_prompt=neg, width=w, height=h,
                     num_inference_steps=spec["steps"], guidance_scale=spec["cfg"], generator=generator, **ip)
        if hires:
            # the same modules, not from_pipe(): that made a second copy of the model (14 GB on a 12 GB card)
            _phase = "detail"
            refine = StableDiffusionXLImg2ImgPipeline(**pipe.components)
            refine.set_progress_bar_config(disable=True)
            image = image.resize((round(w * HIRES_SCALE / 8) * 8, round(h * HIRES_SCALE / 8) * 8), resample=3)  # bicubic
            image = _run(refine, CFG_UNTIL[1], prompt=full_prompt(prompt, style), negative_prompt=neg, image=image,
                         strength=0.38, num_inference_steps=HIRES_STEPS, guidance_scale=spec["cfg"],
                         generator=generator, **ip)
        GEN_CACHE.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".part.png")
        image.save(tmp)
        os.replace(tmp, out)
    return out


def outpaint(image, mask, prompt: str, style: str, seed: int, log=print, tidy=None):
    """Paint the white part of `mask` (a PIL "L" image) in `image` (a PIL picture at an SDXL size) so it continues
    the rest: a picture widened to another shape. The unpainted part is kept exactly; the result then gets the same
    hi-res pass as generate(). `tidy`: a function (PIL picture -> PIL picture) run before that pass, e.g. to flatten
    a background, so the pass doesn't sharpen a faint seam into a drawn line. Returns a PIL picture HIRES_SCALE x
    bigger."""
    import torch
    from diffusers import StableDiffusionXLImg2ImgPipeline, StableDiffusionXLInpaintPipeline
    from PIL import Image, ImageFilter

    with _lock:
        spec = STYLES[style]
        pipe = _load(style, log)
        ip = {}
        if getattr(pipe, "image_encoder", None) is not None:  # loaded for an earlier picture: draw as without it
            pipe.set_ip_adapter_scale(0.0)
            ip = {"ip_adapter_image": Image.new("RGB", (224, 224))}
        neg = ", ".join(x for x in (spec["negative"], _sex_negative(prompt, style),
                                    FLAT_NEGATIVE if _flat(prompt, style) else "") if x)
        generator = torch.Generator("cuda" if device() == "cuda" else "cpu").manual_seed(seed)
        paint = StableDiffusionXLInpaintPipeline(**pipe.components)  # the same modules: no second copy
        paint.set_progress_bar_config(disable=True)
        # full guidance throughout (not _run): the inpainting blend splits its mask by guidance, and switching it
        # off midway leaves the mask and the picture with different batch sizes
        painted = paint(prompt=full_prompt(prompt, style), negative_prompt=neg, image=image, mask_image=mask,
                        width=image.width, height=image.height, strength=0.99, num_inference_steps=spec["steps"] + 8,
                        guidance_scale=spec["cfg"], generator=generator, **ip).images[0]
        # what wasn't to be painted stays exactly as it was: the blend runs outside it (the painted part shrunk
        # first), never over its outline
        soft = mask.filter(ImageFilter.MinFilter(13)).filter(ImageFilter.GaussianBlur(4))
        image = Image.composite(painted, image, soft)
        if tidy:
            image = tidy(image)
        refine = StableDiffusionXLImg2ImgPipeline(**pipe.components)
        refine.set_progress_bar_config(disable=True)
        w, h = image.size
        image = image.resize((round(w * HIRES_SCALE / 8) * 8, round(h * HIRES_SCALE / 8) * 8), resample=3)
        return _run(refine, CFG_UNTIL[1], prompt=full_prompt(prompt, style), negative_prompt=neg, image=image,
                    strength=0.3, num_inference_steps=HIRES_STEPS, guidance_scale=spec["cfg"], generator=generator,
                    **ip)
