"""Channel profiles (HIDDEN-HISTORY-FILES-SHORTS-IMPLEMENTATION-SPEC.md section 4): one production engine, several
channels with their own editorial defaults. A profile sets defaults for a new Script-to-Video project (visual style,
target length, voice direction...); it never forks the editor or the renderer. A project records the profile's id and
version (DirectorPlan.project.channel_profile_id / _version, and its output meta.json). A project with no id, like
every project made before profiles, keeps the general defaults it always had; an unknown id falls back to them with
a warning, it never fails.
"""
from typing import Literal

from pydantic import BaseModel, Field

from .styles import CaptionStyle, available_fonts

SCHEMA = 1  # this file's profile schema; a profile written for a newer schema is not loaded


class Format(BaseModel):
    format: str = "short"
    aspect_ratio: str = "9:16"
    target_seconds: float = 0
    fps: int = 30


class ChannelProfile(BaseModel):
    id: str
    display_name: str
    description: str = ""
    version: int = Field(ge=1)
    schema_version: int = SCHEMA
    format_defaults: Format = Field(default_factory=Format)
    visual_style: str
    palette: dict[str, str] = {}      # role -> hex colour
    caption_style: str = ""
    font_preferences: list[str] = []  # first installed one wins; the app's fonts are the fallback
    voice_defaults: str = ""          # direction for the voice, not a voice id
    voice: str = ""                   # the voice a new project starts with (config.LANGS ids); "" = the language default
    voice_rate: str = ""              # its speed ("+5%"); "" = the format default
    voice_km: str = ""                # the voice a Khmer project starts with; "" = the language default
    voice_style: str = ""             # the delivery its Gemini narrators are asked for (tts.gemini_style)
    music_mood: str = ""
    sound_design_defaults: list[str] = []
    story_rules: list[str] = []
    research_rules: list[str] = []
    footage_priority: list[str] = []
    preflight_rules: dict[str, str] = {}  # check -> severity
    metadata_defaults: dict[str, str] = {}
    # the theme a new project starts from (styles.CaptionStyle fields); {} = the general caption look
    caption_defaults: dict[str, str | int | float] = {}
    caption_font_preferences: list[str] = []  # first installed one wins; none = the language's caption font
    headline_font_preferences: list[str] = []
    emphasis_font_preferences: list[str] = []  # the keyword words in captions
    look: str = ""  # the footage colour grade a project starts with (styles.LOOKS); "" = the general clean grade
    # how the edit moves (VideoScript.motion): "" = punchy (hits, flashes, 3D camera moves); "clean" = a documentary
    # cut: clips matched in colour, silent cuts, soft pushes instead of flashes and shakes; "measured" = every scene
    # calm unless marked otherwise, slow 2D moves, longer dissolves, graphics that fade in
    motion: Literal["", "clean", "measured"] = ""


