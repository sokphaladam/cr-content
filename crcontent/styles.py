"""Looks for music videos: how the lyrics are drawn (font, colours, effect) and how the footage is graded."""
import re
from pathlib import Path

from pydantic import BaseModel

from .config import ASSETS_DIR, LANGS, SYSTEM_FONT_DIRS

# family name libass looks up -> font file (assets/fonts, or the system's / the user's installed fonts)
FONTS: dict[str, dict[str, str]] = {
    "en": {
        "Arial": "arialbd.ttf",
        "Impact": "impact.ttf",
        "Segoe UI Black": "seguibl.ttf",
        "Segoe UI Semibold": "seguisb.ttf",
        "Bahnschrift": "bahnschrift.ttf",
        "Georgia": "georgiab.ttf",
        "Trebuchet MS": "trebucbd.ttf",
        "Verdana": "verdanab.ttf",
        "Comic Sans MS": "comicbd.ttf",
        "Gabriola": "Gabriola.ttf",
        # retro display faces that come with Microsoft Office (listed only when installed)
        "Cooper Black": "COOPBL.TTF",
        "Broadway": "BROADW.TTF",
        "Bauhaus 93": "BAUHS93.TTF",
        "Rockwell Extra Bold": "ROCKEB.TTF",
        "Showcard Gothic": "SHOWG.TTF",
        # the channel profiles' brand faces (Google Fonts; listed only when installed)
        "Inter": "Inter-Medium.ttf",
        "Montserrat": "Montserrat-Medium.ttf",
        "Anton": "Anton-Regular.ttf",
        "Bebas Neue": "BebasNeue-Regular.ttf",
        "Cormorant Garamond": "CormorantGaramond-Bold.ttf",
        "Cinzel": "Cinzel-ExtraBold.ttf",
        "Oswald": "Oswald-Bold.ttf",
    },
    "km": {
        # the channel profiles' Khmer faces (Google Fonts; listed only when installed)
        "Koulen": "Koulen-Regular.ttf",
        "Moul": "Moul-Regular.ttf",
        "Battambang": "Battambang-Bold.ttf",
        "Hanuman": "Hanuman-Bold.ttf",
        "Kantumruy Pro": "KantumruyPro-Bold.ttf",
        "Khmer OS Battambang": "KhmerOSbattambang.ttf",
        "Khmer OS Siemreap": "KhmerOSsiemreap.ttf",
        "Khmer OS Content": "KhmerOScontent.ttf",
        "Khmer OS Muol Light": "KhmerOSmuollight.ttf",
        "Khmer OS Bokor": "KhmerOSbokor.ttf",
        "Khmer OS Fasthand": "KhmerOSfasthand.ttf",
        "Khmer OS Freehand": "KhmerOSfreehand.ttf",
        "Khmer UI": "KhmerUIb.ttf",
        "Leelawadee UI": "LeelaUIb.ttf",
        # the Khmer fonts that come with macOS
        "Khmer Sangam MN": "Khmer Sangam MN.ttf",
        "Khmer MN": "Khmer MN.ttc",
    },
}

# the same families under the file names macOS gives them
MAC_FILES: dict[str, str] = {
    "arialbd.ttf": "Arial Bold.ttf",
    "impact.ttf": "Impact.ttf",
    "georgiab.ttf": "Georgia Bold.ttf",
    "trebucbd.ttf": "Trebuchet MS Bold.ttf",
    "verdanab.ttf": "Verdana Bold.ttf",
    "comicbd.ttf": "Comic Sans MS Bold.ttf",
}


# The weight each brand face is drawn at (its file is cut at this weight; see fonts.py). Any other font is drawn
# bold, as before. libass takes the number as the style's weight, so it never thickens a face that has no bold.
FONT_WEIGHTS = {"Inter": 500, "Montserrat": 500, "Cinzel": 800, "Oswald": 700, "Anton": 400, "Bebas Neue": 400,
                "Cormorant Garamond": 700, "Koulen": 400, "Moul": 400}


def ass_weight(family: str) -> int:
    """The Bold field / \b value for `family` in subtitles: its weight, or -1 (bold) for fonts not listed."""
    return FONT_WEIGHTS.get(family, -1)


def font_dirs() -> list[Path]:
    return [d for d in (ASSETS_DIR / "fonts", *SYSTEM_FONT_DIRS) if d.is_dir()]


