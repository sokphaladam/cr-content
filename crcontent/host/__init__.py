"""The talking host: a cartoon character that lip-syncs the voiceover, tilts its head, glances and gestures.

Rhubarb Lip Sync finds the mouth shapes in the voice; everything is drawn here from the character's picture layers
(crcontent/host/<character>, made by its build.py) and streamed into FFmpeg over the picture, under the captions.
numpy, OpenCV and Pillow are imported when a host is drawn: the desktop engine has them only with its AI add-on."""
import hashlib
import json
import random
import re
import subprocess
import sys
import tempfile
import time
import wave
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FPS = 30
MOUTHS = "ABCDEFX"
HERE = Path(__file__).parent
DROP = 0.35  # seconds the host takes to land on the end card


RHUBARB = "https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v1.14.0/Rhubarb-Lip-Sync-1.14.0-{}.zip"
RHUBARB_SHA256 = {"Windows": "62fa416a8d5e382a3828ee4bef358ce520d0b4cabdeaea75a7ac266d098d1fe3",
                  "macOS": "f991deacac6c973a14a4431a16a58b842f436531e120cfaea142c87c0d3ab4c5"}


def rhubarb() -> Path | None:
    """Rhubarb Lip Sync's program: in the data folder's tools, or where the hand-made avatar clips keep it."""
    from ..config import CODE_DIR, ROOT

    for base in (ROOT / "tools", CODE_DIR / "avatar-lipsync" / "tools"):
        for name in ("rhubarb.exe", "rhubarb"):
            if (base / "rhubarb" / name).is_file():
                return base / "rhubarb" / name
    return None


def install_rhubarb(log=print) -> Path:
    """Download Rhubarb Lip Sync into the data folder's tools (once), and return its program."""
    import requests

    from ..config import ROOT

    system = {"win32": "Windows", "darwin": "macOS"}.get(sys.platform)
    if not system:
        raise RuntimeError("Rhubarb Lip Sync isn't installed (it goes in the data folder: tools/rhubarb)")
    folder = ROOT / "tools" / "rhubarb"
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile(dir=folder) as f:
        digest, got, said = hashlib.sha256(), 0, time.time()
        try:
            with requests.get(RHUBARB.format(system), stream=True, timeout=60) as r:
                r.raise_for_status()
                mb = int(r.headers.get("content-length") or 0) // 1_000_000
                log(f"      downloading the lip-sync program, only this once ({mb} MB)")
                for chunk in r.iter_content(1 << 16):
                    f.write(chunk)
                    digest.update(chunk)
                    got += len(chunk)
                    if time.time() - said > 5:
                        said = time.time()
                        log(f"      lip-sync program: {got // 1_000_000} of {mb} MB")
        except requests.RequestException as e:
            raise RuntimeError("the lip-sync program couldn't be downloaded; check the internet and render again") from e
        if digest.hexdigest() != RHUBARB_SHA256[system]:
            raise RuntimeError("the lip-sync program's download was damaged; render again")
        with zipfile.ZipFile(f) as z:
            # the program goes last: once it's there, everything it needs is too
            for item in sorted(z.infolist(), key=lambda i: Path(i.filename).stem == "rhubarb"):
                name = item.filename.partition("/")[2]  # without the archive's own top folder
                if item.is_dir() or not name.startswith(("res/", "rhubarb", "LICENSE")):
                    continue
                target = folder / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(item))
    program = rhubarb()
    if not program:
        raise RuntimeError("the lip-sync program is missing from its download")
    program.chmod(0o755)  # a zip doesn't keep the Mac's "may run" mark
    return program


