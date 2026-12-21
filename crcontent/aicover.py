"""One AI cover from Nano Banana 3 (Gemini's image model): a video frame often doesn't show the title's
subject big and striking, so the model paints that picture, using the payoff frame as reference so it fits the
video. It also sets the headline, a ribbon tag and a fact badge in designed type (as the Gemini app does);
in Khmer it draws no words and our own headline goes on top. One cover per click:
each picture costs Gemini credit."""
import base64
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import requests

from . import llm, thumbs
from .config import CACHE_DIR
from .render import duration

MODEL = os.getenv("COVER_IMAGE_MODEL", "gemini-nano-banana-3")  # Google's id for "Nano Banana 3"
TIMEOUT = 180


# The cover's look per channel style (profiles.py visual_style); anything else gets the wildlife look.
LOOKS = {
    "cinematic_wildlife": {
        "subject": "the animal, person or object it names",
        "emotion": "gross if it says disgusting, dangerous if it says deadly, strange if it says weird",
        "accuracy": "Accurate to reality: the right species and anatomy, nothing invented.",
        "light": "Cinematic wildlife photography: shallow depth of field, dark or plain background behind the "
                 "subject, strong light on it, one warm accent colour. Not mostly blue-green.",
        "channel": "a top cinematic wildlife documentary YouTube channel",
        "type": "huge, heavy condensed sans-serif, all caps, white with a dark outline and drop shadow",
        "emphasis": "a bold gradient",
    },
    "cinematic_history": {
        "subject": "the person, body, artefact, place or event it names",
        "emotion": "eerie if it says mystery, grim if it says murder, awe if it says lost or ancient",
        "accuracy": "Accurate to the period: the right clothing, objects, buildings and landscape, no anachronisms, "
                    "nothing invented.",
        "light": "Cinematic history documentary: moody low-key light like a museum spotlight or candle, deep "
                 "shadows, aged desaturated tones with fine film grain, one amber, gold or blood-red accent. "
                 "Not modern-looking, not glossy.",
        "channel": "a top cinematic history documentary YouTube channel",
        "type": "huge, bold high-contrast serif (engraved, old-newspaper feel), all caps, aged off-white with a "
                "dark drop shadow",
        "emphasis": "amber gold",
    },
}


def look(job: Path) -> str:
    """The channel's visual style from the video's meta.json profile; "cinematic_wildlife" when it has none."""
    from .profiles import PROFILES

    meta = job / "meta.json"
    pid = json.loads(meta.read_text(encoding="utf-8")).get("channel_profile_id", "") if meta.exists() else ""
    style = getattr(PROFILES.get(pid), "visual_style", "")
    return style if style in LOOKS else "cinematic_wildlife"


def prompt(info: dict, direction: str, idea: str = "", headline: str = "", typeset: dict | None = None,
           style: str = "cinematic_wildlife", aspect: str = "16:9") -> str:
    """typeset {headline, emphasis, tag, badge}: Nano Banana draws the words too (designed type, like the Gemini
    app does); None: a clean picture, our own headline goes on top (Khmer, which image models garble)."""
    lk = LOOKS.get(style, LOOKS["cinematic_wildlife"])
    # "YouTube thumbnail" alone makes the model paint a 16:9 frame even when asked for 9:16, so name the shape
    shape = ("a tall vertical 9:16 YouTube Shorts cover, portrait, composed full-bleed for the tall frame "
             "(no letterbox, borders or blurred bars, not a landscape picture inside it)"
             if aspect == "9:16" else "a 16:9 landscape YouTube thumbnail")
    lines = [
        f"Make {'the finished cover' if typeset else 'the background picture for the cover'}: {shape}. "
        "It must make a viewer stop scrolling and click.",
        f"The video: {json.dumps(info, ensure_ascii=False)}",
        f"Show the exact subject the title promises ({lk['subject']}), big, filling about half "
        "the frame, sharp, at its most striking moment (the payoff when given), with the title's emotion on screen: "
        f"{lk['emotion']}.",
        f"{lk['accuracy']} Use the reference frame from the video for what the subject looks like.",
        f"{lk['light']} Simple: readable at 160 pixels wide.",
    ]
    if typeset:
        lines += [
            f"Design the finished thumbnail, text included, like {lk['channel']}:",
            f"- Headline, {lk['type']}: "
            f"\"{typeset['headline']}\". Set \"{typeset['emphasis']}\" in it in {lk['emphasis']}, bigger.",
        ]
        if typeset.get("tag"):
            lines.append(f"- Above it, a small tilted ribbon label with black text: \"{typeset['tag']}\".")
        if typeset.get("badge"):
            lines.append(f"- Below it, a white tilted sticker badge with black text: \"{typeset['badge']}\".")
        lines += ["- Spell every word exactly as given. No other text, logos or watermarks.",
                  "- Text in the upper part, never covering the subject's face; the subject large in the lower part."]
    else:
        lines += ["Leave one side calm and empty for a headline added later.",
                  "Absolutely no text, letters, numbers, logos or watermarks in the picture."]
    if direction:
        lines.append(f"The picture to paint: {direction}")
    if headline and not typeset:
        lines.append(f"The headline that will sit on it (do not write it): {headline}. The picture must show it.")
    if idea.strip():
        lines.append(f"The creator's idea, follow it: {idea.strip()}")
    return "\n".join(lines)