def font_path(file: str) -> Path | None:
    names = [file, MAC_FILES[file]] if file in MAC_FILES else [file]
    for folder in font_dirs():
        for name in names:
            if (folder / name).exists():
                return folder / name
    return None


def available_fonts(lang: str) -> list[str]:
    """Font families for `lang` that are installed on this computer."""
    return [name for name, file in FONTS.get(lang, FONTS["en"]).items() if font_path(file)]


EFFECTS = ("karaoke", "fill", "pop", "fade", "glitch")  # word by word / smooth sweep / words appear / whole line fades /
# breaks in like a bad signal
OUTLINES = ("outline", "shadow", "box", "glow", "soft_box")  # soft_box: captions only (a see-through dark box per line)
# scene headlines: "box" = on a solid box (every project before channel styles); the clean ones sit on a dark fade at
# the top of the frame instead. "kicker": left-aligned, a small label above a big title (Wildlife Facts); "rule":
# centred, a thin accent rule and a small stamp under the title (Hidden History Files). Write "label | title" in a
# headline for the small part.
HEADLINE_STYLES = ("box", "kicker", "rule")
POSITIONS = ("low", "middle", "high")
SIZES = ("s", "m", "l")
CASES = ("as_is", "upper", "lower")


class LyricStyle(BaseModel):
    preset: str = "classic"
    font: str = ""  # "" = the preset's font for the song's language
    size: str = "m"
    position: str = "low"
    color: str = "#FFFFFF"  # words not sung yet
    highlight: str = "#FFE500"  # sung words
    effect: str = "karaoke"
    outline: str = "outline"
    case: str = "as_is"

    def clean(self, lang: str) -> "LyricStyle":
        """Unknown values back to the defaults, and a font that exists for this language."""
        s = self.model_copy()
        s.size = s.size if s.size in SIZES else "m"
        s.position = s.position if s.position in POSITIONS else "low"
        s.effect = s.effect if s.effect in EFFECTS else "karaoke"
        s.outline = s.outline if s.outline in OUTLINES else "outline"
        s.case = s.case if s.case in CASES else "as_is"
        s.color, s.highlight = _hex(s.color, "#FFFFFF"), _hex(s.highlight, "#FFE500")
        fonts = available_fonts(lang)
        preset = PRESETS.get(s.preset, PRESETS["classic"])
        wanted = s.font or (preset["font_km"] if lang == "km" else preset["font"])
        s.font = wanted if wanted in fonts else (fonts[0] if fonts else LANGS["km" if lang == "km" else "en"].font_name)
        return s


def _hex(value: str, default: str) -> str:
    v = (value or "").strip().lstrip("#")
    return f"#{v.upper()}" if len(v) == 6 and all(c in "0123456789abcdefABCDEF" for c in v) else default


def is_light(hex_color: str) -> bool:
    """Relative luminance above the middle: dark text reads on it."""
    v = _hex(hex_color, "#FFFFFF").lstrip("#")
    return 0.2126 * int(v[0:2], 16) + 0.7152 * int(v[2:4], 16) + 0.0722 * int(v[4:6], 16) > 140


def ass_color(hex_color: str, alpha: int = 0) -> str:
    """'#RRGGBB' -> ASS '&HAABBGGRR&' (alpha 0 = opaque, 255 = invisible)."""
    v = _hex(hex_color, "#FFFFFF").lstrip("#")
    return f"&H{alpha:02X}{v[4:6]}{v[2:4]}{v[0:2]}&"


