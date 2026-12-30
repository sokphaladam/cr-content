"""Turn a pasted, free-form script (e.g. from a chat assistant) into a VideoScript.

Gemini handles any layout; a basic parser covers the common
"[0–3s] Hook / Visual: / On-screen text: / Voiceover:" layout when Gemini isn't available.
"""
import json
import re

from . import llm

from .config import LLM_MODEL, LANGS
from .script import KHMER_NOTE, SCHEMA, Scene, VideoScript, make_client

KHMER_CHARS = re.compile(r"[ក-៿]")
# emoji & pictographs: pasted scripts are full of decorative ones; kept only in on-screen text (emoji.py draws them)
EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\U000023E9-\U000023FA\U00002600-\U000027BF\U00002B00-\U00002BFF\U0001F1E6-\U0001F1FF"
    "\U0000FE0F\U0000200D\U000020E3]+"
)
STOPWORDS = set("""close a an the of to and or with on in at by for from into onto then simple animation appearing
appear each its it is are be being close-up closeup shot shots camera staring scene showing shows show while
that this these those very like as up down out over under some more most almost just
they them their he she his her we you your our even next time also when what which who will would can could has
have had was were not but if than there here about after before again ever every only all did does way""".split())


def strip_emoji(text: str) -> str:
    return re.sub(r"\s{2,}", " ", EMOJI.sub("", text)).strip()


def detect_lang(text: str) -> str:
    return "km" if len(KHMER_CHARS.findall(text)) > 20 else "en"


IMPORT_SYSTEM = """You convert a pasted script for a short vertical video (TikTok / Reels / Shorts) into structured scenes.

Rules:
- One output scene per scene/section/beat in the input, in order. Ignore production tips, timing notes, and any chat
  text that is not part of the script (e.g. "Want me to translate this?").
- narration: the exact voiceover words. Do not rewrite, shorten, or translate them. If a scene has no voiceover, use
  its on-screen text as the narration.
- visual_query: 2-4 concrete ENGLISH words a stock footage site would have, based on the scene's visual description
  (e.g. "Close-up of an octopus eye staring at the camera" -> "octopus eye closeup"). Never describe animations,
  icons or text overlays; pick the real-world subject instead.
- on_screen_text: the scene's on-screen text exactly as written (keep its emoji, and a "label | title" split with its
  "|"), or "" if none.
- title: the script's title, or a short catchy one if missing.
- caption: the post caption if the script has one; otherwise write a 1-2 sentence caption in the script's language
  that ends with a question.
- hashtags: from the script if present, otherwise 5-8 fitting tags; no # sign."""


