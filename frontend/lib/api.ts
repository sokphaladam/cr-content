// Typed client for the Python engine (crcontent/web.py). The browser calls it directly.

import type { MusicUse } from "./musicLicence";

declare global {
  interface Window {
    /** Set by the desktop app (src-tauri), which starts the engine on a free port. */
    __ENGINE_URL__?: string;
    /** Tauri's IPC bridge (desktop app only): src-tauri commands such as pick_folder. */
    __TAURI_INTERNALS__?: { invoke: <T>(cmd: string, args?: Record<string, unknown>) => Promise<T> };
  }
}

const desktopEngine = typeof window !== "undefined" ? window.__ENGINE_URL__ : undefined;

export const API_BASE = (desktopEngine ?? process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

export type Lang = "en" | "km";
// must match director_plan.STYLES in the engine
export type VisualStyle = "cinematic_documentary" | "cinematic_wildlife" | "educational" | "storytelling" | "cinematic_history";
/** Research brief (crcontent/history/models.py): a claim is "supported" only with attached source evidence. */
export type ClaimStatus = "supported" | "disputed" | "uncertain" | "unsupported";
export interface ResearchSource {
  id: string; title: string; publisher: string; author: string; url: string; source_type: string; provider: string;
  publication_date: string; accessed_at: string; excerpts: string[]; note: string;
  source_role: "primary" | "scholarly_secondary" | "museum_or_archive" | "reference"; license_note: string; retrieval_error: string;
}
export interface ClaimEvidence { source_id: string; excerpt: string; stance: "supports" | "disputes" }
export interface HistoricalClaim {
  id: string; claim_text: string; claim_type: string; status: ClaimStatus; importance: "central" | "supporting" | "optional";
  evidence: ClaimEvidence[]; source_ids: string[]; notes: string; script_scene_ids: string[]; locked: boolean;
}
export interface ResearchBrief {
  version: number; id: string; topic: string; project_kind: string; project_ref: string; created_at: string; updated_at: string;
  period: string; places: string[]; people: string[]; entities: string[]; summary: string;
  timeline_events: { date: string; event: string }[]; claims: HistoricalClaim[]; sources: ResearchSource[];
  contradictions: { claim_id: string; note: string; source_ids: string[] }[]; open_questions: string[];
  research_status: "draft" | "needs_review" | "approved"; revision: number; approved_revision: number; approved_at: string;
  provider_notes: string[];
}
export type ResearchKind = "draft" | "long" | "topic";
/** The history gate (crcontent/history/gate.py): what stops a history video from rendering and publishing. */
export interface HistoryGateItem {
  key: string; level: "blocked" | "review"; title: string; detail: string; overridable: boolean; fix: string;
  approved: { note: string; at: string } | null;
}
export interface HistoryGate {
  status: "ready" | "review_required" | "blocked" | "not_history";
  items: HistoryGateItem[];
  approved: { key: string; title: string; note: string; at: string }[];
  trace?: HistoryTrace; // claims -> sources, shots -> material
}
/** One of your recordings, read in by Audio8 (crcontent/audio8.py). */
export interface Audio8Voice {
  id: string; // "en-US-<Name>-Audio8": a voice id like the others
  name: string;
  transcript: string;
  channel: string; // the channel profile it's recommended for ("" = none)
  seconds: number;
}

/** A channel's editorial defaults for a new Script-to-Video project (crcontent/profiles.py). */
export interface ChannelProfile {
  id: string;
  display_name: string;
  description: string;
  version: number;
  format_defaults: { format: "short" | "long"; aspect_ratio: string; target_seconds: number; fps: number };
  visual_style: VisualStyle;
  palette: Record<string, string>;
  voice_defaults: string;
  voice: string; // the voice a new project starts with; "" = the language default
  voice_km: string; // the voice a Khmer project starts with
  voice_rate: string;
  music_mood: string;
  sound_design_defaults: string[];
  caption_defaults: Partial<CaptionStyle>; // the look a new project starts from; {} = the general captions
  caption_font_preferences: string[]; // first installed one wins
  headline_font_preferences: string[];
  emphasis_font_preferences: string[]; // the keyword words in captions
  look: Look | ""; // the footage colour grade a project starts with; "" = the general clean grade
  motion: MotionStyle; // "" = punchy edit; clean = matched colour, silent cuts, soft pushes; measured = calm scenes, slow moves, longer dissolves, fading graphics
}

/** The Director Plan of a Script-to-Video project (crcontent/director_plan.py). */
export type FootageMatch = "own" | "drawn" | "exact" | "good" | "subject_only" | "weak" | "unchecked";
export interface PlanFootage {
  source: string;
  kind: "video" | "photo";
  file: string;
  thumb: string;
  page: string;
  author: string;
  licence: string;
  licence_url: string;
  query: string;
  width: number;
  height: number;
  duration: number;
  subject_score: number | null;
  action_score: number | null;
  quality_score: number | null;
  problem: string;
  match: FootageMatch;
  // provenance (missing on footage found before it existed)
  asset_type?: "" | "own" | "graphic" | "archival" | "museum" | "photograph" | "stock" | "reconstruction";
  depicts?: "" | "actual" | "illustrative" | "unknown";
  rights?: "" | "licensed" | "rights_unknown";
  period_score?: number | null;
  // visual intelligence (plan v3); missing on older footage
  specificity_score?: number | null;
  crop_score?: number | null;
  confidence?: number | null; // 0-1
  explanation?: string;
  quality_label?: "" | "excellent" | "good" | "review" | "reject";
  tech?: {
    fps: number | null; codec: string; pix_fmt: string; bitrate: number | null; file_size: number | null;
    decode_error: string; sharpness: number | null; exposure: number | null; frozen_seconds: number | null;
    black_seconds: number | null; watermark: boolean | null; crop_scale: number | null; notes?: string[];
  } | null;
  action_start?: number | null; // seconds into the clip where the edit starts (just before the action shows)
  evidence?: string; // /cache URL of the frames the check looked at
}
export interface PlanShot {
  id: string;
  scene_id: string;
  purpose: string;
  shot_type: string;
  subject: string;
  action: string;
  visual_description: string;
  camera: { angle: string; movement: string; framing: string };
  lighting: string;
  duration_seconds: number;
  narration_reference: string;
  footage_queries: string[];
  sound_design: string[];
  transition_out: string;
  visual_priority: "low" | "normal" | "high";
  factual_requirements: string[];
  alternatives: string[];
  evidence: "exact_action" | "subject" | "supporting" | "illustrative";
  visual_origin?: "" | "archive" | "context" | "evidence" | "graphic" | "reconstruction"; // history projects
  // shot brief (plan v3); missing on older plans
  subject_identity?: string;
  required_objects?: string[];
  location_or_habitat?: string;
  period?: string;
  crop_priority?: string;
  requested_duration?: number;
  locked: boolean;
  footage: PlanFootage | null;
  candidates: PlanFootage[];
  warnings: string[];
  searches?: { query: string; source: string; found: number; note: string }[]; // the last footage search, per library
}
export interface PlanScene {
  id: string;
  narration: string;
  on_screen_text: string;
  visual_notes: string;
  purpose: string;
  viewer_objective: string;
  emotion: string;
  transition_out: string;
  // story beats (plan v2); empty on a script-seeded or older plan
  phase?: "" | "setup" | "tension" | "payoff";
  beat_role?: string;
  viewer_question?: string;
  opens?: string[];
  resolves?: string[];
  tension?: number | null;
  references?: string[]; // the pasted script's File: links (tried as this scene's footage before any search)
  claim_ids?: string[]; // research claims this scene states (history projects)
}
export interface PlanLoop {
  id: string;
  question: string;
  left_open: boolean;
}
export interface DirectorPlan {
  version: number;
  planned_by: "script" | "ai";
  project: {
    title: string; format: "short" | "long"; aspect_ratio: string; language: string; visual_style: string; target_seconds?: number;
    channel_profile_id?: string; channel_profile_version?: number; // missing / "" = the general defaults
  };
  story: { hook: string; central_idea: string; emotional_arc: string[]; payoff: string; audience: string; key_facts: string[]; loops?: PlanLoop[]; research_revision?: number };
  continuity: { subjects: string[]; locations: string[]; lighting: string[]; visual_style: string };
  scenes: PlanScene[];
  shots: PlanShot[];
  edit_plan: { music_mood: string; sound_effects: string[]; colour_grade: string; pacing: string };
  suggestions: string[];
  warnings: string[];
  story_warnings?: string[]; // Setup / Tension / Payoff problems (missing on an older engine)
  evidence?: string; // the channel analytics the AI Director was given ("" = none; missing on an older engine)
  footage_job?: string | null; // a footage search running for it (GET and re-plan answers only)
  media_folder?: string; // where your own clips for its shots go (GET only)
  providers?: { source: string; available: boolean; reason: string }[]; // libraries a search uses; skipped ones say why (GET only)
}
export type PlanKind = "draft" | "long" | "short"; // short: a Shorts Mode job

/** What an AI reconstruction may show (crcontent/history/reconstruct.py): only the approved research's facts. */
export type ReconstructionBrief = {
  shot_id: string; period: string; location: string; verified: string[]; uncertain: string[]; must_not_invent: string[];
  framing: string; aspect: string; kind: "proposed reconstruction" | "illustrative"; research_revision: number;
  prompt: string; negative: string;
};

/** A scene's colour sliders (crcontent/styles.py ADJUST), -100..100 or 0..100; left out = unchanged. */
export type Adjust = Partial<Record<"brightness" | "contrast" | "saturation" | "warmth" | "fade" | "sharpen" | "vignette", number>>;

export interface Scene {
  narration: string;
  visual_query: string;
  on_screen_text: string;
  media: string; // "" = automatic footage, otherwise a project-relative path
  seconds?: number; // length of a scene without narration (a sound-effect beat)
  keywords?: string[]; // transcript editor: words drawn in the keyword colour (see keyword())
  impacts?: string[]; // words that land with a hit (zoom punch, shake, flash) in the render
  hit_style?: HitStyle | ""; // how its hits look; "" = punch
  cuts?: [number, number][]; // transcript editor: seconds cut out of the voiceover cuts_key
  cuts_key?: string;
  media_start?: number; // timeline: seconds into the clip where the scene's footage starts
  source_n?: number; // a long video's scene: its number in the job (edits are written back by it)
  chapter?: string; // a long video's scene that opens a chapter: its title (the preview's chapter label)
  layout?: Layout;
  media2?: string; // split layout: the clip below ("" = picked automatically)
  broll?: BRoll[];
  texts?: TextOverlay[];
  // AI scene art (the script has an art_style): the picture's prompt, its seed (another seed = another take),
  // the camera move over it and atmosphere effects
  art_prompt?: string;
  art_seed?: number;
  motion?: Motion | "";
  effects?: Effect[];
  sound?: string; // a sound effect as the scene starts (from a Director Plan)
  speed?: number; // playback speed of the scene's clip (0.5 = slow motion, from a Director Plan)
  look?: Look | ""; // its own colour filter; "" = the project's look
  adjust?: Adjust; // its colour sliders, on top of the look
  background?: string; // the subject cut out, on "blur", a colour ("#1e90ff") or a picture's path; "" = its own
  stabilize?: boolean; // a video clip: take the camera shake out (render only)
  smooth?: boolean; // a slowed video clip: draw the in-between frames (render only)
  // calm: no automatic hits or flash, slower re-framing ("auto" = the Edit Director's, "on"/"off" = yours)
  calm?: "" | "auto" | "on" | "off";
  calm_note?: string;
  alt?: Partial<Pick<Scene, "narration" | "on_screen_text" | "keywords" | "impacts" | "cuts" | "cuts_key">>; // a two-language draft: the other language's words (lib/bilingual.ts)
  transition?: SceneTransition; // how the cut into this scene looks; "" = a hard cut (ignored on the first scene)
}

/** One of the Edit Director's proposals (crcontent/edit_director.py): nothing changes until it's applied. */
export interface EditDecision {
  id: string;
  kind: "calm" | "graphic" | "sound";
  scene: number;
  reason: string;
  essential: boolean;
  clip?: Partial<Clip>;
}
export interface EditPlan {
  decisions: EditDecision[];
  gaps: { scene: number; shot: string; text: string }[];
  notes: string[];
  sound_source: string;
}

/** A style pack's proposals (crcontent/style_packs.py): each scene's beat and what it gets, plus the graphics. */
export interface PackBeat {
  scene: number;
  phase: "" | "setup" | "tension" | "payoff";
  role: string;
  tension: number;
  source: "plan" | "guess" | "video"; // video: a tutorial pack (marks from the scene's own video)
  gets: string;
  skipped: string;
}
export type PackPlan = Omit<EditPlan, "sound_source"> & { beats: PackBeat[] };
export const STYLE_PACKS = [
  { value: "wildlife_poster", label: "Wildlife Poster", hint: "Torn rips, badge, paper stickers, end card", channel: "wildlife_facts" },
  { value: "history_paper", label: "History Paper", hint: "Case-file page, line drawing, red and gold seals", channel: "hidden_history_files" },
  // crcontent/tutorial.py: marks what changes in each scene's own video (a click, a menu), not story beats
  { value: "tutorial_clean", label: "Tutorial Clean", hint: "Screen recording: blue box, zoom, arrow, step pills", channel: "tutorial" },
  { value: "tutorial_marker", label: "Tutorial Marker", hint: "Screen recording: red marker circle, arrow, sticky notes", channel: "tutorial" },
] as const;

/** Looks the local AI scene art can draw in (crcontent/imagegen.py STYLES). */
export type ArtStyle = "anime" | "cinematic" | "flat";
export const ART_STYLES: { value: ArtStyle; label: string; hint: string }[] = [
  { value: "anime", label: "Anime", hint: "Anime illustration: skies, city lights, characters" },
  { value: "cinematic", label: "Cinematic", hint: "Photoreal film stills with dramatic light" },
  { value: "flat", label: "Flat 2D", hint: "Flat motion-graphics illustration, for explainers" },
];
/** Camera moves over a picture (crcontent/fx.py MOTIONS); the _3d ones split it into depth layers. */
/** How a scene's hits look (crcontent/pacing.py HIT_STYLES). */
export type HitStyle = "punch" | "soft" | "flash" | "shake" | "glitch" | "shockwave" | "none";
export type Motion = "push_in" | "pull_out" | "pan_left" | "pan_right" | "tilt_up" | "tilt_down" | "orbit_3d" | "dolly_3d" | "rise_3d" | "still" | "breathe";
// the cut styles a Short can use (crcontent/shorts/edit.py TRANSITIONS), with how long each runs around the cut (s)
export type SceneTransition = "" | "cut" | "flash" | "dip" | "glitch" | "blur" | "rip" | "shutter" | "zoom" | "shake" | "grid" | "dissolve"; // dissolve: long videos only
/** A long video's cuts (crcontent/longform/video.TRANSITIONS): what its render can draw. */
export const LONG_TRANSITIONS: { value: "cut" | "dissolve" | "dip"; label: string }[] = [
  { value: "dissolve", label: "Dissolve" },
  { value: "dip", label: "Dip to black" },
  { value: "cut", label: "Cut" },
];
export const TRANSITIONS: { value: Exclude<SceneTransition, "">; label: string; around: number }[] = [
  { value: "cut", label: "Cut", around: 0 },
  { value: "flash", label: "Flash", around: 0.3 },
  { value: "dip", label: "Dip", around: 0.16 },
  { value: "glitch", label: "Glitch", around: 0.16 },
  { value: "blur", label: "Whip blur", around: 0.12 },
  { value: "rip", label: "Paper rip", around: 0.14 },
  { value: "shutter", label: "Shutter", around: 0.08 },
  { value: "zoom", label: "Zoom punch", around: 0.15 },
  { value: "shake", label: "Shake", around: 0.12 },
  { value: "grid", label: "Grid split", around: 0.17 },
];
export type Effect = "glow" | "light_leak" | "dust" | "snow" | "embers" | "sparkles" | "petals" | "bokeh" | "rain" | "neon_glow" | "speed_lines" | "chromatic" | "grain" | "vignette" | "flash";
/** Effects you pick per scene; bloom, grain and vignette come with the art style. */
export const MOOD_EFFECTS: Effect[] = ["dust", "snow", "embers", "sparkles", "petals", "speed_lines", "light_leak", "flash"];

export interface ArtStatus {
  installed: boolean; // diffusers + torch are installed
  gpu: string; // "" = no usable GPU (NVIDIA with CUDA, or an Apple Silicon Mac)
  folder: string; // where models are kept
  styles: Record<
    ArtStyle,
    {
      label: string;
      downloaded: boolean;
      downloading: boolean;
      error: string;
      // bytes fetched / in total; speed (bytes/s) and eta (s) while this engine is downloading it; null = not started
      progress: { done: number; total: number; active: boolean; speed?: number; eta?: number | null } | null;
    }
  >;
  motions: Record<Motion, string>;
  effects: Record<Effect, string>;
  hit_styles?: Record<HitStyle, string>;
  // the one-time AI add-on (torch, Stable Diffusion, Whisper), installed from Settings
  addon?: AddonStatus;
}

/** Whether the talking host can be drawn on this computer (crcontent/host/runtime.py). */
export interface HostRuntime {
  state: "ready" | "no_libraries" | "no_lipsync" | "unsupported" | "bad_art" | "bad_rig" | "failed";
  message: string; // what's wrong; "" when ready
  installing: boolean;
  stage: string;
  error: string; // why the last install failed
}

export interface AddonStatus {
  needed: boolean; // this engine lacks the AI libraries and the add-on can be installed here
  ready: boolean;
  scope: "all" | "music"; // an Intel Mac gets the music extras only (scene art needs NVIDIA or Apple Silicon)
  size: string; // "about 3 GB"
  installing: boolean;
  stage: string; // "Downloading torch", "Installing (a few minutes…)"…
  done: number; // bytes
  total: number;
  speed: number; // bytes/s
  error: string;
  folder: string;
}

/** How a scene's footage fills the frame: cropped / the whole clip over a blurred copy / two clips stacked. */
export type Layout = "fill" | "fit" | "split";

/** A cutaway over the footage for a while (seconds from the scene's start). */
/** VideoScript.motion: how the edit moves (crcontent/pacing.py scene_edit). */
export type MotionStyle = "" | "clean" | "measured";

export interface BRoll {
  media: string;
  start?: number; // seconds into the clip it starts from
  at: number;
  duration: number;
  fade?: number; // seconds it dissolves in over (0 = hard cut)
  sound?: string; // a sound effect on the cut: whoosh, impact or thunder
  speed?: number; // playback speed of a video clip (0.5 = slow motion, from a Director Plan)
  basis?: number; // >0: timed on the Director Plan's estimate; the render stretches it to the real voice
  alt?: AltTiming & { basis?: number }; // a two-language draft: the other language's timing (lib/bilingual.ts)
}

/** An item's [start, duration] in the other language's video; `ref`: where it was in this one when that was noted. */
export interface AltTiming {
  at?: [number, number];
  ref?: [number, number];
}

/** Extra text on the frame for a while (seconds from the scene's start); x, y = its middle as fractions. */
export interface TextOverlay {
  text: string;
  at: number;
  duration: number;
  x: number;
  y: number;
  size: "s" | "m" | "l";
  color: string;
  box: boolean;
  alt?: AltTiming & { text?: string }; // the other language's
}

/** How a narrated video's captions and headlines look (crcontent/styles.py CaptionStyle). */
export interface CaptionStyle {
  preset: string;
  font: string; // "" = the language's caption font
  size: "s" | "m" | "l";
  y: number; // middle of the caption, fraction of the frame height
  headline_y: number; // top of the headline
  color: string;
  highlight: string; // the spoken word
  keyword: string; // keywords marked in the transcript
  outline: "outline" | "shadow" | "box" | "glow" | "soft_box";
  case: "as_is" | "upper" | "lower";
  words: number; // shown together; 0 = the language's default
  headline_font: string; // "" = the caption font
  emphasis_font: string; // the keyword words' font; "" = the caption font
  headline_color: string;
  headline_background: string; // ~90% opaque behind regular headlines
  hook_fill: string; // the opening hook's card
  // "box": on a solid box; clean ones sit on a dark fade at the top: "kicker" (small label above a big title, left)
  // or "rule" (centred title, accent rule, small stamp under it). Write "label | title" in a headline for the label.
  headline_style?: "box" | "kicker" | "rule";
}

export const DEFAULT_CAPTIONS: CaptionStyle = {
  preset: "classic",
  font: "",
  size: "m",
  y: 0.62,
  headline_y: 0.12,
  color: "#F8FAFC",
  highlight: "#FACC15",
  keyword: "#38BDF8",
  outline: "outline",
  case: "as_is",
  words: 0,
  headline_font: "",
  emphasis_font: "",
  headline_color: "#FFFFFF",
  headline_background: "#000000",
  hook_fill: "#FFFFFF",
};

/** A word in a scene's voiceover: times in seconds; `at` = its [start, end) in the narration text (null if not found). */
export interface VoiceWord {
  text: string;
  start: number;
  end: number;
  at: [number, number] | null;
  caption?: string; // the word as captions show it: with the narration's emoji that follow it
  glue?: boolean; // written together with the next word (Khmer): no space after it
}

/** A long video's channel package as the live preview draws it (crcontent/longform/editor._package_view). */
export interface LongPackage {
  id: string; // the channel profile id
  style: "field" | "case";
  name: string;
  video_title: string;
  accent: string;
  text: string;
  headline: string;
  ground: string;
  label: string;
  chapter: string;
  end_label: string;
  end_title: string;
  thanks: string;
  title_font: string;
  body_font: string;
  lang: Lang;
  of: string; // "CHAPTER 1 OF 6"
  title_scale: number; // the render's text sizes -> CSS px in these fonts (package.metrics)
  body_scale: number;
  label_scale: number;
  title_line: number; // a title's CSS line height
  title_seconds: number;
  card_seconds: number;
  lower_third_seconds: number;
  end_seconds: number;
  end_layout: "two" | "one" | "subscribe";
  captions: boolean;
}
export type EndCardLayout = LongPackage["end_layout"];

export interface SceneVoice {
  key: string; // the cached audio's name
  take?: number; // changes when the scene is voiced again under the same key
  duration: number;
  words: VoiceWord[];
  pauses?: [number, number][]; // its long pauses, as cuts (crcontent/voiceover.py pause_cuts)
}

/** Which audio a voiceover plays, for voiceoverUrl / voiceoverPeaks: a new take has a new URL, so the old one isn't reused. */
export const takeOf = (v: SceneVoice) => (v.take ? `${v.key}?take=${v.take}` : v.key);

/** A word as Scene.keywords stores it (same as crcontent/voiceover.py keyword()). */
export const keyword = (text: string) => text.replace(/^[\p{P}\p{S}\s]+|[\p{P}\p{S}\s]+$/gu, "").toLowerCase();

/** Where the talking host's square picture goes: its middle and width as fractions of the frame. */
export interface HostPlace { x: number; y: number; size: number }
/** How the host moves (crcontent/script.py HostPerformance): a preset, and what was changed in it (0-2, 1 = normal). */
export interface HostPerformance {
  preset: "calm" | "natural" | "expressive";
  head_motion?: number | null;
  gaze_motion?: number | null;
  gesture_intensity?: number | null;
  gesture_frequency?: number | null;
  idle_motion?: number | null;
  blink_rate?: number | null;
}
/** The talking character over a Short (crcontent/script.py Host). */
export interface Host {
  character: "jackdaw" | "raven";
  place: HostPlace;
  show: "all" | "ends"; // the whole video, or only the opening scene and the end card
  end: "sign" | "stay" | "hide"; // on a full-frame end card: lands at end_place, stays, or leaves
  end_place: HostPlace;
  energy: number; // 0-2: how much it moves, when `performance` is not set
  performance?: HostPerformance | null;
  lip_sync?: { transition_ms: number }; // one mouth shape turning into the next
  front?: boolean; // over the captions and headlines (the default), or behind them
}
/** Where each character starts: in the corner under the captions, and on its channel's end card. */
export const HOST_PLACES: Record<Host["character"], Pick<Host, "place" | "end_place">> = {
  jackdaw: { place: { x: 0.255, y: 1.01, size: 0.926 }, end_place: { x: 0.5, y: 0.327, size: 0.78 } }, // on the wildlife sign
  raven: { place: { x: 0.255, y: 1.06, size: 0.926 }, end_place: { x: 0.82, y: 0.47, size: 0.36 } }, // beside the case file's question
};
/** A few seconds of the Short with its host moving (crcontent/host/preview.py). */
export interface HostPreviewRequest { script: VideoScript; lang: Lang; voice: string; rate: string; start: number; seconds: number }
export interface HostPreview { video: string; start: number; seconds: number; notes: string[] }
export const newHost = (character: Host["character"]): Host => ({ character, ...HOST_PLACES[character], show: "all", end: "sign", energy: 1 });

export interface VideoScript {
  title: string;
  scenes: Scene[];
  caption: string;
  hashtags: string[];
  // from a content plan's Music / Mood and Key Visual columns; key_scene is 1-based (0 = none)
  mood?: string;
  key_visual?: string;
  key_scene?: number;
  captions?: CaptionStyle;
  look?: Look | ""; // footage colour grade (set by a channel profile); "" = the clean grade
  channel?: string; // the channel profile whose style was applied; "" = General
  style_pack?: string; // a style pack the editor applies by itself once the voiceover is ready, then clears
  motion?: MotionStyle; // a channel's motion style; "" = the punchy edit
  cut_pauses?: boolean; // long pauses in the voiceover are cut (SceneVoice.pauses), except in scenes with their own cuts
  facts?: string[]; // content plan's Fact Check notes
  sources?: string; // added to the description as "Sources: …"
  pinned_comment?: string; // to paste under the video and pin
  art_style?: ArtStyle | ""; // "" = stock footage; else every scene without chosen media is drawn in this look
  art_bible?: string; // the director's notes (characters, world, palette) that keep the pictures consistent
  art_subject?: string; // the real subject every picture must get right ("name: visible features"), checked by Gemini
  art_avoid?: string; // what the image model must not draw instead (look-alikes)
  // the timeline's global clips and lane controls (crcontent/script.py Clip, TrackState); missing on older drafts
  timeline_version?: number;
  clips?: Clip[];
  tracks?: Partial<Record<TrackName, TrackState>>;
  host?: Host | null; // the talking character; null = none
}

export type TrackName = "voice" | "music" | "graphics" | "sfx";
/** A graphic or sound effect on the timeline, in seconds from the video's start (not tied to a scene). */
export interface Clip {
  id: string;
  track: "graphics" | "sfx";
  start: number;
  duration: number;
  source_in: number; // sfx: seconds into the sound it starts from
  sound: string; // sfx: a catalog sound ("user:<id>" = imported)
  template: string; // graphics: a Remotion template (crcontent/graphic_templates.py)
  template_version?: number; // the template version its props were made for (0 = current)
  props: Record<string, string | number>;
  gain: number; // 0-2
  fade_in: number;
  fade_out: number;
  layer: number;
  duck?: boolean; // sfx: the music dips while it plays
  essential?: boolean; // sfx: false = a nice-to-have (a suggestion marked optional)
  note?: string; // why it's there (a suggestion's reason)
  origin?: "" | "director" | "pack" | "edited"; // the Edit Director's or a style pack's (replaced when re-run), or one of theirs you changed
  alt?: AltTiming & { props?: Record<string, string | number> }; // the other language's timing and words
}
export interface TrackState {
  mute: boolean;
  solo: boolean; // the preview plays only soloed lanes; the render ignores it
  volume: number; // 0-2
  locked: boolean;
  hidden: boolean;
  duck?: number; // music: how far it dips under the voice, 0-1 (1 = the default)
}
/** A graphics template's field: what the inspector shows and the props are checked against. */
export interface TemplateField {
  key: string;
  type: "text" | "number" | "choice" | "color";
  label: string;
  default: string | number;
  group: "content" | "style" | "position" | "motion";
  min?: number;
  max?: number;
  step?: number | null;
  max_len?: number;
  required?: boolean;
  options?: string[];
}
export interface TemplateDef {
  version: number;
  label: string;
  description: string;
  seconds: number; // a new graphic's length
  fields: TemplateField[];
}
export type SoundCategory = "impact" | "transition" | "suspense" | "ambience" | "action" | "reveal";
/** A sound the timeline can use: synthesized by the app, or imported with its licence and credit. */
export interface SoundInfo {
  name: string;
  label: string;
  category: SoundCategory;
  description: string;
  ambient: boolean;
  duration: number;
  source: string; // "synthesized", or where an imported one came from
  licence: string;
  credit: string;
}
export interface TimelineCatalog {
  sounds: SoundInfo[];
  templates: Record<string, TemplateDef>;
  categories: SoundCategory[];
  licences: string[];
  needs_credit: string[]; // licences that ask for a credit in the description
}
/** A suggested sound event (crcontent/sound_director.py): nothing is added until the creator picks it. */
export interface SoundSuggestion {
  start: number;
  sound: string;
  duration: number;
  gain: number;
  fade_in: number;
  fade_out: number;
  duck: boolean;
  essential: boolean;
  scene: number;
  reason: string;
}
export type GraphicStill = { key: string; url: string } | { errors: string[] } | { failed: string };

/** A video's real subject, for drawing its pictures (each one showing it is checked and redrawn when wrong). */
export interface ArtSubject {
  subject: string;
  avoid: string;
}

/** A comment to pin under the video from fact-check notes (same as crcontent/facts.py pinned_comment()). */
export const pinnedComment = (notes: string[]) => {
  const kept = notes.map((n) => n.trim()).filter(Boolean);
  return kept.length ? `📌 Fact check & sources:\n${kept.map((n) => `• ${n}`).join("\n")}` : "";
};

export interface SongSection {
  name: string; // "Verse 1", "Chorus"...
  lyrics: string[]; // sung lines; [] = instrumental
  styles: string[];
  seconds: number;
  visual_query: string;
}

export interface SongScript {
  title: string;
  genre: string;
  mood: string;
  bpm: number;
  vocal: string; // description of the singing voice
  styles: string[];
  avoid: string[];
  sections: SongSection[];
  caption: string;
  hashtags: string[];
}

export type Look =
  | "natural" | "cinematic" | "film" | "moody" | "vibrant" | "dusk" | "mono"
  | "cyberpunk" | "golden" | "pastel" | "noir" | "vintage" | "ice" | "teal" | "crossprocess";
export type LyricPreset = "classic" | "neon" | "bold_pop" | "cinematic" | "minimal" | "retro" | "boxed" | "playlist" | "glitch";
export type CutPace = "slow" | "normal" | "fast";
/** Old-tape treatments for a section (crcontent/fx.py TAPES / FRAMES). */
export type Tape = "" | "play" | "rewind" | "static_in" | "static";
export type TapeFrame = "full" | "4:3";

/** One section of a shot list: what it shows, how fast it cuts, and how it looks as an old tape. */
export interface DirectedSection {
  scene: string;
  pace: CutPace;
  tape?: Tape; // "" = a clean modern picture
  wear?: number; // 0..1: how worn the tape looks (each replay of a memory a little more)
  frame?: TapeFrame; // "4:3": a home video on a dark screen inside the frame
  stamp?: string; // the camcorder date, e.g. "MAY 31 1998"
  fade?: boolean; // the person in the memory fades away
}

/** Your music video idea as a shot list (crcontent/director.py direct_idea): a scene and cutting pace per section of
 *  the song, in order, plus the recurring characters and world. Followed by the pictures, the cuts and the footage. */
export interface SongDirection {
  idea: string; // the idea it was made from; ignored once the idea changes
  bible: string;
  sections: DirectedSection[];
  notes: string[]; // what can't be done literally, and what is done instead
  look?: Look | ""; // Gemini's suggestions when it was made (applied to the settings then)
  lyric_preset?: LyricPreset | "";
  lyric_font?: string;
}

/** How a music video's lyrics are drawn (crcontent/styles.py LyricStyle). */
export interface LyricStyle {
  preset: LyricPreset;
  font: string; // "" = the preset's font for the song's language
  size: "s" | "m" | "l";
  position: "low" | "middle" | "high";
  color: string; // "#RRGGBB", words not sung yet
  highlight: string; // sung words
  effect: "karaoke" | "fill" | "pop" | "fade" | "glitch";
  outline: "outline" | "shadow" | "box" | "glow";
  case: "as_is" | "upper" | "lower";
}

export interface StyleCatalog {
  presets: Record<LyricPreset, LyricStyle & { label: string; font_km: string }>;
  looks: Record<Look, string>; // look -> label
  fonts: Record<Lang, string[]>; // installed font families per language
}

/** How many AI pictures a music video gets (crcontent/pipeline.py PICTURE_PACES): fewer = one per ~8 s, normal ~4.5 s, more ~3 s. */
export type PicturePace = "fewer" | "normal" | "more" | "cover";
export type PictureFit = "fit" | "fill"; // a cover picture: the whole character on its colour, or filling the screen

/** One planned picture of a music video (crcontent/pipeline.py song_slots + Gemini's prompt). */
export interface SongArtSlot {
  section: string;
  lyrics: string; // what is sung while it's on screen
  start: number; // seconds into the song
  seconds: number; // on screen in all
  also: string[]; // repeated sections that show it again, e.g. "Chorus #2"
  prompt: string;
  motion: Motion;
  effects: Effect[];
  seed: number;
  frame?: "4:3" | "cover"; // a home-video section: drawn landscape; a cover character: drawn portrait, set on a flat frame
  picture: MediaInfo | null; // already drawn (free to check before the render)
  draw_aspect?: Aspect; // the shape it is drawn in (a cover character portrait unless it fills the screen)
}

/** A song's picture plan; a music video with the same look, pace and idea uses it as it is. */
export interface SongArtPlan {
  style: ArtStyle;
  pictures: PicturePace;
  idea: string;
  aspect: Aspect;
  bible: string;
  slots: SongArtSlot[];
  direction_current?: boolean; // false: the shot list changed since these pictures were planned
}

/** Everything chosen for the next music video of a song. */
export interface MusicVideoSettings {
  idea: string;
  look: Look | "";
  lyric_style: LyricStyle | null; // null = the song's last style (or Classic)
  art_style?: ArtStyle | ""; // "" = stock footage; undefined = the song's last choice
  pictures?: PicturePace; // undefined = the song's last choice
  direction?: SongDirection | null; // the shot list for the idea; undefined = the song's
  cold_open?: boolean; // the song's name in neon over the opening seconds; undefined = the song's last choice
  now_playing?: boolean; // a now-playing card: title, progress bar, spinning record; undefined = the song's last choice
  picture_fit?: PictureFit; // a cover picture: fit (whole) or fill (the whole screen); undefined = the song's last choice
}

/** The look and lyric style that fit a song, from its mood, genre and the idea (instant, no Gemini call). */
export interface StyleSuggestion {
  look: Look;
  lyric_preset: LyricPreset;
  reason: string; // "nostalgic, hazy, dreamy song"
  prompt: string; // a starter prompt for the cover picture: paste it into the picture and redraw
  video_prompt: string; // a starter prompt for a looping background video that fits the song's mood and meaning
}

export interface VideoIdeaSuggestion {
  title: string;
  idea: string;
  look: Look;
  lyric_style: LyricPreset;
}

/** One tag's numbers from a YouTube Studio import (crcontent/shorts/analytics.py summary). */
export interface AnalyticsRow {
  tag: string;
  videos: number;
  views: number;
  stayed: number | null; // Stayed to watch %, views-weighted
  viewed: number | null; // Average percentage viewed
}

export interface ChannelAnalytics {
  imported: string | null; // null = never imported
  videos?: number;
  summary?: Record<"hook_style" | "theme" | "length" | "animal", AnalyticsRow[]>;
  evidence?: string; // "" when no tag has enough videos to count
  min_videos?: number;
}

export interface Options {
  langs: Record<Lang, { name: string; voices: string[] }>;
  music: string[];
  music_use?: Record<string, MusicUse>; // each track's licence for monetized videos (missing on an older engine)
  keys: { ai: boolean; stock: "" | "pexels" | "pixabay" | "mixkit"; elevenlabs: boolean; jamendo?: boolean };
  styles?: StyleCatalog; // missing on an older engine
  captions?: { presets: Record<string, Partial<CaptionStyle> & { label: string }> };
}

export type Aspect = "16:9" | "9:16";

export interface Job {
  id: string;
  kind?: "song" | "song_video" | "lyrics_sync" | "excel" | "publish" | "campaign_prepare" | "campaign_clips" | "highlights" | "long_video" | "short" | "lyric_video" | "inspect" | "plan_footage" | "research" | "style_pack" | "voiceover" | "fact_check" | "host_preview";
  status: "queued" | "running" | "done" | "error";
  step: number;
  progress?: number | null; // how far the current step is, 0..1 (null/absent: no measure for it)
  detail?: string; // what the current step is doing right now ("Rendering the cover 1:23 / 4:26")
  log: string[];
  title: string;
  video?: string;
  source?: string; // long_video: its output folder, set as soon as the script is read (the editor can open it)
  error?: string;
  cancelled?: boolean; // stopped by the user (error says what was kept)
  summary?: string; // excel: "5 of 6 videos made; failed: Ep 3"
  videos?: string[]; // short: every pre-flight folder made (video is the first)
  platform?: Platform; // publish
  url?: string; // publish: link to the uploaded video ("" for a TikTok draft)
  publish_at?: string; // publish: YouTube goes public at this time ("" when not scheduled)
  comment?: CommentState | null; // publish (youtube): how posting the video's comment went
  thumbnail?: ThumbnailState | null; // publish (youtube): how setting the cover as its thumbnail went
  channel_name?: string; // publish (youtube): the channel it went to
  slug?: string; // lyric_video: the song folder
}

export type Platform = "youtube" | "tiktok" | "facebook" | "instagram";
export type TikTokPrivacy = "PUBLIC_TO_EVERYONE" | "MUTUAL_FOLLOW_FRIENDS" | "FOLLOWER_OF_CREATOR" | "SELF_ONLY";

/** The connected TikTok account and the visibilities TikTok lets it post with (publish.py tiktok_creator). */
export interface TikTokCreator {
  username: string;
  nickname: string;
  privacy_options: TikTokPrivacy[];
  max_seconds: number;
  // interactions the creator turned off in TikTok's own settings
  comment_disabled: boolean;
  duet_disabled: boolean;
  stitch_disabled: boolean;
}

/** What a TikTok direct post allows and discloses, chosen on the Upload card (TikTok's Direct Post guidelines). */
export interface TikTokPost {
  allow_comment: boolean;
  allow_duet: boolean;
  allow_stitch: boolean;
  brand_organic: boolean; // "Your brand": promoting yourself or your own business
  brand_content: boolean; // "Branded content": a paid partnership with a third party
}

/** A connected channel/account and its upload settings (crcontent/publish.py status()). */
export interface PublishAccount {
  configured: boolean; // the developer app keys are saved
  client_id: string; // the saved client ID (TikTok: client key); the secret never comes back
  connected: boolean;
  account: string; // channel or display name
  connecting: boolean;
  auto: boolean; // upload every new render automatically
  privacy: string; // youtube: public | unlisted | private; tiktok: TikTokPrivacy
  mode?: "direct" | "draft"; // tiktok only
  when: "now" | "slots"; // auto-upload right after a render, or at the next free time in `times`
  times: string[]; // daily posting times, "HH:MM"
  comment?: boolean; // youtube: post the video's pinned comment (fact check) after upload
  can_comment?: boolean; // youtube: the connection allows posting comments (older ones need connecting again)
  category?: string; // youtube: default category id, or "auto" (Music for music videos, People & Blogs otherwise)
  channel?: string; // youtube: the default channel's id (the one `account` names)
  channels?: YouTubeChannel[]; // youtube: every connected channel (missing on an older engine)
  page?: string; // facebook: the default Page's id
  pages?: { id: string; name: string }[]; // facebook: every Page the Meta sign-in gave
  account_id?: string; // instagram: the default account's id
  accounts?: { id: string; name: string; page: string }[]; // instagram: the accounts linked to those Pages
  share_to_feed?: boolean; // instagram: Reels also show in the profile grid
  no_linked_account?: boolean; // instagram: signed in, but no Page has an Instagram professional account linked
}

/** A connected YouTube channel. */
export interface YouTubeChannel {
  id: string;
  name: string;
  can_comment: boolean;
}

/** A video's YouTube tags (its hashtags unless changed) and whether its cover becomes the thumbnail. */
export interface YouTubeOptions {
  tags: string[];
  custom_tags: boolean;
  thumbnail: "auto" | "cover" | "youtube"; // auto: the cover for videos, YouTube's frame for Shorts
  short: boolean;
  comment?: string; // posted under the video after upload ("" = none); missing on an older engine
  custom_comment?: boolean; // you wrote it (else: the automatic fact-check notes)
}

/** The video's YouTube comment: posted, waiting for a scheduled video to go public, skipped or failed. */
/** How setting the cover as the YouTube thumbnail went (publish.py youtube.thumbnail). */
export interface ThumbnailState {
  status: "set" | "error";
  at?: string;
  error?: string;
}

export interface CommentState {
  status: "posted" | "pending" | "skipped" | "error";
  at?: string;
  error?: string;
}

export type PublishAccounts = Record<Platform, PublishAccount> & {
  redirect_uri: Record<Platform, string>;
  youtube_categories?: Record<string, string>; // id -> name (missing on an older engine)
};

export type ServiceKey = "GEMINI_API_KEY" | "PIXABAY_API_KEY" | "PEXELS_API_KEY" | "UNSPLASH_ACCESS_KEY" | "ELEVENLABS_API_KEY" | "JAMENDO_CLIENT_ID" | "YOUTUBE_API_KEY";

/** A free instrumental track on Jamendo (crcontent/music.py search()). */
export interface MusicResult {
  id: string;
  name: string;
  artist: string;
  duration: number;
  preview: string; // stream URL to listen before adding it
  image: string;
  license: string;
  commercial: boolean; // false: the licence is non-commercial only
  use?: MusicUse; // what the licence allows in a monetized video (missing on an older engine)
  tags: string[];
}
/** Whether each service key is set; `hint` shows only its last 4 characters. */
export type ServiceKeys = Record<ServiceKey, { set: boolean; hint: string }>;

/** An upload waiting in (or done from) the schedule (crcontent/schedule.py). Times are local, "2026-10-13T09:00". */
export interface ScheduledUpload {
  id: string;
  video: string;
  title: string;
  platform: Platform;
  at: string;
  privacy?: string; // tiktok: the visibility it posts with ("" = the setting at that time)
  status: "scheduled" | "uploading" | "done" | "error";
  source: "manual" | "auto";
  url: string;
  error: string;
  channel?: string; // youtube: the channel id ("" = the default channel)
  channel_name?: string; // youtube: that channel's name
}

/* ---------- Campaigns (Whop Content Rewards) ---------- */

export interface CampaignReference {
  id: string;
  title: string;
  url: string;
  file: string; // project path once downloaded or uploaded
  kind: "video" | "audio" | "image" | "document" | "link";
  status: "new" | "ready" | "manual" | "error"; // manual: download it yourself and add the file
  note: string;
  duration: number;
  transcribed: boolean;
}

export interface CampaignRequirements {
  min_seconds: number;
  max_seconds: number;
  hashtags: string[]; // without #
  mentions: string[]; // without @
  must_include: string[]; // phrases the caption must contain
  disclosure: string; // "#ad", "Paid partnership" or ""
  captions: boolean;
  rules: string[];
  avoid: string[];
}

export interface CampaignClip extends VideoSummary {
  post: string;
  duration: number;
  hook: string;
  why: string;
  reference: string;
  published: Partial<Record<Platform, Published>>;
  scheduled: ScheduledUpload[];
}

export interface Campaign {
  id: string;
  name: string;
  brand: string;
  url: string;
  kind: "clipping" | "ugc" | "other";
  platforms: string[];
  rate: string;
  budget: string;
  brief: string;
  lang: Lang;
  requirements: CampaignRequirements;
  references: CampaignReference[];
  created: string;
  updated: string;
  clips: CampaignClip[];
}

export interface CampaignSummary {
  id: string;
  name: string;
  brand: string;
  rate: string;
  platforms: string[];
  updated: string;
  references: number;
  clips: number;
  uploaded: number;
}

export interface Published {
  id: string;
  url: string;
  at: string;
  draft?: boolean;
  privacy?: string; // tiktok: the visibility it was posted with
  publish_at?: string; // youtube: scheduled to go public at this local time
  comment?: CommentState; // youtube: the video's fact-check comment
  thumbnail?: ThumbnailState; // youtube: the cover as its thumbnail
  channel?: string; // youtube: the channel it was uploaded to
  channel_name?: string;
}

export interface ExcelEpisode {
  ep: number;
  title: string;
  topic: string;
  status: string;
  scenes: number;
  posted: boolean;
}

/** Shorts Mode: one episode of an uploaded content plan. */
export interface ShortsEpisode {
  ep: number;
  title: string;
  beats: number;
  status: string;
  posted: boolean;
  loops: boolean; // the last line carries a [loops] marker
}

/** The numbers the Shorts pre-flight checks hold a Short to (shorts.json's rules and the checks' own). */
export interface ShortsRules {
  hook_max: number; // the first line ends by this (s)
  length_min: number;
  length_max: number; // the real voiceover's length (s)
  loop_tail: number; // the last seconds cut back to the opening shot
  match_pass: number; // a beat's clip scores at least this /10 against its planned shot
  generic_max: number; // the most a clip without the shot's key objects can score
  fresh_days: number; // no clip another Short used this recently
  judge_ready: number; // Gemini's hook score a ready Short needs
  bright_min: number;
  sharp_min: number; // the hook clip's brightness and sharpness floors (0..1)
}

export interface ShortsPlan {
  file: string; // uploaded copy on the engine, passed back to make the pre-flight reports
  name: string;
  episodes: ShortsEpisode[];
}

export interface ExcelPlan {
  file: string; // uploaded copy on the engine, passed back to make drafts or videos
  name: string;
  episodes: ExcelEpisode[];
}

export interface VideoSummary {
  name: string;
  title: string;
  lang: Lang;
  created: string;
  // long_video: Script to Video (16:9, from a script .md); short: Shorts Mode (9:16, from a content plan, pre-flight first)
  kind: "video" | "song" | "music_video" | "long_video" | "short";
  source: "" | "upload"; // "upload" = your own song (mp3 + lyrics)
  aspect: Aspect;
  song_folder: string; // music video: the song it was made from ("" if that song was deleted)
  video: boolean;
  captions?: boolean; // captions.srt exists (a long video's subtitles)
  audio: boolean; // song.mp3 exists
  thumb: boolean;
  thumb_v: number; // changes when the thumbnail is redrawn (cache buster)
}

export interface VideoDetail extends VideoSummary {
  script: VideoScript | null;
  song: SongScript | null;
  stems: { vocals?: string; instrumental?: string }; // files inside the output folder
  versions: VideoSummary[]; // song: the music videos made from it, newest first
  idea: string; // song: the last video idea used; music video: the idea it was made with
  look?: Look | ""; // same, for the footage colour grade
  art_style?: ArtStyle | ""; // same, for the AI scene art ("" = stock footage)
  pictures?: PicturePace; // same, for how many AI pictures
  direction?: SongDirection | null; // songs: the shot list made from the idea
  cold_open?: boolean; // same, for the neon title intro
  now_playing?: boolean; // same, for the now-playing card
  picture_fit?: PictureFit; // same, for how a cover picture sits on the frame
  lyric_style?: LyricStyle | null; // same, for the lyrics
  post: string;
  published?: Partial<Record<Platform, Published>>; // missing on an older engine
  youtube?: YouTubeOptions | null; // tags and thumbnail for YouTube uploads (null before rendering)
  duration: number; // seconds
  thumb_text: string; // headline last used for the thumbnail
  thumb_at: number; // seconds into the video of the thumbnail frame
  thumb_style: ThumbStyle;
  thumb_emphasis: string; // word(s) highlighted in the headline ("" = automatic)
  thumb_image?: string; // photo used instead of a video frame (project path), "" = a frame
  thumb_suggestions: ThumbSuggestions | null; // last "Suggest covers" result
}

/** One Smart Highlights candidate (crcontent/highlights report.json). Files are inside the source video's folder. */
export interface HighlightCandidate {
  candidate: number;
  final_rank: number; // 1 = the pick (Gemini's order when the judge ran, else the score's)
  score_rank: number;
  start: number; // seconds into the source video
  end: number;
  length: number;
  section: string; // "Final Chorus"
  kind: string; // "chorus"
  score: number;
  parts: { structure: number; lyrics: number; visual?: number; hook: number; repeat_penalty?: number };
  hook_line: string; // the lyric it opens on
  lyrics: string[];
  // title / line / question / hashtags / comment: the upload text (older reports only have the caption)
  ai: { rank: number; reason: string; hook_text: string; caption: string; title?: string; hashtags?: string[]; comment?: string } | null;
  hook_text: string;
  caption: string;
  covers: { file: string; at: number; score: number }[];
  job: string; // the rendered clip's output folder ("" = not rendered, or deleted since)
}

export interface HighlightsReport {
  title: string;
  judge: boolean; // Gemini ranked them
  chosen: number[]; // candidate numbers that were rendered
  candidates: HighlightCandidate[]; // in final order
  page: string; // report.html, inside the video's folder
}

/** One "Suggest titles" option: a ready-to-post title, description and hashtags (no # sign). */
export interface PostSuggestion {
  angle: string; // e.g. "Curiosity gap", "Emotional story"
  title: string;
  description: string;
  hashtags: string[];
  score?: number; // local 0-100 check (English only), a stand-in for vidIQ's title score
  issues?: string[]; // what lost points
}

export type ThumbStyle = "bold" | "box" | "stacked" | "poster" | "designed" | "magazine"; // designed: a full layout Gemini draws; magazine: a one-cover video's character in front of huge words

export interface ThumbSuggestion {
  text: string;
  emphasis: string;
  style: ThumbStyle;
  at: number;
  image?: string; // stock photo used instead of a frame (project path), "" = the frame at `at`
  file: string; // preview image inside the video's output folder
  design?: string; // style "designed": its layout (svg in the output folder), used when you pick it
}

export interface ThumbSuggestions {
  items: ThumbSuggestion[];
  note: string; // set when Gemini wasn't available and headlines came from the script
  idea?: string; // the cover idea they were made for
}

export interface StockResult {
  source: "pexels" | "pixabay" | "mixkit" | "unsplash";
  id: number | string;
  kind: "video" | "photo";
  thumb: string;
  duration?: number;
  author: string;
}

export interface MediaInfo {
  media: string;
  url: string;
  kind: "video" | "photo";
}

/** A two-language draft's other language: its title, post text, voice and caption look (lib/bilingual.ts). */
export interface AltDraft {
  lang: Lang;
  title: string;
  caption: string;
  hashtags: string;
  topic: string;
  voice: string;
  rate: string;
  captions: CaptionStyle;
  facts: string[];
  pinned_comment: string;
}

export interface DraftData {
  alt?: AltDraft | null;
  script: VideoScript;
  lang: Lang;
  topic: string;
  voice: string;
  rate: string;
  music: string;
}

export interface DraftSummary {
  kind: "script" | "song";
  id: string; // script: draft id; song: its output folder name
  title: string;
  lang: Lang;
  alt_lang?: Lang | ""; // a two-language draft's other language
  updated: string;
  scenes: number;
  cover: string; // first scene background (project path) or ""
  // songs only
  source?: "" | "upload";
  versions?: number; // music videos made from it
  thumb?: string; // output folder of the newest version with a thumbnail
  thumb_v?: number;
}

export interface TimedWord {
  text: string;
  start: number; // seconds into the song
  end: number;
}

export interface TimedLine {
  section: number; // index into song.sections
  text: string;
  words: TimedWord[];
  check?: boolean; // the automatic sync isn't sure about this line: worth checking by ear
}

export interface LyricsTiming {
  lines: TimedLine[] | null; // null = not timed yet
  timing: "" | "exact" | "whisper" | "even" | "edited"; // exact: from the song generator's own word timings
}

/** Google sign-in and the library synced to the cloud (crcontent/cloud.py). */
export interface Account {
  configured: boolean; // CLOUD_URL and GOOGLE_CLIENT_ID are set
  user: { email: string; name: string; picture: string } | null;
  sync: { running: boolean; last: string; error: string; summary: string; stage: "" | "checking" | "syncing" | "stopping"; done: number; total: number }; // done/total: files in this stage
}

/** A caption font the app can download (crcontent/fonts.py). */
export interface CaptionFont {
  family: string;
  installed: boolean; // in the app's fonts folder or the OS
  used_by: string[]; // "Hidden History Files headline"
  weight: string; // the cut captions use: "Medium", "ExtraBold"
}

/** Where the library lives (crcontent/locations.py). */
export interface Locations {
  data: string;
  videos: string;
  videos_default: boolean; // videos go to <data>/output
  default_data: string;
  locked: boolean; // set by CRCONTENT_DATA_DIR, not changeable from the app
}

/** Running on a Mac: the desktop app starts "at login" from the menu bar instead of "with Windows" from the tray. */
export function isMac(): boolean {
  return typeof navigator !== "undefined" && /Mac/i.test(navigator.userAgent);
}

/** What the "start in the background" option is called on this OS. */
export function autostartLabel(): string {
  return isMac() ? "Open at Login" : "Start with Windows";
}

/** Desktop app only: does it start at sign-in (in the tray / menu bar)? undefined = not in the desktop app. */
export async function getAutostart(): Promise<boolean | undefined> {
  const tauri = typeof window !== "undefined" ? window.__TAURI_INTERNALS__ : undefined;
  return tauri ? tauri.invoke<boolean>("get_autostart") : undefined;
}

/** Desktop app only: start at sign-in (in the tray / menu bar) or not; returns the new state. */
export async function setAutostart(enabled: boolean): Promise<boolean | undefined> {
  const tauri = typeof window !== "undefined" ? window.__TAURI_INTERNALS__ : undefined;
  return tauri ? tauri.invoke<boolean>("set_autostart", { enabled }) : undefined;
}

/** A newer version of the desktop app on GitHub (src-tauri check_update). */
export interface AppUpdate {
  version: string;
  current: string;
  notes: string; // the release's description (Markdown)
  date: string;
}

function desktop() {
  return typeof window !== "undefined" ? window.__TAURI_INTERNALS__ : undefined;
}

/** Desktop app only: this app's version; undefined in the browser. */
export async function appVersion(): Promise<string | undefined> {
  return desktop()?.invoke<string>("app_version");
}

/** Desktop app only: the newer version on GitHub, null when this one is the latest, undefined in the browser. */
export async function checkUpdate(): Promise<AppUpdate | null | undefined> {
  return desktop()?.invoke<AppUpdate | null>("check_update");
}

/** Desktop app only: download and install the update found by checkUpdate, then restart (progress comes as
 *  `desktop-update` window events: { downloaded, total }). */
export async function installUpdate(): Promise<void> {
  await desktop()?.invoke("install_update");
}

/** Desktop app only: a native folder picker. null = cancelled, undefined = not in the desktop app. */
export async function pickFolder(title: string, start?: string): Promise<string | null | undefined> {
  const tauri = typeof window !== "undefined" ? window.__TAURI_INTERNALS__ : undefined;
  return tauri ? tauri.invoke<string | null>("pick_folder", { title, start: start ?? null }) : undefined;
}

export class ApiError extends Error {}

// Quick calls give up after this long, so a request lost while the engine restarts can't hang the UI.
// Gemini, upload and render calls pass `timeout: 0` (no limit).
const TIMEOUT_MS = 15_000;

/** What the GPU and FFmpeg really do here (crcontent/media_engine.py): "available" means a real test passed. */
export type CapabilityState = "available" | "unavailable" | "unsupported" | "error" | "unknown";

export interface GpuStatus {
  schema_version: number;
  checked_at: string;
  gpu: { vendor: string | null; name: string | null; dedicated_memory_bytes: number | null; driver_version: string | null; state: CapabilityState; error?: string };
  ffmpeg: {
    path: string | null;
    path_kind: "bundled" | "system" | null;
    version: string | null;
    libass: CapabilityState;
    nvenc_h264: CapabilityState;
    nvenc_hevc: CapabilityState;
    nvdec: CapabilityState;
    cuda_hwaccel: CapabilityState;
    errors: Record<string, string>;
  };
  fallback: { software_decode: boolean; software_encode: boolean };
}

export interface ProxyStatus {
  state: "original" | "none" | "queued" | "generating" | "ready" | "failed";
  key?: string;
  progress?: number;
  error?: string;
  proxy?: string; // the file to preview, when ready
  width?: number;
  height?: number;
}

export interface ProxyCache {
  count: number;
  bytes: number;
  limit: number;
  busy: number;
}

export interface GpuMetrics {
  gpu_utilization: number | null;
  memory_used_bytes: number | null;
  memory_total_bytes: number | null;
  encoder_utilization: number | null;
  decoder_utilization: number | null;
}

export type FactProblem = { claim: string; verdict: string; says: string; source: string };
export type OnStatus = (text: string, progress: number | null) => void;

/** POST to an endpoint that answers {id} of a background job (web.py _background), follow it, return its result. */
async function runJob<T>(path: string, json: unknown, onStatus?: OnStatus): Promise<T> {
  const { id } = await request<{ id: string }>(path, { method: "POST", json });
  for (;;) {
    const j = await request<Job & { result?: T }>(`/api/jobs/${id}`);
    if (j.status === "done") return j.result as T;
    if (j.status === "error") throw new Error(j.error || "It failed.");
    onStatus?.(j.detail || "Working…", j.progress ?? null);
    await new Promise((r) => setTimeout(r, 700));
  }
}

async function request<T>(path: string, init: RequestInit & { json?: unknown; timeout?: number } = {}): Promise<T> {
  const { json, timeout = TIMEOUT_MS, ...rest } = init;
  let res: Response;
  try {
    res = await fetch(API_BASE + path, {
      ...rest,
      headers: json !== undefined ? { "Content-Type": "application/json", ...rest.headers } : rest.headers,
      body: json !== undefined ? JSON.stringify(json) : rest.body,
      signal: timeout ? AbortSignal.timeout(timeout) : rest.signal,
    });
  } catch (e) {
    if ((e as Error).name === "TimeoutError") throw new ApiError("The video engine didn't answer in time. Try again.");
    throw new ApiError(desktopEngine
      ? "Can't reach the video engine. Restart the app; if it keeps happening, see engine.log in %APPDATA%\\com.crcontent.shorts-studio."
      : "Can't reach the video engine. Start it with: npm run dev (in frontend/), or python app.py");
  }
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    // FastAPI validation errors (422) come as a list: name the wrong field instead of only the status
    const detail = Array.isArray(data.detail)
      ? data.detail.map((d: { loc?: unknown[]; msg?: string }) => `${(d.loc ?? []).slice(1).join(".")}: ${d.msg}`).join("; ")
      : data.detail;
    throw new ApiError(typeof detail === "string" && detail ? detail : `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

/** URL for a project-relative file (uploads/..., cache/...) or an output folder file. */
export const fileUrl = (projectPath: string) =>
  `${API_BASE}/${projectPath.split("/").map(encodeURIComponent).join("/")}`;
/** "Review packaging": Gemini's scores for the title, thumbnail and opening, and stronger versions of each. */
export interface PackagingReview {
  title: { score: number; verdict: string };
  thumbnail: { score: number; verdict: string };
  opening: { score: number; verdict: string };
  titles: string[];
  thumbnail_texts: { text: string; emphasis: string }[];
  opening_line: string;
  fixes: string[];
  fluff: string[]; // stock intros found in the opening ("welcome back", "in this video")
  current_title: string;
}

/** A YouTube video with far more views than its channel has subscribers, and Gemini's remake plan for it. */
export interface Outlier {
  id: string;
  url: string;
  title: string;
  channel: string;
  views: number;
  subs: number;
  ratio: number; // views per subscriber
  published: string;
  seconds: number;
  thumbnail: string;
  weak?: ("title" | "thumbnail" | "execution")[];
  verdict?: string;
  target?: boolean; // strong idea, under-delivered: worth remaking
  better_title?: string;
  better_thumbnail?: string;
  hook?: string;
  plan?: string;
  topic?: string;
}

export interface TopicIdea {
  format: string; // the hook style: "rank these", "myth vs fact", ...
  topic: string; // the angle, for the script writer
  hook: string; // the opening line, payoff first
}

/** Lyric video tab (songs/<slug>/, made by the neonmekong pipeline). */
export interface LyricSong {
  slug: string;
  title: string;
  analyzed: boolean;
  rendered: boolean;
}
export interface LyricSongDetail {
  slug: string;
  title: string;
  analyzed: boolean;
  song: Record<"title" | "genre" | "mood_phrase" | "scene_theme" | "subscribe_line" | "plan" | "generated_on" | "playlist" | "lyric_style" | "mood_grade" | "beat_pulse" | "pulse_parts" | "pulse_when" | "neon_intro" | "now_playing" | "presentation", string>;
  sections: { tag: string; kind: string; start: number; end: number }[]; // the sung sections, in seconds
  styles: Record<string, string>; // lyric style key -> label
  grades: Record<string, string>; // mood grade key -> label
  pulse: { levels: Record<string, string>; parts: Record<string, string>; when: Record<string, string> }; // the beat effect's choices
  suggestion: { grade: string; style: string; pulse: string; reason: string } | null; // what fits the song
  chorus: { start: number | null; end: number | null };
  bpm: number | null;
  duration: number | null;
  vocal_start: number | null;
  palette: string[];
  warnings: string[];
  lyrics: string;
  video_prompt: string; // a starter prompt for a looping background video that fits the song's mood and meaning
  audio: string; // the song's audio file in its folder, for playing the preview ("" = none)
  background: string; // the song's own background picture in its folder ("" = the drawn neon city)
  files: string[];
  upload_text: string;
  has_instrumental: boolean;
}
/** One picture of a lyric video: a sung section's picture, shown behind its lyrics. */
/** A group of files Settings > Clean up can delete (crcontent/cleanup.py). */
export interface CleanupGroup {
  id: string;
  label: string;
  hint: string;
  cost: string; // what deleting them costs
  files: number;
  bytes: number;
  examples: string[];
}

export interface LyricPicture {
  id: string;
  tag: string; // "Chorus"
  kind: string;
  start: number; // seconds into the song
  end: number;
  lyrics: string; // what is sung meanwhile
  prompt: string; // the suggested (or edited) picture prompt
  file: string; // in the song's pictures/ folder ("" = shows the cover)
  motion: string; // the camera move over it ("" = the slow drift); suggested from the section, or chosen
  motion_edited?: boolean;
}
/** The picture being drawn now: the model loading, then each step of the drawing and its detail pass. */
export interface LyricDrawStatus {
  state: "idle" | "running" | "done" | "error";
  pid: string;
  phase: "queued" | "loading" | "drawing" | "detail" | "done" | "error" | "";
  text: string;
  done: number;
  total: number;
  error: string;
}
/** Today's Gemini requests as the app counted them (Google reports no "left"); limits come from its 429 errors. */
export interface GeminiUsage {
  day: string; // the quota day (Pacific time)
  resets_in: number; // seconds until the daily counts reset
  current: string; // the model the app calls
  key_set: boolean;
  models: { model: string; requests: number; limit: number | null; blocked_for: number; message: string }[];
}

export type CoverMode = "picture" | "animated";
/** "light": moving light and particles over the still; "character": the picture itself moves (image-to-video);
 * "parallax": a slow 2.5D camera over the picture (near parts slide further). */
export type LoopMotion = "light" | "character" | "parallax" | "living";
/** A part of the cover a living loop moves: a box in 0..1 of the picture, how it moves and how much. */
export interface LivingRegion {
  kind: string; // crcontent/living.py KINDS: sway, breathe, blink, flicker, rain, leaves, steam, protect
  box: [number, number, number, number]; // x, y, width, height
  intensity: number; // 0..100
  anchor: "top" | "bottom" | "left" | "right"; // the edge that stays put (sway, breathe)
}
export interface GpuLoopJob {
  state: "idle" | "running" | "done" | "error";
  text: string;
  done: number;
  total: number;
  error: string;
}
/** A song's animated cover (crcontent/coverloop.py), the same in both editors. */
export interface CoverLoop {
  loop: string; // the clip's file in the song folder ("" = none yet)
  cover_mode: CoverMode; // which cover the video holds and the thumbnail is made from
  loop_prompt: string; // what the animated cover shows (the suggestion until you edit it)
  loop_seconds: number;
  /** The Anim Studio package the loop came from (null = made another way). */
  animation_source: { title: string; imported_at: string; video: { width: number; height: number; fps: number; loopValidated: boolean } } | null;
  loop_previous: boolean; // an import replaced a loop that can be brought back
  loop_pictures_over?: boolean; // section pictures cover an imported Anim Studio scene (songs only)
  loop_versions?: { id: string; title: string; exported_at: string | null; imported_at: string | null; editable: boolean; duration: number | null; in_use: boolean }[]; // kept Anim Studio packages, newest first
  loop_effects: string[]; // what moves in a GPU loop
  effect_choices: Record<string, string>; // effect -> its label
  loop_motion: LoopMotion; // what the last GPU loop moved
  loop_intensity: number; // parallax strength, 0..100
  loop_depth: boolean; // false = the last parallax had no depth model, so it was a flat 2D drift
  loop_seam: { jump: number; step: number; ok: boolean } | null; // how the loop joins its start (measured; null = not checked)
  loop_settings: Record<string, unknown> | null; // what made a character loop (model, seed, steps…)
  loop_changed: number | null; // the share of the picture a character loop moves (null = not a character loop)
  loop_change_max: number; // above it the video model redrew the scene instead of animating it
  loop_movement: string;
  loop_regions: LivingRegion[]; // what a living loop moves
  region_kinds: Record<string, string>; // kind -> label // what a character loop's video model is told: only how things move
  video_model_ready: boolean; // the character-motion model is downloaded (else the first run fetches ~24 GB)
  job: GpuLoopJob; // a GPU loop being made in the background
  other_loops: { slug: string; title: string }[]; // songs of either editor with one to reuse
}

export interface LyricPictures extends CoverLoop {
  slots: LyricPicture[];
  cover: string; // the song's background picture ("" = the drawn neon city)
  video_prompt: string; // a prompt for other text-to-video tools, to make your own clip
  cover_prompt: string;
  meaning: string; // what the song is about, as Gemini read it ("" = the prompts came from keywords)
  motions: Record<string, string>; // camera move key -> label
  traditions: Record<string, { label: string; hint: string }>; // art traditions for the anime look ("" = plain anime)
  tradition: string; // the one this song's pictures are drawn in ("custom" = the user's own words)
  custom_look: string;
  custom_avoid: string;
  cover_motion: string; // the camera move over the cover (the song-long background); "" = the slow drift
  tradition_suggested: string; // what suits the song's mood
}

export const songFileUrl = (slug: string, file: string, bust = "") =>
  `${API_BASE}/songs/${encodeURIComponent(slug)}/${file}${bust ? `?v=${bust}` : ""}`;

/** One frame of the lyric video at `t` seconds in this lyric style and mood grade (nothing is saved). */
export interface LyricLook { style: string; grade: string; neon: boolean; playing: boolean; pulse: string; parts: string; when: string; mode: string }
export const lyricPreviewUrl = (slug: string, t: number, o: LyricLook, bust = "") =>
  `${API_BASE}/api/lyricvideo/${encodeURIComponent(slug)}/preview?${new URLSearchParams({ t: String(t), style: o.style, grade: o.grade, neon: o.neon ? "1" : "", playing: o.playing ? "1" : "", pulse: o.pulse, parts: o.parts, when: o.when, mode: o.mode, v: bust })}`;

/** The thumbnail as the render will make it from the cover in use. */
export const lyricThumbUrl = (slug: string, bust = "") =>
  `${API_BASE}/api/lyricvideo/${encodeURIComponent(slug)}/thumbnail/preview?v=${bust}`;

/** The lyric video playing live from `t` (a motion-JPEG stream for an <img>), in this look. */
export const lyricStreamUrl = (slug: string, t: number, o: LyricLook) =>
  `${API_BASE}/api/lyricvideo/${encodeURIComponent(slug)}/preview/stream?${new URLSearchParams({ t: String(t), style: o.style, grade: o.grade, neon: o.neon ? "1" : "", playing: o.playing ? "1" : "", pulse: o.pulse, parts: o.parts, when: o.when, mode: o.mode })}`;

/** Video Quality Inspector (crcontent/quality.py): one check on the rendered file. */
export interface QualityCheck {
  id: string; // stable across re-runs: detector, plus @start for timestamped issues
  stage: "render" | "preview";
  category: "technical" | "visual" | "audio" | "captions" | "lyrics" | "storytelling" | "rights";
  severity: "critical" | "high" | "medium" | "low" | "info";
  status: "fail" | "warning" | "pass" | "not_checked";
  title: string;
  description: string;
  recommendation?: string;
  start?: number;
  end?: number;
  evidence?: string; // relative to the report's base
  detector: string;
  // preview: how it was reached (measured from the project/media, a rule of thumb, inferred from the AI Director's
  // story beats, AI-assisted, or not checked)
  method?: "measured" | "heuristic" | "inferred" | "ai" | "not_checked";
  scene?: number; // preview (Shorts): the scene to open in the editor, 0-based
  shot?: string; // planned footage findings: the Director Plan shot it's about ("shot-003-1")
  // preview (Shorts): a safe one-click change, applied as one undoable edit: caption-style fields, or fields of the
  // scene's `text`-th non-empty overlay; or `licence`: a media file to record as public domain (saved at once, no undo)
  fix?: { label: string; captions?: { y?: number; headline_y?: number }; text?: number; set?: { x?: number; y?: number; at?: number }; scene?: { media_start?: number }; licence?: string; factcheck?: boolean };
  disposition?: Disposition; // render: what you decided about it (kept across re-checks by id)
  reopened?: boolean; // marked fixed, but a later check still found it
}

export type FixSuggestion = { scene: number; field: "narration" | "on_screen_text" | "visual_query"; text: string; why: string };
export type Disposition = "unreviewed" | "reviewed" | "dismissed" | "fixed";

/** Traceability for a history video (crcontent/history/gate.py trace). */
export type HistoryTrace = {
  claims: { id: string; text: string; status: string; importance: string; scenes: number[]; sources: { title: string; url: string }[] }[];
  shots: { id: string; origin: string; subject: string; material: string; depicts: string; rights: string; source: string;
    author: string; licence: string; rights_note: string }[];
};

export interface QualityReport {
  stage: "render" | "preview";
  mode?: "quick" | "full"; // preview only
  fingerprint?: string | { sha256: string }; // preview: the project state it was made from
  profile: "short" | "lyric";
  profile_label: string;
  channel_profile?: string; // the channel profile the video was made with ("" = none)
  history?: HistoryTrace; // a Hidden History render: claims -> sources, shots -> material (H7)
  history_status?: "ready" | "review_required" | "blocked";
  file?: string;
  created: string;
  cancelled: boolean;
  sampled: string;
  verdict: "pass" | "warning" | "fail" | "incomplete";
  counts: Record<QualityCheck["status"], number>;
  media?: { duration: number; width?: number; height?: number; fps?: number };
  checks: QualityCheck[];
  outdated?: boolean; // the file / project changed since this report
  scene_changed?: boolean; // a music video: the song's Anim Studio scene changed after the render
  base?: string; // render: URL path of the video's folder (evidence frames)
  resolved?: { id: string; title: string }[]; // render: marked fixed, and a later check no longer finds them
  archived?: boolean; // an earlier report from the history (read-only)
  error?: string; // the analysis stopped part way (verdict "incomplete")
}

/** One asset in a video's rights checklist (crcontent/rights.py). `auto`: suggested by the app, not yet confirmed. */
export type Permission = "yes" | "no" | "unknown";
export interface RightsAsset {
  id: string;
  name: string;
  type: "footage" | "image" | "music" | "sound" | "voice" | "font" | "other";
  source: string;
  license: string;
  attribution_required: Permission;
  attribution_text: string;
  commercial: Permission;
  derivatives: Permission;
  restrictions: string;
  confirmed: boolean;
  notes: string;
  auto: boolean;
}
export interface RightsList {
  items: RightsAsset[];
  summary: { total: number; documented: number; blocked: string[] };
}

/** Which rendered file to inspect: a library video, or one output of a Lyric Studio song. */
export type InspectTarget = { scope: "video"; name: string } | { scope: "song"; name: string; file: string };
const inspectPath = (t: InspectTarget) =>
  `/api/inspect/${t.scope}/${encodeURIComponent(t.name)}${t.scope === "song" ? `?file=${encodeURIComponent(t.file)}` : ""}`;

export const outputUrl = (folder: string, file: string) =>
  `${API_BASE}/media/${encodeURIComponent(folder)}/${file}`;

export const api = {
  options: () => request<Options>("/api/options"),
  writeScript: (body: { topic: string; lang: Lang; scenes: number; seconds: number; style: string }) =>
    request<VideoScript>("/api/script", { method: "POST", json: body, timeout: 0 }),
  /** Ideas for the next Shorts in a mix of hook formats, none a near-repeat of the library's recent titles. */
  topicIdeas: (niche: string, lang: Lang) =>
    request<{ topics: TopicIdea[] }>("/api/topic-ideas", { method: "POST", json: { niche, lang }, timeout: 0 }),
  /** Proven ideas, weakly packaged: YouTube videos about `query` with 5x+ views per subscriber, judged by Gemini. */
  outliers: (query: string, lang: Lang, length: "short" | "long" | "any") =>
    request<{ videos: Outlier[]; found: number; note?: string }>("/api/outliers", { method: "POST", json: { query, lang, length }, timeout: 0 }),
  importScript: (text: string) =>
    request<{ script: VideoScript; lang: Lang; method: "claude" | "basic" }>("/api/import", { method: "POST", json: { text, lang: "auto" }, timeout: 0 }),
  /** Script to Video: a finished script becomes a Short draft or starts a Long Video storyboard, with its Director Plan. */
  scriptVideo: (body: {
    text: string; format: "short" | "long"; lang: Lang | "auto"; visual_style: VisualStyle;
    voice?: string; rate?: string; music?: string; target_seconds?: number; channel_profile_id?: string;
    research_brief_id?: string; // an approved topic brief the script was written from
  }) =>
    request<{
      format: "short" | "long"; id: string; title: string; scenes: number; method?: "claude" | "basic";
      planned_by?: "script" | "ai"; director_note?: string; footage_job?: string; voice_note?: string; profile_note?: string;
    }>(
      "/api/script-video", { method: "POST", json: body, timeout: 0 }),
  profiles: () => request<ChannelProfile[]>("/api/profiles"),
  // kind "long": a long video open in the editor (its plan and research live in its output folder)
  historyGate: (draftId: string, kind: PlanKind = "draft") => request<HistoryGate>(`/api/history/${kind}/${encodeURIComponent(draftId)}/gate`),
  approveGateItem: (draftId: string, key: string | string[], note: string, kind: PlanKind = "draft") =>
    request<HistoryGate>(`/api/history/${kind}/${encodeURIComponent(draftId)}/gate/approve`, {
      method: "POST", json: typeof key === "string" ? { key, note } : { keys: key, note } }),
  confirmRights: (draftId: string, shot_id: string, note: string, kind: PlanKind = "draft") =>
    request<HistoryGate>(`/api/history/${kind}/${encodeURIComponent(draftId)}/rights`, { method: "POST", json: { shot_id, note } }),
  research: (kind: ResearchKind, ref: string) =>
    request<{ brief: ResearchBrief | null; job: string | null; blockers: string[] }>(`/api/research/${kind}/${encodeURIComponent(ref)}`),
  researchTopic: (topic: string) => request<{ id: string; job: string }>("/api/research/topic", { method: "POST", json: { topic } }),
  runResearch: (kind: ResearchKind, ref: string) =>
    request<{ id: string }>(`/api/research/${kind}/${encodeURIComponent(ref)}/run`, { method: "POST" }),
  saveResearch: (kind: ResearchKind, ref: string, brief: ResearchBrief) =>
    request<ResearchBrief>(`/api/research/${kind}/${encodeURIComponent(ref)}`, { method: "PUT", json: brief }),
  addResearchSource: (kind: ResearchKind, ref: string, body: { url: string; note?: string; excerpt?: string }) =>
    request<ResearchBrief>(`/api/research/${kind}/${encodeURIComponent(ref)}/sources`, { method: "POST", json: body, timeout: 0 }),
  /** A Hidden History Files script from an approved topic brief (the creator reviews it before making the video). */
  researchScript: (ref: string, target_seconds: number) =>
    request<{ title: string; text: string; warnings: string[] }>(`/api/research/topic/${encodeURIComponent(ref)}/script`,
      { method: "POST", json: { target_seconds }, timeout: 0 }),
  approveResearch: (kind: ResearchKind, ref: string) =>
    request<ResearchBrief>(`/api/research/${kind}/${encodeURIComponent(ref)}/approve`, { method: "POST" }),
  plan: (kind: PlanKind, ref: string) => request<DirectorPlan>(`/api/plans/${kind}/${encodeURIComponent(ref)}`),
  /** Apply a channel profile to an existing project: its plan records the profile id and version. */
  planChannel: (kind: PlanKind, ref: string, profile_id: string) =>
    request<DirectorPlan>(`/api/plans/${kind}/${encodeURIComponent(ref)}/channel`, { method: "POST", json: { profile_id } }),
  savePlan: (kind: PlanKind, ref: string, plan: DirectorPlan) =>
    request<DirectorPlan>(`/api/plans/${kind}/${encodeURIComponent(ref)}`, { method: "PUT", json: plan }),
  /** Ask the AI Director again: the whole video, or only `scenes` (shots the user edited are kept). */
  directPlan: (kind: PlanKind, ref: string, body: { scenes?: string[]; note?: string }) =>
    request<DirectorPlan>(`/api/plans/${kind}/${encodeURIComponent(ref)}/direct`, { method: "POST", json: body, timeout: 0 }),
  /** Find, download and check footage for the plan's shots (all, or `shots`) in the background. */
  planFootage: (kind: PlanKind, ref: string, shots: string[] = []) =>
    request<{ id: string }>(`/api/plans/${kind}/${encodeURIComponent(ref)}/footage`, { method: "POST", json: { shots } }),
  stopPlanFootage: (kind: PlanKind, ref: string) =>
    request<{ id: string | null }>(`/api/plans/${kind}/${encodeURIComponent(ref)}/footage/cancel`, { method: "POST" }),
  /** Put the plan's footage into the video. A Short gets its scenes back (to load into the editor); a long video's
   *  storyboard is updated on the engine. */
  assemblePlan: (kind: PlanKind, ref: string, scenes: Scene[] = []) =>
    request<{ scenes?: Scene[]; mood?: string; notes: string[] }>(`/api/plans/${kind}/${encodeURIComponent(ref)}/assemble`, {
      method: "POST", json: { scenes } }),
  /** History (H6): a reconstruction shot's brief, built from the approved research. */
  reconstruction: (kind: PlanKind, ref: string, shot: string) =>
    request<{ brief: ReconstructionBrief; installed: boolean }>(`/api/history/${kind}/${encodeURIComponent(ref)}/shots/${encodeURIComponent(shot)}/reconstruction`),
  /** Draw it with the local generator, in the background (watch the job). */
  drawReconstruction: (kind: PlanKind, ref: string, shot: string, prompt: string) =>
    request<{ id: string }>(`/api/history/${kind}/${encodeURIComponent(ref)}/shots/${encodeURIComponent(shot)}/reconstruction`, {
      method: "POST", json: { prompt } }),
  rejectReconstruction: (kind: PlanKind, ref: string, shot: string) =>
    request<DirectorPlan>(`/api/history/${kind}/${encodeURIComponent(ref)}/shots/${encodeURIComponent(shot)}/reconstruction`, { method: "DELETE" }),
  /** Your own clip or photo for one shot: used now, and the shot is locked. */
  ownFootage: (kind: PlanKind, ref: string, shot: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<DirectorPlan>(`/api/plans/${kind}/${encodeURIComponent(ref)}/shots/${encodeURIComponent(shot)}/own`, {
      method: "POST", body: form, timeout: 0 });
  },
  pickFootage: (kind: PlanKind, ref: string, shot: string, index: number) =>
    request<DirectorPlan>(`/api/plans/${kind}/${encodeURIComponent(ref)}/shots/${encodeURIComponent(shot)}/pick`, {
      method: "POST", json: { index }, timeout: 0 }),
  translate: (script: VideoScript, target: Lang) =>
    request<VideoScript>("/api/translate", { method: "POST", json: { script, target }, timeout: 0 }),
  ideas: (narration: string, current: string) =>
    request<{ queries: string[] }>("/api/ideas", { method: "POST", json: { narration, current }, timeout: 0 }),
  footage: (q: string, kind: "video" | "photo") =>
    request<{ results: StockResult[] }>(`/api/footage?q=${encodeURIComponent(q)}&kind=${kind}`),
  designFootage: (prompt: string, narration: string, animate = false) =>
    request<MediaInfo>("/api/footage/design", { method: "POST", json: { prompt: prompt ?? "", narration: narration ?? "", animate: animate === true }, timeout: 0 }),
  pick: (r: StockResult) =>
    request<MediaInfo>("/api/footage/pick", { method: "POST", json: { source: r.source, kind: r.kind, id: r.id }, timeout: 0 }),
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<MediaInfo>("/api/upload", { method: "POST", body: form, timeout: 0 });
  },
  audio8Voices: () => request<{ installed: boolean; voices: Audio8Voice[] }>("/api/voices/audio8"),
  addAudio8Voice: (file: File, name: string, transcript: string, channel: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("name", name);
    form.append("transcript", transcript);
    form.append("channel", channel);
    return request<Audio8Voice>("/api/voices/audio8", { method: "POST", body: form, timeout: 0 });
  },
  deleteAudio8Voice: (id: string) => request<{ ok: boolean }>(`/api/voices/audio8/${encodeURIComponent(id)}`, { method: "DELETE" }),
  campaigns: () => request<CampaignSummary[]>("/api/campaigns"),
  campaign: (id: string) => request<Campaign>(`/api/campaigns/${id}`),
  readCampaign: (body: { text: string; url: string }) => request<Campaign>("/api/campaigns", { method: "POST", json: body, timeout: 0 }),
  editCampaign: (id: string, changes: Partial<Omit<Campaign, "id" | "clips" | "references">>) =>
    request<Campaign>(`/api/campaigns/${id}`, { method: "PUT", json: changes }),
  deleteCampaign: (id: string) => request<{ deleted: string }>(`/api/campaigns/${id}`, { method: "DELETE" }),
  addReference: (id: string, url: string, title = "") =>
    request<Campaign>(`/api/campaigns/${id}/references`, { method: "POST", json: { url, title } }),
  /** The last YouTube Studio import (what the AI Director and the hook judge are given). */
  analytics: () => request<ChannelAnalytics>("/api/analytics"),
  importAnalytics: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ChannelAnalytics>("/api/analytics", { method: "POST", body: form, timeout: 0 });
  },
  uploadReference: (id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Campaign>(`/api/campaigns/${id}/references/upload`, { method: "POST", body: form, timeout: 0 });
  },
  removeReference: (id: string, refId: string) => request<Campaign>(`/api/campaigns/${id}/references/${refId}`, { method: "DELETE" }),
  prepareCampaign: (id: string) => request<{ id: string }>(`/api/campaigns/${id}/prepare`, { method: "POST" }),
  makeClips: (id: string, body: { count: number; layout: "fill" | "crop"; idea: string }) =>
    request<{ id: string }>(`/api/campaigns/${id}/clips`, { method: "POST", json: body }),
  schedule: (video = "") => request<ScheduledUpload[]>(`/api/schedule${video ? `?video=${encodeURIComponent(video)}` : ""}`),
  /** `channel`: the YouTube channel id ("" = the default channel). */
  /** `tiktokPrivacy`: the visibility a TikTok upload posts with at that time ("" = the TikTok setting then). */
  scheduleVideo: (name: string, platforms: Platform[], at: string, channel = "", tiktokPrivacy: TikTokPrivacy | "" = "") =>
    request<ScheduledUpload[]>(`/api/videos/${encodeURIComponent(name)}/schedule`, {
      method: "POST",
      json: { platforms, at, channel, tiktok_privacy: tiktokPrivacy },
    }),
  scheduleCampaign: (id: string, platforms: Platform[]) =>
    request<{ scheduled: number; campaign: Campaign }>(`/api/campaigns/${id}/schedule`, { method: "POST", json: { platforms } }),
  cancelScheduled: (id: string) => request<{ cancelled: string }>(`/api/schedule/${id}`, { method: "DELETE" }),
  render: (body: { script: VideoScript; topic: string; lang: Lang; voice: string; rate: string; music: string; draft_id: string }) =>
    request<{ id: string }>("/api/render", { method: "POST", json: body, timeout: 0 }),
  writeSong: (body: { topic: string; lang: Lang; seconds: number; style: string; vocal: string }) =>
    request<SongScript>("/api/song/write", { method: "POST", json: body, timeout: 0 }),
  composeSong: (body: { song: SongScript; topic: string; lang: Lang; stems: boolean }) =>
    request<{ id: string }>("/api/song/compose", { method: "POST", json: body, timeout: 0 }),
  /** A long 16:9 video from a script .md: builds voiceover, timing and footage up to the storyboard to check. */
  longVideo: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ id: string; title: string; scenes: number; notes: string[] }>("/api/longform", { method: "POST", body: form, timeout: 0 });
  },
  importSong: (body: { file: File; title: string; lyrics: string; lang: Lang; aspect: Aspect }) => {
    const form = new FormData();
    form.append("file", body.file);
    form.append("title", body.title);
    form.append("lyrics", body.lyrics);
    form.append("lang", body.lang);
    form.append("aspect", body.aspect);
    return request<{ id: string }>("/api/song/import", { method: "POST", body: form, timeout: 0 });
  },
  readExcel: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ExcelPlan>("/api/excel/read", { method: "POST", body: form, timeout: 0 });
  },
  excelDrafts: (file: string, eps: number[]) =>
    request<{ drafts: { ep: number; id: string; title: string }[] }>("/api/excel/drafts", { method: "POST", json: { file, eps }, timeout: 0 }),
  shortsRules: () => request<ShortsRules>("/api/shorts/rules"),
  readShorts: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ShortsPlan>("/api/shorts/read", { method: "POST", body: form, timeout: 0 });
  },
  /** Shorts Mode: voiceover, timing, footage and the pre-flight report for each episode (renders wait for approval). */
  makeShorts: (file: string, eps: number[]) =>
    request<{ id: string }>("/api/shorts/make", { method: "POST", json: { file, eps }, timeout: 0 }),
  excelRender: (file: string, eps: number[]) =>
    request<{ id: string }>("/api/excel/render", { method: "POST", json: { file, eps }, timeout: 0 }),
  lyrics: (name: string) => request<LyricsTiming>(`/api/videos/${encodeURIComponent(name)}/lyrics`),
  saveLyrics: (name: string, lines: TimedLine[]) =>
    request<LyricsTiming>(`/api/videos/${encodeURIComponent(name)}/lyrics`, { method: "PUT", json: { lines } }),
  resyncLyrics: (name: string) =>
    request<{ id: string }>(`/api/videos/${encodeURIComponent(name)}/lyrics/sync`, { method: "POST", timeout: 0 }),
  musicVideo: (name: string, settings: MusicVideoSettings) =>
    request<{ id: string }>(`/api/videos/${encodeURIComponent(name)}/music-video`, { method: "POST", json: settings, timeout: 0 }),
  styleSuggestion: (name: string, body: { idea: string; pictures: string }) =>
    request<StyleSuggestion>(`/api/videos/${encodeURIComponent(name)}/style-suggestion`, { method: "POST", json: body }),
  videoIdeas: (name: string) =>
    request<{ ideas: VideoIdeaSuggestion[] }>(`/api/videos/${encodeURIComponent(name)}/video-ideas`, { method: "POST", timeout: 0 }),
  highlights: (name: string) =>
    request<{ report: HighlightsReport | null; job: string | null }>(`/api/videos/${encodeURIComponent(name)}/highlights`),
  findHighlights: (name: string, body: { ai_judge: boolean; artist: string }) =>
    request<{ id: string }>(`/api/videos/${encodeURIComponent(name)}/highlights`, { method: "POST", json: body }),
  drafts: () => request<DraftSummary[]>("/api/drafts"),
  draft: (id: string) => request<DraftData & { id: string }>(`/api/drafts/${encodeURIComponent(id)}`),
  createDraft: (d: DraftData) => request<{ id: string; updated: string }>("/api/drafts", { method: "POST", json: d }),
  saveDraft: (id: string, d: DraftData) =>
    request<{ id: string; updated: string }>(`/api/drafts/${encodeURIComponent(id)}`, { method: "PUT", json: d }),
  deleteDraft: (id: string) => request<unknown>(`/api/drafts/${encodeURIComponent(id)}`, { method: "DELETE" }),
  job: (id: string) => request<Job>(`/api/jobs/${id}`),
  /** Stop a render or footage job: a queued one never starts, a running one stops at its next step. */
  cancelJob: (id: string) => request<{ id: string; status: Job["status"] }>(`/api/jobs/${id}/cancel`, { method: "POST" }),
  inspection: (t: InspectTarget) => request<{ report: QualityReport | null; job: string | null }>(inspectPath(t)),
  inspect: (t: InspectTarget) => request<{ id: string }>(inspectPath(t), { method: "POST" }),
  previewShort: (body: { script: VideoScript; lang: Lang; music: string; lengths: number[]; full: boolean; draft?: string; aspect?: "9:16" | "16:9"; host_preview?: "" | "current" | "outdated" }) =>
    request<QualityReport>("/api/inspect/preview/short", { method: "POST", json: body }),
  storyReview: (body: { script: VideoScript; lang: Lang }) =>
    request<QualityReport>("/api/inspect/preview/short/story", { method: "POST", json: body, timeout: 0 }),
  /** AI-written fixes for one pre-render issue: each replaces one field of one kept scene (`scene` is 0-based). */
  suggestFix: (body: { script: VideoScript; lang: Lang; issue: QualityCheck }) =>
    request<FixSuggestion[]>("/api/inspect/preview/short/suggest", { method: "POST", json: body, timeout: 0 }),
  /** Records a library media file as public domain (its source record), so it has a licence on record. */
  markPublicDomain: (rel: string) =>
    request<{ licence: string }>("/api/inspect/preview/public-domain", { method: "POST", json: { rel } }),
  /** Optional AI check: three frames of each scene's footage against its narration (Gemini). */
  footageReview: (body: { script: VideoScript; lengths: number[] }) =>
    request<QualityReport>("/api/inspect/preview/short/footage", { method: "POST", json: body, timeout: 0 }),
  rights: (scope: "video" | "song", name: string) => request<RightsList>(`/api/rights/${scope}/${encodeURIComponent(name)}`),
  saveRights: (scope: "video" | "song", name: string, items: RightsAsset[]) =>
    request<RightsList>(`/api/rights/${scope}/${encodeURIComponent(name)}`, { method: "PUT", json: { items } }),
  previewSong: (slug: string) => request<{ report: QualityReport | null }>(`/api/inspect/preview/song/${encodeURIComponent(slug)}`),
  checkSong: (slug: string, full: boolean) =>
    request<QualityReport>(`/api/inspect/preview/song/${encodeURIComponent(slug)}?full=${full}`, { method: "POST" }),
  reviewIssue: (t: InspectTarget, issue: string, disposition: Disposition) => {
    const [base, query] = inspectPath(t).split("?");
    return request<{ report: QualityReport | null }>(`${base}/issues/${encodeURIComponent(issue)}${query ? `?${query}` : ""}`, {
      method: "PUT", json: { disposition } });
  },
  inspectionHistory: (t: InspectTarget) => {
    const [base, query] = inspectPath(t).split("?");
    return request<{ history: { id: string; created: string; verdict: QualityReport["verdict"]; counts: QualityReport["counts"] }[] }>(
      `${base}/history${query ? `?${query}` : ""}`);
  },
  inspectionHistoryEntry: (t: InspectTarget, id: string) => {
    const [base, query] = inspectPath(t).split("?");
    return request<{ report: QualityReport }>(`${base}/history/${encodeURIComponent(id)}${query ? `?${query}` : ""}`);
  },
  cancelInspection: (id: string) => request<unknown>(`/api/inspect/jobs/${id}/cancel`, { method: "POST" }),
  lyricSongs: () => request<LyricSong[]>("/api/lyricvideo"),
  lyricSong: (slug: string) => request<LyricSongDetail>(`/api/lyricvideo/${slug}`),
  createLyricSong: (audio: File, lyrics: string, title: string, style: string) => {
    const form = new FormData();
    form.append("audio", audio);
    form.append("lyrics", lyrics);
    form.append("title", title);
    form.append("style", style);
    return request<{ slug: string; job: string }>("/api/lyricvideo", { method: "POST", body: form, timeout: 0 });
  },
  editLyricSong: (slug: string, body: { song: Partial<LyricSongDetail["song"]>; chorus_start?: number; chorus_end?: number }) =>
    request<LyricSongDetail>(`/api/lyricvideo/${slug}`, { method: "PUT", json: body }),
  renderLyricSong: (slug: string, body: { draft: boolean; ai: "template" | "gemini"; no_video: boolean }) =>
    request<{ job: string }>(`/api/lyricvideo/${slug}/render`, { method: "POST", json: body }),
  setLyricBackground: (slug: string, image: File) => {
    const form = new FormData();
    form.append("image", image);
    return request<LyricSongDetail>(`/api/lyricvideo/${slug}/background`, { method: "POST", body: form, timeout: 0 });
  },
  removeLyricBackground: (slug: string) => request<LyricSongDetail>(`/api/lyricvideo/${slug}/background`, { method: "DELETE" }),
  lyricPictures: (slug: string) => request<LyricPictures>(`/api/lyricvideo/${slug}/pictures`),
  editLyricPictures: (slug: string, prompts: Record<string, string>, motions: Record<string, string> = {},
    cover: { cover_mode?: "picture" | "animated"; loop_prompt?: string; loop_movement?: string; loop_regions?: LivingRegion[]; loop_pictures_over?: boolean } = {}) =>
    request<LyricPictures>(`/api/lyricvideo/${slug}/pictures`, { method: "PUT", json: { prompts, motions, ...cover } }),
  /** A quick small preview of a living loop of the song's cover (the regions are saved too). */
  previewLyricLoop: (slug: string, regions: LivingRegion[]) =>
    request<LyricPictures & { preview: string }>(`/api/lyricvideo/${slug}/loop/preview`, { method: "POST", json: { regions }, timeout: 0 }),
  uploadLyricLoop: (slug: string, file: File) => {
    const body = new FormData();
    body.append("video", file);
    return request<LyricPictures>(`/api/lyricvideo/${slug}/loop/upload`, { method: "POST", body, timeout: 300_000 });
  },
  /** An Anim Studio "Package for CR Content" ZIP as the animated cover (checked before it replaces the loop). */
  importLyricLoop: (slug: string, file: File) => {
    const body = new FormData();
    body.append("package", file);
    return request<LyricPictures>(`/api/lyricvideo/${slug}/loop/import`, { method: "POST", body, timeout: 600_000 });
  },
  restoreLyricLoopVersion: (slug: string, id: string) => request<LyricPictures>(`/api/lyricvideo/${slug}/loop/versions/${id}`, { method: "POST", timeout: 300_000 }),
  rollbackLyricLoop: (slug: string) => request<LyricPictures>(`/api/lyricvideo/${slug}/loop/rollback`, { method: "POST" }),
  importCoverLoop: (name: string, file: File) => {
    const body = new FormData();
    body.append("package", file);
    return request<CoverLoop>(`/api/videos/${encodeURIComponent(name)}/cover-loop/import`, { method: "POST", body, timeout: 600_000 });
  },
  rollbackCoverLoop: (name: string) => request<CoverLoop>(`/api/videos/${encodeURIComponent(name)}/cover-loop/rollback`, { method: "POST" }),
  /** A short clip of a section's picture going through its camera move (`move` tries one that is not saved). */
  lyricMotionClip: (slug: string, id: string, move?: string) =>
    request<{ file: string }>(`/api/lyricvideo/${slug}/pictures/${id}/motion-clip${move !== undefined ? `?move=${encodeURIComponent(move)}` : ""}`, { method: "POST", timeout: 120_000 }),
  drawLyricLoop: (slug: string, again = false) =>
    request<LyricPictures>(`/api/lyricvideo/${slug}/loop${again ? "?again=true" : ""}`, { method: "POST", timeout: 600_000 }),
  coverLoop: (name: string) => request<CoverLoop>(`/api/videos/${encodeURIComponent(name)}/cover-loop`),
  editCoverLoop: (name: string, body: { cover_mode?: CoverMode; loop_prompt?: string; loop_movement?: string }) =>
    request<CoverLoop>(`/api/videos/${encodeURIComponent(name)}/cover-loop`, { method: "PUT", json: body }),
  drawCoverLoop: (name: string, again = false) =>
    request<CoverLoop>(`/api/videos/${encodeURIComponent(name)}/cover-loop${again ? "?again=true" : ""}`, { method: "POST", timeout: 600_000 }),
  uploadCoverLoop: (name: string, file: File) => {
    const body = new FormData();
    body.append("video", file);
    return request<CoverLoop>(`/api/videos/${encodeURIComponent(name)}/cover-loop/upload`, { method: "POST", body, timeout: 300_000 });
  },
  reuseCoverLoop: (name: string, from: string) =>
    request<CoverLoop>(`/api/videos/${encodeURIComponent(name)}/cover-loop/from/${encodeURIComponent(from)}`, { method: "POST" }),
  removeCoverLoop: (name: string) => request<CoverLoop>(`/api/videos/${encodeURIComponent(name)}/cover-loop`, { method: "DELETE" }),
  gpuLyricLoop: (slug: string, body: { effects: string[]; use_cover: boolean; again: boolean; motion: LoopMotion; intensity: number }) =>
    request<LyricPictures>(`/api/lyricvideo/${slug}/loop/gpu`, { method: "POST", json: body }),
  gpuLyricLoopStatus: (slug: string) => request<GpuLoopJob>(`/api/lyricvideo/${slug}/loop/status`),
  gpuCoverLoop: (name: string, body: { effects: string[]; again: boolean; motion: LoopMotion; intensity: number }) =>
    request<CoverLoop>(`/api/videos/${encodeURIComponent(name)}/cover-loop/gpu`, { method: "POST", json: body }),
  gpuCoverLoopStatus: (name: string) => request<GpuLoopJob>(`/api/videos/${encodeURIComponent(name)}/cover-loop/status`),
  copyLyricLoop: (slug: string, source: string) =>
    request<LyricPictures>(`/api/lyricvideo/${slug}/loop/from/${encodeURIComponent(source)}`, { method: "POST" }),
  removeLyricLoop: (slug: string) => request<LyricPictures>(`/api/lyricvideo/${slug}/loop`, { method: "DELETE" }),
  suggestLyricMotions: (slug: string) => request<LyricPictures>(`/api/lyricvideo/${slug}/pictures/motion/suggest`, { method: "POST" }),
  resetLyricPictures: (slug: string) => request<LyricPictures>(`/api/lyricvideo/${slug}/pictures/reset`, { method: "POST" }),
  uploadLyricPicture: (slug: string, id: string, file: File) => {
    const form = new FormData();
    form.append("image", file);
    return request<LyricPictures>(`/api/lyricvideo/${slug}/pictures/${id}/upload`, { method: "POST", body: form, timeout: 0 });
  },
  /** Starts drawing a picture (returns at once); follow it with lyricDrawStatus. */
  drawLyricPicture: (slug: string, id: string, body: { prompt: string; style: ArtStyle; seed?: number; tradition?: string; custom_look?: string; custom_avoid?: string }) =>
    request<{ started: string }>(`/api/lyricvideo/${slug}/pictures/${id}/draw`, { method: "POST", json: body }),
  lyricDrawStatus: (slug: string) => request<LyricDrawStatus>(`/api/lyricvideo/${slug}/pictures/draw-status`),
  rewriteLyricPrompt: (slug: string, id: string, prompt: string, instruction: string) =>
    request<{ prompt: string; by: string }>(`/api/lyricvideo/${slug}/pictures/${id}/rewrite`, { method: "POST", json: { prompt, instruction }, timeout: 120_000 }),
  removeLyricPicture: (slug: string, id: string) => request<LyricPictures>(`/api/lyricvideo/${slug}/pictures/${id}`, { method: "DELETE" }),
  deleteLyricSong: (slug: string) => request<{ deleted: string }>(`/api/lyricvideo/${slug}`, { method: "DELETE" }),
  reanalyzeLyricSong: (slug: string) => request<{ job: string }>(`/api/lyricvideo/${slug}/reanalyze`, { method: "POST" }),
  videos: () => request<VideoSummary[]>("/api/videos"),
  video: (name: string) => request<VideoDetail>(`/api/videos/${encodeURIComponent(name)}`),
  makeThumbnail: (name: string, cover: { text: string; at: number; style: ThumbStyle; emphasis: string; image: string; design?: string }) =>
    // a designed cover may ask Gemini for a new layout, which takes a minute or two
    request<VideoSummary>(`/api/videos/${encodeURIComponent(name)}/thumbnail`, { method: "POST", json: cover, timeout: cover.style === "designed" ? 0 : 60_000 }),
  suggestThumbnails: (name: string, idea = "") =>
    request<ThumbSuggestions>(`/api/videos/${encodeURIComponent(name)}/thumbnail/suggest`, { method: "POST", json: { idea }, timeout: 0 }),
  // Nano Banana 3 paints one cover picture; draw it with makeThumbnail
  aiCover: (name: string, idea = "") =>
    request<{ text: string; emphasis: string; style: ThumbStyle; at: number; image: string }>(
      `/api/videos/${encodeURIComponent(name)}/thumbnail/ai`, { method: "POST", json: { idea }, timeout: 0 }),
  suggestPosts: (name: string, idea = "") =>
    request<{ items: PostSuggestion[] }>(`/api/videos/${encodeURIComponent(name)}/post/suggest`, { method: "POST", json: { idea }, timeout: 0 }),
  savePost: (name: string, post: Omit<PostSuggestion, "angle">) =>
    request<{ post: string }>(`/api/videos/${encodeURIComponent(name)}/post`, { method: "PUT", json: post }),
  reviewPackaging: (name: string) =>
    request<PackagingReview>(`/api/videos/${encodeURIComponent(name)}/packaging`, { method: "POST", timeout: 0 }),
  setPostTitle: (name: string, title: string) =>
    request<{ post: string }>(`/api/videos/${encodeURIComponent(name)}/post/title`, { method: "PUT", json: { title } }),
  journey: () => request<{ journey: string }>("/api/settings/journey"),
  saveJourney: (journey: string) => request<{ journey: string }>("/api/settings/journey", { method: "PUT", json: { journey } }),
  serviceKeys: () => request<ServiceKeys>("/api/settings/keys"),
  locations: () => request<Locations>("/api/settings/locations"),
  /** A clip's preview proxy, queued when `mode` wants one: preview `proxy` when state is ready. */
  proxy: (path: string, mode: string, size: number, again = false) =>
    request<ProxyStatus>("/api/media/proxies", { method: "POST", json: { path, mode, size, again } }),
  deleteProxy: (path: string) => request<{ deleted: number }>(`/api/media/proxies?path=${encodeURIComponent(path)}`, { method: "DELETE" }),
  proxyCache: () => request<ProxyCache>("/api/media/cache"),
  renderEncoder: () => request<{ encoder: "auto" | "cpu" }>("/api/render/encoder"),
  saveRenderEncoder: (encoder: "auto" | "cpu") =>
    request<{ encoder: "auto" | "cpu" }>("/api/render/encoder", { method: "PUT", json: { encoder } }),
  clearProxies: () => request<ProxyCache & { deleted: number }>("/api/media/cache/cleanup", { method: "POST" }),
  gpuStatus: () => request<GpuStatus>("/api/gpu/status", { timeout: 120_000 }),
  gpuRefresh: () => request<GpuStatus>("/api/gpu/refresh", { method: "POST", timeout: 120_000 }),
  gpuMetrics: () => request<GpuMetrics>("/api/gpu/metrics"),
  mediaDiagnostics: () => request<GpuStatus & { metrics: GpuMetrics }>("/api/media/diagnostics", { timeout: 120_000 }),
  account: () => request<Account>("/api/account"),
  signInWithGoogle: () => request<{ url: string }>("/api/account/google", { method: "POST" }),
  signOut: () => request<Account>("/api/account/sign-out", { method: "POST" }),
  syncNow: () => request<Account>("/api/account/sync", { method: "POST" }),
  stopSync: () => request<Account>("/api/account/sync/stop", { method: "POST" }),
  fonts: () => request<CaptionFont[]>("/api/fonts"),
  downloadFont: (family: string) => request<{ family: string; installed: boolean }>("/api/fonts/download", { method: "POST", json: { family }, timeout: 0 }),
  fontFaces: () => request<{ family: string; url: string }[]>("/api/fonts/faces"),
  // moving a big library to another drive takes a while: no time limit
  moveLocations: (data: string, videos: string) =>
    request<Locations & { left_behind: number; restarting: boolean }>("/api/settings/locations", { method: "PUT", json: { data, videos }, timeout: 0 }),
  cleanupScan: () => request<{ groups: CleanupGroup[]; bytes: number }>("/api/settings/cleanup", { timeout: 0 }),
  cleanupRun: (groups: string[]) =>
    request<{ freed: number; files: number; failed: number }>("/api/settings/cleanup", { method: "POST", json: { groups }, timeout: 0 }),
  openLocation: (which: "data" | "videos") => request<{ opened: string }>("/api/settings/locations/open", { method: "POST", json: { which } }),
  geminiUsage: () => request<GeminiUsage>("/api/gemini/usage"),
  saveServiceKeys: (keys: Partial<Record<ServiceKey, string>>) => request<ServiceKeys>("/api/settings/keys", { method: "PUT", json: { keys } }),
  publishAccounts: () => request<PublishAccounts>("/api/publish/accounts"),
  connectPlatform: (platform: Platform) => request<{ url: string }>(`/api/publish/${platform}/connect`, { method: "POST" }),
  /** `channel`: disconnect only this YouTube channel (else every channel). */
  disconnectPlatform: (platform: Platform, channel = "") =>
    request<PublishAccounts>(`/api/publish/${platform}${channel ? `?channel=${encodeURIComponent(channel)}` : ""}`, { method: "DELETE" }),
  savePublishApp: (platform: Platform, keys: { client_id: string; client_secret: string }) =>
    request<PublishAccounts>(`/api/publish/${platform}/app`, { method: "PUT", json: keys }),
  publishSettings: (platform: Platform, settings: Partial<Pick<PublishAccount, "auto" | "privacy" | "mode" | "when" | "times" | "comment" | "category" | "channel" | "page" | "account_id" | "share_to_feed">>) =>
    request<PublishAccounts>(`/api/publish/${platform}/settings`, { method: "PUT", json: settings }),
  /** `youtube` overrides the channel's visibility for this upload; `publish_at` uploads it private and YouTube makes it public then.
   *  `facebook_publish_at`: the same for Facebook (a scheduled Reel or Page video). */
  publishVideo: (
    name: string,
    platforms: Platform[],
    options: {
      privacy?: string;
      publish_at?: string;
      category?: string;
      channel?: string;
      tiktok_privacy?: TikTokPrivacy | "DRAFT";
      tiktok_post?: TikTokPost; // direct posts only
      facebook_publish_at?: string; // uploads now; Facebook publishes it at this local time (10 min to 28 days ahead)
    } = {},
  ) =>
    request<{ jobs: Partial<Record<Platform, string>> }>(`/api/videos/${encodeURIComponent(name)}/publish`, {
      method: "POST",
      json: { platforms, ...options },
    }),
  saveYouTubeOptions: (
    name: string,
    options: { tags?: string[]; reset_tags?: boolean; thumbnail?: YouTubeOptions["thumbnail"]; comment?: string; reset_comment?: boolean },
  ) =>
    request<YouTubeOptions>(`/api/videos/${encodeURIComponent(name)}/youtube`, { method: "PUT", json: options }),
  tiktokCreator: () => request<TikTokCreator>("/api/tiktok/creator"),
  /** Post the video's comment under its YouTube upload now. */
  postYouTubeComment: (name: string) => request<CommentState>(`/api/videos/${encodeURIComponent(name)}/youtube/comment`, { method: "POST", timeout: 60_000 }),
  /** Set the cover as the thumbnail of a video already on YouTube (after verifying the channel, say). */
  setYouTubeThumbnail: (name: string) => request<ThumbnailState>(`/api/videos/${encodeURIComponent(name)}/youtube/thumbnail`, { method: "POST", timeout: 90_000 }),
  artStatus: () => request<ArtStatus>("/api/art/status"),
  artProgressUrl: `${API_BASE}/api/art/progress`, // server-sent events: the status while a model downloads
  hostRuntime: (character: Host["character"]) => request<HostRuntime>(`/api/host/runtime?character=${character}`),
  hostPreview: (body: HostPreviewRequest) => request<{ id: string }>("/api/host/preview", { method: "POST", json: body }),
  hostPreviewJob: (id: string) => request<Job & { result?: HostPreview }>(`/api/jobs/${id}`),
  installHostRuntime: (character: Host["character"]) =>
    request<HostRuntime>(`/api/host/runtime/install?character=${character}`, { method: "POST" }),
  installAddon: () => request<AddonStatus>("/api/addon/install", { method: "POST" }),
  artDownload: (style: ArtStyle) => request<{ downloading: boolean }>(`/api/art/download/${style}`, { method: "POST" }),
  /** `score`: how well the picture shows the subject (0-10; null when it wasn't checked), `problem`: what's wrong. */
  artDraw: (body: { prompt: string; style: ArtStyle; seed?: number; aspect?: Aspect } & Partial<ArtSubject>) =>
    request<{ media: string; url: string; kind: "photo"; seed: number; score: number | null; problem: string }>("/api/art/draw", {
      method: "POST",
      json: body,
      timeout: 900_000, // up to 3 takes when the subject comes out wrong
    }),
  /** How well a drawn picture shows the video's real subject (null: it isn't meant to show it). */
  artCheck: (media: string, subject: string, prompt: string) =>
    request<{ score: number | null; problem: string }>("/api/art/check", { method: "POST", json: { media, subject, prompt }, timeout: 120_000 }),
  /** Real footage or a real photo of the subject (stock, else Wikimedia Commons), checked to really show it. */
  artReal: (subject: string, exclude: string[] = []) =>
    request<{ media: string; url: string; kind: "photo" | "video"; credit: string }>("/api/art/real", {
      method: "POST",
      json: { subject, exclude },
      timeout: 300_000,
    }),
  songArtPlan: (name: string) => request<{ plan: SongArtPlan | null }>(`/api/videos/${encodeURIComponent(name)}/art-plan`),
  directIdea: (name: string, idea: string) =>
    request<SongDirection>(`/api/videos/${encodeURIComponent(name)}/direct`, { method: "POST", json: { idea }, timeout: 180_000 }),
  saveDirection: (name: string, direction: SongDirection) =>
    request<SongDirection>(`/api/videos/${encodeURIComponent(name)}/direct`, { method: "PUT", json: direction }),
  planSongArt: (name: string, body: { style: ArtStyle; pictures: PicturePace; idea: string; bible?: string; direction?: SongDirection | null }) =>
    request<{ plan: SongArtPlan }>(`/api/videos/${encodeURIComponent(name)}/art-plan`, { method: "POST", json: body, timeout: 300_000 }),
  saveSongArtPlan: (name: string, body: { bible?: string; fit?: PictureFit; slots: Pick<SongArtSlot, "prompt" | "motion" | "effects" | "seed">[] }) =>
    request<{ plan: SongArtPlan }>(`/api/videos/${encodeURIComponent(name)}/art-plan`, { method: "PUT", json: body }),
  /** Each scene's hits and re-framing cuts (seconds into it), worked out as the render does (pacing.py). */
  pacing: (scenes: { words: { text: string; start: number }[]; impacts: string[]; length: number; calm: string; still: boolean; broll: boolean }[],
    motion: string) =>
    request<{ scenes: { impacts: number[]; cuts: number[] }[] }>("/api/pacing", { method: "POST", json: { scenes, motion } }),
  /** A few seconds of a scene's photo with its camera move and effects, made by the render's own effects code. */
  previewSceneShot: (body: { media: string; motion: Motion | ""; effects: Effect[]; look?: string; adjust?: Adjust; first?: boolean; hit_style?: string }) =>
    request<MediaInfo>("/api/scene/preview-shot", { method: "POST", json: body, timeout: 300_000 }),
  /** One frame of a scene with its background replaced (the first call downloads the model). */
  sceneCutout: (body: { media: string; start: number; background: string; fill: boolean; landscape: boolean }) =>
    request<MediaInfo & { found: boolean }>("/api/scene/cutout", { method: "POST", json: body, timeout: 0 }),
  /** A few seconds of a drawn picture with its camera move and effects. */
  previewShot: (body: { media: string; style: ArtStyle; motion: Motion; effects: Effect[]; aspect: Aspect; look?: string }) =>
    request<MediaInfo>("/api/art/preview-shot", { method: "POST", json: body, timeout: 300_000 }),
  artPlan: (script: VideoScript, replace = false) => request<VideoScript>("/api/art/plan", { method: "POST", json: { script, replace }, timeout: 180_000 }),
  deleteVideo: (name: string) => request<unknown>(`/api/videos/${encodeURIComponent(name)}`, { method: "DELETE" }),
  /** Returns an mp3 blob for the voice preview. */
  /** Each scene's voiceover with word timings (null for silent scenes); `pad` = silence after each scene. */
  /** Gemini + Google Search on the claims no note backs: notes for the confirmed ones, problems for the rest. */
  factCheck: (script: VideoScript, onStatus?: OnStatus) =>
    runJob<{ notes: string[]; problems: FactProblem[] }>("/api/facts/check", { script }, onStatus),
  // an Audio8 voice takes ~1 min a scene on the GPU; onStatus counts the scenes voiced
  voiceover: (scenes: string[], voice: string, rate: string, onStatus?: OnStatus, fresh = false) =>
    runJob<{ pad: number; scenes: (SceneVoice | null)[] }>("/api/voiceover", { scenes, voice, rate, fresh }, onStatus),
  /** A long (16:9) video job as a draft for the editor, with each scene's ready-made voiceover (null = silent). */
  longDraft: (name: string) =>
    request<{
      script: VideoScript; lang: Lang; title: string; voices: (SceneVoice | null)[]; pad: number; aspect: "16:9"; package: LongPackage | null;
      voice: string; rate: string; music: string; // what it's made with: Create Video's choice over Settings
      building: boolean; // Create Video is still making it: the scenes waiting for a voiceover / footage
      waiting: { voice: number[]; footage: number[] } | null;
      pair?: { name: string; lang: Lang } | null; // the same video in its other language
      stopped?: string; // making it stopped part way (the engine closed) and it couldn't be finished: finishLong carries on
    }>(
      `/api/longform/${encodeURIComponent(name)}/draft`,
      { timeout: 120_000 },
    ),
  /** The editor's scenes written back into the long video job; notes = edits it couldn't use (new narration...). */
  saveLongDraft: (name: string, scenes: Scene[], clips: Clip[], tracks: Partial<Record<TrackName, TrackState>>,
    choice: { voice: string; rate: string; music: string }, // the Audio tab's narrator, speed and music
    captions?: Partial<CaptionStyle>, // kept for the editor (the long render draws its package's text)
    facts?: string[], // the Post tab's Fact check notes
    post?: { caption: string; hashtags: string[]; sources: string; pinned_comment: string }) => // the rest of the Post tab
    // split: scenes split in the editor, by their old number: the new numbers of their later pieces, in order
    request<{ notes: string[]; split?: Record<string, number[]> }>(`/api/longform/${encodeURIComponent(name)}/draft`, { method: "PUT", json: { scenes, clips, tracks, choice, captions, facts, post } }),
  /** One scene of a long video voiced again; `narration` must be what's saved. The same answer as voiceover(). */
  revoiceLong: (name: string, n: number, narration: string) =>
    runJob<{ pad: number; scenes: (SceneVoice | null)[] }>(`/api/longform/${encodeURIComponent(name)}/scenes/${n}/revoice`, { narration }),
  /** Carry on making a long video that stopped part way (the job's id). */
  finishLong: (name: string) => request<{ id: string }>(`/api/longform/${encodeURIComponent(name)}/finish`, { method: "POST" }),
  /** Make the long video in a second language too, linked to it (the job's id): from that language's script, or translated. */
  addLongLanguage: (name: string, lang: Lang, text: string, voice: string) =>
    request<{ id: string }>(`/api/longform/${encodeURIComponent(name)}/language`, { method: "POST", json: { lang, text, voice } }),
  linkLong: (name: string, other: string) =>
    request<{ name: string; lang: Lang }>(`/api/longform/${encodeURIComponent(name)}/pair`, { method: "PUT", json: { other } }),
  unlinkLong: (name: string) => request<{ unlinked: string }>(`/api/longform/${encodeURIComponent(name)}/pair`, { method: "DELETE" }),
  /** Approve the long video as it is and render it (the job's id). */
  renderLong: (name: string) => request<{ id: string }>(`/api/longform/${encodeURIComponent(name)}/approve`, { method: "POST" }),
  /** Each channel with a long-video package and its end card layout. */
  endCards: () => request<{ id: string; name: string; layout: EndCardLayout }[]>("/api/longform-end-cards"),
  saveEndCard: (channel: string, layout: EndCardLayout) =>
    request<{ id: string; name: string; layout: EndCardLayout }[]>("/api/longform-end-cards", { method: "PUT", json: { channel, layout } }),
  voiceoverUrl: (take: string) => `${API_BASE}/api/voiceover/${take.replace(/(?=\?)|$/, ".mp3")}`,
  timelineCatalog: () => request<TimelineCatalog>("/api/timeline/catalog"),
  /** Preview frames of graphics (Remotion stills, cached by the engine); one answer per item, in order. */
  /** captions: the project's caption style (its fonts and channel look, which the graphics draw with). */
  graphicStills: (items: { template: string; props: Record<string, string | number>; seconds: number; version?: number }[], lang: Lang,
    captions: Partial<CaptionStyle> = {}) =>
    request<{ items: GraphicStill[] }>("/api/graphics/stills", { method: "POST", json: { items, lang, captions }, timeout: 0 }),
  /** What the preview plays graphics live with: each one's checked props, and the project's look (fonts, channel style). */
  graphicLive: (items: { template: string; props: Record<string, string | number>; version?: number }[], lang: Lang,
    captions: Partial<CaptionStyle> = {}, pkg = "") => // pkg: a long video's channel package id, its look instead
    request<{ house: Record<string, string>; items: ({ props: Record<string, unknown> } | { errors: string[] })[] }>(
      "/api/graphics/live", { method: "POST", json: { items, lang, captions, package: pkg } }),
  /** Caption keywords picked from each scene's narration (crcontent/pacing.py auto_keywords), in keyword() form. */
  autoKeywords: (scenes: { narration: string; visual_query: string; impacts?: string[] }[]) =>
    request<{ keywords: string[][] }>("/api/keywords/auto", { method: "POST", json: { scenes } }),
  sfxUrl: (name: string) => `${API_BASE}/api/sfx/${encodeURIComponent(name)}.wav`,
  /** Add a sound to the library with the licence it comes under (and the credit it asks for). */
  importSound: (file: File, info: { label: string; category: string; licence: string; credit: string; source: string }) => {
    const form = new FormData();
    form.append("file", file);
    for (const [k, v] of Object.entries(info)) form.append(k, v);
    return request<SoundInfo & { name: string }>("/api/sfx/import", { method: "POST", body: form, timeout: 0 });
  },
  editDirect: (body: { script: VideoScript; lengths: number[]; draft: string; ai: boolean }) =>
    request<EditPlan>("/api/edit/direct", { method: "POST", json: body, timeout: 0 }),
  /** Runs in the background; onStatus gets each step ("Picking scene 2 of 6's graphic", 0..1 or null). */
  stylePack: (body: { script: VideoScript; lengths: number[]; draft: string; pack: string; end_card: boolean },
    onStatus?: OnStatus) => runJob<PackPlan>("/api/style/pack", { ...body, ai: false }, onStatus),
  suggestSounds: (body: { script: VideoScript; lengths: number[]; draft: string; ai: boolean }) =>
    request<{ source: "ai" | "rules"; note: string; events: SoundSuggestion[] }>("/api/sounds/suggest", { method: "POST", json: body, timeout: 0 }),
  sfxPeaks: (name: string) => request<{ rate: number; peaks: number[] }>(`/api/sfx/${encodeURIComponent(name)}/peaks`),
  /** The voiceover's loudness: `rate` values per second, 0-1. */
  voiceoverPeaks: (take: string) => request<{ rate: number; peaks: number[] }>(`/api/voiceover/${take.replace(/(?=\?)|$/, "/peaks")}`),
  /** A strip of `frames` frames across a clip (project path of one image) and the clip's length (0 for a photo). */
  /** Where eye track follows the subject in a clip: [t, crop x %, crop y %, subject x, subject y on screen (0-1)]. */
  eyeTrack: (path: string, start: number, length: number, speed: number, w: number, h: number) =>
    request<{ points: [number, number, number, number, number][] }>(
      `/api/eye-track?path=${encodeURIComponent(path)}&start=${start}&length=${length}&speed=${speed}&w=${w}&h=${h}`, { timeout: 120_000 }),
  filmstrip: (path: string) => request<{ duration: number; frames: number; sprite: string }>(`/api/filmstrip?path=${encodeURIComponent(path)}`, { timeout: 60_000 }),
  /** The clips the render will pick for scenes with automatic footage (project paths; null = none found). */
  /** `hook`: the first query is the video's opening scene (the engine picks the brightest, liveliest clip for it). */
  autoFootage: (queries: string[], hook = false) =>
    request<{ media: (string | null)[] }>("/api/footage/auto", { method: "POST", json: { queries, hook }, timeout: 180_000 }),
  musicSearch: (q: string) => request<{ results: MusicResult[] }>(`/api/music/search?q=${encodeURIComponent(q)}`),
  /** Download a Jamendo track into the music library; returns its file name (as listed in options.music). */
  /** Add your own music file (e.g. from YouTube's Audio Library) with its licence; returns its library file name. */
  importMusic: (file: File, info: { title: string; moods: string; licence: string; artist: string; credit: string; source: string }) => {
    const form = new FormData();
    form.append("file", file);
    for (const [k, v] of Object.entries(info)) form.append(k, v);
    return request<{ file: string; credit: string }>("/api/music/import", { method: "POST", body: form, timeout: 0 });
  },
  musicPick: (id: string) => request<{ file: string; credit: string }>("/api/music/pick", { method: "POST", json: { id }, timeout: 120_000 }),
  speak: async (text: string, voice: string, rate: string): Promise<Blob> => {
    let res: Response;
    try {
      res = await fetch(`${API_BASE}/api/speak`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, voice, rate }),
      });
    } catch {
      throw new ApiError("Can't reach the video engine.");
    }
    if (!res.ok) throw new ApiError((await res.json().catch(() => ({}))).detail ?? `Preview failed (${res.status})`);
    return res.blob();
  },
};