def _run(cmd) -> None:
    done = subprocess.run([str(c) for c in cmd], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode:
        raise RuntimeError(f"{Path(str(cmd[0])).name} failed: {done.stderr.strip()[-600:]}")


def listen(audio: Path, tmp: Path, program: Path, recognizer: str = "phonetic") -> tuple[Path, list[dict], int]:
    """(the voice as a wav, its mouth shapes, its length in frames)."""
    wav, cues = tmp / "voice.wav", tmp / "mouth.json"
    _run(["ffmpeg", "-y", "-v", "error", "-i", audio, "-vn", "-ac", 1, "-ar", 48000, "-c:a", "pcm_s16le", wav])
    _run([program, "-q", "-r", recognizer, "-f", "json", "--extendedShapes", "X", "-o", cues, wav])
    with wave.open(str(wav)) as w:
        total = max(1, round(w.getnframes() / w.getframerate() * FPS))
    return wav, json.loads(cues.read_text("utf-8"))["mouthCues"], total


def loudness(wav: Path, frames: int):
    """One smoothed 0..1 value per video frame."""
    import numpy as np

    with wave.open(str(wav)) as w:
        rate = w.getframerate()
        samples = np.frombuffer(w.readframes(w.getnframes()), np.int16) / 32768
    step = rate / FPS
    chunks = (samples[int(i * step):int((i + 1) * step)] for i in range(frames))
    rms = np.array([np.sqrt(np.mean(c ** 2)) if len(c) else 0.0 for c in chunks])
    if frames >= 7:
        rms = np.convolve(rms, np.ones(7) / 7, mode="same")
    return rms / rms.max() if rms.max() > 0 else rms


def value_at(cues: list[dict], t: float, default: str) -> str:
    return next((c["value"] for c in cues if c["start"] <= t < c["end"]), default)


def blink_frames(total: int, seed) -> dict[int, str]:
    """{frame: face} for every blink: half shut, shut, shut, half shut."""
    rng, out, f = random.Random(seed), {}, 0
    while True:
        f += int(rng.uniform(2.0, 4.5) * FPS)
        if f >= total:
            return out
        out.update(zip(range(f, f + 4), ("blink_half", "blink", "blink", "blink_half")))


def ease(steps, sigma: float):
    """Turns sudden jumps into smooth moves (they start a little before the word, as people's do)."""
    import cv2
    import numpy as np

    return cv2.GaussianBlur(np.float32(steps)[None], (0, 0), sigma, borderType=cv2.BORDER_REPLICATE)[0]


def beats(volume) -> list[tuple[int, int, bool]]:
    """Every phrase, long ones split about every 2 s: (first frame, end frame, it starts a phrase)."""
    import numpy as np

    talking = np.convolve(volume > 0.07, np.ones(9), mode="same") > 0
    out, f, total = [], 0, len(volume)
    while f < total:
        if not talking[f]:
            f += 1
            continue
        end = f
        while end < total and talking[end]:
            end += 1
        cuts = np.linspace(f, end, max(1, round((end - f) / (2 * FPS))) + 1).astype(int)
        out += [(int(a), int(b), i == 0) for i, (a, b) in enumerate(zip(cuts, cuts[1:]))]
        f = end
    return out


GESTURES = {"point": (6, 118), "open": (88, 92), "small": (24, 30), "left": (105, 10)}  # left, right wing in degrees


def performance(volume, moods: list[str], seed, energy: float, arm: str):
    """How a person explaining something would move: a value per frame for each part (degrees, px), and the glances."""
    import numpy as np

    rng, total = random.Random(seed), len(volume)
    m = {k: np.zeros(total, np.float32) for k in ("tilt", "turn", "nod", "left", "right")}
    gaze, side, last = [""] * total, 1, ""
    for start, end, first in beats(volume):
        mood = moods[min(start + 3, total - 1)]
        side = -side if rng.random() < 0.7 else side
        m["tilt"][start:end] = side * rng.uniform(2, 5) * (1.5 if mood == "curious" else 1)
        m["turn"][start:end] = side * rng.uniform(3, 11)
        m["nod"][start:end] = rng.uniform(-4, 4) + (-5 if mood == "surprised" else 4 if mood == "serious" else 0)
        # look away while starting a thought, then back at the viewer
        away = min(end, start + int(rng.uniform(0.5, 0.9) * FPS))
        if first or rng.random() < 0.4:
            gaze[start:away] = [rng.choice(("_left", "_right", "_up"))] * (away - start)
        choices = {"both": ["point", "open", "small", "left"], "right": ["point", "open", "small"],
                   "left": ["left", "open", "small"]}[arm] if mood != "surprised" else ["open"]
        gesture = last = rng.choice([c for c in choices if c != last] or choices)
        hold = min(end, start + int(rng.uniform(1.0, 1.7) * FPS))
        left, right = GESTURES[gesture]
        m["left"][start:hold], m["right"][start:hold] = left * rng.uniform(0.9, 1.1), right * rng.uniform(0.9, 1.1)
    t = np.arange(total) / FPS
    stress = ease(volume, 1.5) - ease(volume, 12)  # above 0 on stressed syllables
    out = {"tilt": ease(m["tilt"], 5) + 0.8 * np.sin(t * 1.3), "turn": ease(m["turn"], 5) + 1.5 * np.sin(t * 0.9 + 1),
           "nod": ease(m["nod"], 4) + 16 * stress, "sway": 0.7 * np.sin(t * 1.05) + 0.12 * ease(m["tilt"], 9)}
    for wing in ("left", "right"):
        up = ease(m[wing], 4)
        out[wing] = up + stress * (14 + 0.35 * up) + 1.5 * np.sin(t * 1.9 + (wing == "left"))
    return {k: np.float32(v * energy) for k, v in out.items()}, gaze


def _over(under, top):
    """`top` drawn on `under`, in place, only where `top` has anything (both with their colours times alpha)."""
    import numpy as np

    ys, xs = np.flatnonzero(top[..., 3].max(1) > 0.5), np.flatnonzero(top[..., 3].max(0) > 0.5)
    if len(ys):
        box = slice(ys[0], ys[-1] + 1), slice(xs[0], xs[-1] + 1)
        under[box] = top[box] + under[box] * (1 - top[box][..., 3:] / 255)
    return under


def _swing(image, pivot, angle: float, dx: float = 0, dy: float = 0):
    import cv2

    turn = cv2.getRotationMatrix2D(tuple(map(float, pivot)), float(angle), 1)
    turn[:, 2] += dx, dy
    return cv2.warpAffine(image, turn, image.shape[1::-1], flags=cv2.INTER_LINEAR)


class Character:
    """A character folder's layers. Without a rig.json it has no wings or glances: only its head bobs."""

    def __init__(self, folder: Path):
        import numpy as np
        from PIL import Image

        def layer(path: Path):
            if not path.exists():
                raise RuntimeError(f"Missing picture: {path}")
            rgba = np.asarray(Image.open(path).convert("RGBA")).astype(np.float32)
            rgba[..., :3] *= rgba[..., 3:] / 255  # colours times alpha: moving a layer then leaves no dark edges
            return rgba

        self.body, self.head = layer(folder / "body.png"), layer(folder / "head.png")
        self.mouths = {m: layer(folder / "mouth" / f"{m}.png") for m in MOUTHS}
        self.faces = {p.stem: layer(p) for p in (folder / "face").glob("*.png")}
        for name in ("neutral", "blink"):
            if name not in self.faces:
                raise RuntimeError(f"Missing picture: {folder / 'face' / (name + '.png')}")
        self.rig, self.extra = None, {}
        if (folder / "rig.json").exists():
            self.rig = json.loads((folder / "rig.json").read_text("utf-8"))
            self.extra = {name: layer(folder / f"{name}.png") for name in ("front", "wing_left", "wing_right")}
        for image in (self.head, *self.mouths.values(), *self.faces.values(), *self.extra.values()):
            if image.shape != self.body.shape:
                raise RuntimeError("Every layer must have the same canvas size as body.png")
        self.height, self.width = self.body.shape[:2]
        if self.width % 2 or self.height % 2:
            raise RuntimeError("Canvas width and height must be even numbers")

    def frames(self, wav: Path, cues: list[dict], total: int, moods: list[str], seed, *, energy: float = 1,
               arm: str = "both", bob: float = 14, shown=None, background=None):
        """Every video frame as RGBA bytes. `shown(second)` False: an empty frame (quick). `background`: an RGB
        colour behind the character instead of transparency."""
        import cv2
        import numpy as np

        volume, blinks = loudness(wav, total), blink_frames(total, seed)
        shapes = [value_at(cues, f / FPS, "X") for f in range(total)]
        rig, empty = self.rig, bytes(self.width * self.height * 4)
        reach = (rig or {}).get("reach", (1, 1))  # how much of a gesture each wing can make
        move, gaze = performance(volume, moods, seed, energy, arm) if rig else (None, [""] * total)
        rows, cols = np.mgrid[0:self.height, 0:self.width].astype(np.float32)
        if rig:
            fx, fy, sx, sy = rig["face"]
            bulge = np.float32(np.exp(-((cols - fx) / sx) ** 2 - ((rows - fy) / sy) ** 2))

        def draw(f: int) -> bytes:
            if shown and not shown(f / FPS):
                return empty
            face = blinks.get(f, moods[f] + (gaze[f] if energy else ""))
            if face not in self.faces:  # a character without half blinks or glances
                face = "blink" if f in blinks else moods[f]
            looks = _over(self.head.copy(), self.faces[face])
            top = _over(looks.copy(), self.mouths[shapes[f]])
            if f and shapes[f - 1] != shapes[f]:  # a half-way frame between two mouth shapes
                top = (top + _over(looks, self.mouths[shapes[f - 1]])) / 2
            dy = -volume[f] * bob
            if rig:
                # the face slides over the head: reads as turning and nodding
                top = cv2.remap(top, cols - bulge * move["turn"][f], rows - bulge * move["nod"][f], cv2.INTER_LINEAR)
                top = _swing(top, rig["neck"], -move["tilt"][f], move["turn"][f] * 0.5, dy * 0.6)
                frame = _over(self.body.copy(), top)
                _over(frame, _swing(self.extra["wing_left"], rig["left"], -move["left"][f] * reach[0]))
                _over(frame, _swing(self.extra["wing_right"], rig["right"], move["right"][f] * reach[1]))
                _over(frame, self.extra["front"])
                frame = _swing(frame, (self.width / 2, self.height * 0.94), -move["sway"][f])
            else:
                frame = _over(self.body.copy(), _swing(top, (0, 0), 0, 0, round(dy)))
            alpha = frame[..., 3:]
            if background is None:
                frame[..., :3] *= 255 / np.maximum(alpha, 1)
            else:
                frame[..., :3] += np.float32(background) * (1 - alpha / 255)
                alpha[:] = 255
            return np.clip(frame + 0.5, 0, 255).astype(np.uint8).tobytes()

        with ThreadPoolExecutor(4) as pool:
            for start in range(0, total, 16):  # a few at a time, so the frames don't pile up in memory
                yield from pool.map(draw, range(start, min(start + 16, total)))


def stream(cmd: list[str], frames, cwd: Path | None = None, each=None) -> None:
    """Runs an FFmpeg command that reads raw frames from its input. `each(n)` is called after every frame."""
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err)
        try:
            for n, data in enumerate(frames):
                proc.stdin.write(data)
                if each:
                    each(n)
            proc.stdin.close()
        except (BrokenPipeError, OSError):  # FFmpeg gave up: its message says why
            pass
        except BaseException:  # stopped, or a frame failed: don't leave FFmpeg waiting
            proc.kill()
            proc.wait()
            raise
        if proc.wait():
            err.seek(0)
            raise RuntimeError(f"ffmpeg failed: {err.read().decode('utf-8', 'replace').strip()[-1500:]}")


