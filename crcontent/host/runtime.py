"""Can the talking host be drawn here? If not: why, and installing the little it lacks.

The host needs NumPy, OpenCV, Pillow and Rhubarb Lip Sync, not the 3 GB AI add-on (crcontent/addons.py). The installed
app bundles OpenCV and Pillow but not NumPy, which would shadow the add-on's; it goes to <ROOT>/addons/host instead, at
the end of the import path, so the add-on's own copy wins when both are there."""

import hashlib
import importlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import sysconfig
import threading
import zipfile
from functools import lru_cache
from pathlib import Path

import requests

from .. import config
from . import motion

HERE = Path(__file__).parent
# module -> (PyPI project, version); NumPy's is the AI add-on's too (addons.PINNED)
WHEELS = {"numpy": ("numpy", "2.4.6"), "cv2": ("opencv-python", "4.14.0.94"), "PIL": ("pillow", "12.3.0")}

_lock = threading.Lock()
_state: dict = {"installing": False, "stage": "", "error": ""}


def folder() -> Path:
    """Where the libraries go: one folder per Python version, since compiled ones fit only theirs."""
    return config.ROOT / "addons" / "host" / f"py{sys.version_info.major}{sys.version_info.minor}"


def missing() -> list[str]:
    """The host's libraries this engine can't find."""
    if folder().is_dir() and str(folder()) not in sys.path:
        sys.path.append(str(folder()))
    importlib.invalidate_caches()
    return [m for m in WHEELS if importlib.util.find_spec(m) is None]


def drawing(character: str) -> tuple[str, str]:
    """(state, what's wrong) of everything but the lip-sync program, which a render downloads by itself."""
    if lacking := missing():
        names = ", ".join(WHEELS[m][0] for m in lacking)
        if sys.platform not in ("win32", "darwin"):
            return "unsupported", f"The host can't be installed on this system by the app. It needs {names}."
        return "no_libraries", f"The host needs a one-time download ({names}; up to 100 MB in all). Install it in the Host tab."
    try:
        import numpy  # noqa: F401  (before cv2, which can't be imported again after failing without it)
        import cv2  # noqa: F401
        from PIL import Image
    except Exception as e:
        return "failed", f"The host's libraries don't load ({type(e).__name__}: {str(e)[:200]})."
    art = HERE / character
    try:
        body = Image.open(art / "body.png").size
        names = ["head.png", "face/neutral.png", "face/blink.png", *(f"mouth/{m}.png" for m in "ABCDEFX")]
        if (art / "rig.json").exists():
            names += ["front.png", "wing_left.png", "wing_right.png"]
        for name in names:
            if Image.open(art / name).size != body:
                raise ValueError(f"{name} isn't the size of body.png")
        if body[0] % 2 or body[1] % 2:
            raise ValueError("body.png's width and height must be even")
    except Exception as e:
        return "bad_art", f"The {character}'s pictures are damaged or missing ({str(e)[:200]}). Reinstall the app."
    try:
        if (art / "rig.json").exists():
            check_rig(json.loads((art / "rig.json").read_text("utf-8")), body)
    except Exception as e:
        return "bad_rig", f"The {character}'s rig.json is not valid ({str(e)[:200]}). Reinstall the app."
    return "ready", ""


def art_version(character: str) -> str:
    """Changes with the character's pictures or rig."""
    digest = hashlib.sha256()
    for path in sorted((HERE / character).rglob("*")):
        if path.suffix in (".png", ".json") and path.name != "source.png":  # the source isn't in the drawing
            digest.update(path.relative_to(HERE).as_posix().encode() + path.read_bytes())
    return digest.hexdigest()[:12]


def check_rig(rig: dict, size: tuple[int, int]) -> None:
    """Raises when a joint is missing or off the canvas."""
    for name, count in (("neck", 2), ("left", 2), ("right", 2), ("face", 4), ("reach", 2)):
        if name == "reach" and name not in rig:
            continue
        values = rig.get(name)
        if not isinstance(values, list) or len(values) != count or any(type(v) not in (int, float) for v in values):
            raise ValueError(f'"{name}" must be {count} numbers')
        if name == "reach":
            if not all(0 <= v <= 1 for v in values):
                raise ValueError('"reach" must be from 0 to 1')
        elif not (0 <= values[0] <= size[0] and 0 <= values[1] <= size[1]):
            raise ValueError(f'"{name}" is outside the picture')
        elif min(values[2:], default=1) <= 0:
            raise ValueError('"face" needs a width and height above 0')
    limits = rig.get("limits", {})
    if not isinstance(limits, dict) or any(k not in motion.LIMITS or type(v) not in (int, float) or v <= 0
                                           for k, v in limits.items()):
        raise ValueError(f'"limits" must be numbers above 0 for {", ".join(motion.LIMITS)}')