# label shown in the UI, plus the style; font_km is used for Khmer songs
PRESETS: dict[str, dict] = {
    "classic": {"label": "Classic", "font": "Arial", "font_km": "Khmer OS Battambang", "size": "m", "position": "low",
                "color": "#FFFFFF", "highlight": "#FFE500", "effect": "karaoke", "outline": "outline", "case": "as_is"},
    "neon": {"label": "Neon", "font": "Bahnschrift", "font_km": "Khmer OS Siemreap", "size": "m", "position": "middle",
             "color": "#FFFFFF", "highlight": "#3DF5FF", "effect": "fill", "outline": "glow", "case": "upper"},
    "bold_pop": {"label": "Bold pop", "font": "Impact", "font_km": "Khmer OS Muol Light", "size": "l", "position": "middle",
                 "color": "#FFFFFF", "highlight": "#FFE500", "effect": "pop", "outline": "outline", "case": "upper"},
    "cinematic": {"label": "Cinematic", "font": "Georgia", "font_km": "Khmer OS Content", "size": "m", "position": "low",
                  "color": "#F4EDE1", "highlight": "#F4EDE1", "effect": "fade", "outline": "shadow", "case": "as_is"},
    "minimal": {"label": "Minimal", "font": "Bahnschrift", "font_km": "Khmer UI", "size": "s", "position": "low",
                "color": "#9AA4B5", "highlight": "#FFFFFF", "effect": "fill", "outline": "shadow", "case": "lower"},
    "retro": {"label": "Retro 70s", "font": "Cooper Black", "font_km": "Khmer OS Muol Light", "size": "l",
              "position": "middle", "color": "#FFE9C7", "highlight": "#FF8A3D", "effect": "fill", "outline": "shadow",
              "case": "as_is"},
    "boxed": {"label": "Boxed", "font": "Arial", "font_km": "Khmer OS Battambang", "size": "m", "position": "low",
              "color": "#FFFFFF", "highlight": "#FFE500", "effect": "karaoke", "outline": "box", "case": "as_is"},    # a playlist / lyric video: plain white lines fading in and out under a soft shadow, no colour sweep
    "playlist": {"label": "Playlist", "font": "Segoe UI Semibold", "font_km": "Khmer OS Battambang", "size": "m",
                 "position": "low", "color": "#FFFFFF", "highlight": "#FFFFFF", "effect": "fade", "outline": "shadow",
                 "case": "as_is"},
    # lines that break in like a bad signal, the song title's words in cyan (static, lost connection, VHS, cyberpunk)
    "glitch": {"label": "Glitch", "font": "Bahnschrift", "font_km": "Khmer OS Siemreap", "size": "m",
               "position": "middle", "color": "#FFFFFF", "highlight": "#5CF2FF", "effect": "glitch",
               "outline": "shadow", "case": "upper"},
}


def preset_style(name: str) -> LyricStyle:
    p = PRESETS.get(name, PRESETS["classic"])
    return LyricStyle(preset=name if name in PRESETS else "classic",
                      **{k: v for k, v in p.items() if k not in ("label", "font", "font_km")})


# Colour grades for the footage: applied to every shot so clips from different sources look like one film. Kept
# light: no grade darkens by more than 0.03 (pastel pictures turn muddy), vignettes are gentle, and film grain is
# faint (animated noise at any strength eats the encoder's bitrate and turns to blocks after upload).
LOOKS: dict[str, dict[str, str]] = {
    "natural": {"label": "Natural", "vf": "eq=contrast=1.05:saturation=1.08"},  # as rich as no look (render.CLEAN_GRADE)
    "cinematic": {"label": "Cinematic", "vf": (
        "colorbalance=rs=-0.06:gs=-0.01:bs=0.08:rh=0.07:gh=0.02:bh=-0.07,"
        "eq=contrast=1.1:saturation=1.05:brightness=-0.03,vignette=angle=PI/6")},
    "film": {"label": "Warm film", "vf": (
        "colorbalance=rs=0.04:bs=-0.04:rm=0.05:bm=-0.03,eq=contrast=1.05:saturation=0.88:brightness=-0.03,"
        "noise=alls=2:allf=t,vignette=angle=PI/6")},
    "moody": {"label": "Moody", "vf": (
        "eq=contrast=1.12:saturation=0.72:brightness=-0.03:gamma=0.95,colorbalance=bs=0.05:bm=0.03,"
        "vignette=angle=PI/5")},
    "vibrant": {"label": "Vibrant", "vf": "eq=contrast=1.06:saturation=1.35:brightness=-0.03,unsharp=5:5:0.4"},
    "dusk": {"label": "Neon dusk", "vf": (  # pink shadows, orange highlights: synthwave sunsets and city nights
        "colorbalance=rs=0.09:gs=-0.07:bs=0.07:rm=0.05:gm=-0.04:bm=0.02:rh=0.10:gh=0.03:bh=-0.09,"
        "eq=contrast=1.08:saturation=1.25:brightness=-0.03,vignette=angle=PI/6")},
    "mono": {"label": "Black & white", "vf": "hue=s=0,eq=contrast=1.15:brightness=-0.03,noise=alls=2:allf=t,vignette=angle=PI/6"},
    "cyberpunk": {"label": "Cyberpunk", "vf": (  # magenta highlights over cyan-blue shadows, punchy colour
        "colorbalance=rs=-0.04:gs=-0.06:bs=0.16:rm=0.06:gm=-0.06:bm=0.1:rh=0.16:gh=-0.04:bh=0.06,"
        "eq=contrast=1.14:saturation=1.4:brightness=-0.02,vignette=angle=PI/5")},
    "golden": {"label": "Golden hour", "vf": (  # low warm sun: amber highlights, soft peach shadows
        "colorbalance=rs=0.05:gs=0.01:bs=-0.06:rm=0.08:gm=0.03:bm=-0.1:rh=0.12:gh=0.06:bh=-0.12,"
        "eq=contrast=1.05:saturation=1.2,vignette=angle=PI/6")},
    "pastel": {"label": "Soft pastel", "vf": (  # lifted blacks, gentle colour: dreamy and clean
        "eq=contrast=0.9:saturation=0.85:brightness=0.03:gamma=1.06,colorbalance=rs=0.04:bs=0.05:rh=0.03:bh=0.04")},
    "noir": {"label": "Film noir", "vf": (  # hard black and white with grain and a heavy vignette
        "hue=s=0,curves=preset=strong_contrast,eq=brightness=-0.02,noise=alls=3:allf=t,vignette=angle=PI/4")},
    "vintage": {"label": "Vintage 8mm", "vf": (  # faded, warm and grainy like old home film
        "curves=preset=vintage,eq=saturation=0.85,noise=alls=3:allf=t,vignette=angle=PI/5")},
    "ice": {"label": "Ice blue", "vf": (  # cold blue shadows and pale highlights
        "colorbalance=rs=-0.06:bs=0.12:rm=-0.05:bm=0.1:rh=-0.04:bh=0.06,eq=contrast=1.08:saturation=0.9")},
    "teal": {"label": "Teal & orange", "vf": (  # the blockbuster split: teal shadows, orange skin and highlights
        "colorbalance=rs=-0.12:gs=0.02:bs=0.1:rh=0.14:gh=0.04:bh=-0.12,eq=contrast=1.12:saturation=1.12,"
        "vignette=angle=PI/6")},
    "crossprocess": {"label": "Cross-process", "vf": "curves=preset=cross_process,eq=saturation=1.05:brightness=-0.02"},
}