PROFILES: dict[str, ChannelProfile] = {p.id: p for p in (
    ChannelProfile(
        id="wildlife_facts", display_name="Wildlife Facts", version=5,  # 2: look, themed cards; 3: house graphics; 4: clean captions; 5: clean motion
        description="Animal facts: the animal on screen, in motion, from the first frame.",
        visual_style="cinematic_wildlife",
        palette={"background": "#101722", "accent": "#FFC857", "text": "#F8FAFC", "keyword": "#42C7D9",
                 "secondary": "#246B78"},
        # clean captions (approved mockup B): the footage stays clear in the middle; small captions on a see-through
        # box low in the frame, a left-aligned title on a dark fade at the top ("GLASS FROG | Its blood disappears")
        caption_defaults={"preset": "bold", "size": "m", "y": 0.71, "headline_y": 0.085, "color": "#F8FAFC",
                          "highlight": "#FFC857", "keyword": "#42C7D9", "outline": "soft_box", "case": "as_is",
                          "headline_color": "#F8FAFC", "headline_background": "#10202B", "hook_fill": "#FFC857",
                          "headline_style": "kicker"},
        # Latin brand faces first; a Khmer project skips them (not Khmer-capable) and takes the first installed Khmer one
        # (Google's Kantumruy Pro, picked over Koulen in the 2026-12-19 mockup for the documentary look; else
        # Koulen/Battambang, else the Khmer OS fonts Windows ships)
        caption_font_preferences=["Montserrat", "Inter", "Kantumruy Pro", "Battambang", "Khmer OS Battambang"],
        headline_font_preferences=["Anton", "Bebas Neue", "Montserrat", "Kantumruy Pro", "Koulen", "Khmer OS Bokor"],
        emphasis_font_preferences=["Bebas Neue", "Anton", "Kantumruy Pro", "Battambang", "Khmer OS Bokor"],
        look="natural",  # real animal colours, a little lift; never over-saturated
        motion="clean",  # the footage carries it: no flashes, shakes or a whoosh on every cut
        sound_design_defaults=["crisp natural ambience", "subtle impacts on meaningful actions", "restrained whooshes"],
        voice_defaults="warm, curious, quick", voice="en-US-Puck-Gemini", voice_rate="+5%", voice_km="km-KH-Tari-Gemini",
        # the user's narrator brief (2026-12-19)
        voice_style=("Style: A professional wildlife documentary narrator: warm, confident, resonant medium-low voice, "
                     "clear native pronunciation. Cinematic, curious, controlled excitement; build quiet tension around "
                     "danger, lift on surprising discoveries, a short deliberate pause before each revelation. "
                     "Medium-fast, natural rhythm. Never robotic, shouting, cartoonish, over-dramatic or monotonous."),
        music_mood="curious, light",
        story_rules=["hook with the animal doing the surprising thing", "one fact per beat", "natural loop to the start"],
        footage_priority=["user_media", "species_footage", "licensed_stock"],
    ),
    ChannelProfile(
        id="hidden_history_files", display_name="Hidden History Files", version=4,  # 2: look, themed cards; 3: measured motion, lower captions, house graphics; 4: clean captions
        description="Source-backed history mysteries: archive, artifacts and maps, cinematic documentary look.",
        format_defaults=Format(target_seconds=40), visual_style="cinematic_history",
        palette={"background": "#101419", "accent": "#B99A60", "text": "#D6C9AC", "keyword": "#76AFA7",
                 "headline": "#F0E8D8", "secondary": "#315C60", "danger": "#B45D52"},
        # captions low like documentary subtitles, on a see-through box, still inside the 0.80 safe line; a centred
        # title, a gold rule and a date/place stamp on a dark fade ("DECEMBER 1900 · FLANNAN ISLES | The lighthouse
        # went dark"); a lighter gold for the spoken word so it reads on the box
        caption_defaults={"preset": "minimal", "size": "m", "y": 0.71, "headline_y": 0.085, "color": "#EDE3CC",
                          "highlight": "#D8B977", "keyword": "#9CCBC3", "outline": "soft_box", "case": "as_is",
                          "headline_color": "#F0E8D8", "headline_background": "#101419", "hook_fill": "#B99A60",
                          "headline_style": "rule"},
        caption_font_preferences=["Inter", "Montserrat", "Hanuman", "Khmer OS Siemreap"],
        headline_font_preferences=["Cinzel", "Cormorant Garamond", "Bebas Neue", "Montserrat", "Moul", "Khmer OS Muol Light"],
        emphasis_font_preferences=["Oswald", "Bebas Neue", "Hanuman", "Khmer OS Muol Light"],
        look="film",  # warm, faint grain; light enough not to change what archive material shows
        motion="measured",  # deliberate reveals; impacts only on beats the script marks
        font_preferences=["Cinzel", "Inter", "Oswald", "Cormorant Garamond", "Bebas Neue", "Montserrat"],
        voice_defaults="measured, curious, authoritative; not horror-trailer delivery",
        voice="en-US-Charon-Gemini", voice_rate="+0%", voice_km="km-KH-Algieba-Gemini",
        voice_style=("Style: A history documentary narrator: measured, curious, quietly authoritative, warm and "
                     "clear, native pronunciation. Let mysteries breathe with a short pause before each reveal. "
                     "Natural storytelling rhythm. Never a horror-trailer voice, never robotic or monotonous."),
        music_mood="low restrained ambience", sound_design_defaults=["impacts only on real story beats"],
        story_rules=["hook (0-3s): surprising evidence, consequence or specific question; no channel intro",
                     "context (3-10s): who, where and when",
                     "investigation (10-25s): clues, records, artifacts or conflicting explanations",
                     "revelation (25-40s): what the evidence actually shows",
                     "resonance: why it matters or what remains uncertain"],
        research_rules=["central claims need at least one directly relevant credible source",
                        "dates, numbers, quotes, named people and causes must be explicitly supported",
                        "Wikipedia is never the sole evidence for a central claim",
                        "record disagreements; never invent dates, quotes, places or consensus"],
        footage_priority=["user_media", "archive", "museum", "wikimedia", "licensed_stock", "ai_reconstruction"],
        preflight_rules={"unsupported_central_claim": "blocked", "rights_unknown": "review_required",
                         "unlabelled_reconstruction": "blocked"},
        metadata_defaults={"credits_heading": "Sources and visual credits"},
    ),
)}