def _log(title: str, text: str) -> None:
    """The prompt as sent, in the engine console, so you can read what the cover was asked for."""
    print(f"\n===== [ai cover] {title} =====\n{text}\n===== end =====", flush=True)


def paint(text: str, reference: bytes | None, aspect: str, api_key: str = "") -> bytes:
    """Image bytes from Nano Banana 3, or an llm.APIError the web layer turns into a message."""
    key = api_key or os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise llm.AuthenticationError("GEMINI_API_KEY is not set (add it to .env)", 401)
    _log(f"Nano Banana ({MODEL}, {aspect}, reference frame: {'yes' if reference else 'no'})", text)
    parts: list[dict] = [{"text": text}]
    if reference:
        parts.append({"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(reference).decode()}})
    body = {"contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": aspect}}}
    try:
        r = requests.post(llm.URL.format(model=MODEL), json=body, timeout=TIMEOUT, headers={"x-goog-api-key": key})
    except requests.RequestException as e:
        raise llm.APIConnectionError(f"Couldn't reach Gemini: {e}")
    if r.status_code == 429:
        raise llm.RateLimitError("Nano Banana is out of quota for now. Try again later.", 429)
    if r.status_code != 200:
        raise llm.APIStatusError(f"Nano Banana failed ({r.status_code}): {r.text[:200]}", r.status_code)
    for cand in r.json().get("candidates", []):
        for part in (cand.get("content") or {}).get("parts", []):
            if "inlineData" in part:
                return base64.b64decode(part["inlineData"]["data"])
    raise llm.APIStatusError("Nano Banana returned no picture (it may have declined the prompt).", 502)


WATCH_SYSTEM = thumbs.HEADLINES_SYSTEM + """

You are watching the whole finished video (picture and sound). Plan ONE cover that fits what the video actually
shows and says, and makes the title's promise visible. Pick the strongest moment (the payoff, the most striking
shot of the title's subject) as `moment`. `picture` describes, for an image model that never saw the video, the
exact image to paint: the subject (species, colours, pose), the action from that moment, framing, light and
background. The picture must show what the headline says.
`tag`: 2-4 words for a small ribbon above the headline (the angle, e.g. "THIEVES AT EVERY KILL").
`badge`: 3-7 words with a striking number or fact the video actually says (e.g. "STOLE 37% OF THE KILL!");
"" if the video gives none. Never invent a number."""

WATCH_SCHEMA = {
    "type": "object",
    "properties": {
        "text": {"type": "string"}, "emphasis": {"type": "string"},
        "style": {"type": "string", "enum": list(thumbs.THUMB_STYLES)},
        "moment": {"type": "number"}, "picture": {"type": "string"},
        "tag": {"type": "string"}, "badge": {"type": "string"},
    },
    "required": ["text", "emphasis", "style", "moment", "picture", "tag", "badge"],
}