def look_filter(name: str) -> str:
    return LOOKS.get(name, LOOKS["natural"])["vf"]


# a scene's own colour sliders (Scene.adjust): name -> its range; 0 = unchanged (frontend/lib/adjust.ts draws the preview)
ADJUST = {"brightness": (-100, 100), "contrast": (-100, 100), "saturation": (-100, 100), "warmth": (-100, 100),
          "fade": (0, 100), "sharpen": (0, 100), "vignette": (0, 100)}


def clean_adjust(adjust: dict | None) -> dict[str, float]:
    """The sliders that change something, inside their ranges."""
    out = {k: min(max(float((adjust or {}).get(k) or 0), lo), hi) for k, (lo, hi) in ADJUST.items()}
    return {k: v for k, v in out.items() if v}


def adjust_filter(adjust: dict | None) -> str:
    """The sliders as FFmpeg filters to put after the scene's grade, starting with a comma; "" when none is moved."""
    a = {k: v / 100 for k, v in clean_adjust(adjust).items()}
    vf = []
    if a.keys() & {"brightness", "contrast", "saturation"}:
        vf.append(f"eq=brightness={0.25 * a.get('brightness', 0):.3f}:contrast={1 + 0.5 * a.get('contrast', 0):.3f}"
                  f":saturation={1 + a.get('saturation', 0):.3f}")
    if w := a.get("warmth"):
        vf.append(f"colorbalance=rm={0.25 * w:.3f}:bm={-0.25 * w:.3f}")
    if f := a.get("fade"):
        vf.append(f"curves=all='0/{0.2 * f:.3f} 1/{1 - 0.06 * f:.3f}'")
    if s := a.get("sharpen"):
        vf.append(f"unsharp=5:5:{1.5 * s:.3f}")
    if v := a.get("vignette"):
        vf.append(f"vignette=angle={v:.3f}")
    return "".join(f",{x}" for x in vf)


