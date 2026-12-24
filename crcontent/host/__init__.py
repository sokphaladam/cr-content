"""The talking host: a cartoon character that lip-syncs the voiceover, tilts its head, glances and gestures.

Rhubarb Lip Sync finds the mouth shapes in the voice; everything is drawn here from the character's picture layers
(crcontent/host/<character>, made by its build.py) and streamed into FFmpeg over the picture, under the captions.
numpy, OpenCV and Pillow are imported when a host is drawn: the desktop engine has no numpy of its own (runtime.py
installs it)."""
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import motion, runtime, visemes
from .analysis import FPS, MOUTHS, levels, listen, loudness
from .performance import events, expressions, value_at  # noqa: F401  (events, expressions: the pipeline's)

HERE = Path(__file__).parent
VERSION = 1  # the host as drawn from the same voice and script: raise it when it moves or looks different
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

    def __init__(self, folder: Path, scale: float = 1):
        """`scale`: below 1, a smaller canvas (quicker to draw), for a host that shows small."""
        import cv2
        import numpy as np
        from PIL import Image

        def layer(path: Path):
            if not path.exists():
                raise RuntimeError(f"Missing picture: {path}")
            rgba = np.asarray(Image.open(path).convert("RGBA")).astype(np.float32)
            rgba[..., :3] *= rgba[..., 3:] / 255  # colours times alpha: moving a layer then leaves no dark edges
            if scale >= 1:
                return rgba
            size = [max(2, round(side * scale / 2) * 2) for side in rgba.shape[1::-1]]
            return cv2.resize(rgba, size, interpolation=cv2.INTER_AREA)

        self.body, self.head = layer(folder / "body.png"), layer(folder / "head.png")
        self.mouths = {m: layer(folder / "mouth" / f"{m}.png") for m in MOUTHS}
        self.faces = {p.stem: layer(p) for p in (folder / "face").glob("*.png")}
        for name in ("neutral", "blink"):
            if name not in self.faces:
                raise RuntimeError(f"Missing picture: {folder / 'face' / (name + '.png')}")
        self.rig, self.extra = None, {}
        if (folder / "rig.json").exists():
            self.rig = json.loads((folder / "rig.json").read_text("utf-8"))
            if scale < 1:  # its joints are in pixels
                self.rig |= {k: [v * scale for v in self.rig[k]] for k in ("neck", "face", "left", "right")}
            self.extra = {name: layer(folder / f"{name}.png") for name in ("front", "wing_left", "wing_right")}
        for image in (self.head, *self.mouths.values(), *self.faces.values(), *self.extra.values()):
            if image.shape != self.body.shape:
                raise RuntimeError("Every layer must have the same canvas size as body.png")
        self.scale = min(scale, 1)
        self.height, self.width = self.body.shape[:2]
        if self.width % 2 or self.height % 2:
            raise RuntimeError("Canvas width and height must be even numbers")

    def frames(self, wav: Path, cues: list[dict], total: int, moods: list[str], seed, *, energy: float = 1,
               performance=None, events=(), transition: float = visemes.TRANSITION, arm: str = "both", bob: float = 14,
               shown=None, background=None, part: tuple[int, int] | None = None):
        """Every video frame as RGBA bytes. `energy`, `performance`: how much it moves (motion.settings); `events`: what
        it reacts to (performance.events). `shown(second)` False: an empty frame (quick). `background`: an RGB colour
        behind the character instead of transparency. `part`: only these frames (first, end), the same as in the whole."""
        import cv2
        import numpy as np

        how = motion.settings(energy, performance)
        volume, blinks = loudness(wav, total), motion.blink_frames(total, seed, how["blink_rate"])
        shapes = visemes.mouths(cues, levels(wav, total), transition)
        if performance is not None:
            bob *= how["head_motion"]
        rig, empty = self.rig, bytes(self.width * self.height * 4)
        reach = (rig or {}).get("reach", (1, 1))  # how much of a gesture each wing can make
        bob *= self.scale
        move, gaze = (motion.curves(volume, moods, list(events), seed, how, arm, rig.get("limits")) if rig else
                      (None, [""] * total))
        if move:
            move["turn"], move["nod"] = move["turn"] * self.scale, move["nod"] * self.scale  # these are pixels
        rows, cols = np.mgrid[0:self.height, 0:self.width].astype(np.float32)
        if rig:
            fx, fy, sx, sy = rig["face"]
            bulge = np.float32(np.exp(-((cols - fx) / sx) ** 2 - ((rows - fy) / sy) ** 2))

        def draw(f: int) -> bytes:
            if shown and not shown(f / FPS):
                return empty
            face = blinks.get(f, moods[f] + gaze[f])
            if face not in self.faces:  # a character without half blinks or glances
                face = "blink" if f in blinks else moods[f]
            looks = _over(self.head.copy(), self.faces[face])
            # while the mouth changes: a mix of its two shapes
            (one, much), *other = shapes[f].items()
            mouth = self.mouths[one] if not other else self.mouths[one] * much + self.mouths[other[0][0]] * other[0][1]
            top = _over(looks, mouth)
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
                edge = (alpha[..., 0] > 0) & (alpha[..., 0] < 255)  # elsewhere it's all or nothing already
                soft = frame[edge]
                soft[:, :3] *= 255 / np.maximum(soft[:, 3:], 1)
                frame[edge] = soft
            else:
                frame[..., :3] += np.float32(background) * (1 - alpha / 255)
                alpha[:] = 255
            return cv2.convertScaleAbs(frame).tobytes()

        with ThreadPoolExecutor(4) as pool:
            first, end = part or (0, total)
            for start in range(first, end, 16):  # a few at a time, so the frames don't pile up in memory
                yield from pool.map(draw, range(start, min(start + 16, end)))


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
            size: tuple[int, int], log=print, faces: list[dict] | None = None, text: str = "",
            part: tuple[float, float] | None = None, progress=None, record: dict | None = None) -> str:
    """work/<picture> with the host over it, as a new file name in work/. The picture's own sound is the voice it
    speaks; `faces`: events() of the script (or only its expressions()); `text`: an .ass file in work/ to burn in under the host.
    `part`: only these seconds (start, end) of it, moving just as in the whole; `progress(fraction)` is called as it's
    drawn; `record` gets what was drawn and from what, for the quality report. Raises when it can't be drawn."""
    from ..render import _on_cpu, _with_emoji, duration, intermediate

    state, problem = runtime.drawing(host.character)
    if state != "ready":
        raise RuntimeError(problem)
    program = rhubarb() or install_rhubarb(log)
    W, H = size
    out, length = "picture_host.mkv", duration(work / picture)
    record = {} if record is None else record
    record.update(character=host.character, art=runtime.art_version(host.character), renderer=VERSION, fps=FPS, warnings=[])
    # half as big again as it shows, so that shrinking it still smooths its edges
    sizes = [host.place.size, *([host.end_place.size] if host.end == "sign" else [])]
    character = Character(HERE / host.character, max(sizes) * W * 1.5 / 1080)
    with tempfile.TemporaryDirectory() as tmp:
        wav, cues, total = listen(work / picture, Path(tmp), program, log=log, about=record)
        total = max(1, total - 3)  # the sound can outlast the picture by a frame or two, which would make the video longer
        spans = windows(host, hook_end, length, cards)
        # the wing on the side of the middle of the frame points; near the middle, both do
        arm = "right" if host.place.x < 0.4 else "left" if host.place.x > 0.6 else "both"
        n = len(spans)
        first, end = (max(0, round(part[0] * FPS)), min(total, round(part[1] * FPS))) if part else (0, total)
        if first >= end:
            raise RuntimeError("that part is after the video's end")
        # a part keeps its times in the video until the end, so everything below is timed as in the whole
        late = f"setpts=PTS+{first / FPS:.6f}/TB," if part else ""
        chain = [f"[1:v]{late}split={n}" + "".join(f"[s{k}]" for k in range(n))] if n > 1 else [f"[1:v]{late}null[s0]"]
        last, sound = "0:v", ["-map", "0:a?", "-c:a", "copy"]
        if part:
            span = f"start={first / FPS:.6f}:end={end / FPS:.6f}"
            chain += [f"[0:v]trim={span}[part]", f"[0:a]atrim={span},asetpts=PTS-STARTPTS[sound]"]
            last, sound = "part", ["-map", "[sound]", "-c:a", "aac"]
        if text:
            chain.append(f"[{last}]ass={_with_emoji(work, text)}:fontsdir=fonts:shaping=complex[text]")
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
        if part:
            chain.append(f"[{last}]setpts=PTS-STARTPTS[done]")
            last = "done"
        cmd = ["ffmpeg", "-y", "-hide_banner", "-v", "error", "-i", picture, "-f", "rawvideo", "-pix_fmt", "rgba",
               "-s", f"{character.width}x{character.height}", "-r", str(FPS), "-i", "-", "-filter_complex", ";".join(chain),
               "-map", f"[{last}]", *sound, *intermediate(), "-pix_fmt", "yuv420p", out]

        def each(n: int) -> None:  # a line now and then also lets a stopped job stop here
            if n and n % (10 * FPS) == 0:
                log(f"      host: {n // FPS} of {(end - first) // FPS} s drawn")
            if progress and n % 5 == 0:
                progress(n / (end - first))

        looks = [e for e in faces or [] if "value" in e]
        moods = [value_at(looks, f / FPS, "neutral") for f in range(total)]
        reacts = [e for e in faces or [] if "type" in e]
        if reacts:
            log("      host reacts to: " + ", ".join(f"{e['at']:.1f}s {e['type']} ({e['reason']})"
                                                     for e in sorted(reacts, key=lambda e: e["at"])))

        def frames():
            return character.frames(wav, cues, total, moods, seed, energy=host.energy, performance=host.performance, events=reacts,
                                    transition=host.lip_sync.transition_ms / 1000, arm=arm, part=(first, end),
                                    shown=lambda t: any(s["start"] <= t + 0.05 and t - 0.05 < s["end"] for s in spans))

        try:
            began = time.time()
            stream(cmd, frames(), cwd=work, each=each)
        except RuntimeError as e:
            if (cpu := _on_cpu(cmd)) is None:
                raise
            log(f"      ! the GPU encoder refused the host ({str(e).splitlines()[-1][:120]}): trying on the CPU")
            record["warnings"].append("The GPU encoder refused it, so the CPU encoded it.")
            began, cmd = time.time(), cpu
            stream(cpu, frames(), cwd=work, each=each)
        record.update(frames=end - first, draw_seconds=round(time.time() - began, 1), video_seconds=[round(length, 3), round(duration(work / out), 3)],
                      encoder="NVENC" if "h264_nvenc" in cmd else "CPU", shown=[[round(s["start"], 2), round(s["end"], 2)] for s in spans])
        log(f"      host drawn: {end - first} frames in {record['draw_seconds']} s ({record['encoder']}), lip-sync {record['lip_sync']}")
    return out
