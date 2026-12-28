"""Line drawings for the History Paper pack: one per topic ("a lighthouse"), drawn by the local image generator
(imagegen, the "flat" look: free, on this computer's GPU) and turned into ink lines on a clear background, so the
graphic can ink them in any colour (remotion/src/HistoryPaper.tsx masks with them).

Saved by name in CACHE_DIR/drawings; a graphic's props keep only the name, the render and the preview get the
picture as a data: URL (graphic_templates._derived). Nothing is downloaded here: without the look's model the pack
simply goes without a drawing.
"""
import hashlib
from pathlib import Path

from .config import CACHE_DIR

DIR = CACHE_DIR / "drawings"
SIZE = 640  # the saved drawing's longest side: plenty for a third of a 1080-wide frame
PROMPT = "{subject}, simple black ink line drawing, engraving style outline, white background, centered, no shading"


def name_for(subject: str) -> str:
    return hashlib.sha1(subject.strip().lower().encode()).hexdigest()[:16] + ".png"


def path(name: str) -> Path | None:
    p = DIR / Path(name).name  # a bare name only: props come from the editor
    return p if name and p.is_file() else None


def ink(image):
    """A picture as white lines on a clear background: its dark strokes, or its edges when it's mostly dark fills."""
    from PIL import Image, ImageFilter, ImageOps

    g = ImageOps.autocontrast(image.convert("L"))
    g.thumbnail((SIZE, SIZE))
    dark = g.point(lambda v: 255 if v < 110 else 0)
    if sum(dark.histogram()[255:]) > 0.35 * g.width * g.height:  # filled shapes, not lines: trace their outlines
        dark = g.filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 40 else 0)
    out = Image.new("RGBA", g.size, (255, 255, 255, 0))
    out.putalpha(dark.filter(ImageFilter.GaussianBlur(0.6)))
    return out


def make(subject: str, reference: Path | None = None, log=print, step=None) -> str:
    """The drawing's name ("" when the local generator or its flat look isn't set up, or the drawing fails).
    `reference`: a real photo of the subject (the video's own) for the drawing to copy its look from, so a named
    person or object is drawn as itself, not as a generic one. `step`: told each drawing step (imagegen.step_hook)."""
    subject = subject.strip()
    if not subject:
        return ""
    if reference and not reference.is_file():
        reference = None
    name = name_for(f"{subject}\n{reference}" if reference else subject)
    if path(name):
        return name
    from . import imagegen

    if not imagegen.installed() or not imagegen.downloaded("flat"):
        return ""
    try:
        from PIL import Image

        with imagegen._lock:  # the hook is shared: set it only once the GPU is ours
            before, imagegen.step_hook = imagegen.step_hook, step
            try:
                drawn = imagegen.generate(PROMPT.format(subject=subject), "flat", (1024, 1024), hires=False,
                                          reference=reference, log=log)
            finally:
                imagegen.step_hook = before
        DIR.mkdir(parents=True, exist_ok=True)
        ink(Image.open(drawn)).save(DIR / name)
        imagegen.unload_later()
        return name
    except Exception as e:  # a drawing is a nicety: the page works without one
        log(f"      ! no line drawing for '{subject}': {e}")
        return ""


def url(name: str) -> str:
    from .shorts import motion

    p = path(name)
    return motion._data_url(p, "image/png") if p else ""