def import_with_claude(text: str, lang: str, client: llm.Client | None = None) -> VideoScript:
    client = client or make_client()
    system = IMPORT_SYSTEM + (
        "\n- The script is in Khmer. You may add normal spaces between phrases (every 2-5 words) so captions can be "
        "timed, but do not change any words." if lang == "km" else ""
    )
    response = client.beta.messages.create(
        model=LLM_MODEL,
        max_tokens=16000,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        system=system,
        messages=[{"role": "user", "content": f"Script language: {LANGS[lang].name}\n\n<script>\n{text}\n</script>"}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Gemini declined to convert this script.")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("The script is too long to convert in one go; split it into parts.")
    data = json.loads(next(b.text for b in response.content if b.type == "text"))
    return _clean(VideoScript.model_validate(data))


# ---------- Basic parser (no Gemini needed) ----------

FIELD = re.compile(r"^\s*(?:[-*•]\s*)?\**\s*(visual|b-?roll|footage|on[- ]?screen(?: text)?|text overlay|text|"
                   r"voice ?over|vo|narration|script|caption|hashtags?|title|sounds?|sfx|graphics?|beats?|style(?: pack)?)\s*\**\s*[:：]\s*(.*)$", re.I)
SCRIPT_ONLY = {"sound", "sounds", "sfx", "graphic", "graphics", "beat", "beats", "style", "style pack"}


def scene_notes(text: str) -> list[dict[str, str]]:
    """Each timestamped section's labelled lines ({"visual": ..., "sound": ..., "graphic": ...}), in order: what the
    parser shortens or skips, read for the Director Plan. Lines before the first section (the title) are left out."""
    out: list[dict[str, str]] = []
    for line in text.splitlines():
        if SECTION.match(line) and not FIELD.match(line):
            out.append({})
        elif out and (m := FIELD.match(line)):
            key = m.group(1).lower().rstrip("s") if m.group(1).lower() in SCRIPT_ONLY else m.group(1).lower()
            out[-1].setdefault("sound" if key == "sfx" else key, m.group(2).strip())
    return out
SECTION = re.compile(r"^\s*(?:\[[^\]]*\]|\(?\d{1,2}[:.]?\d{0,2}\s*[–-]\s*\d{1,2}[:.]?\d{0,2}\s*s?\)?|#+\s|scene\s*\d+|"
                     r"\*\*\s*\[)", re.I)
END_MARKERS = re.compile(r"^\s*(production tips|notes?|tips|want me to|would you like|let me know)\b", re.I)


def _keywords(visual: str) -> str:
    words = re.findall(r"[A-Za-z]+", visual.lower())
    picked = [w for w in words if w not in STOPWORDS and len(w) > 2]
    return " ".join(list(dict.fromkeys(picked))[:3])  # first 3 distinct content words


def parse_basic(text: str) -> VideoScript:
    title, caption, hashtags = "", "", []
    scenes: list[dict] = []
    current: dict | None = None
    last_field = None

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if END_MARKERS.match(line):
            break
        m = FIELD.match(line)
        if m:
            key, value = m.group(1).lower().replace("-", " "), m.group(2).strip().strip('"“”')
            if key == "title":
                title = value
                continue
            if key == "caption":
                caption = value
                continue
            if key.startswith("hashtag"):
                hashtags = [h.lstrip("#") for h in re.split(r"[\s,]+", value) if h.strip("#")]
                continue
            if key in SCRIPT_ONLY:  # edit notes for the Director (web.py reads them per scene), never voiceover
                last_field = None
                continue
            if current is None:
                current = {"narration": "", "visual": "", "text": ""}
                scenes.append(current)
            field = ("visual" if key in ("visual", "b roll", "broll", "footage")
                     else "text" if key.startswith(("on", "text")) else "narration")
            if current[field] and field == "narration":  # a second voiceover line means a new scene
                current = {"narration": "", "visual": "", "text": ""}
                scenes.append(current)
            current[field] = (current[field] + " " + value).strip()
            last_field = field
            continue
        if SECTION.match(line):
            current = {"narration": "", "visual": "", "text": ""}
            scenes.append(current)
            last_field = None
            continue
        if current is not None and last_field:  # continuation line of the previous field
            current[last_field] = (current[last_field] + " " + line.strip('"“”')).strip()

    scenes = [s for s in scenes if s["narration"] or s["text"]]
    if not scenes:  # no labels at all: a plain finished script, read as prose
        prose = _prose(text)
        if prose:
            return prose
        raise ValueError("Couldn't find any scenes. Label lines with “Voiceover:”, “Visual:” and “On-screen text:”, "
                         "or connect Gemini to import scripts in any format.")
    return _clean(VideoScript(
        title=title or strip_emoji(scenes[0]["text"]) or "Imported script",
        scenes=[Scene(narration=s["narration"].strip('"“”') or strip_emoji(s["text"]),
                      visual_query=_keywords(s["visual"]) or "abstract background",
                      on_screen_text=s["text"]) for s in scenes],
        caption=caption,
        hashtags=hashtags,
    ))


SENTENCE = re.compile(r"(?<=[.!?។])\s+")
MAX_WORDS = 30  # a longer paragraph is split into scenes of whole sentences up to about this many words


def _prose(text: str) -> VideoScript | None:
    """A script with no labels: an optional title line (short, no closing punctuation), then one scene per line or
    paragraph (long ones split at sentence ends), narration kept word for word. None when there's nothing to say."""
    lines = [l.strip() for l in text.splitlines()]
    lines = [l for l in lines if l and not END_MARKERS.match(l)]
    title = ""
    if len(lines) > 1 and len(lines[0].split()) <= 10 and not re.search(r"[.!?។,:;]$", lines[0]):
        title = lines.pop(0).lstrip("#").strip()
    parts: list[str] = []
    for line in lines:
        chunk = ""
        for sentence in SENTENCE.split(line):
            if chunk and len((chunk + " " + sentence).split()) > MAX_WORDS:
                parts.append(chunk)
                chunk = sentence
            else:
                chunk = f"{chunk} {sentence}".strip()
        if chunk:
            parts.append(chunk)
    parts = [x for x in parts if re.search(r"\w", x)]
    if not parts:
        return None
    # shortcut: _keywords reads Latin letters only, so Khmer prose searches by its title's words or a generic
    # background; upgrade with a Khmer word list if offline Khmer imports matter
    subject = _keywords(title).split()[:1]
    return _clean(VideoScript(
        title=title or "Imported script",
        scenes=[Scene(narration=x, visual_query=" ".join(dict.fromkeys(subject + _keywords(x).split()[:2]))
                      or "abstract background", on_screen_text="") for x in parts],
        caption="",
        hashtags=[],
    ))


def _clean(script: VideoScript) -> VideoScript:
    for s in script.scenes:
        s.on_screen_text = s.on_screen_text.strip()  # emoji are drawn in colour (emoji.py)
        s.narration = strip_emoji(s.narration)
    script.title = strip_emoji(script.title)
    script.cut_pauses = True
    script.hashtags = [h.lstrip("#").replace(" ", "") for h in script.hashtags if h.strip("#")]
    return script


def import_script(text: str, lang: str = "auto", use_claude: bool = True) -> tuple[VideoScript, str, str]:
    """Returns (script, lang, method) where method is "claude" or "basic"."""
    text = text.strip()
    if not text:
        raise ValueError("Paste a script first.")
    lang = detect_lang(text) if lang not in LANGS else lang
    if use_claude:
        try:
            return import_with_claude(text, lang), lang, "claude"
        except (llm.APIError, RuntimeError):
            pass  # fall back to the basic parser below
    return parse_basic(text), lang, "basic"