# words in a song's mood, genre and video idea -> the look and lyric style they point to (a free, instant
# suggestion; Gemini's ideas and shot lists pick their own)
LOOK_WORDS = {
    "film": ("nostalgic", "nostalgia", "retro", "vintage", "memory", "memories", "vhs", "hazy", "dreamy",
             "summer", "warm", "disco", "lofi", "lo-fi", "bittersweet", "polaroid", "90s", "80s", "70s"),
    "vibrant": ("energetic", "euphoric", "party", "dance", "upbeat", "bright", "cute", "happy", "playful", "fun",
                "kawaii", "hype", "joyful"),
    "moody": ("sad", "melancholic", "melancholy", "lonely", "loneliness", "dark", "moody", "heartbreak", "grief",
              "cold", "longing", "empty"),
    "dusk": ("neon", "night", "city lights", "cyberpunk", "synthwave", "nightclub", "midnight", "sunset"),
    "cinematic": ("epic", "cinematic", "orchestral", "dramatic", "drama", "anthem", "heroic", "rock"),
    "mono": ("black and white", "monochrome"),
    "noir": ("noir", "detective", "jazz", "smoky", "mystery"),
    "cyberpunk": ("cyberpunk", "futuristic", "robot", "electronic", "edm", "techno"),
    "golden": ("sunrise", "golden", "sunny", "hopeful", "joyful", "road trip", "beach"),
    "pastel": ("pastel", "soft", "tender", "lullaby", "innocent", "sweet", "calm"),
    "vintage": ("home video", "8mm", "old film", "family", "childhood", "retro film"),
    "ice": ("winter", "frozen", "ice", "snow", "isolation", "distance"),
    "teal": ("movie", "blockbuster", "action", "thriller", "adventure"),
}
LYRIC_WORDS = {
    "glitch": ("glitch", "glitchy", "static", "signal", "disconnected", "lost connection", "cyber", "digital",
               "broken", "distortion", "error", "fuzz"),
    "neon": ("neon", "synthwave", "edm", "electronic", "nightclub", "club", "cyberpunk", "future bass"),
    "retro": ("disco", "funk", "70s", "80s", "groovy", "retro", "boogie"),
    "bold_pop": ("hip hop", "hip-hop", "rap", "phonk", "trap", "hype", "drill", "party"),
    "cinematic": ("epic", "cinematic", "orchestral", "ballad", "film score", "anthem"),
    "minimal": ("lofi", "lo-fi", "ambient", "acoustic", "chill", "soft", "minimal", "piano"),
    "playlist": ("dreamy", "dream pop", "j-pop", "jpop", "k-pop", "city pop", "bedroom pop", "indie"),
}
LOOK_WHY = {"cyberpunk": "futuristic", "golden": "golden and warm", "pastel": "soft and gentle", "noir": "moody noir",
            "vintage": "old-film", "ice": "cold and distant", "teal": "cinematic", "crossprocess": "punchy",
            "film": "warm and nostalgic", "vibrant": "bright and upbeat", "moody": "dark and sad",
            "dusk": "neon night", "cinematic": "dramatic", "mono": "black and white", "natural": "clean and true"}
# a flat pastel cover turns muddy under the dark grades (the app's One cover picks the same way)
COVER_LOOKS = ("natural", "film", "vibrant")


def _hits(text: str, words: tuple[str, ...]) -> list[str]:
    return [w for w in words if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text)]


def suggest_style(mood: str, genre: str, idea: str = "", cover: bool = False) -> dict:
    """The footage look and lyric preset that fit a song: {"look", "lyric_preset", "reason"}. Counts the words of
    LOOK_WORDS / LYRIC_WORDS in its mood, genre and video idea (the mood and genre count double: they describe
    the song itself). A one-cover video keeps to looks that leave its pastel clean and leans to Playlist lyrics."""
    song = f"{mood} {genre}".lower()
    text = f"{song} {idea}".lower()

    def score(words: tuple[str, ...]) -> int:
        return len(_hits(text, words)) + len(_hits(song, words))

    looks = {k: score(v) for k, v in LOOK_WORDS.items() if not cover or k in COVER_LOOKS}
    look = max(looks, key=looks.get) if looks and max(looks.values()) > 0 else "natural"
    lyrics = {k: score(v) for k, v in LYRIC_WORDS.items()}
    if cover:  # a calm fade suits one held picture unless the song clearly asks for something else
        lyrics["playlist"] += 1
    preset = max(lyrics, key=lyrics.get) if max(lyrics.values()) > 0 else "classic"
    words = _hits(song, tuple(dict.fromkeys(w for ws in (*LOOK_WORDS.values(), *LYRIC_WORDS.values()) for w in ws)))
    found = [w for w in words if not any(w != o and w in o for o in words)][:3]  # "dreamy", not also "dream"
    reason = (", ".join(found) or LOOK_WHY[look]) + (" song" if found else "")
    return {"look": look, "lyric_preset": preset, "reason": reason}


