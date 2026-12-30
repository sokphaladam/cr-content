"""Background removal (Scene.background): the subject of a clip or photo cut out and put on a blur, a colour or a
picture. Local and free: U2-Net (Apache-2.0), which finds any subject (people, animals, things), run by OpenCV.

The result is a new clip or picture the render uses as the scene's footage, kept in cache/cutout."""
import hashlib
import json
import re
import subprocess
import threading
from fractions import Fraction
from pathlib import Path

from .config import CACHE_DIR, FPS, HEIGHT, ROOT, WIDTH
from .visuals import IMAGE_EXTS

MODEL = ROOT / "models" / "u2net.onnx"
MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx"  # 176 MB
MODEL_SHA256 = "8d10d2f3bb75ae3b6d527c77944fc5e7dcd94b29809d47a739a7a728a912b491"
DIR = CACHE_DIR / "cutout"
VERSION = 1       # bump when the cut-out is drawn differently, so kept ones are made again
COLOR = re.compile(r"#[0-9a-fA-F]{6}")
EVERY = 2         # the subject is looked for on every 2nd frame; between them the mask is the mean, which also calms it
FOUND = 0.005     # share of the picture the subject covers; less counts as "no subject"

_lock = threading.Lock()  # one network, one frame at a time
_net = None


def picture(background: str) -> Path | None:
    """The picture a scene's background names (a photo inside the data folder), else None (blur or a colour)."""
    if background == "blur" or COLOR.fullmatch(background):
        return None
    path = (ROOT / background).resolve()
    if ROOT.resolve() not in path.parents or path.suffix.lower() not in IMAGE_EXTS or not path.is_file():
        raise RuntimeError("the background picture is missing")
    return path


def _need() -> None:
    """RuntimeError without OpenCV, or without the numpy it needs (the installed app has that in its AI add-on)."""
    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401
    except ImportError:
        raise RuntimeError("it needs the AI add-on (Settings), or in a dev setup: pip install -r requirements-highlights.txt") from None


def _model(log=print):
    global _net
    if _net is None:
        import cv2

        if not MODEL.exists():
            import requests

            log("      downloading the background removal model (176 MB, once)")
            MODEL.parent.mkdir(parents=True, exist_ok=True)
            part, digest = MODEL.with_suffix(".part"), hashlib.sha256()
            try:
                with requests.get(MODEL_URL, stream=True, timeout=60) as r, open(part, "wb") as f:
                    r.raise_for_status()
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
                        digest.update(chunk)
            except requests.RequestException as e:
                raise RuntimeError(f"couldn't download the background removal model ({type(e).__name__})") from None
            if digest.hexdigest() != MODEL_SHA256:
                part.unlink()
                raise RuntimeError("the background removal model didn't download correctly: try again")
            part.replace(MODEL)
        _net = cv2.dnn.readNetFromONNX(str(MODEL))
    return _net


def _mask(bgr, log=print):
    """Where the subject is in a frame: 0..1 at the network's 320 x 320."""
    import cv2
    import numpy as np

    x = cv2.resize(bgr, (320, 320), interpolation=cv2.INTER_AREA)[:, :, ::-1].astype(np.float32)
    x = (x / max(float(x.max()), 1.0) - (0.485, 0.456, 0.406)) / (0.229, 0.224, 0.225)
    with _lock:
        net = _model(log)
        net.setInput(x.astype(np.float32).transpose(2, 0, 1)[None])
        out = net.forward(net.getUnconnectedOutLayersNames()[0])[0, 0]
    return np.clip((out - 0.1) / 0.8, 0, 1)  # firmer edges: no ghost of the old background