def theme_captions(profile: ChannelProfile | None, lang: str) -> CaptionStyle:
    """A new project's CaptionStyle from `profile`: its caption_defaults over the general defaults, and the first
    of its preferred fonts installed for `lang` (Khmer only lists Khmer-capable fonts, so a Latin brand face never
    lands on Khmer text). None -> the general CaptionStyle, unchanged."""
    if profile is None:
        return CaptionStyle()
    known = CaptionStyle.model_fields.keys() - {"font", "headline_font", "emphasis_font"}
    try:
        style = CaptionStyle(**{k: v for k, v in profile.caption_defaults.items() if k in known})
    except ValueError:  # a bad value in a profile never stops a project from being made
        style = CaptionStyle()
    fonts = available_fonts(lang)
    style.font = next((f for f in profile.caption_font_preferences if f in fonts), "")
    style.headline_font = next((f for f in profile.headline_font_preferences if f in fonts), "")
    style.emphasis_font = next((f for f in profile.emphasis_font_preferences if f in fonts), "")
    return style.clean(lang)


def house_props(script) -> dict:
    """Props a channel project's new timeline graphics start with: its accent colour (the captions' spoken-word
    highlight) and, for measured motion, a fade in. {} for a General project: the templates' own defaults."""
    if not getattr(script, "channel", ""):
        return {}
    return {"accent": script.captions.highlight, **({"enter": "fade"} if script.motion == "measured" else {})}


def card_theme(profile: ChannelProfile | None) -> dict[str, str]:
    """The colours of the cards the app draws for a project (longform/cards.draw theme); {} = the general cards."""
    if profile is None:
        return {}
    p = profile.palette
    return {k: v for k, v in {"background": p.get("background"), "accent": p.get("accent"),
                              "ink": p.get("headline") or p.get("text")}.items() if v}


def resolve(profile_id: str) -> tuple[ChannelProfile | None, str]:
    """(profile, warning). "" -> (None, ""): the general defaults. An unknown id -> (None, a warning)."""
    if not profile_id:
        return None, ""
    found = PROFILES.get(profile_id)
    if found is None or found.schema_version > SCHEMA:
        return None, f"Channel profile {profile_id!r} isn't known to this app, so the general defaults are used."
    return found, ""


def stamp(meta: dict, plan) -> dict:
    """Copy a plan's profile into an output's meta.json dict (nothing for a project without one)."""
    pid = getattr(getattr(plan, "project", None), "channel_profile_id", "")
    if pid:
        found = PROFILES.get(pid)
        meta.update(channel_profile_id=pid, channel_profile_version=plan.project.channel_profile_version,
                    channel_profile_name=found.display_name if found else pid)
    return meta