def catalog() -> dict:
    """What the UI offers: presets, looks and fonts per language."""
    return {
        "presets": {k: {**preset_style(k).model_dump(), "label": v["label"], "font": v["font"], "font_km": v["font_km"]}
                    for k, v in PRESETS.items()},
        "looks": {k: v["label"] for k, v in LOOKS.items()},
        "fonts": {lang: available_fonts(lang) for lang in FONTS},
    }


# ---------- Captions of narrated videos (word by word, spoken word highlighted) ----------

class CaptionStyle(BaseModel):
    """How a narrated video's captions and scene headlines look. Positions are fractions of the frame height, set by
    dragging them on the live preview."""
    preset: str = "classic"
    font: str = ""  # "" = the language's caption font
    size: str = "m"
    y: float = 0.62  # middle of the caption
    headline_y: float = 0.13  # top of the scene headline (~250 px: clear of the platforms' top bar)
    color: str = "#F8FAFC"  # words not being spoken
    highlight: str = "#FACC15"  # the word being spoken
    keyword: str = "#38BDF8"  # words marked as keywords in the transcript
    outline: str = "outline"
    case: str = "as_is"
    words: int = 0  # words shown together; 0 = the language's default
    headline_font: str = ""  # "" = the caption font
    emphasis_font: str = ""  # the keyword words' font; "" = the caption font
    headline_color: str = "#FFFFFF"
    headline_background: str = "#000000"  # drawn ~90% opaque behind regular scene headlines
    hook_fill: str = "#FFFFFF"  # the opening hook's card; its text is dark or light to contrast with it
    headline_style: str = "box"  # HEADLINE_STYLES

    def clean(self, lang: str) -> "CaptionStyle":
        """Unknown values back to the defaults, positions inside the frame, a font installed for this language."""
        s = self.model_copy()
        s.size = s.size if s.size in SIZES else "m"
        s.outline = s.outline if s.outline in OUTLINES else "outline"
        s.case = s.case if s.case in CASES else "as_is"
        s.y = min(max(float(s.y), 0.08), 0.92)
        s.headline_y = min(max(float(s.headline_y), 0.03), 0.85)
        s.headline_style = s.headline_style if s.headline_style in HEADLINE_STYLES else "box"
        s.words = min(max(int(s.words), 0), 6)
        s.color, s.highlight = _hex(s.color, "#F8FAFC"), _hex(s.highlight, "#FACC15")
        s.keyword = _hex(s.keyword, "#38BDF8")
        s.headline_color, s.headline_background = _hex(s.headline_color, "#FFFFFF"), _hex(s.headline_background, "#000000")
        s.hook_fill = _hex(s.hook_fill, "#FFFFFF")
        fonts = available_fonts(lang)
        s.font = s.font if s.font in fonts else ""
        s.headline_font = s.headline_font if s.headline_font in fonts else ""
        s.emphasis_font = s.emphasis_font if s.emphasis_font in fonts else ""
        return s

    def font_file(self, lang: str) -> str:
        return FONTS.get(lang, FONTS["en"]).get(self.font, "")


CAPTION_PRESETS: dict[str, dict] = {
    "classic": {"label": "Classic", "font": "", "size": "m", "color": "#F8FAFC", "highlight": "#FACC15",
                "keyword": "#38BDF8", "outline": "outline", "case": "as_is"},
    "bold": {"label": "Bold", "font": "Impact", "size": "l", "color": "#F8FAFC", "highlight": "#FACC15",
             "keyword": "#38BDF8", "outline": "outline", "case": "upper"},
    "boxed": {"label": "Boxed", "font": "", "size": "m", "color": "#F8FAFC", "highlight": "#FACC15",
              "keyword": "#38BDF8", "outline": "box", "case": "as_is"},
    "neon": {"label": "Neon", "font": "Bahnschrift", "size": "m", "color": "#FFFFFF", "highlight": "#3DF5FF",
             "keyword": "#FF5AF0", "outline": "glow", "case": "upper"},
    "minimal": {"label": "Minimal", "font": "Bahnschrift", "size": "s", "color": "#F8FAFC", "highlight": "#FACC15",
                "keyword": "#38BDF8", "outline": "shadow", "case": "lower"},
}


def caption_catalog() -> dict:
    return {"presets": CAPTION_PRESETS, "outlines": list(OUTLINES), "sizes": list(SIZES), "cases": list(CASES)}