def _frames(src: Path, w: int, h: int, vf: str, args: list[str]):
    """The frames of `src` through `vf` as BGR arrays."""
    import numpy as np

    proc = subprocess.Popen(["ffmpeg", "-v", "error", *args, "-i", str(src), "-an", "-vf", vf, "-pix_fmt", "bgr24",
                             "-f", "rawvideo", "-"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        while len(raw := proc.stdout.read(w * h * 3)) == w * h * 3:
            yield np.frombuffer(raw, np.uint8).reshape(h, w, 3)
    finally:
        proc.kill()
        proc.stdout.close()
        proc.wait()


class _Shot:
    """How a scene's footage is read: its size, crop and background."""

    def __init__(self, footage: Path, start: float, background: str, size: tuple[int, int], fill: bool, stabilize: bool, log):
        from .render import _cover, _real_still

        self.photo = footage.suffix.lower() in IMAGE_EXTS
        self.src = _real_still(footage) if self.photo else footage
        # BT.709 like the rest of the render (it takes a clip's colours as they are); a photo is already RGB
        self.color = "" if self.photo else ",scale=in_color_matrix=bt709"
        shake = "deshake=rx=32:ry=32:edge=mirror," if stabilize and not self.photo else ""  # before the new, still background
        short = min(size) * (2 if self.photo else 1)  # a photo keeps room for the camera to move in
        fit = f"{shake}scale='if(lt(iw,ih),min(iw,{short}),-2)':'if(lt(iw,ih),-2,min(ih,{short}))',crop=trunc(iw/2)*2:trunc(ih/2)*2,setsar=1"
        self.seek = [] if self.photo else ["-stream_loop", "-1", "-ss", f"{start:.3f}"]
        # one frame first: its real size (a phone clip can be turned) and where the subject stands
        png = subprocess.run(["ffmpeg", "-v", "error", *self.seek, "-i", str(self.src), "-frames:v", "1", "-vf", fit + self.color,
                              "-c:v", "png", "-f", "image2pipe", "-"], stdin=subprocess.DEVNULL, capture_output=True, timeout=60).stdout
        import cv2
        import numpy as np

        first = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR) if png else None
        if first is None:
            raise RuntimeError(f"can't read {footage.name}")
        self.h, self.w = first.shape[:2]
        self.box = (0, 0, self.w, self.h)  # the part of the frame that's kept: x, y, width, height
        mask = _mask(first, log)
        self.found = float(mask.mean()) > FOUND
        back = picture(background)
        self.back = None
        if back and fill:
            # the new picture has to fit the video's frame, so the footage is cropped to it here, around the subject
            cw, ch = min(self.w, round(self.h * size[0] / size[1])) // 2 * 2, min(self.h, round(self.w * size[1] / size[0])) // 2 * 2
            weight = mask.sum() or 1.0
            cx = float((mask.sum(0) * np.arange(320)).sum() / weight + 0.5) / 320 if self.found else 0.5
            cy = float((mask.sum(1) * np.arange(320)).sum() / weight + 0.5) / 320 if self.found else 0.5
            self.box = (*(int(min(max(c * n - m / 2, 0), n - m)) for c, n, m in ((cx, self.w, cw), (cy, self.h, ch))), cw, ch)
        cw, ch = self.box[2:]
        if back:
            self.back = next(_frames(_real_still(back), cw, ch, _cover(cw, ch).split(",fps=")[0], []), None)
            if self.back is None:
                raise RuntimeError("can't read the background picture")
        elif background != "blur":
            self.back = np.full((ch, cw, 3), [int(background[k:k + 2], 16) for k in (5, 3, 1)], np.uint8)  # BGR
        self.fit = fit
        self.first = self.draw(first, mask)

    def draw(self, bgr, mask):
        """A frame's subject over the new background (none given: the frame itself, blurred). The mask is always made
        from the whole frame and cropped here: from a close crop the network can't tell what the subject is."""
        import cv2
        import numpy as np

        x, y, w, h = self.box
        a = cv2.resize(mask, (self.w, self.h), interpolation=cv2.INTER_LINEAR)[y:y + h, x:x + w].astype(np.float32)
        bgr, back = np.ascontiguousarray(bgr[y:y + h, x:x + w]), self.back
        if back is None:
            small = cv2.resize(bgr, (max(w // 8, 1), max(h // 8, 1)), interpolation=cv2.INTER_AREA)
            back = cv2.resize(cv2.GaussianBlur(small, (0, 0), max(w, h) / 8 / 30), (w, h))
        return cv2.blendLinear(bgr, back, np.ascontiguousarray(a), 1 - a)


def _key(footage: Path, *rest) -> str:
    seen = [str(footage), footage.stat().st_mtime_ns, VERSION, *rest]
    return hashlib.sha1(json.dumps(seen).encode()).hexdigest()[:16]


def _back_key(background: str) -> list:
    back = picture(background)
    return [background, back.stat().st_mtime_ns if back else 0]


def still(footage: Path, start: float, background: str, size: tuple[int, int] = (WIDTH, HEIGHT), fill: bool = True) -> tuple[Path, bool]:
    """The first frame of the cut-out as a JPEG (the editor's sample), and whether a subject was found."""
    _need()
    import cv2

    out = DIR / f"still-{_key(footage, start, _back_key(background), size, fill)}.jpg"
    note = out.with_suffix(".json")
    if out.exists() and note.exists():
        return out, json.loads(note.read_text(encoding="utf-8"))
    shot = _Shot(footage, start, background, size, fill, False, print)
    DIR.mkdir(parents=True, exist_ok=True)
    scale = min(1.0, 720 / min(shot.box[2:]))
    cv2.imwrite(str(out), cv2.resize(shot.first, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA))
    note.write_text(json.dumps(shot.found), encoding="utf-8")
    return out, shot.found


def make(footage: Path, start: float, length: float, speed: float, background: str, size: tuple[int, int] = (WIDTH, HEIGHT),
         fill: bool = True, stabilize: bool = False, log=print) -> Path:
    """The scene's footage on its new background: a picture for a photo; for a clip, the part the scene shows
    (`length` seconds at `speed`, from `start`), so it plays from 0. RuntimeError when it can't be made."""
    _need()
    import cv2

    photo = footage.suffix.lower() in IMAGE_EXTS
    key = _key(footage, start, round(length * speed, 3), speed, _back_key(background), size, fill, stabilize)
    out = DIR / f"{key}.{'png' if photo else 'mp4'}"
    if out.exists():
        out.touch()  # still wanted (cleanup goes by age)
        return out
    log(f"      removing the background of {footage.name}")
    shot = _Shot(footage, start, background, size, fill, stabilize, log)
    if not shot.found:
        raise RuntimeError("no clear subject found")
    DIR.mkdir(parents=True, exist_ok=True)
    part = out.with_suffix(f".{threading.get_ident()}.part{out.suffix}")
    if photo:
        cv2.imwrite(str(part), shot.first)
        part.replace(out)
        return out
    from .render import intermediate

    rate = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate", "-of", "csv=p=0",
                           str(footage)], stdin=subprocess.DEVNULL, capture_output=True, text=True).stdout.strip().strip(",")
    try:
        own = float(Fraction(rate))
    except (ValueError, ZeroDivisionError):
        own = FPS
    fps = round(min(own or FPS, FPS / speed), 3)  # no more frames than the video shows
    count = max(round((length * speed + 0.2) * fps), 2)  # a little over: the scene never runs into the loop
    err = open(out.with_suffix(".log"), "w+", encoding="utf-8", errors="replace")
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "{}x{}".format(*shot.box[2:]),
                            "-r", str(fps), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                            *intermediate(), str(part)], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err)
    frames = _frames(shot.src, shot.w, shot.h, f"{shot.fit},fps={fps}{shot.color}", shot.seek)
    try:
        before, waiting = None, []  # the last mask, and the frames since that wait for the next one
        for k, frame in enumerate(frames):
            if k >= count:
                break
            waiting.append(frame)
            if k % EVERY and k < count - 1:
                continue
            mask = _mask(frame, log)
            for f in waiting[:-1]:
                enc.stdin.write(shot.draw(f, (before + mask) / 2).tobytes())
            enc.stdin.write(shot.draw(frame, mask).tobytes())
            before, waiting = mask, []
        for f in waiting:  # the clip ended between two masks
            enc.stdin.write(shot.draw(f, before).tobytes())
        enc.stdin.close()
        if enc.wait(timeout=120) or before is None:
            raise RuntimeError("the clip couldn't be written")
        part.replace(out)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"the clip couldn't be written ({type(e).__name__})") from None
    finally:
        frames.close()
        if enc.poll() is None:
            enc.kill()
            enc.wait()
        err.close()
        out.with_suffix(".log").unlink(missing_ok=True)
        part.unlink(missing_ok=True)
    return out


def swap(footage: Path | None, start: float, length: float, speed: float, background: str, size: tuple[int, int],
         layout: str = "fill", stabilize: bool = False, log=print) -> tuple[Path | None, float, bool]:
    """What the render uses for a scene: (footage, start, stabilize), cut out when it has a background. When that
    can't be done the original stays, and the log says so."""
    if not background or not footage or layout == "split":
        return footage, start, stabilize
    try:
        return make(footage, start, length, speed, background, size, layout == "fill", stabilize, log), 0.0, False
    except RuntimeError as e:
        log(f"      ! {footage.name}: its background is NOT removed ({e})")
        return footage, start, stabilize