@lru_cache  # once per program file; a failure isn't remembered
def _launch(program: Path, changed: int) -> None:
    subprocess.run([str(program), "--version"], stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=True,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def check(character: str) -> tuple[str, str]:
    """ready, no_libraries, no_lipsync, unsupported, bad_art, bad_rig or failed, and what to tell the creator."""
    from . import rhubarb

    state, message = drawing(character)
    if state != "ready":
        return state, message
    program = rhubarb()
    if not program:
        if sys.platform not in ("win32", "darwin"):
            return "unsupported", "Put Rhubarb Lip Sync in the data folder (tools/rhubarb): the app can't install it on this system."
        return "no_lipsync", "The host needs its lip-sync program, Rhubarb (one-time download, 87 MB). The first render gets it too."
    try:
        _launch(program, program.stat().st_mtime_ns)
    except (OSError, subprocess.SubprocessError) as e:
        return "failed", f"The lip-sync program doesn't start ({str(e)[:200]}): {program}"
    return "ready", ""


def status(character: str) -> dict:
    state, message = check(character)
    with _lock:
        return {"state": state, "message": message, **_state}


def _set(**kw) -> None:
    with _lock:
        _state.update(kw)


def _wheel(project: str, version: str) -> tuple[str, str]:
    """(url, sha256) of the project's build for this Python and computer."""
    reply = requests.get(f"https://pypi.org/pypi/{project}/{version}/json", timeout=30)
    reply.raise_for_status()
    python, here, fits = f"cp{sys.version_info.major}{sys.version_info.minor}", sysconfig.get_platform(), []
    if sys.platform == "darwin":  # the engine may be a universal Python: what counts is what it runs as
        import platform
        here = platform.machine()
    for file in reply.json()["urls"]:
        if not file["filename"].endswith(".whl"):
            continue
        _, abi, system = file["filename"][:-4].split("-")[-3:]
        if abi not in (python, "abi3"):
            continue
        if sys.platform == "darwin":
            if system.startswith("macosx_") and system.endswith(here):
                fits.append((tuple(map(int, system.split("_")[1:3])), file))
        elif system == here.replace("-", "_"):
            fits.append(((0, 0), file))
    if not fits:
        raise RuntimeError(f"{project} {version} has no build for this computer ({here}, {python})")
    file = min(fits, key=lambda f: f[0])[1]  # on a Mac: the build for the oldest macOS runs on newer ones too
    return file["url"], file["digests"]["sha256"]


def _install_library(module: str) -> None:
    project, version = WHEELS[module]
    _set(stage=f"Downloading {project}")
    url, digest = _wheel(project, version)
    reply = requests.get(url, timeout=60)
    reply.raise_for_status()
    if hashlib.sha256(reply.content).hexdigest() != digest:
        raise RuntimeError(f"the download of {project} was damaged; try again")
    _set(stage=f"Installing {project}")
    target = folder()
    part = target.with_name(target.name + ".part")
    shutil.rmtree(part, ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(reply.content)) as z:
        z.extractall(part)
    target.mkdir(parents=True, exist_ok=True)
    # the module's own folder goes last: once it's there, everything it needs is too
    for item in sorted(part.iterdir(), key=lambda p: p.name == module):
        shutil.rmtree(target / item.name, ignore_errors=True)
        item.replace(target / item.name)
    shutil.rmtree(part, ignore_errors=True)


def _install() -> None:
    from . import install_rhubarb, rhubarb

    try:
        for module in missing():
            _install_library(module)
        if not rhubarb():
            _set(stage="Downloading the lip-sync program")
            install_rhubarb(lambda line: _set(stage=line.strip()[:1].upper() + line.strip()[1:]))
    except requests.RequestException:
        _set(error="The download failed. Check the internet connection and try again.")
    except Exception as e:
        _set(error=f"{type(e).__name__}: {str(e)[:400]}")
    finally:
        _set(installing=False, stage="")


def install() -> None:
    """Install what's missing in the background (no-op while that runs); status() tells how it goes."""
    with _lock:
        if _state["installing"]:
            return
        _state.update(installing=True, stage="Starting", error="")
    threading.Thread(target=_install, daemon=True).start()