SENTENCE_END = re.compile(r"[.!?។៕…][\"'”’)]*$")
QUESTION = re.compile(r"\?[\"'”’)]*$|^(តើ|ហេតុអ្វី)")  # Khmer often asks without a question mark
GRAVE = re.compile(r"\b(extinct(ion)?|endangered|threatened|die[sd]?|dying|dead(ly)?|death|kill(s|ed|ing)?|danger(s|ous)?|"
                   r"poach(ed|ing|ers)?|venom(ous)?|poison(ous)?|war|victims?)\b|ផុតពូជ|ស្លាប់|គ្រោះថ្នាក់|រងគ្រោះ|សង្គ្រាម|សម្លាប់", re.I)
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
SURPRISE = 2.5  # seconds a surprised face lasts at most


def _big_number(text: str) -> bool:
    """A number worth a surprised face: 100 or more, but not a year."""
    for n in NUMBER.findall(text):
        value = float(n.replace(",", ""))
        if value >= 100 and not ("," not in n and "." not in n and 1000 <= value <= 2100):
            return True
    return False


def expressions(scenes: list[tuple[float, list, list[str]]]) -> list[dict]:
    """The host's faces from what is said: [{"start", "end", "value"}] in seconds, the first that fits a moment wins.
    scenes: (start in the video, its words, the words its script marks as hits). Questions are curious, big numbers
    and hit words surprised, danger and death serious, and the hook opens curious; everything else stays neutral."""
    from ..pacing import impacts

    asked, wow, grave, hook = [], [], [], []
    for n, (at, words, marked) in enumerate(scenes):
        sentence: list = []
        for k, word in enumerate(words):
            sentence.append(word)
            if not SENTENCE_END.search(word.text.strip()) and k < len(words) - 1:
                continue
            text = "".join(w.text + ("" if w.glue else " ") for w in sentence).strip()
            start, end = at + sentence[0].start, at + word.end + 0.2

            def cue(value: str, a: float = start, b: float = end) -> dict:
                return {"start": round(max(a - 0.1, 0), 3), "end": round(b, 3), "value": value}

            hits = impacts(sentence, marked) + [w.start for w in sentence if _big_number(w.text)]
            if QUESTION.search(text):
                asked.append(cue("curious"))
            elif GRAVE.search(text):
                grave.append(cue("serious"))
            elif hits:
                first = at + min(hits)
                wow.append(cue("surprised", first, min(max(end, first + 1), first + SURPRISE)))
            elif n == 0 and not hook and sentence[0] is words[0]:
                hook.append(cue("curious"))
            sentence = []
    return asked + grave + wow + hook


