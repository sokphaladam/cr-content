"""One AI cover picture from Nano Banana 3 (Gemini's image model): a video frame often doesn't show the title's
subject big and striking, so the model paints that picture, using the payoff frame as reference so it fits the
video. It draws no words; our own headline goes on top (sharp, our fonts, Khmer included). One cover per click:
each picture costs Gemini credit."""
import base64
import hashlib
import json
import os
from pathlib import Path

import requests

from . import llm, thumbs
from .config import CACHE_DIR

MODEL = os.getenv("COVER_IMAGE_MODEL", "gemini-nano-banana-3")  # Google's id for "Nano Banana 3"
TIMEOUT = 180


def prompt(info: dict, direction: str, idea: str = "") -> str:
    lines = [
        "Paint the background picture for a YouTube thumbnail. It must make a viewer stop scrolling and click.",
        f"The video: {json.dumps(info, ensure_ascii=False)}",
        "Show the exact subject the title promises (the animal, person or object it names), big, filling about half "
        "the frame, sharp, at its most striking moment (the payoff when given), with the title's emotion on screen: "
        "gross if it says disgusting, dangerous if it says deadly, strange if it says weird.",
        "Accurate to reality: the right species and anatomy, nothing invented. Use the reference frame from the "
        "video for what the subject looks like.",
        "Dark or plain background behind the subject, strong light on it, one warm accent colour (yellow, orange or "
        "red). Not mostly blue-green. Simple: readable at 160 pixels wide.",
        "Leave one side calm and empty for a headline added later.",
        "Absolutely no text, letters, numbers, logos or watermarks in the picture.",
    ]
    if direction:
        lines.append(f"Art direction: {direction}")
    if idea.strip():
        lines.append(f"The creator's idea, follow it: {idea.strip()}")
    return "\n".join(lines)


def paint(text: str, reference: bytes | None, aspect: str, api_key: str = "") -> bytes:
    """Image bytes from Nano Banana 3, or an llm.APIError the web layer turns into a message."""
    key = api_key or os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise llm.AuthenticationError("GEMINI_API_KEY is not set (add it to .env)", 401)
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


def make(job: Path, video: Path, size: tuple[int, int], lang: str, idea: str = "") -> dict:
    """Plan one cover (headline, emphasis, style, frame) with Gemini, paint its picture with Nano Banana, and
    return it in the shape the thumbnail endpoint takes; `image` is the picture's project path in the cache."""
    from .visuals import project_path

    info = thumbs.brief(job)
    covers, _ = thumbs.suggestions(video, info, lang, 1, idea)
    cover = covers[0]
    picture = paint(prompt(info, cover.get("direction", ""), idea), thumbs._frame_jpeg(video, cover["at"], 768),
                    "16:9" if size[0] >= size[1] else "9:16")
    folder = CACHE_DIR / "covers"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{job.name}-{hashlib.sha1(picture).hexdigest()[:8]}.png"
    out.write_bytes(picture)
    return {"text": cover["text"], "emphasis": cover["emphasis"], "style": cover["style"], "at": cover["at"],
            "image": project_path(out)}
