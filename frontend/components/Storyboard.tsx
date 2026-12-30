"use client";

import {
  ArrowDown,
  ClipboardCheck,
  ArrowUp,
  AudioLines,
  Captions,
  Check,
  ChevronLeft,
  CircleAlert,
  Clapperboard,
  Contrast,
  Copy,
  Dices,
  Ellipsis,
  GalleryHorizontal,
  ImageIcon,
  Languages,
  Film,
  ListVideo,
  Music2,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightClose,
  PanelRightOpen,
  Paintbrush,
  Palette,
  Pause,
  Play,
  Plus,
  Redo2,
  ScrollText,
  Send,
  SlidersHorizontal,
  Sparkles,
  Blend,
  Bird,
  Trash2,
  Undo2,
  Wand2,
  BookOpenCheck,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import { oneLanguage, pairDecisions, roomOf, separateWords, sharedWords, textKeysOf } from "@/lib/bilingual";
import { api, DEFAULT_CAPTIONS, fileUrl, pinnedComment, type AltDraft, type ArtStyle, type CaptionStyle, type ChannelProfile, type Clip, type DraftData, type DraftSummary, type Host, type Lang, type Look, type MotionStyle, type Options, type PackPlan, type TrackName, type TrackState, type VideoScript, type VideoSummary } from "@/lib/api";
import { usePaneWidth } from "@/lib/appearance";
import { isImagePath, langCode } from "@/lib/format";
import type { DraftTimeline, Segment } from "@/lib/useDraftTimeline";
import { useVoicePreview } from "@/lib/useVoicePreview";
import { USE_HINT, USE_LABEL, useMonetizableOnly, type MusicUse } from "@/lib/musicLicence";
import { AddLanguage } from "./AddLanguage";
import { AddLongLanguage } from "./AddLongLanguage";
import { ArtStylePicker, artBlocker, useArtStatus } from "./ArtControls";
import { PictureReview } from "./PictureReview";
import { ShortsPreviewCheck } from "./PreviewInspector";
import { applyFix } from "@/lib/qualityFix";
import { MusicFinder } from "./MusicFinder";
import { CaptionPanel, type FrameEdits, type ItemRef } from "./LivePreview";
import { AdjustPanel } from "./AdjustPanel";
import { EffectsPanel, TransitionsPanel } from "./EffectPicker";
import { HostPanel } from "./HostPanel";
import { useHostPreview } from "@/lib/useHostPreview";
import { SceneCard, type DraftScene } from "./SceneCard";
import { Timeline } from "./Timeline";
import { DirectorPlanPanel, goToShot } from "./DirectorPlanPanel";
import { ResearchPanel } from "./ResearchPanel";
import { HistoryGatePanel } from "./HistoryGatePanel";
import { ClipInspector, GraphicsBin, useCatalog } from "./ClipInspector";
import { SoundPanel } from "./SoundPanel";
import { EditDirectorPanel } from "./EditDirectorPanel";
import { StylePackPanel } from "./StylePackPanel";
import { applyEdits } from "@/lib/editDirector";
import { duplicateIn, isDirectors, makeClip, splitAt, touched, trackOf } from "@/lib/clips";
import { houseProps, templateDefaults } from "@/lib/templates";
import { useVideoStill } from "@/lib/videoStill";
import { Transcript, clock } from "./Transcript";
import { Button, Chip, Field, IconButton, ResizeHandle, Segmented, Spinner, useToast } from "./ui";

export interface Draft {
  id: string | null; // folder name in drafts/, null until first saved
  title: string;
  scenes: DraftScene[];
  caption: string;
  hashtags: string; // edited as free text, split on render
  lang: Lang;
  topic: string;
  voice: string; // "" = language default
  rate: string;
  music: string;
  mood: string; // content plan's Music / Mood: picks the background track
  key_visual: string; // content plan's Key Visual: the cover is taken from the scene keyUid
  keyUid: string | null;
  captions: CaptionStyle;
  look: Look | ""; // footage colour grade; "" = the clean grade
  channel: string; // the channel profile whose style was applied; "" = General
  style_pack: string; // a pasted script's "Style:" pack, applied once the voiceover is ready, then ""
  motion: MotionStyle; // the channel's motion style; "" = the punchy edit
  cut_pauses: boolean; // the voiceover's long pauses are cut (new Shorts); "Restore pauses" turns it off
  facts: string[];
  sources: string;
  pinned_comment: string;
  art_style: ArtStyle | ""; // "" = stock footage; else scenes without chosen media are drawn in this look
  art_bible: string; // the director's notes that keep every picture in one style
  art_subject: string; // the real subject the pictures must get right (checked in each)
  art_avoid: string; // what the image model must not draw instead
  clips: Clip[]; // the timeline's graphics and sound effects (seconds from the video's start)
  tracks: Partial<Record<TrackName, TrackState>>; // the timeline lanes' mute / solo / volume / lock / hide
  host: Host | null; // the talking character over the video; null = none
  alt: AltDraft | null; // the other language of a two-language draft (lib/bilingual.ts); null = one language
}

/** A two-language draft with its other language in front, and that language's scenes on its own timeline. */
export interface OtherLanguage {
  draft: Draft;
  segments: Segment[];
  ready: boolean; // both languages are voiced
  status: string; // how far its voiceover is
  error: string | null;
}

/** One video to render: a script in its language and voice. */
export interface RenderVideo {
  script: VideoScript;
  topic: string;
  lang: Lang;
  voice: string;
  rate: string;
  music: string;
}

export type SaveState = "idle" | "saving" | "saved" | "error";

let uidCounter = 0;
const uid = () => `s${++uidCounter}`;
const emptyScene = () => ({ narration: "", visual_query: "", on_screen_text: "", media: "", uid: uid() });

export function toDraft(
  script: VideoScript,
  lang: Lang,
  topic: string,
  extra: Partial<Pick<DraftData, "voice" | "rate" | "music" | "alt">> & { id?: string | null } = {},
): Draft {
  const scenes = (script.scenes.length ? script.scenes : [{ narration: "", visual_query: "", on_screen_text: "", media: "" }]).map(
    (s) => ({ ...s, media: s.media ?? "", uid: uid() }),
  );
  return {
    id: extra.id ?? null,
    voice: extra.voice ?? "",
    rate: extra.rate ?? "+5%",
    music: extra.music ?? "",
    title: script.title,
    scenes,
    caption: script.caption,
    hashtags: script.hashtags.map((h) => `#${h}`).join(" "),
    lang,
    topic,
    mood: script.mood ?? "",
    key_visual: script.key_visual ?? "",
    keyUid: scenes[(script.key_scene ?? 0) - 1]?.uid ?? null,
    captions: { ...DEFAULT_CAPTIONS, ...script.captions },
    look: script.look ?? "",
    channel: script.channel ?? "",
    style_pack: script.style_pack ?? "",
    motion: script.motion ?? "",
    cut_pauses: script.cut_pauses ?? false,
    facts: script.facts ?? [],
    sources: script.sources ?? "",
    pinned_comment: script.pinned_comment ?? "",
    art_style: script.art_style ?? "",
    art_bible: script.art_bible ?? "",
    art_subject: script.art_subject ?? "",
    art_avoid: script.art_avoid ?? "",
    clips: script.clips ?? [],
    tracks: script.tracks ?? {},
    host: script.host ?? null,
    alt: extra.alt ?? null,
  };
}

/** The content plan's mood and key visual, with the key scene's 1-based position among `scenes` (0 when it's gone). */
function planFields(
  d: Draft,
  scenes: DraftScene[],
): Pick<
  VideoScript,
  | "mood" | "key_visual" | "key_scene" | "captions" | "look" | "channel" | "style_pack" | "motion" | "cut_pauses" | "facts" | "sources" | "pinned_comment" | "art_style" | "art_bible" | "art_subject" | "art_avoid"
  | "clips" | "tracks" | "host"
> {
  return {
    mood: d.mood,
    key_visual: d.key_visual,
    key_scene: scenes.findIndex((s) => s.uid === d.keyUid) + 1,
    captions: d.captions,
    look: d.look,
    channel: d.channel,
    style_pack: d.style_pack,
    motion: d.motion,
    cut_pauses: d.cut_pauses,
    facts: d.facts.map((f) => f.trim()).filter(Boolean),
    sources: d.sources.trim(),
    pinned_comment: d.pinned_comment.trim(),
    art_style: d.art_style,
    art_bible: d.art_bible,
    art_subject: d.art_subject,
    art_avoid: d.art_avoid,
    clips: d.clips,
    tracks: d.tracks,
    host: d.host,
  };
}

/** What gets written to drafts/<id>/draft.json: everything, including unfinished scenes. */
export function toDraftData(d: Draft): DraftData {
  return {
    script: {
      title: d.title,
      scenes: d.scenes.map(({ uid: _, ...scene }) => scene), // eslint-disable-line @typescript-eslint/no-unused-vars
      caption: d.caption,
      hashtags: d.hashtags.split(/[\s,]+/).map((h) => h.replace(/^#/, "")).filter(Boolean),
      ...planFields(d, d.scenes),
    },
    lang: d.lang,
    topic: d.topic,
    voice: d.voice,
    rate: d.rate,
    music: d.music,
    alt: d.alt,
  };
}

/** What gets rendered: scenes with narration (or a silent beat's length), trimmed. */
function toScript(both: Draft): VideoScript {
  const d = oneLanguage(both);
  const kept = d.scenes.filter((s) => s.narration.trim() || s.seconds);
  return {
    title: d.title.trim() || "Untitled video",
    ...planFields(d, kept),
    scenes: kept.map((s) => ({
      narration: s.narration.trim(),
      visual_query: s.visual_query.trim() || "abstract background",
      on_screen_text: s.on_screen_text.trim(),
      media: s.media,
      seconds: s.seconds,
      keywords: s.keywords,
      cuts: s.cuts,
      cuts_key: s.cuts_key,
      media_start: s.media_start,
      layout: s.layout,
      media2: s.media2,
      broll: s.broll,
      texts: s.texts?.filter((t) => t.text.trim()),
      art_prompt: s.art_prompt?.trim(),
      art_seed: s.art_seed,
      motion: s.motion,
      effects: s.effects,
      calm: s.calm, // the render paces calm scenes; the Edit Director leaves "on"/"off" alone
      calm_note: s.calm_note,
      hit_style: s.hit_style, // the effect picker's choices
      impacts: s.impacts, // the preview already hits on these words; the render must too
      sound: s.sound, // the Director Plan's sound on the cut into the scene
      speed: s.speed,
      look: s.look,
      adjust: s.adjust,
      background: s.background,
      stabilize: s.stabilize,
      smooth: s.smooth,
      transition: s.transition,
    })),
    caption: d.caption.trim(),
    hashtags: d.hashtags.split(/[\s,]+/).map((h) => h.replace(/^#/, "")).filter(Boolean),
  };
}

/** The voice and speed a draft renders with (its own, or the language's default voice). */
export function draftVoice(draft: Pick<Draft, "lang" | "voice" | "rate">, options: Options) {
  const voices = options.langs[draft.lang].voices;
  return { voice: voices.includes(draft.voice) ? draft.voice : (voices[0] ?? ""), rate: draft.rate || "+5%" };
}

const SAMPLE: Record<Lang, string> = {
  en: "Did you know octopuses have three hearts? Follow for more.",
  km: "តើអ្នកដឹងទេ ថាមឹកដៃប្រាំបី មានបេះដូងបី? តាមដានយើង ដើម្បីដឹងបន្ថែម។",
};
export const RATES = [
  { value: "-10%", label: "Slower" },
  { value: "+0%", label: "Normal" },
  { value: "+5%", label: "Slightly fast" },
  { value: "+15%", label: "Fast" },
];

export const REGION: Record<string, string> = { "en-US": "English (US)", "en-GB": "English (UK)", "en-AU": "English (Australia)", "km-KH": "Khmer" };

/** "playful-sneaky-pizzicato_Sneaky-Snitch.mp3" -> "playful sneaky pizzicato · Sneaky Snitch" */
export const trackName = (file: string) => file.replace(/\.mp3$/i, "").replace("_", " · ").replace(/-/g, " ");

/** "en-US-AndrewMultilingualNeural" -> "Andrew Multilingual" */
export function voiceName(v: string) {
  return v.split("-").slice(2).join(" ").replace(/Neural$/, "").replace(/([a-z])([A-Z])/g, "$1 $2");
}

/** Voices grouped by region, keeping the engine's order (recommended voices first). */
/** A voice's name in a picker, marked ★ with the channels whose profile recommends it (profiles.ChannelProfile.voice). */
export function voiceLabel(v: string, profiles: { voice?: string; display_name: string }[]) {
  const channels = profiles.filter((p) => p.voice === v).map((p) => p.display_name);
  return channels.length ? `${voiceName(v)}  ★ Recommended for ${channels.join(", ")}` : voiceName(v);
}

export function groupVoices(voices: string[]) {
  const groups = new Map<string, string[]>();
  for (const v of voices) {
    const region = v.split("-").slice(0, 2).join("-");
    groups.set(region, [...(groups.get(region) ?? []), v]);
  }
  return [...groups.entries()];
}

/** The content plan's fact-check notes and the comment to pin under the video, made from them. */
function FactCheck({ draft, setDraft }: { draft: Draft; setDraft: (update: (d: Draft) => Draft) => void }) {
  const toast = useToast();
  const notes = draft.facts.join("\n");
  return (
    <section aria-labelledby="fact-check" className="grid gap-4 card p-4 sm:p-5">
      <div className="grid gap-0.5">
        <h2 id="fact-check" className="card-title m-0">
          Fact check
        </h2>
        <p className="m-0 text-base text-ink-soft">Notes to keep the voiceover accurate. They aren&apos;t in the video; share them in a pinned comment.</p>
      </div>
      <Field label="Notes" hint="one per line" htmlFor="facts">
        <textarea
          id="facts"
          rows={Math.min(Math.max(draft.facts.length, 2), 8)}
          className="field-input resize-y text-base leading-relaxed"
          value={notes}
          placeholder="e.g. Based on Humphrey et al. (2020), Scientific Reports."
          onChange={(e) => setDraft((d) => ({ ...d, facts: e.target.value.split("\n") }))}
        />
      </Field>
      <Field label="Pinned comment" hint="paste it under the video and pin it" htmlFor="pinned">
        <textarea
          id="pinned"
          rows={4}
          className="field-input resize-y text-base leading-relaxed"
          value={draft.pinned_comment}
          onChange={(e) => setDraft((d) => ({ ...d, pinned_comment: e.target.value }))}
        />
      </Field>
      <div className="-mt-2 flex flex-wrap gap-1.5">
        <Button size="sm" variant="ghost" disabled={!draft.facts.some((f) => f.trim())} onClick={() => setDraft((d) => ({ ...d, pinned_comment: pinnedComment(d.facts) }))}>
          Make from notes
        </Button>
        <Button
          size="sm"
          variant="ghost"
          icon={<Copy className="size-3.5" />}
          disabled={!draft.pinned_comment.trim()}
          onClick={() =>
            navigator.clipboard.writeText(draft.pinned_comment).then(
              () => toast("Comment copied", "success"),
              () => toast("Couldn't copy. Select the text and copy it.", "error"),
            )
          }
        >
          Copy
        </Button>
      </div>
    </section>
  );
}

function SaveStatus({ state, saved }: { state: SaveState; saved: boolean }) {
  if (state === "saving")
    return (
      <span role="status" className="flex shrink-0 items-center gap-1.5 text-sm text-ink-soft">
        <Spinner className="size-3.5" /> Saving
      </span>
    );
  if (state === "error")
    return (
      <span role="alert" className="flex shrink-0 items-center gap-1.5 text-sm font-semibold text-danger">
        <CircleAlert className="size-3.5" /> Not saved. Is the engine running?
      </span>
    );
  if (!saved)
    return <span className="hidden shrink-0 text-sm text-ink-soft md:inline">Your edits will be saved as a new draft</span>;
  return (
    <span role="status" className="flex shrink-0 items-center gap-1 text-sm text-ink-soft">
      <Check className="size-3.5 text-ok" /> Saved
    </span>
  );
}

export function Storyboard({
  draft,
  setDraft,
  options,
  rendering,
  saveState,
  activeUid,
  activeItem = null,
  onActive,
  onSelectItem,
  activeClip = null,
  onSelectClip,
  onBack,
  onDeleteDraft,
  onRender,
  revoiceLong,
  longPair = null,
  longVideos = [],
  onOpenPair,
  onLongLanguage,
  timeline,
  other: second,
  drafts,
  history,
  onMusicAdded,
  stage,
  exportPanel,
  exportKey,
}: {
  draft: Draft;
  setDraft: (update: (d: Draft) => Draft) => void;
  options: Options;
  rendering: boolean;
  saveState: SaveState;
  activeUid: string | null;
  activeItem?: ItemRef | null; // a B-roll / text clip of a scene, selected in the timeline or the preview
  onActive: (uid: string, seek?: boolean) => void; // seek: also move the preview's playhead to the scene
  onSelectItem?: (item: ItemRef) => void; // select a clip (the playhead moves to it)
  activeClip?: string | null; // a graphic / sound clip on the timeline
  onSelectClip?: (id: string, seek: boolean) => void;
  onBack: () => void;
  onDeleteDraft: () => void;
  onRender: (videos: RenderVideo[], both: boolean) => Promise<string | null>; // rendered one after another; both: a long video's other language too
  longPair?: { name: string; lang: Lang } | null; // a long video's other language: a linked video of its own
  longVideos?: VideoSummary[];
  onOpenPair?: () => Promise<void>;
  onLongLanguage?: (make: (name: string) => Promise<string | null>) => Promise<void>; // make: its job's id, or null when done at once
  revoiceLong?: (sourceN: number, narration: string) => ReturnType<typeof api.voiceover>; // a long video's scene voiced again in its job (none while it's still being made)
  timeline: DraftTimeline;
  other: OtherLanguage | null; // a two-language draft's other language
  drafts: DraftSummary[]; // to take a second language from
  history: { canUndo: boolean; canRedo: boolean; undo: () => void; redo: () => void };
  onMusicAdded: () => void; // a track was added to the music library: reload the list
  stage: ReactNode; // the player in the middle of the editor
  exportPanel: ((postFields: ReactNode) => ReactNode) | null; // the rendered video's cover, post text and publishing, with the draft's post fields placed among them (null until there is one)
  exportKey: string | null; // which rendered video exportPanel is about: a new one opens the Export tab
}) {
  const toast = useToast();
  const long = draft.scenes.some((s) => s.source_n !== undefined); // a long video open in the editor
  const voices = options.langs[draft.lang].voices;
  const { voice, rate } = draftVoice(draft, options);
  const music = draft.music || (options.music.length ? "" : "none");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [addingLang, setAddingLang] = useState(false);
  const [renderLang, setRenderLang] = useState<Lang | "both" | "">(""); // "" = the language being edited
  const [leftTab, setLeftTab] = useState<LeftTab>("scenes");
  const [planStamp, setPlanStamp] = useState(""); // the Director Plan's story, so the pre-render check follows it
  const [channel, setChannel] = useState(""); // the project's channel profile ("" = General or no plan)
  const [profiles, setProfiles] = useState<ChannelProfile[]>([]); // for the voice picker's ★ recommended marks
  useEffect(() => {
    api.profiles().then(setProfiles, () => setProfiles([]));
  }, []);
  useEffect(() => {
    if (!draft.id) return;
    api.plan(long ? "long" : "draft", draft.id).then((p) => setChannel(p.project.channel_profile_id ?? ""), () => setChannel(""));
  }, [draft.id, long]);
  const [narrowTab, setNarrowTab] = useState<LeftTab | "scene">("scene");
  const wide = useMinWidth(1024);
  // a draft whose scenes have no footage yet: once its plan's footage search is done, put the footage in the video by
  // itself (the Director panel does this too, but only while its tab is open). An ordinary edit: it can be undone.
  const scenesRef = useRef(draft.scenes);
  useEffect(() => {
    scenesRef.current = draft.scenes; // the latest scenes, read once the search is done
  });
  useEffect(() => {
    const id = draft.id;
    if (!id) return;
    let live = true;
    (async () => {
      try {
        let plan = await api.plan("draft", id);
        for (let job = plan.footage_job; job && live; job = plan.footage_job) {
          await new Promise((r) => setTimeout(r, 3000));
          const j = await api.job(job);
          if (j.status !== "done" && j.status !== "error") continue;
          plan = await api.plan("draft", id);
          break;
        }
        if (!live || scenesRef.current.some((s) => s.media) || !plan.shots.some((s) => s.footage)) return;
        const r = await api.assemblePlan("draft", id, scenesRef.current.map(({ uid: _, ...s }) => s)); // eslint-disable-line @typescript-eslint/no-unused-vars
        if (!live || scenesRef.current.some((s) => s.media)) return; // the panel (or you) got there first
        setDraft((d) => ({
          ...d,
          mood: d.mood || r.mood || "",
          scenes: d.scenes.map((s, i) => (r.scenes?.[i] ? { ...s, ...r.scenes[i], uid: s.uid } : s)),
        }));
      } catch {
        // no plan (an older draft) or the engine is away: the Director panel's button still does it
      }
    })();
    return () => {
      live = false;
    };
  }, [draft.id, setDraft]);
  // the side panels can be dragged wider or narrower; the widths are remembered
  const leftPane = usePaneWidth("editor-project", 400, 320, 640);
  const rightPane = usePaneWidth("editor-inspector", 360, 320, 520);
  // a video just rendered (or opened): show its Export panel
  const [seenExport, setSeenExport] = useState(exportKey);
  if (exportKey !== seenExport) {
    setSeenExport(exportKey);
    if (exportKey) {
      setLeftTab("post");
      setNarrowTab("post");
    }
  }
  const [findingMusic, setFindingMusic] = useState(false);
  // the music menu lists only tracks a monetized video may use, unless you turn the filter off
  const [safeOnly, setSafeOnly] = useMonetizableOnly();
  const licenceOf = (m: string): MusicUse => options.music_use?.[m] ?? "unknown";
  const listed = safeOnly ? options.music.filter((m) => licenceOf(m) === "ok") : options.music;
  const hidden = options.music.length - listed.length;

  const onPreviewError = useCallback((m: string) => toast(m, "error"), [toast]);
  const preview = useVoicePreview(onPreviewError);
  const listenState = (id: string) => (preview.active === id ? (preview.loading ? "loading" : "playing") : "idle");

  const other: Lang = draft.lang === "km" ? "en" : "km";
  const otherLabel = other === "km" ? "ខ្មែរ" : "English";

  const updateScene = (i: number, patch: Partial<DraftScene>) =>
    setDraft((d) => ({ ...d, scenes: d.scenes.map((s, j) => (j === i ? { ...s, ...patch } : s)) }));
  const moveScene = (i: number, dir: -1 | 1) =>
    setDraft((d) => {
      const scenes = [...d.scenes];
      const j = i + dir;
      if (j < 0 || j >= scenes.length) return d;
      [scenes[i], scenes[j]] = [scenes[j], scenes[i]];
      return { ...d, scenes };
    });
  const reorderScene = (from: number, to: number) =>
    setDraft((d) => {
      const scenes = [...d.scenes];
      const [moved] = scenes.splice(from, 1);
      scenes.splice(to, 0, moved);
      return { ...d, scenes };
    });
  /** Select a scene: the preview jumps to it and the inspector shows it. */
  const activate = (uid: string) => {
    onActive(uid);
    showInspector();
  };
  /** Select a scene's B-roll / text clip: the same, with that clip highlighted in the inspector. */
  const selectItem = (item: ItemRef) => {
    onSelectItem?.(item);
    showInspector();
  };
  const selectClip = (id: string, seek: boolean) => {
    onSelectClip?.(id, seek);
    showInspector();
  };
  const clip = draft.clips.find((c) => c.id === activeClip) ?? null;
  const cat = useCatalog();
  /** A new graphic of `template` at the playhead (its default look and length), selected in the inspector. */
  const addGraphic = (template: string) => {
    if (trackOf(draft.tracks, "graphics").locked) return toast("The graphics lane is locked: unlock it on the timeline first.", "error");
    const def = cat?.templates[template];
    const c = makeClip(draft.clips, "graphics", timeline.now, {
      template, template_version: def?.version ?? 0, duration: def?.seconds ?? 3, props: templateDefaults(def, houseProps(draft)),
    });
    setDraft((d) => ({ ...d, clips: [...d.clips, c] }));
    selectClip(c.id, false);
  };
  const patchClip = (id: string, patch: Partial<Clip>) =>
    setDraft((d) => ({ ...d, clips: d.clips.map((c) => (c.id === id ? touched({ ...c, ...patch }) : c)) }));
  function showInspector() {
    if (!wide) setNarrowTab("scene");
    if (rightPane.collapsed) rightPane.setCollapsed(false); // a selection is never hidden behind a folded panel
  }
  const removeScene = (i: number) => setDraft((d) => (d.scenes.length > 1 ? { ...d, scenes: d.scenes.filter((_, j) => j !== i) } : d));
  const addScene = () => {
    const s = emptyScene();
    setDraft((d) => ({ ...d, scenes: [...d.scenes, s] }));
    activate(s.uid);
    setTimeout(() => document.getElementById(`narration-${s.uid}`)?.focus(), 0);
  };

  function switchTo(lang: Lang) {
    if (lang === draft.lang) return;
    if (longPair) {
      timeline.stop();
      preview.stop();
      return void onOpenPair?.();
    }
    if (!second || (!second.ready && !second.error))
      return toast(`Still making the ${options.langs[lang].name} voiceover. Its clips are timed to it, so switch when it's done.`);
    timeline.stop();
    preview.stop();
    setDraft((d) => (d === draft ? second.draft : d));
  }

  async function render() {
    const wanted = draft.alt ? renderLang || draft.lang : draft.lang;
    const picked = [...(wanted !== other ? [draft] : [])];
    if (wanted === other || wanted === "both") {
      if (!second?.ready) return toast(second?.error || `Still making the ${options.langs[other].name} voiceover. Render when it's done.`, second?.error ? "error" : undefined);
      picked.push(second.draft);
    }
    const videos = picked.map((d) => ({ script: toScript(d), topic: d.topic, lang: d.lang, ...draftVoice(d, options), music }));
    const empty = videos.find((v) => !v.script.scenes.length);
    if (empty) return toast(`Write the ${draft.alt ? `${options.langs[empty.lang].name} ` : ""}voiceover for at least one scene first.`, "error");
    preview.stop();
    const error = await onRender(videos, renderLang === "both");
    if (error) toast(error, "error");
  }

  const filled = draft.scenes.filter((s) => s.narration.trim()).length;
  const art = useArtStatus();
  const [planning, setPlanning] = useState(false);
  const [drawingAll, setDrawingAll] = useState<string>(""); // "2/6" while drawing every scene

  /** Gemini writes a picture prompt, camera move and effects for every scene (all at once, so they match). */
  async function planPictures(replace: boolean, quiet = false) {
    if (!draft.art_style) return null;
    setPlanning(true);
    try {
      const script = toDraftData(draft).script;
      if (!draft.art_bible) {
        // never planned: a prompt that is just the footage search words (drawn before planning) is planned afresh
        script.scenes = script.scenes.map((s) => (s.art_prompt?.trim() === s.visual_query.trim() ? { ...s, art_prompt: "" } : s));
      }
      const planned = await api.artPlan(script, replace);
      const scenes = draft.scenes.map((s, i) => {
        const p = planned.scenes[i];
        return p ? { ...s, art_prompt: p.art_prompt ?? s.art_prompt, motion: p.motion ?? s.motion, effects: p.effects ?? s.effects } : s;
      });
      const plan = {
        art_bible: planned.art_bible ?? draft.art_bible,
        art_subject: planned.art_subject ?? draft.art_subject,
        art_avoid: planned.art_avoid ?? draft.art_avoid,
      };
      setDraft((d) => ({
        ...d,
        ...plan,
        scenes: d.scenes.map((s) => {
          const p = scenes.find((x) => x.uid === s.uid);
          return p ? { ...s, art_prompt: p.art_prompt, motion: p.motion, effects: p.effects } : s;
        }),
      }));
      if (!quiet) toast("Pictures planned. Draw them one by one, or all at once.", "success");
      return { ...plan, scenes };
    } catch (e) {
      toast((e as Error).message, "error");
      return null;
    } finally {
      setPlanning(false);
    }
  }

  /** The draft as it will be drawn: planned first (when it never was and Gemini is connected), so every picture
   *  gets a real prompt, and the video's subject is checked in each picture and drawn from a real photo. */
  async function plannedDraft() {
    if (draft.art_bible || !options.keys.ai) return draft;
    toast("Planning the pictures first (Gemini)…", "info");
    const plan = await planPictures(false, true);
    return plan ? { ...draft, ...plan } : null;
  }

  // scenes that get an AI picture: no stock footage chosen for them (or an AI picture already)
  const drawable = (sc: DraftScene) => !sc.media || sc.media.startsWith("cache/gen/");
  const promptOf = (sc: DraftScene) => (sc.art_prompt || sc.visual_query || "").trim();
  const [reviewing, setReviewing] = useState<number | null>(null); // the one-by-one view, from this scene
  const [confirmRedraw, setConfirmRedraw] = useState(false);

  /** Draw one scene's picture (a new take: another seed). True when it worked. */
  async function drawScene(uid: string, newTake: boolean, from: Pick<Draft, "scenes" | "art_subject" | "art_avoid"> = draft) {
    const style = draft.art_style;
    const scene = from.scenes.find((sc) => sc.uid === uid);
    const prompt = scene ? promptOf(scene) : "";
    if (!style || !prompt) return false;
    try {
      const seed = newTake ? Math.floor(Math.random() * 2 ** 31) + 1 : scene!.art_seed || undefined;
      const m = await api.artDraw({ prompt, style, seed, subject: from.art_subject, avoid: from.art_avoid });
      if (m.score !== null && m.score < 8) toast(`Scene ${from.scenes.findIndex((sc) => sc.uid === uid) + 1}: ${m.problem} (${m.score}/10 after 3 takes)`, "error");
      setDraft((d) => ({
        ...d,
        scenes: d.scenes.map((sc) => (sc.uid === uid ? { ...sc, media: m.media, media_start: 0, art_seed: m.seed, art_prompt: prompt } : sc)),
      }));
      return true;
    } catch (e) {
      toast((e as Error).message, "error");
      return false;
    }
  }

  /** Draw every scene that has a prompt but no picture yet, one after another; when all have one, `redraw` draws a
   *  new take of every AI picture. */
  async function drawAll(redraw = false) {
    if (!draft.art_style) return;
    const from = await plannedDraft();
    if (!from) return;
    const todo = from.scenes.filter((sc) => drawable(sc) && promptOf(sc) && (redraw || !sc.media));
    if (!todo.length) return toast("Plan pictures first: no scene has a picture prompt yet.", "info");
    for (const [k, scene] of todo.entries()) {
      setDrawingAll(`${k + 1}/${todo.length}`);
      if (!(await drawScene(scene.uid, redraw, from))) break;
    }
    setDrawingAll("");
  }

  const artScenes = draft.scenes.filter(drawable);
  const undrawn = artScenes.filter((sc) => !sc.media && promptOf(sc)).length;
  const allDrawn = artScenes.length > 0 && artScenes.every((sc) => sc.media);

  const lengths = Object.fromEntries(timeline.segments.map((s) => [s.scene.uid, s.length]));
  const hostPreview = useHostPreview(draft.id);
  const totalSeconds = timeline.segments.reduce((sum, s) => sum + s.length, 0);
  const activeIndex = Math.max(0, draft.scenes.findIndex((s) => s.uid === activeUid));
  const activeScene = draft.scenes[activeIndex];

  // the scenes the render keeps, with their length on the timeline: what sound suggestions are timed against
  const soundLengths = draft.scenes
    .filter((s) => s.narration.trim() || s.seconds)
    .map((s) => timeline.segments.find((g) => g.scene.uid === s.uid)?.length ?? 0);
  /** A style pack's plan; in a two-language draft it's made for both, so each graphic has each language's words. */
  async function packPlan(pack: string, end_card: boolean, onStatus?: (text: string, progress: number | null) => void) {
    const plan = await api.stylePack({ script: toScript(draft), lengths: soundLengths, draft: draft.id!, pack, end_card }, onStatus);
    if (!draft.alt || !second?.ready || pack.startsWith("tutorial")) return plan; // a tutorial's marks come from the footage
    const keeps = (d: Draft) => d.scenes.filter((s) => s.narration.trim() || s.seconds).map((s) => s.uid);
    const uids = keeps(second.draft);
    const theirs = await api.stylePack({
      script: toScript(second.draft), draft: draft.id!, pack, end_card,
      lengths: uids.map((uid) => second.segments.find((g) => g.scene.uid === uid)?.length ?? 0),
    }, onStatus);
    return { ...plan, decisions: pairDecisions(plan.decisions, theirs.decisions, keeps(draft), uids, textKeysOf(cat)) };
  }
  const withPack = (d: Draft, plan: PackPlan, picked: Set<string>) => {
    const kept = d.scenes.filter((sc) => sc.narration.trim() || sc.seconds).map((sc) => sc.uid);
    const done = applyEdits(d, plan, picked, kept, "pack");
    return { ...done, draft: separateWords(done.draft, textKeysOf(cat), roomOf(cat)) };
  };
  const sharedNote = (d: Draft) => {
    const n = d.alt ? sharedWords(d.clips.filter((c) => c.origin === "pack"), textKeysOf(cat)) : 0;
    return n ? ` ${n} graphic${n === 1 ? " shows" : "s show"} the same words in both languages: check ${n === 1 ? "it" : "them"} in each.` : "";
  };
  // a pasted script's "Style:" pack fills every scene by itself once each kept scene has its voiceover length,
  // as one edit (Ctrl+Z undoes it), then the field is cleared so removing the graphics doesn't bring them back
  const packing = useRef(false);
  const packReady = !!draft.id && !!draft.style_pack && soundLengths.length > 0 && soundLengths.every((l) => l > 0)
    && (!draft.alt || !!second?.ready || !!second?.error); // both languages' lengths
  useEffect(() => {
    if (!packReady || packing.current) return;
    packing.current = true;
    const pack = draft.style_pack;
    packPlan(pack, true)
      .then((plan) => {
        const all = new Set(plan.decisions.map((x) => x.id));
        setDraft((d) => ({ ...withPack(d, plan, all).draft, style_pack: "" }));
        const n = new Set(plan.decisions.map((x) => x.scene)).size;
        toast(`Style pack applied to ${n} scene${n === 1 ? "" : "s"} from your script. Change it in Visuals.${sharedNote(withPack(draft, plan, all).draft)}`, "success");
      })
      .catch((e) => toast(`Couldn't apply the script's style pack: ${(e as Error).message}`, "error"))
      .finally(() => { packing.current = false; });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- runs once the lengths are ready; the draft is read then
  }, [packReady]);
  /** Sound clips added in one edit (one undo step): each at its own start, or at the playhead. */
  const addSounds = (list: Partial<Clip>[]) =>
    setDraft((d) => {
      let clips = d.clips;
      for (const over of list) clips = [...clips, makeClip(clips, "sfx", over.start ?? timeline.now, over)];
      return { ...d, clips };
    });

  const revoice = async ({ uid, narration, source_n }: DraftScene) => {
    preview.stop();
    try {
      await timeline.revoice(uid, narration, revoiceLong && source_n !== undefined ? () => revoiceLong(source_n, narration) : undefined);
      // the transcript's cuts were timed on the old take
      setDraft((d) => ({ ...d, scenes: d.scenes.map((s) => (s.uid === uid && s.cuts?.length ? { ...s, cuts: [], cuts_key: "" } : s)) }));
      toast("New voiceover ready. Press Listen to hear it.", "success");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const audioPanel = (
    <div className="grid gap-4 p-3">
      <div className="grid gap-1">
        <label className="field-label" htmlFor="voice">
          Voice
        </label>
        <div className="flex gap-1.5">
          <select
            id="voice"
            className="field-input h-9 min-w-0 py-0"
            value={voice}
            onChange={(e) => {
              preview.stop();
              setDraft((d) => ({ ...d, voice: e.target.value }));
            }}
          >
            {groupVoices(voices).map(([region, list]) => (
              <optgroup key={region} label={REGION[region] ?? region}>
                {list.map((v) => (
                  <option key={v} value={v}>
                    {voiceLabel(v, profiles)}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
          <Button
            aria-label={listenState("voice") === "playing" ? "Stop voice preview" : "Listen to this voice"}
            title="Listen to this voice"
            className="h-9 w-9 shrink-0 px-0!"
            icon={listenState("voice") === "loading" ? <Spinner /> : listenState("voice") === "playing" ? <Pause className="size-4 fill-current" /> : <Play className="size-4 fill-current" />}
            onClick={() => preview.toggle("voice", draft.scenes.find((s) => s.narration.trim())?.narration || SAMPLE[draft.lang], voice, rate)}
          />
        </div>
      </div>
      <div className="grid justify-items-start gap-1">
        <span className="field-label">Speed</span>
        <Segmented
          name="rate"
          size="sm"
          value={rate}
          onChange={(v) => {
            preview.stop();
            setDraft((d) => ({ ...d, rate: v }));
          }}
          options={RATES}
        />
      </div>
      <div className="grid gap-1">
        <label className="field-label" htmlFor="music">
          Music
        </label>
        <div className="flex gap-1.5">
          <select id="music" className="field-input h-9 min-w-0 py-0" value={music} onChange={(e) => setDraft((d) => ({ ...d, music: e.target.value }))}>
            {options.music.length > 0 && <option value="">{draft.mood ? "Matches the mood" : "Random track"}</option>}
            <option value="none">No music</option>
            {music && music !== "none" && !listed.includes(music) && (
              <option value={music}>
                {trackName(music)}
                {licenceOf(music) !== "ok" ? ` (${USE_LABEL[licenceOf(music) as Exclude<MusicUse, "ok">]})` : ""}
              </option>
            )}
            {listed.map((m) => (
              <option key={m} value={m}>
                {trackName(m)}
                {licenceOf(m) !== "ok" ? ` (${USE_LABEL[licenceOf(m) as Exclude<MusicUse, "ok">]})` : ""}
              </option>
            ))}
          </select>
          <Button
            aria-label="Find free music"
            title="Find free music on Jamendo"
            aria-expanded={findingMusic}
            className="h-9 w-9 shrink-0 px-0!"
            icon={<Music2 className="size-4" />}
            onClick={() => setFindingMusic((f) => !f)}
          />
        </div>
        <label className="flex items-center gap-1.5 text-xs text-ink-soft" title="Hide tracks whose licence doesn't allow monetized videos (non-commercial or no-derivatives)">
          <input type="checkbox" className="size-3.5" checked={safeOnly} onChange={(e) => setSafeOnly(e.target.checked)} />
          Monetizable only{safeOnly && hidden > 0 ? ` (${hidden} hidden)` : ""}
        </label>
        {music && music !== "none" && licenceOf(music) !== "ok" && (
          <p role="status" className="m-0 flex items-start gap-1 text-xs text-warn">
            <CircleAlert className="mt-px size-3.5 shrink-0" />
            {USE_HINT[licenceOf(music) as Exclude<MusicUse, "ok">]}
          </p>
        )}
      </div>
      {findingMusic && (
        <MusicFinder
          initialQuery={draft.mood || draft.title}
          ready={!!options.keys.jamendo}
          onClose={() => setFindingMusic(false)}
          onPicked={(file) => {
            setDraft((d) => ({ ...d, music: file }));
            onMusicAdded();
          }}
        />
      )}
      <SoundPanel
        script={toScript(draft)}
        lengths={soundLengths}
        draftId={draft.id ?? ""}
        musicDuck={trackOf(draft.tracks, "music").duck ?? 1}
        onMusicDuck={(v) => setDraft((d) => ({ ...d, tracks: { ...d.tracks, music: { ...trackOf(d.tracks, "music"), duck: v } } }))}
        onAdd={addSounds}
      />
    </div>
  );

  const visualsPanel = (
    <div className="grid gap-3 p-3">
      {draft.id && (
        <StylePackPanel
          script={toScript(draft)}
          makePlan={packPlan}
          hasPackEdits={draft.clips.some((c) => c.origin === "pack")}
          onApply={(plan, picked) => {
            setDraft((d) => withPack(d, plan, picked).draft); // one edit: Ctrl+Z undoes it all
            const { draft: next, skipped } = withPack(draft, plan, picked);
            return { skipped, note: sharedNote(next) };
          }}
          onScene={(k) => {
            const sc = draft.scenes.filter((x) => x.narration.trim() || x.seconds)[k];
            if (sc) activate(sc.uid);
          }}
        />
      )}
      <ArtStylePicker value={draft.art_style} onChange={(v) => setDraft((d) => ({ ...d, art_style: v }))} status={art.status} reload={art.reload} />
      {draft.art_style && (
        <div className="grid gap-1.5">
          <Button
            size="sm"
            variant="secondary"
            icon={<Wand2 className="size-3.5" />}
            loading={planning}
            disabled={!options.keys.ai}
            title="Gemini plans one consistent look, then a picture, camera move and effects for every scene"
            onClick={() => planPictures(draft.scenes.some((s) => s.art_prompt))}
          >
            {draft.scenes.some((s) => s.art_prompt) ? "Re-plan pictures" : "Plan pictures"}
          </Button>
          <div className="grid grid-cols-2 gap-1.5">
            <Button
              size="sm"
              variant="secondary"
              icon={<GalleryHorizontal className="size-3.5" />}
              disabled={!!artBlocker(art.status, draft.art_style) || planning || !!drawingAll || !artScenes.some(promptOf)}
              title="Draw and check each picture in turn: keep it, or ask for another take"
              onClick={async () => {
                if (!(await plannedDraft())) return;
                const first = artScenes.findIndex((sc) => !sc.media);
                setReviewing(first < 0 ? 0 : first);
              }}
            >
              One by one
            </Button>
            <Button
              size="sm"
              variant={confirmRedraw ? "danger" : "secondary"}
              icon={allDrawn ? <Dices className="size-3.5" /> : <Paintbrush className="size-3.5" />}
              loading={!!drawingAll}
              disabled={!!artBlocker(art.status, draft.art_style) || planning}
              title={allDrawn ? "A new take of every AI picture (replaces the current ones)" : "Draw every scene that has no picture yet"}
              onClick={() => {
                if (!allDrawn) return void drawAll();
                if (!confirmRedraw) {
                  setConfirmRedraw(true);
                  setTimeout(() => setConfirmRedraw(false), 3000);
                  return;
                }
                setConfirmRedraw(false);
                void drawAll(true);
              }}
            >
              {drawingAll
                ? `Drawing ${drawingAll}…`
                : allDrawn
                  ? confirmRedraw
                    ? `Replace all ${artScenes.length}?`
                    : "Redraw all"
                  : undrawn < artScenes.length && undrawn > 0
                    ? `Draw the other ${undrawn}`
                    : "Draw all"}
            </Button>
          </div>
        </div>
      )}
      {draft.art_style && draft.art_bible && (
        <div className="grid gap-2">
          <label className="grid gap-1">
            <span className="field-label">Look of the video</span>
            <textarea rows={4} className="field-input resize-y text-sm leading-snug" value={draft.art_bible} onChange={(e) => setDraft((d) => ({ ...d, art_bible: e.target.value }))} />
          </label>
          <label className="grid gap-1">
            <span className="field-label">
              Real subject <span className="font-normal">checked in each picture showing it, and drawn from a real photo of it</span>
            </span>
            <input
              className="field-input h-9 text-sm"
              value={draft.art_subject}
              placeholder="peacock mantis shrimp: green and orange body, eyes on stalks, folded club arms"
              onChange={(e) => setDraft((d) => ({ ...d, art_subject: e.target.value }))}
            />
          </label>
          <label className="grid gap-1">
            <span className="field-label">
              Never draw <span className="font-normal">look-alikes the model draws instead</span>
            </span>
            <input
              className="field-input h-9 text-sm"
              value={draft.art_avoid}
              placeholder="snail shell, lobster, crayfish, isopod, beetle"
              onChange={(e) => setDraft((d) => ({ ...d, art_avoid: e.target.value }))}
            />
          </label>
        </div>
      )}
    </div>
  );

  const postPanel = (
    <div className="grid gap-4 p-3.5">
      <Field label="Caption" htmlFor="caption">
        <textarea id="caption" lang={draft.lang} rows={3} className="field-input resize-y" value={draft.caption} onChange={(e) => setDraft((d) => ({ ...d, caption: e.target.value }))} />
      </Field>
      <Field label="Hashtags" hint="separate with spaces" htmlFor="hashtags">
        <input id="hashtags" className="field-input" value={draft.hashtags} onChange={(e) => setDraft((d) => ({ ...d, hashtags: e.target.value }))} />
      </Field>
      <Field label="Sources" hint="added to the description" htmlFor="sources">
        <input
          id="sources"
          className="field-input"
          value={draft.sources}
          placeholder="e.g. Humphrey et al. (2020), Scientific Reports"
          onChange={(e) => setDraft((d) => ({ ...d, sources: e.target.value }))}
        />
      </Field>
      <FactCheck draft={draft} setDraft={setDraft} />
    </div>
  );

  const keptScenes = draft.scenes.filter((s) => s.narration.trim() || s.seconds); // the scenes toScript() renders
  // the Effects and Transitions tabs edit the scene being edited (or the selected graphic), like the preview does
  const fxEdit: FrameEdits = {
    captions: draft.captions,
    setCaptions: (patch) => setDraft((d) => ({ ...d, captions: { ...d.captions, ...patch } })),
    look: draft.look,
    patchScene: (uid, patch) => setDraft((d) => ({ ...d, scenes: d.scenes.map((s) => (s.uid === uid ? { ...s, ...patch(s) } : s)) })),
    clips: draft.clips,
    tracks: draft.tracks,
    selectedClip: activeClip,
    patchClip,
  };
  // the host's animated preview: this script with the footage the editor shows where none was picked. Its key leaves out
  // what isn't in the picture, so writing the post doesn't make it outdated
  const segmentOf = (uid: string) => timeline.segments.find((g) => g.scene.uid === uid);
  const hostRequest = () => {
    const script = toScript(draft);
    return {
      script: { ...script, scenes: script.scenes.map((s, i) => {
        const seg = segmentOf(keptScenes[i].uid);
        return { ...s, media: s.media || seg?.footage || "", media2: s.media2 || seg?.footage2 || "" };
      }) },
      lang: draft.lang, ...draftVoice(draft, options),
    };
  };
  const hostKey = () => {
    const { script, ...rest } = hostRequest();
    return JSON.stringify([{ ...script, caption: "", hashtags: [], facts: [], sources: "", pinned_comment: "" }, rest,
      keptScenes.map((s) => segmentOf(s.uid)?.voice?.take)],
      (_, v) => v ?? undefined); // a setting that's null is one that isn't there
  };
  const hostSample = {
    preview: hostPreview.preview,
    outdated: hostPreview.preview.state === "ready" && hostPreview.preview.key !== hostKey(),
    blocked: !keptScenes.some((s) => s.narration.trim()) ? "Write a voiceover first: the host speaks it."
      : keptScenes.some((s) => s.narration.trim() && !segmentOf(s.uid)?.voice) ? timeline.voiceStatus || "Press Play on the video to make its voiceover first." : "",
    onStart: () => {
      timeline.stop();
      void hostPreview.start({ ...hostRequest(), start: timeline.now, seconds: 5 }, hostKey());
    },
    onCancel: hostPreview.cancel,
    onPlay: () => timeline.stop(),
  };
  const fxFootage = activeScene ? timeline.segments.find((g) => g.scene.uid === activeScene.uid)?.footage ?? (activeScene.media || null) : null;
  const pickScene = <p className="m-0 p-4 text-base text-ink-soft">Select a scene on the timeline or in Scenes first.</p>;
  const panels: Record<LeftTab | "scene", ReactNode> = {
    effects: activeScene ? <EffectsPanel edit={fxEdit} scene={activeScene} footage={fxFootage} index={activeIndex} lang={draft.lang} /> : pickScene,
    transitions: activeScene ? <TransitionsPanel edit={fxEdit} scene={activeScene} footage={fxFootage} index={activeIndex} /> : pickScene,
    adjust: activeScene ? <AdjustPanel edit={fxEdit} scenes={draft.scenes} scene={activeScene} footage={fxFootage} index={activeIndex} looks={options.styles?.looks ?? {}} /> : pickScene,
    research: draft.id ? <ResearchPanel key={draft.id} kind={long ? "long" : "draft"} refId={draft.id} /> : null,
    media: (
      <>
        <MediaBin scenes={draft.scenes} activeUid={activeUid} activeItem={activeItem} onActive={activate} onSelectItem={selectItem} />
        <h3 className="group-label m-0 border-t border-line px-3 pt-3">Graphics: click to add at the playhead</h3>
        <GraphicsBin lang={draft.lang} captions={draft.captions} onAdd={addGraphic} />
      </>
    ),
    scenes: (
      <SceneBin
        scenes={draft.scenes}
        lang={draft.lang}
        activeUid={activeUid}
        lengths={lengths}
        onActive={activate}
        onMove={moveScene}
        onReorder={reorderScene}
        onRemove={removeScene}
        onAdd={addScene}
      />
    ),
    script: (
      <div className="p-3">
        <Transcript draft={draft} setDraft={setDraft} timeline={timeline} onActive={(uid) => onActive(uid, false)} />
      </div>
    ),
    // a long video (its scenes carry their job scene numbers) keeps its Director Plan in its output folder
    director: draft.id ? (
      <>
      <DirectorPlanPanel
        key={draft.id}
        kind={long ? "long" : "draft"}
        refId={draft.id}
        onPlan={(p) => setPlanStamp(JSON.stringify([p.planned_by, p.story, p.scenes]))}
        onAssemble={long ? undefined : async () => {
          const r = await api.assemblePlan("draft", draft.id!, draft.scenes.map(({ uid: _, ...s }) => s)); // eslint-disable-line @typescript-eslint/no-unused-vars
          // an ordinary edit: it can be undone, and autosave keeps it
          setDraft((d) => ({
            ...d,
            mood: d.mood || r.mood || "",
            scenes: d.scenes.map((s, i) => (r.scenes?.[i] ? { ...s, ...r.scenes[i], uid: s.uid } : s)),
          }));
          return r.notes;
        }}
      />
      <EditDirectorPanel
        script={toScript(draft)}
        lengths={soundLengths}
        draftId={draft.id}
        hasDirectorEdits={draft.clips.some(isDirectors) || draft.scenes.some((sc) => sc.calm === "auto")}
        onApply={(plan, picked) => {
          const kept = draft.scenes.filter((sc) => sc.narration.trim() || sc.seconds).map((sc) => sc.uid);
          setDraft((d) => applyEdits(d, plan, picked, kept).draft); // one edit: Ctrl+Z undoes it all
          return applyEdits(draft, plan, picked, kept).skipped; // (the updater runs later; the count doesn't depend on it)
        }}
        onScene={(k) => {
          const sc = draft.scenes.filter((x) => x.narration.trim() || x.seconds)[k];
          if (sc) activate(sc.uid);
        }}
      />
      </>
    ) : (
      <p className="m-0 p-3 text-sm text-ink-soft">The Director Plan shows once the draft is saved.</p>
    ),
    visuals: visualsPanel,
    audio: audioPanel,
    host: <HostPanel host={draft.host} lang={draft.lang} suggested={channel === "hidden_history_files" ? "raven" : "jackdaw"} sample={hostSample} onChange={(host) => setDraft((d) => ({ ...d, host }))} />,
    // finishing: the post text, then (once rendered) the video's cover and publishing
    post: exportPanel ? exportPanel(postPanel) : postPanel,
    scene: clip ? (
      <ClipInspector
        key={clip.id}
        clip={clip}
        locked={trackOf(draft.tracks, clip.track).locked}
        onChange={(patch) => patchClip(clip.id, patch)}
        onSplit={() => setDraft((d) => ({ ...d, clips: splitAt(d.clips, clip.id, timeline.now) }))}
        onDuplicate={() => {
          const next = duplicateIn(draft.clips, clip.id);
          setDraft((d) => ({ ...d, clips: next }));
          selectClip(next[next.length - 1].id, false);
        }}
        onDelete={() => setDraft((d) => ({ ...d, clips: d.clips.filter((c) => c.id !== clip.id) }))}
      />
    ) : activeScene ? (
      <ul className="m-0 list-none p-3">
        <SceneCard
          key={activeScene.uid}
          scene={activeScene}
          index={activeIndex}
          total={draft.scenes.length}
          length={lengths[activeScene.uid] ?? 0}
          lang={draft.lang}
          active={false}
          listenState={listenState(activeScene.uid)}
          onActivate={() => undefined}
          onChange={(patch) => updateScene(activeIndex, patch)}
          onMove={(dir) => moveScene(activeIndex, dir)}
          onRemove={() => removeScene(activeIndex)}
          onListen={() => preview.toggle(activeScene.uid, activeScene.narration, voice, rate)}
          onRevoice={(long && (!revoiceLong || activeScene.source_n === undefined)) || voice.endsWith("Neural") ? undefined : () => void revoice(activeScene)}
          revoicing={timeline.revoicing !== null}
          artStyle={draft.art_style}
          artStatus={art.status}
          artSubject={{ subject: draft.art_subject, avoid: draft.art_avoid }}
          usedMedia={draft.scenes.filter((o) => o.uid !== activeScene.uid && o.media).map((o) => o.media)}
          activeItem={activeItem?.uid === activeScene.uid ? activeItem : null}
        />
      </ul>
    ) : null,
    captions: (
      <div className="p-3">
        <CaptionPanel style={draft.captions} onChange={(patch) => setDraft((d) => ({ ...d, captions: { ...d.captions, ...patch } }))} options={options} lang={draft.lang} channel={draft.channel || channel}
          look={draft.look}
          onLook={(look: Look | "") => setDraft((d) => ({ ...d, look }))}
          motion={draft.motion}
          onMotion={(motion) => setDraft((d) => ({ ...d, motion }))}
          onApplyChannel={(p: ChannelProfile) => {
            setChannel(p.id);
            setDraft((d) => ({ ...d, channel: p.id, motion: p.motion }));
            // a project with a Director Plan records the profile; one without keeps just the look
            if (draft.id) api.planChannel("draft", draft.id, p.id).catch(() => {});
          }}
        />
      </div>
    ),
    check: (
      <div className="p-3">
        {channel === "hidden_history_files" && draft.id && <HistoryGatePanel draftId={draft.id} kind={long ? "long" : "draft"} refreshKey={planStamp} />}
        <ShortsPreviewCheck
          script={toScript(draft)}
          draftId={draft.id ?? undefined}
          planStamp={planStamp}
          aspect={long ? "16:9" : "9:16"}
          hostPreview={hostPreview.preview.state !== "ready" ? "" : hostSample.outdated ? "outdated" : "current"}
          lang={draft.lang}
          music={music}
          lengths={keptScenes.map((s) => timeline.segments.find((g) => g.scene.uid === s.uid)?.length ?? 0)}
          total={totalSeconds}
          onIssue={(c) => {
            const scene = c.scene !== undefined ? keptScenes[c.scene] : undefined;
            if (scene) onActive(scene.uid, c.start === undefined); // open it in the editor
            if (c.start !== undefined) timeline.seekTime(c.start);
          }}
          onApply={(c) => setDraft((d) => applyFix(d, c, keptScenes))}
          onFacts={(notes) => setDraft((d) => ({ ...d, facts: [...d.facts.filter((f) => f.trim()), ...notes] }))}
          fixIn={(c) => {
            if (c.shot) {
              const shot = c.shot;
              return {
                label: `open ${shot} in the Director Plan`,
                go: () => {
                  setLeftTab("director");
                  if (!wide) setNarrowTab("director");
                  // shortcut: waits 400 ms for the plan tab to load; scroll from the panel's onLoad if it proves too short
                  setTimeout(() => goToShot(shot), 400);
                },
              };
            }
            if (c.category === "captions" && c.scene === undefined)
              return { label: "open Captions", go: () => { setLeftTab("captions"); if (!wide) setNarrowTab("captions"); } };
            // hook / opening findings carry no scene: the hook is scene 1
            const i = c.scene ?? (/^(story\.hook|history\.hook|pacing\.opening|ai\.story\.hook)/.test(c.id) ? 0 : undefined);
            const scene = i !== undefined ? keptScenes[i] : undefined;
            return scene && { label: `edit scene ${i! + 1}`, go: () => activate(scene.uid) };
          }}
          onUseSuggestion={(o) => {
            const uid = keptScenes[o.scene]?.uid;
            // a new footage search only takes effect with automatic footage ("" = picked at render)
            const patch = o.field === "visual_query" ? { visual_query: o.text, media: "" } : { [o.field]: o.text };
            setDraft((d) => ({ ...d, scenes: d.scenes.map((s) => (s.uid === uid ? { ...s, ...patch } : s)) }));
          }}
        />
      </div>
    ),
  };

  // Research is part of the history workflow only (spec 5.1: no one else is pushed into research-first)
  let leftTabs = channel === "hidden_history_files" ? LEFT_TABS : LEFT_TABS.filter((t) => t.value !== "research");
  if (long) leftTabs = leftTabs.filter((t) => t.value !== "host"); // Shorts only
  const narrowTabs = [INSPECTOR_TAB, ...leftTabs];

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* Toolbar */}
      <header className="flex h-12 shrink-0 items-center gap-1.5 border-b border-line bg-panel px-2 sm:px-3">
        <IconButton label="Back to start" onClick={onBack}>
          <ChevronLeft className="size-5" />
        </IconButton>
        <input
          aria-label="Video title"
          lang={draft.lang}
          value={draft.title}
          placeholder="Untitled video"
          onChange={(e) => setDraft((d) => ({ ...d, title: e.target.value }))}
          className="h-8 min-w-[120px] flex-1 truncate rounded-md border border-transparent bg-transparent px-2 text-md font-semibold text-ink hover:border-line focus:border-cobalt focus:bg-paper focus:outline-none lg:max-w-[420px]"
        />
        <span className="hidden shrink-0 text-sm text-ink-soft tabular-nums xl:inline">
          {options.langs[draft.lang].name} · {draft.scenes.length} scene{draft.scenes.length === 1 ? "" : "s"}
          {totalSeconds > 0 && ` · ${clock(totalSeconds)}`}
          {filled < draft.scenes.length && ` · ${draft.scenes.length - filled} without voiceover`}
        </span>
        {channel && (
          <span className="hidden shrink-0 rounded-sm border border-line px-1.5 text-xs text-ink-soft md:inline" title="Channel profile">
            {channel.replace(/_/g, " ")}
          </span>
        )}
        <SaveStatus state={saveState} saved={draft.id !== null} />
        <div className="ml-auto flex shrink-0 items-center gap-1">
          <IconButton label="Undo (Ctrl+Z)" onClick={history.undo} disabled={!history.canUndo}>
            <Undo2 className="size-4" />
          </IconButton>
          <IconButton label="Redo (Ctrl+Shift+Z)" onClick={history.redo} disabled={!history.canRedo}>
            <Redo2 className="size-4" />
          </IconButton>
          <span aria-hidden className="mx-1 h-5 w-px bg-line" />
          {draft.alt || longPair ? (
            <>
              {second && !second.ready && !second.error && (
                <span role="status" title={second.status || `Making the ${options.langs[other].name} voiceover…`}>
                  <Spinner className="size-3.5" />
                </span>
              )}
              <Segmented
                name="draft-language"
                size="sm"
                value={draft.lang}
                options={(["en", "km"] as const).map((l) => ({ value: l, label: langCode(l), lang: l }))}
                onChange={switchTo}
              />
              <IconButton label={`Change or remove ${options.langs[other].name}`} onClick={() => setAddingLang(true)}>
                <Languages className="size-4" />
              </IconButton>
            </>
          ) : (
            <Button size="sm" variant="ghost" icon={<Languages className="size-3.5" />} onClick={() => setAddingLang(true)}>
              <span className="hidden md:inline">Add&nbsp;</span>
              <span lang={other}>{otherLabel}</span>
            </Button>
          )}
          {draft.id && (
            <DraftMenu
              confirmDelete={confirmDelete}
              onDelete={() => {
                if (!confirmDelete) {
                  setConfirmDelete(true);
                  setTimeout(() => setConfirmDelete(false), 3000);
                  return;
                }
                preview.stop();
                onDeleteDraft();
              }}
            />
          )}
          {(draft.alt || longPair) && (
            <select
              aria-label="Languages to render"
              className="h-8 rounded-md border border-line bg-panel px-1.5 text-sm text-ink"
              value={longPair && renderLang !== "both" ? draft.lang : renderLang || draft.lang}
              onChange={(e) => setRenderLang(e.target.value as Lang | "both")}
            >
              {(!longPair || draft.lang === "en") && <option value="en">English</option>}
              {(!longPair || draft.lang === "km") && <option value="km">ខ្មែរ</option>}
              <option value="both">Both videos</option>
            </select>
          )}
          <Button size="sm" variant="primary" onClick={render} loading={rendering} icon={<Clapperboard className="size-3.5" />}>
            {rendering ? "Rendering…" : "Render"}
          </Button>
        </div>
      </header>

      {!long && (
        <AddLanguage draft={draft} setDraft={setDraft} script={toScript(draft)} lang={other} options={options} drafts={drafts} open={addingLang} onClose={() => setAddingLang(false)} />
      )}

      {long && onLongLanguage && (
        <AddLongLanguage lang={other} linked={!!longPair} channel={channel} options={options} videos={longVideos} onLanguage={onLongLanguage} open={addingLang} onClose={() => setAddingLang(false)} />
      )}

      {reviewing !== null && draft.art_style && (
        <PictureReview
          items={artScenes.map((sc) => ({
            label: `Scene ${draft.scenes.indexOf(sc) + 1}`,
            text: sc.narration,
            prompt: sc.art_prompt || sc.visual_query || "",
            media: sc.media || null,
          }))}
          start={reviewing}
          aspect="9:16"
          blocker={artBlocker(art.status, draft.art_style)}
          onDraw={(k, newTake) => drawScene(artScenes[k].uid, newTake)}
          onPrompt={(k, prompt) => updateScene(draft.scenes.indexOf(artScenes[k]), { art_prompt: prompt })}
          onClose={() => setReviewing(null)}
        />
      )}

      {wide ? (
        <div className="flex min-h-0 flex-1">
          {/* Project: scenes, script, visuals, audio, post */}
          {leftPane.collapsed ? (
            <PanelRail side="left" label="Project" items={leftTabs} onOpen={(t) => { setLeftTab(t); leftPane.setCollapsed(false); }} />
          ) : (
            <aside aria-label="Project" className="relative flex min-h-0 shrink-0 border-r border-line bg-paper" style={{ width: leftPane.width }}>
              <PanelNav label="Project" value={leftTabs.some((t) => t.value === leftTab) ? leftTab : "scenes"} onChange={setLeftTab} items={leftTabs} />
              <div className="flex min-h-0 min-w-0 flex-1 flex-col">
                <PanelHeader title={leftTabs.find((t) => t.value === leftTab)?.label ?? "Scenes"} />
                <div role="tabpanel" className="min-h-0 flex-1 overflow-y-auto">
                  {panels[leftTabs.some((t) => t.value === leftTab) ? leftTab : "scenes"]}
                </div>
              </div>
              <ResizeHandle edge="right" label="Resize project panel" width={leftPane.width} min={320} max={640} onResize={leftPane.setWidth} onReset={leftPane.reset} />
            </aside>
          )}

          {/* Stage */}
          <section aria-label="Preview" className="relative min-w-0 flex-1 bg-sunken">
            {stage}
            {/* fold the side panels away for a bigger preview (remembered); a selection opens the inspector again */}
            <div className="absolute top-1 right-2 flex gap-0.5">
              <IconButton label={leftPane.collapsed ? "Show the project panel" : "Hide the project panel"} aria-pressed={!leftPane.collapsed} onClick={() => leftPane.setCollapsed(!leftPane.collapsed)}>
                {leftPane.collapsed ? <PanelLeftOpen className="size-4" /> : <PanelLeftClose className="size-4" />}
              </IconButton>
              <IconButton label={rightPane.collapsed ? "Show the inspector" : "Hide the inspector"} aria-pressed={!rightPane.collapsed} onClick={() => rightPane.setCollapsed(!rightPane.collapsed)}>
                {rightPane.collapsed ? <PanelRightOpen className="size-4" /> : <PanelRightClose className="size-4" />}
              </IconButton>
            </div>
          </section>

          {/* Inspector: the selected scene, the caption look, the finished video */}
          {rightPane.collapsed ? (
            <PanelRail side="right" label="Inspector" items={[INSPECTOR_TAB]} onOpen={() => rightPane.setCollapsed(false)} />
          ) : (
            <aside aria-label="Inspector" className="relative flex min-h-0 shrink-0 flex-col border-l border-line bg-paper" style={{ width: rightPane.width }}>
              <PanelHeader title={clip ? "Clip" : activeScene ? `Scene ${activeIndex + 1}` : "Inspector"} />
              <div className="min-h-0 flex-1 overflow-y-auto">
                {panels.scene ?? <p className="m-0 p-4 text-base text-ink-soft">Select a scene or a clip to edit it here.</p>}
              </div>
              <ResizeHandle edge="left" label="Resize inspector" width={rightPane.width} min={320} max={520} onResize={rightPane.setWidth} onReset={rightPane.reset} />
            </aside>
          )}
        </div>
      ) : (
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
          <section aria-label="Preview" className="h-[62dvh] shrink-0 bg-sunken">
            {stage}
          </section>
          <PanelTabs label="Editor" value={narrowTabs.some((t) => t.value === narrowTab) ? narrowTab : "scene"} onChange={setNarrowTab} items={narrowTabs} />
          <div role="tabpanel" className="bg-paper">
            {panels[narrowTabs.some((t) => t.value === narrowTab) ? narrowTab : "scene"]}
          </div>
        </div>
      )}

      <Timeline draft={draft} setDraft={setDraft} timeline={timeline} other={second} onActive={activate} activeUid={activeUid} activeItem={activeItem} onSelectItem={selectItem} activeClip={activeClip} onSelectClip={selectClip} />
    </div>
  );
}

type LeftTab = "scenes" | "script" | "media" | "captions" | "effects" | "adjust" | "transitions" | "visuals" | "audio" | "host" | "director" | "research" | "check" | "post";

// in workflow order, in groups: build the story, then style it, the AI helpers, then finish and publish
const LEFT_TABS: { value: LeftTab; label: string; icon: ReactNode; group: number }[] = [
  { value: "scenes", label: "Scenes", icon: <ListVideo className="size-[18px]" />, group: 0 },
  { value: "script", label: "Script", icon: <ScrollText className="size-[18px]" />, group: 0 },
  { value: "media", label: "Media", icon: <Film className="size-[18px]" />, group: 0 },
  { value: "captions", label: "Captions", icon: <Captions className="size-[18px]" />, group: 1 },
  { value: "effects", label: "Effects", icon: <Sparkles className="size-[18px]" />, group: 1 },
  { value: "adjust", label: "Adjust", icon: <Contrast className="size-[18px]" />, group: 1 },
  { value: "transitions", label: "Transitions", icon: <Blend className="size-[18px]" />, group: 1 },
  { value: "visuals", label: "Style", icon: <Palette className="size-[18px]" />, group: 1 },
  { value: "audio", label: "Audio", icon: <AudioLines className="size-[18px]" />, group: 1 },
  { value: "host", label: "Host", icon: <Bird className="size-[18px]" />, group: 1 },
  { value: "director", label: "Director", icon: <Clapperboard className="size-[18px]" />, group: 2 },
  { value: "research", label: "Research", icon: <BookOpenCheck className="size-[18px]" />, group: 2 },
  { value: "check", label: "Check", icon: <ClipboardCheck className="size-[18px]" />, group: 3 },
  { value: "post", label: "Publish", icon: <Send className="size-[18px]" />, group: 3 },
];
const INSPECTOR_TAB = { value: "scene" as const, label: "Inspector", icon: <SlidersHorizontal className="size-4" /> };

/** A panel's title bar: the same height and type in every panel. */
function PanelHeader({ title }: { title: string }) {
  return (
    <div className="flex h-10 shrink-0 items-center border-b border-line px-3">
      <h2 className="m-0 truncate text-sm font-semibold text-ink">{title}</h2>
    </div>
  );
}

/** The project panel's tabs as a vertical rail of icons with short labels (like a video editor's asset rail), in
 *  groups. Arrow keys move between them. */
function PanelNav<T extends string>({ value, onChange, items, label }: {
  value: T; onChange: (v: T) => void; items: { value: T; label: string; icon: ReactNode; group?: number }[]; label: string;
}) {
  return (
    <div role="tablist" aria-label={label} aria-orientation="vertical"
      onKeyDown={(e) => {
        if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
        e.preventDefault();
        const k = items.findIndex((it) => it.value === value);
        const next = items[(k + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length];
        onChange(next.value);
        (e.currentTarget.querySelector(`[data-tab="${next.value}"]`) as HTMLElement | null)?.focus();
      }}
      className="flex w-[76px] shrink-0 flex-col gap-0.5 overflow-y-auto border-r border-line bg-panel px-1 py-1.5">
      {items.map((it, k) => {
        const active = it.value === value;
        return (
          <div key={it.value} className="contents">
            {k > 0 && it.group !== items[k - 1].group && <span aria-hidden className="mx-2 my-1.5 h-px shrink-0 bg-line" />}
            <button type="button" role="tab" data-tab={it.value} aria-selected={active} tabIndex={active ? 0 : -1} onClick={() => onChange(it.value)}
              className={`flex shrink-0 cursor-pointer flex-col items-center gap-0.5 rounded-lg border-0 px-0.5 py-1 text-2xs font-semibold transition-colors ${
                active ? "bg-ink/[0.09] text-ink" : "bg-transparent text-ink-soft hover:bg-ink/[0.05] hover:text-ink"}`}>
              {it.icon}
              <span className="max-w-full truncate">{it.label}</span>
            </button>
          </div>
        );
      })}
    </div>
  );
}

/** The draft's rarely used actions, out of the way of Render: delete (click twice). */
function DraftMenu({ confirmDelete, onDelete }: { confirmDelete: boolean; onDelete: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <div
      className="relative"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOpen(false);
      }}
      onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
    >
      <IconButton label="More actions" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Ellipsis className="size-4" />
      </IconButton>
      {open && (
        <div role="menu" aria-label="Draft actions" className="absolute top-full right-0 z-50 mt-1 grid w-[200px] gap-0.5 popover rounded-lg p-1">
          <button
            type="button"
            role="menuitem"
            autoFocus
            onClick={onDelete}
            className={`flex h-8 w-full cursor-pointer items-center gap-2 rounded-md border-0 bg-transparent px-2.5 text-left text-base text-danger hover:bg-danger/[0.07] focus-visible:bg-danger/[0.07] ${confirmDelete ? "bg-danger/[0.07] font-semibold" : ""}`}
          >
            <Trash2 className="size-3.5" /> {confirmDelete ? "Click again to delete" : "Delete draft"}
          </button>
        </div>
      )}
    </div>
  );
}

/** Compact icon tabs along the top of an editor panel. */
function PanelTabs<T extends string>({
  value,
  onChange,
  items,
  label,
}: {
  value: T;
  onChange: (v: T) => void;
  items: { value: T; label: string; icon: ReactNode }[];
  label: string;
}) {
  return (
    <div role="tablist" aria-label={label} className="flex shrink-0 overflow-x-auto border-b border-line bg-panel px-1">
      {items.map((it) => {
        const active = it.value === value;
        return (
          <button
            key={it.value}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(it.value)}
            title={it.label}
            className={`-mb-px flex min-w-[40px] flex-1 cursor-pointer flex-col items-center gap-0.5 border-b-2 bg-transparent px-1 pt-2 pb-1.5 text-2xs font-semibold transition-colors ${
              active ? "border-ink text-ink" : "border-transparent text-ink-soft hover:text-ink"
            }`}
          >
            {it.icon}
            <span className="max-w-full truncate">{it.label}</span>
          </button>
        );
      })}
    </div>
  );
}

/** Whether the window is at least `px` wide (the editor's three panels need room; below that they stack). */
function useMinWidth(px: number) {
  return useSyncExternalStore(
    (onChange) => {
      const query = window.matchMedia(`(min-width: ${px}px)`);
      query.addEventListener("change", onChange);
      return () => query.removeEventListener("change", onChange);
    },
    () => window.matchMedia(`(min-width: ${px}px)`).matches,
    () => true,
  );
}

function SceneThumb({ media }: { media: string }) {
  if (!media)
    return (
      <span className="grid h-full w-full place-items-center text-white/50">
        <ImageIcon className="size-3.5" />
      </span>
    );
  return isImagePath(media) ? (
    // eslint-disable-next-line @next/next/no-img-element -- local engine file
    <img src={fileUrl(media)} alt="" className="h-full w-full object-cover" />
  ) : (
    <VideoThumb src={fileUrl(media)} />
  );
}

/** A clip's frame as a picture, not a live <video> (videoStill.ts says why); the video only if the grab fails. */
function VideoThumb({ src }: { src: string }) {
  const still = useVideoStill(src);
  if (still === "failed") return <video src={`${src}#t=0.5`} muted playsInline preload="metadata" className="h-full w-full object-cover" />;
  // eslint-disable-next-line @next/next/no-img-element -- a data URL grabbed from the clip
  return still ? <img src={still} alt="" className="h-full w-full object-cover" /> : <span className="block h-full w-full bg-black/40" />;
}

/** The scenes as a compact list, like an editor's media bin: click one to edit it, drag to reorder. */
function SceneBin({
  scenes,
  lang,
  activeUid,
  lengths,
  onActive,
  onMove,
  onReorder,
  onRemove,
  onAdd,
}: {
  scenes: DraftScene[];
  lang: Lang;
  activeUid: string | null;
  lengths: Record<string, number>;
  onActive: (uid: string) => void;
  onMove: (i: number, dir: -1 | 1) => void;
  onReorder: (from: number, to: number) => void;
  onRemove: (i: number) => void;
  onAdd: () => void;
}) {
  const [dragging, setDragging] = useState<number | null>(null);
  const [over, setOver] = useState<number | null>(null);
  return (
    <div className="grid gap-2 p-2">
      <ol className="m-0 grid list-none gap-1 p-0">
        {scenes.map((s, i) => {
          const active = s.uid === activeUid;
          return (
            <li
              key={s.uid}
              draggable
              onDragStart={(e) => {
                setDragging(i);
                e.dataTransfer.effectAllowed = "move";
              }}
              onDragOver={(e) => {
                if (dragging === null) return;
                e.preventDefault();
                setOver(i);
              }}
              onDrop={(e) => {
                e.preventDefault();
                if (dragging !== null && dragging !== i) onReorder(dragging, i);
                setDragging(null);
                setOver(null);
              }}
              onDragEnd={() => {
                setDragging(null);
                setOver(null);
              }}
              className={`group relative rounded-lg ${dragging === i ? "opacity-50" : ""} ${over === i && dragging !== i ? "ring-2 ring-cobalt/60" : ""}`}
            >
              <button
                type="button"
                onClick={() => onActive(s.uid)}
                aria-current={active ? "true" : undefined}
                className={`flex w-full cursor-pointer items-start gap-2.5 rounded-lg border p-1.5 text-left transition-colors ${
                  active ? "border-line-strong bg-select" : "border-transparent bg-transparent hover:bg-ink/[0.04]"
                }`}
              >
                <span className="relative aspect-[9/16] w-10 shrink-0 overflow-hidden rounded bg-media">
                  <SceneThumb media={s.media} />
                </span>
                <span className="grid min-w-0 flex-1 gap-0.5">
                  <span className="flex items-center gap-1.5 text-sm font-bold text-ink">
                    Scene {i + 1}
                    {i === 0 && <Chip tone="caption">Hook</Chip>}
                    <span className="ml-auto font-mono text-2xs font-normal text-ink-soft tabular-nums">{lengths[s.uid] ? `${lengths[s.uid].toFixed(1)}s` : ""}</span>
                  </span>
                  <span lang={lang} className="line-clamp-2 text-sm leading-snug text-ink-soft">
                    {s.narration.trim() || <em>No voiceover</em>}
                  </span>
                  {s.on_screen_text.trim() && (
                    <span lang={lang} className="truncate text-2xs font-semibold tracking-wide text-ink-soft/80 uppercase">
                      {s.on_screen_text}
                    </span>
                  )}
                </span>
              </button>
              <div className="absolute right-1 bottom-1 hidden items-center gap-0.5 rounded-md bg-panel shadow-(--shadow-pop) group-focus-within:flex group-hover:flex">
                <IconButton label="Move scene up" onClick={() => onMove(i, -1)} disabled={i === 0}>
                  <ArrowUp className="size-3.5" />
                </IconButton>
                <IconButton label="Move scene down" onClick={() => onMove(i, 1)} disabled={i === scenes.length - 1}>
                  <ArrowDown className="size-3.5" />
                </IconButton>
                <IconButton label="Remove scene" tone="danger" onClick={() => onRemove(i)} disabled={scenes.length === 1}>
                  <Trash2 className="size-3.5" />
                </IconButton>
              </div>
            </li>
          );
        })}
      </ol>
      <Button size="sm" variant="secondary" icon={<Plus className="size-3.5" />} onClick={onAdd} className="border-dashed">
        Add scene
      </Button>
    </div>
  );
}

/** A side panel folded to a slim rail: its tabs as icons (each opens the panel on that tab), and a button to open it. */
function PanelRail<T extends string>({
  side,
  label,
  items,
  onOpen,
}: {
  side: "left" | "right";
  label: string;
  items: { value: T; label: string; icon: ReactNode }[];
  onOpen: (tab: T) => void;
}) {
  return (
    <nav aria-label={`${label} (hidden)`} className={`flex w-11 shrink-0 flex-col items-center gap-1 bg-panel py-1 ${side === "left" ? "border-r" : "border-l"} border-line`}>
      <IconButton label={`Show the ${label.toLowerCase()} panel`} onClick={() => onOpen(items[0].value)}>
        {side === "left" ? <PanelLeftOpen className="size-4" /> : <PanelRightOpen className="size-4" />}
      </IconButton>
      {items.map((it) => (
        <IconButton key={it.value} label={it.label} onClick={() => onOpen(it.value)}>
          {it.icon}
        </IconButton>
      ))}
    </nav>
  );
}

/** Every footage file the draft uses (main clips, bottom clips of split scenes, B-roll), each with where it's used:
 *  click a use to select that scene or clip. */
function MediaBin({
  scenes,
  activeUid,
  activeItem,
  onActive,
  onSelectItem,
}: {
  scenes: DraftScene[];
  activeUid: string | null;
  activeItem: ItemRef | null;
  onActive: (uid: string) => void;
  onSelectItem: (item: ItemRef) => void;
}) {
  type Use = { label: string; uid: string; item?: ItemRef };
  const files = new Map<string, Use[]>();
  const add = (media: string | undefined, use: Use) => media && files.set(media, [...(files.get(media) ?? []), use]);
  scenes.forEach((s, i) => {
    add(s.media, { label: `Scene ${i + 1}`, uid: s.uid });
    if (s.layout === "split") add(s.media2, { label: `Scene ${i + 1} · bottom`, uid: s.uid });
    (s.broll ?? []).forEach((b, k) => add(b.media, { label: `Scene ${i + 1} · B-roll ${k + 1}`, uid: s.uid, item: { uid: s.uid, list: "broll", k } }));
  });
  if (!files.size)
    return (
      <p className="m-0 p-3 text-sm text-ink-soft">
        No footage picked yet. Pick it for a scene in the Scene inspector, or let the Director tab find footage for the whole video.
      </p>
    );
  return (
    <ul aria-label="Footage in this video" className="m-0 grid list-none gap-1 p-2">
      {[...files].map(([media, uses]) => (
        <li key={media} className="flex items-start gap-2.5 rounded-lg p-1.5">
          <span className="relative aspect-[9/16] w-10 shrink-0 overflow-hidden rounded bg-media">
            <SceneThumb media={media} />
          </span>
          <span className="grid min-w-0 flex-1 gap-1">
            <span className="truncate text-sm font-semibold text-ink" title={media}>
              {media.split(/[\/]/).pop()}
            </span>
            <span className="flex flex-wrap gap-1">
              {uses.map((u) => {
                const on = u.item
                  ? activeItem?.uid === u.uid && activeItem.list === u.item.list && activeItem.k === u.item.k
                  : u.uid === activeUid && !activeItem;
                return (
                  <button
                    key={u.label}
                    type="button"
                    aria-pressed={on}
                    onClick={() => (u.item ? onSelectItem(u.item) : onActive(u.uid))}
                    className={`cursor-pointer rounded border px-1.5 py-0.5 text-2xs font-semibold ${
                      on ? "border-line-strong bg-select text-ink" : "border-line bg-transparent text-ink-soft hover:text-ink"
                    }`}
                  >
                    {u.label}
                  </button>
                );
              })}
            </span>
          </span>
        </li>
      ))}
    </ul>
  );
}