def windows(host, hook_end: float, total: float, cards: list[tuple[float, float]]) -> list[dict]:
    """When and where the host shows: [{"start", "end", "x", "y", "size", "drop"}], in seconds; places as in
    script.HostPlace. The end card is a full-frame card that runs to the end of the video."""
    card = next((a for a, b in cards if b >= total - 1 and a > 0), None)
    until = card if card is not None and host.end != "stay" else total
    place = host.place.model_dump()
    if host.show == "ends":
        out = [{"start": 0.0, "end": min(hook_end, until), **place, "drop": False}]
        if card is not None and host.end == "stay":
            out.append({"start": card, "end": total, **place, "drop": False})
    else:
        out = [{"start": 0.0, "end": until, **place, "drop": False}]
    if card is not None and host.end == "sign":
        out.append({"start": card, "end": total, **host.end_place.model_dump(), "drop": True})
    return out


def overlay(work: Path, picture: str, host, hook_end: float, cards: list[tuple[float, float]], seed: str,
            size: tuple[int, int], log=print, faces: list[dict] | None = None, text: str = "") -> str:
    """work/<picture> with the host over it, as a new file name in work/. The picture's own sound is the voice it
    speaks; `faces`: expressions() of the script; `text`: an .ass file in work/ to burn in under the host. Raises when it
    can't be drawn."""
    from .. import addons
    from ..render import _on_cpu, _with_emoji, duration, intermediate

    if addons.needed():  # the installed app has no NumPy of its own
        raise RuntimeError("the host needs the AI add-on: install it in Settings, AI features")
    program = rhubarb() or install_rhubarb(log)
    W, H = size
    out, length = "picture_host.mkv", duration(work / picture)
    character = Character(HERE / host.character)
    with tempfile.TemporaryDirectory() as tmp:
        wav, cues, total = listen(work / picture, Path(tmp), program)
        total = max(1, total - 3)  # the sound can outlast the picture by a frame or two, which would make the video longer
        spans = windows(host, hook_end, length, cards)
        # the wing on the side of the middle of the frame points; near the middle, both do
        arm = "right" if host.place.x < 0.4 else "left" if host.place.x > 0.6 else "both"
        n = len(spans)
        chain = [f"[1:v]split={n}" + "".join(f"[s{k}]" for k in range(n))] if n > 1 else ["[1:v]null[s0]"]
        last = "0:v"
        if text:
            chain.append(f"[0:v]ass={_with_emoji(work, text)}:fontsdir=fonts:shaping=complex[text]")
            last = "text"
        for k, s in enumerate(spans):
            w = max(2, round(s["size"] * W / 2) * 2)
            h = max(2, round(w * character.height / character.width / 2) * 2)
            x, y = round(s["x"] * W - w / 2), round(s["y"] * H - h / 2)
            # it lands from above the frame, slowing down
            fall = f"-{y + h}*pow(1-clip((t-{s['start']:.3f})/{DROP},0,1),3)" if s["drop"] else ""
            chain.append(f"[s{k}]scale={w}:{h}[h{k}]")
            chain.append(f"[{last}][h{k}]overlay=x={x}:y='{y}{fall}':eof_action=repeat:"
                         f"enable='gte(t,{s['start']:.3f})*lt(t,{s['end']:.3f})'[o{k}]")
            last = f"o{k}"
        cmd = ["ffmpeg", "-y", "-hide_banner", "-v", "error", "-i", picture, "-f", "rawvideo", "-pix_fmt", "rgba",
               "-s", f"{character.width}x{character.height}", "-r", str(FPS), "-i", "-", "-filter_complex", ";".join(chain),
               "-map", f"[{last}]", "-map", "0:a?", *intermediate(), "-pix_fmt", "yuv420p", "-c:a", "copy", out]

        def each(n: int) -> None:  # a line now and then also lets a stopped job stop here
            if n and n % (10 * FPS) == 0:
                log(f"      host: {n // FPS} of {total // FPS} s drawn")

        moods = [value_at(faces or [], f / FPS, "neutral") for f in range(total)]

        def frames():
            return character.frames(wav, cues, total, moods, seed, energy=host.energy, arm=arm,
                                    shown=lambda t: any(s["start"] <= t + 0.05 and t - 0.05 < s["end"] for s in spans))

        try:
            stream(cmd, frames(), cwd=work, each=each)
        except RuntimeError as e:
            if (cpu := _on_cpu(cmd)) is None:
                raise
            log(f"      ! the GPU encoder refused the host ({str(e).splitlines()[-1][:120]}): trying on the CPU")
            stream(cpu, frames(), cwd=work, each=each)
    return out