def _proxy(video: Path) -> bytes:
    """A small copy Gemini can watch inline: 1 frame/s at 320 px (Gemini samples 1 fps anyway), mono speech audio.
    shortcut: inline data caps a request near 20 MB (about 15 min of video), use the Files API for longer ones."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "watch.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", "fps=1,scale=320:-2", "-c:v", "libx264",
                        "-crf", "34", "-preset", "veryfast", "-c:a", "aac", "-ac", "1", "-ar", "16000", "-b:a", "24k",
                        "-movflags", "+faststart", str(out)],
                       stdin=subprocess.DEVNULL, capture_output=True, check=True)
        return out.read_bytes()


def upload_title(job: Path, info: dict) -> str:
    """The title the video goes up with: post.txt's first line (the post editor saves it there), else the script's."""
    post = job / "post.txt"
    first = post.read_text(encoding="utf-8").partition("\n")[0].strip() if post.exists() else ""
    return first or info.get("title", "")


def watch(job: Path, video: Path, info: dict, lang: str, idea: str = "", client=None) -> dict:
    """Gemini watches the rendered video and plans one cover: headline, emphasis, style, moment (s), picture."""
    client = client or thumbs.make_client()
    ask = (f"Language for the headline: {thumbs.LANGS.get(lang, thumbs.LANGS['en']).name}\n"
           f"About the video:\n{json.dumps(info, ensure_ascii=False, indent=2)}\n")
    if idea.strip():
        ask += f"\nThe creator's idea for the cover, follow it:\n<idea>\n{idea.strip()}\n</idea>\n"
    _log(f"Gemini watch ({llm.model_name(thumbs.LLM_MODEL)}) system", WATCH_SYSTEM)
    _log("Gemini watch: video attached + this text", ask)
    content = [{"type": "video", "source": {"type": "base64", "media_type": "video/mp4",
                                            "data": base64.b64encode(_proxy(video)).decode()}},
               {"type": "text", "text": ask}]
    response = client.beta.messages.create(
        model=thumbs.LLM_MODEL, max_tokens=2000, system=WATCH_SYSTEM, messages=[{"role": "user", "content": content}],
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": WATCH_SCHEMA}})
    if response.stop_reason == "refusal":
        raise RuntimeError("Gemini declined to plan the cover.")
    plan = json.loads(next(b.text for b in response.content if b.type == "text"))
    plan["moment"] = max(0.0, min(float(plan["moment"]), duration(video) - 0.1))
    return plan


def fit(picture: bytes, size: tuple[int, int]) -> bytes:
    """Nano Banana sometimes ignores aspectRatio (a 16:9 picture for a 9:16 video). The cover is drawn by filling
    the frame and cropping, which cuts off the headline it painted, so a picture of the wrong shape is fitted
    whole instead: scaled to fit, centred over a blurred, darkened copy of itself that fills the frame.
    A picture already within 3% of the frame's shape is returned as is."""
    w, h = size
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.png"
        src.write_bytes(picture)
        probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "stream=width,height", "-of", "csv=p=0:s=x", str(src)],
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True)
        pw, ph = (int(v) for v in probe.stdout.strip().split("x")[:2])
        if abs((pw / ph) / (w / h) - 1) <= 0.03:
            return picture
        out = Path(tmp) / "out.png"
        vf = (f"split[a][b];"
              f"[a]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=40:2,eq=brightness=-0.15[bg];"
              f"[b]scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos[fg];"
              f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-filter_complex", vf, "-frames:v", "1",
                        str(out)], stdin=subprocess.DEVNULL, capture_output=True, check=True)
        print(f"[ai cover] Nano Banana returned {pw}x{ph}, not {w}x{h}'s shape: fitted whole, not cropped", flush=True)
        return out.read_bytes()


def make(job: Path, video: Path, size: tuple[int, int], lang: str, idea: str = "") -> dict:
    """Gemini watches the rendered video and plans one cover; Nano Banana paints its picture from the chosen moment's
    frame. Returns the cover in the shape the thumbnail endpoint takes; `image` is the picture's project path."""
    from .visuals import project_path

    info = thumbs.brief(job)
    info["title"] = upload_title(job, info)
    plan = watch(job, video, info, lang, idea)
    # Nano Banana sets the type itself (designed, layered) except in Khmer, where our overlay keeps the script right
    typeset = None if lang == "km" else {"headline": plan["text"].strip(), "emphasis": plan["emphasis"].strip(),
                                         "tag": plan.get("tag", "").strip(), "badge": plan.get("badge", "").strip()}
    aspect = "16:9" if size[0] >= size[1] else "9:16"
    picture = paint(prompt(info, plan["picture"], idea, plan["text"], typeset, look(job), aspect),
                    thumbs._frame_jpeg(video, plan["moment"], 768), aspect)
    picture = fit(picture, size)
    folder = CACHE_DIR / "covers"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{job.name}-{hashlib.sha1(picture).hexdigest()[:8]}.png"
    out.write_bytes(picture)
    style = plan["style"] if plan["style"] in thumbs.THUMB_STYLES else "bold"
    if typeset:  # the words are in the picture: draw it plain, no second headline on top
        return {"text": "", "emphasis": "", "style": style, "at": round(plan["moment"], 2), "image": project_path(out)}
    # Khmer: the layout Nano Banana draws in English (ribbon tag, headline, sticker badge), drawn by us in the
    # channel's Khmer face (captions "poster" style): "tag | headline | badge"
    tag, badge = plan.get("tag", "").strip(), plan.get("badge", "").strip()
    text = " | ".join([tag, plan["text"].strip(), badge]) if tag or badge else plan["text"].strip()
    return {"text": text, "emphasis": plan["emphasis"].strip(), "style": "poster",
            "at": round(plan["moment"], 2), "image": project_path(out)}
