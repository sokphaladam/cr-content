"use client";

import { ArrowLeftToLine, ChevronDown, Maximize2, ChevronUp, Copy, Eye, EyeOff, Keyboard, Lock, LockOpen, Plus, Scissors, Trash2, ZoomIn, ZoomOut } from "lucide-react";
import { memo, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent, type ReactNode, type RefObject } from "react";
import { api, fileUrl, takeOf, TRANSITIONS, type Clip, type TrackName, type TrackState } from "@/lib/api";
import { captionBlocks, duplicateIn, makeClip, moveTo, nudge, pasteAt, replace, rippleDelete, snap, SNAP_PX, snapTargets, splitAt, trackOf, trimEnd, trimStart } from "@/lib/clips";
import { houseProps, templateDefaults } from "@/lib/templates";
import { soundLength, useCatalog } from "./ClipInspector";
import { isImagePath, langCode } from "@/lib/format";
import { cutBefore, usePlayhead, type DraftTimeline, type Segment } from "@/lib/useDraftTimeline";
import type { ItemRef } from "./LivePreview";
import type { DraftScene } from "./SceneCard";
import type { Draft, OtherLanguage } from "./Storyboard";
import { Button, IconButton } from "./ui";

type Strip = { duration: number; frames: number; sprite: string };
type Peaks = { rate: number; peaks: number[] };
const VIDEO_H = 52;
const MIN_PPS = 2; // low enough to fit an 8-minute documentary on screen

/** What a pointer drag on the timeline is doing. */
type Drag =
  | { kind: "scrub" }
  | { kind: "slip"; uid: string; x: number; from: number; max: number }
  | { kind: "scene"; uid: string; x: number; over: number }
  | { kind: "item"; uid: string; list: "broll" | "texts"; k: number; x: number; at: number; duration: number; edge: boolean; max: number }
  | { kind: "clip"; id: string; mode: "move" | "start" | "end"; x: number; orig: Clip; moved: boolean };

// copied graphics / sounds, kept while the app is open: paste them into this draft or another one
let clipboard: Clip[] = [];

const SHORTCUTS: [string, string][] = [
  ["Space or K", "Play / pause"],
  ["J / L", "Back / forward 1 s"],
  ["Click", "Select a graphic or sound"],
  ["Shift or Ctrl + click", "Add or remove it from the selection"],
  ["Ctrl + A", "Select every graphic and sound"],
  ["Esc", "Select only the main clip again"],
  ["Ctrl + C / Ctrl + V", "Copy / paste at the playhead (works across drafts)"],
  ["Ctrl + D", "Duplicate"],
  ["S", "Split at the playhead (no clip selected: split the scene there)"],
  ["Q / W", "Trim the start / end to the playhead"],
  ["Ctrl + scroll", "Zoom the timeline"],
  ["← / →", "Nudge 0.1 s (Shift: 1 s)"],
  ["Delete", "Delete the selection"],
  ["Shift + Delete", "Ripple delete: later clips on the lane slide left to close the gap"],
  ["Ctrl + Z / Ctrl + Y", "Undo / redo"],
  ["?", "Show this list"],
];

/** Filmstrips and waveforms, fetched once per clip / voiceover. */
function useCache<T>(keys: string[], load: (key: string) => Promise<T>) {
  const [items, setItems] = useState<Record<string, T | null>>({});
  // asked once each: a result arriving changes `missing`, and re-asking the rest then (as this used to) sent a
  // 70-scene video's filmstrips ~130 times each, keeping the engine too busy to serve the voiceover
  const asked = useRef(new Set<string>());
  const missingKey = keys.filter((k) => !(k in items)).join("|");
  useEffect(() => {
    for (const key of missingKey.split("|")) {
      if (!key || asked.current.has(key)) continue;
      asked.current.add(key);
      load(key)
        .then((v) => setItems((all) => ({ ...all, [key]: v })))
        .catch(() => setItems((all) => ({ ...all, [key]: null })));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- missingKey captures the keys to load
  }, [missingKey]);
  return items;
}

// memo: a long video's waveforms are ~50 values a second of voice each; rebuilt only when their scene's audio,
// cuts or the zoom change, not on every playhead frame or unrelated edit
const sameWave = (a: { seg: Segment; peaks: Peaks; pps: number }, b: { seg: Segment; peaks: Peaks; pps: number }) =>
  a.peaks === b.peaks && a.pps === b.pps && a.seg.length === b.seg.length && (a.seg.cuts === b.seg.cuts || (!a.seg.cuts.length && !b.seg.cuts.length));
const Waveform = memo(function Waveform({ seg, peaks, pps }: { seg: Segment; peaks: Peaks; pps: number }) {
  const bars: string[] = [];
  const every = Math.max(1, Math.round(peaks.rate / Math.min(pps, peaks.rate))); // about one bar per pixel
  for (let i = 0; i < peaks.peaks.length; i += every) {
    const t = i / peaks.rate;
    if (seg.cuts.some(([a, b]) => t >= a && t < b)) continue;
    const x = (t - cutBefore(seg.cuts, t)) * pps;
    const h = Math.max(1, peaks.peaks[i] * 26);
    bars.push(`M${x.toFixed(1)} ${15 - h / 2}v${h}`);
  }
  return (
    <svg aria-hidden className="absolute inset-y-0 left-0 h-full" width={seg.length * pps} viewBox={`0 0 ${seg.length * pps} 30`} preserveAspectRatio="none">
      <path d={bars.join("")} stroke="currentColor" strokeWidth={1} strokeLinecap="round" />
    </svg>
  );
}, sameWave);

/** A sound clip's waveform: the trimmed part of its file. */
const ClipWave = memo(function ClipWave({ c, peaks, pps }: { c: Clip; peaks: Peaks; pps: number }) {
  const bars: string[] = [];
  const every = Math.max(1, Math.round(peaks.rate / Math.min(pps, peaks.rate)));
  const from = Math.floor(c.source_in * peaks.rate);
  const to = Math.min(peaks.peaks.length, Math.ceil((c.source_in + c.duration) * peaks.rate));
  for (let i = from; i < to; i += every) {
    const h = Math.max(1, Math.min(peaks.peaks[i] * c.gain, 1) * 10);
    bars.push(`M${((i / peaks.rate - c.source_in) * pps).toFixed(1)} ${12 - h}v${h * 2}`);
  }
  return (
    <svg aria-hidden className="pointer-events-none absolute inset-y-0 left-0 h-full opacity-60" width={c.duration * pps} viewBox={`0 0 ${c.duration * pps} 24`} preserveAspectRatio="none">
      <path d={bars.join("")} stroke="currentColor" strokeWidth={1} />
    </svg>
  );
});

/** A small toggle in a lane's header (mute, solo, lock, hide). */
function LaneToggle({ on, label, onClick, children }: { on: boolean; label: string; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-pressed={on}
      aria-label={label}
      title={label}
      onClick={onClick}
      className={`grid h-5 min-w-5 cursor-pointer place-items-center rounded px-0.5 text-2xs font-bold ${on ? "bg-cobalt/25 text-ink" : "bg-transparent text-ink-soft hover:bg-ink/10"}`}
    >
      {children}
    </button>
  );
}

const HIDDEN_ROWS = "timeline-hidden-rows";
type LangRow = "texts" | "headline" | "captions" | "voice"; // the rows each language has its own of

const LANES: Record<TrackName, string> ={ voice: "Voice", music: "Music", graphics: "Graphics", sfx: "Sounds" };

/**
 * The draft on a time axis: scene blocks with filmstrips of their footage, cutaways and text, the voiceover's
 * waveform and the playhead. Click to jump there; drag a block's left edge to start its footage later in the clip,
 * drag a block to reorder scenes, drag B-roll and text to retime them (their right edge changes how long they last).
 */
export function Timeline({
  draft,
  setDraft,
  timeline,
  other = null,
  onActive,
  activeUid,
  activeItem = null,
  onSelectItem,
  activeClip = null,
  onSelectClip,
}: {
  draft: Draft;
  setDraft: (update: (d: Draft) => Draft) => void;
  timeline: DraftTimeline;
  other?: OtherLanguage | null; // a two-language draft's other language: its rows, lined up scene by scene
  onActive: (uid: string) => void;
  activeUid: string | null;
  activeItem?: ItemRef | null;
  onSelectItem?: (item: ItemRef) => void; // a click (not a drag) or Enter on a B-roll / text clip
  activeClip?: string | null; // the selected graphic / sound clip
  onSelectClip?: (id: string, seek: boolean) => void; // seek: also move the playhead to it (a click, not a drag)
}) {
  const [open, setOpen] = useState(true);
  const [pps, setPps] = useState(40); // pixels per second
  const [drag, setDrag] = useState<Drag | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const { segments, total } = timeline;
  const shown = segments.filter((s) => s.length > 0);

  const activate = timeline.activate;
  useEffect(() => {
    if (open) activate();
  }, [open, activate]);

  const strips = useCache<Strip>([...new Set(shown.flatMap((s) => [s.footage, ...(s.scene.broll ?? []).map((b) => b.media)]).filter((p): p is string => !!p))], api.filmstrip);
  const waves = useCache<Peaks>([...shown, ...(other?.segments ?? [])].flatMap((s) => (s.voice ? [takeOf(s.voice)] : [])), api.voiceoverPeaks);
  // a two-language draft: rows (like "voice:km") put out of sight; only the view, the video keeps them
  const [hiddenRows, setHiddenRows] = useState<string[]>(() => (localStorage.getItem(HIDDEN_ROWS) || "").split(",").filter(Boolean));
  const hideRows = (rows: string[]) => {
    setHiddenRows(rows);
    localStorage.setItem(HIDDEN_ROWS, rows.join(","));
  };
  const hasRow = (row: LangRow, lang: string) => !other || !hiddenRows.includes(`${row}:${lang}`);
  const langTools = (row: LangRow, label: string, lang: string) =>
    other && (
      <>
        <span lang={lang} className="shrink-0 rounded bg-ink/[0.06] px-1 leading-4 font-semibold text-ink-soft">{langCode(lang)}</span>
        <LaneToggle on={false} label={`Hide the ${lang === "km" ? "Khmer" : "English"} ${label.toLowerCase()} row (it stays in the video)`} onClick={() => hideRows([...hiddenRows, `${row}:${lang}`])}>
          <Eye className="size-3" />
        </LaneToggle>
      </>
    );
  /** The names of a row's two languages, the one being edited first. */
  const langHeads = (row: LangRow, label: string, height = "h-5") =>
    [draft.lang, ...(other ? [other.draft.lang] : [])].filter((l) => hasRow(row, l)).map((l) => (
      <div key={l} className={`mt-1 flex items-center gap-1 pr-1 font-semibold text-ink-soft ${height}`}>
        <span className="min-w-0 flex-1 truncate">{label}</span>
        {langTools(row, label, l)}
      </div>
    ));
  /** The other language's row: each scene's part squeezed or stretched into this language's scene. */
  const otherRow = (row: LangRow, draw: (o: Segment, seg: Segment, scale: number) => ReactNode, height = "h-5") =>
    other && hasRow(row, other.draft.lang) && (
      <div lang={other.draft.lang} className={`relative mt-1 opacity-60 ${height}`} title={`${langCode(other.draft.lang)}: switch to it above to edit`}>
        {shown.map((seg) => {
          const o = other.segments[seg.index];
          return o && o.length > 0 ? (
            <div key={seg.scene.uid} className="absolute top-0 h-full overflow-hidden" style={{ left: seg.start * pps, width: Math.max(seg.length * pps - 2, 4) }}
              onPointerDown={(e) => e.button === 0 && onActive(seg.scene.uid)}>
              {draw(o, seg, (seg.length / o.length) * pps)}
            </div>
          ) : null;
        })}
      </div>
    );
  const cat = useCatalog();
  const clips = draft.clips ?? [];
  const tracks = draft.tracks ?? {};
  const sfxWaves = useCache<Peaks>([...new Set(clips.filter((c) => c.track === "sfx" && c.sound).map((c) => c.sound))], api.sfxPeaks);
  const setClips = (f: (cs: Clip[]) => Clip[]) => setDraft((d) => ({ ...d, clips: f(d.clips ?? []) }));
  const setTrack = (name: TrackName, patch: Partial<TrackState>) =>
    setDraft((d) => ({ ...d, tracks: { ...d.tracks, [name]: { ...trackOf(d.tracks, name), ...patch } } }));
  // where clip edges stick: the playhead, scene cuts and every spoken word's start
  const marks = [
    timeline.now,
    ...shown.flatMap((s) => [s.start, s.start + s.length]),
    ...shown.flatMap((s) =>
      (s.voice?.words ?? []).filter((w) => !s.cuts.some(([a, b]) => w.start >= a && w.start < b)).map((w) => s.start + w.start - cutBefore(s.cuts, w.start)),
    ),
  ];
  const sel = clips.find((c) => c.id === activeClip) ?? null;
  const selLocked = !sel || trackOf(tracks, sel.track).locked;
  // more clips selected along with the main one (Shift / Ctrl + click): delete, nudge and copy act on all of them
  const [picked, setPicked] = useState<string[]>([]);
  const [showKeys, setShowKeys] = useState(false);
  const group = clips.filter((c) => c.id === activeClip || picked.includes(c.id));
  const editable = group.filter((c) => !trackOf(tracks, c.track).locked).map((c) => c.id);
  const doSplit = () => {
    if (sel && !selLocked) setClips((cs) => splitAt(cs, sel.id, timeline.now));
  };
  // CapCut's Q / W: cut away the part of the selected clip before / after the playhead
  const doTrim = (side: "start" | "end") => {
    if (!sel || selLocked || timeline.now <= sel.start || timeline.now >= sel.start + sel.duration) return;
    const next = side === "start" ? trimStart(sel, timeline.now) : trimEnd(sel, timeline.now);
    setClips((cs) => replace(cs, sel.id, () => [next]));
  };
  // CapCut's split on the main track: the scene under the playhead becomes two in the pause before the word there.
  // Each half keeps its piece of the same voiceover (the second plays it with the first's part cut out, the long
  // video's save cuts the file: editor._split_voice) and the footage carries on where the first half stops.
  const splitHere = () => {
    const seg = segments[timeline.pos.i];
    const v = seg?.voice;
    if (!seg || !v) return null;
    const said = v.words.filter((w) => !seg.cuts.some(([a, b]) => w.start >= a && w.start < b));
    const k = said.findIndex((w) => (w.start + w.end) / 2 >= timeline.pos.t); // the first word of the second half
    const last = said[said.length - 1];
    if (k < 0 && last && timeline.pos.t > last.end + 0.05 && timeline.pos.t < v.duration - 0.2) {
      // in the silence after the last word: the second half is that silence (a silent scene, e.g. to delete it)
      const cut = Math.round(timeline.pos.t * 1000) / 1000;
      return { seg, v, c: seg.scene.narration.length, head: seg.scene.narration, tail: "", cut, split: cut - cutBefore(seg.cuts, cut) + timeline.pad };
    }
    const c = k > 0 ? said[k].at?.[0] : undefined; // where it starts in the narration
    if (c === undefined) return null;
    const head = seg.scene.narration.slice(0, c).trim();
    const tail = seg.scene.narration.slice(c).trim();
    if (!head || !tail) return null;
    const cut = Math.round(((said[k - 1].end + said[k].start) / 2) * 1000) / 1000; // in the voiceover's seconds
    return { seg, v, c, head, tail, cut, split: cut - cutBefore(seg.cuts, cut) + timeline.pad }; // split: first half's length
  };
  const doSplitScene = () => {
    const here = splitHere();
    if (!here) return;
    const { seg, v, c, head, tail, cut, split } = here;
    const s = seg.scene;
    const uid2 = `${s.uid}-${Math.random().toString(36).slice(2, 7)}`;
    const valid = s.cuts_key === v.key; // the transcript's cuts belong to this take
    const first: DraftScene = {
      ...s, narration: head,
      cuts: valid ? seg.cuts.filter(([a]) => a < cut).map(([a, b]) => [a, Math.min(b, cut)]) : s.cuts,
      broll: s.broll?.filter((b) => b.at < split).map((b) => ({ ...b, duration: Math.min(b.duration, split - b.at) })),
    };
    const second: DraftScene = {
      ...s, uid: uid2, narration: tail, on_screen_text: "", chapter: undefined, alt: undefined, /* the other language says it all in the first half */ transition: "cut", texts: undefined, sound: undefined,
      ...(tail
        ? { cuts: [[0, cut], ...seg.cuts.filter(([, b]) => b > cut).map(([a, b]): [number, number] => [Math.max(a, cut), b])], cuts_key: v.key }
        : { cuts: undefined, cuts_key: undefined, seconds: Math.round((v.duration - cut + timeline.pad) * 1000) / 1000 }), // + the pause after, as rendered; the long save cuts the file by it
      media_start: (s.media_start ?? 0) + split * (s.speed || 1),
      broll: s.broll?.filter((b) => b.at + b.duration > split).map((b) => ({ ...b, at: Math.max(0, b.at - split), duration: b.duration - Math.max(0, split - b.at), start: (b.start ?? 0) + Math.max(0, split - b.at) * (b.speed || 1) })),
    };
    timeline.adoptVoices({
      [s.uid]: { key: v.key, take: v.take, duration: cut, narration: head, words: v.words.filter((w) => w.start < cut),
        pauses: v.pauses?.filter(([a]) => a < cut).map(([a, b]) => [a, Math.min(b, cut)]) },
      ...(tail && {
        [uid2]: {
          key: v.key, take: v.take, duration: v.duration, narration: tail,
          words: v.words.filter((w) => w.start >= cut).map((w) => ({ ...w, at: w.at && [w.at[0] - c, w.at[1] - c] })),
        },
      }),
    });
    setDraft((d) => {
      const i = d.scenes.findIndex((x) => x.uid === s.uid);
      return i < 0 ? d : { ...d, scenes: [...d.scenes.slice(0, i), first, second, ...d.scenes.slice(i + 1)] };
    });
  };
  const doDuplicate = () => {
    if (!sel || selLocked) return;
    const next = duplicateIn(clips, sel.id);
    setClips(() => next);
    onSelectClip?.(next[next.length - 1].id, false);
  };
  const doDelete = (ripple = false) => {
    if (editable.length) setClips((cs) => (ripple ? rippleDelete(cs, editable) : cs.filter((c) => !editable.includes(c.id))));
    setPicked([]);
  };
  const doCopy = () => {
    if (group.length) clipboard = group.map((c) => ({ ...c, props: { ...c.props } }));
  };
  const doPaste = () => {
    const fits = clipboard.filter((c) => !trackOf(tracks, c.track).locked);
    if (!fits.length) return;
    const [next, ids] = pasteAt(clips, fits, timeline.now);
    setClips(() => next);
    onSelectClip?.(ids[0], false);
    setPicked(ids.slice(1));
  };
  const addClip = (track: Clip["track"]) => {
    if (trackOf(tracks, track).locked) return;
    const first = cat?.sounds.find((x) => !x.ambient) ?? cat?.sounds[0];
    const c =
      track === "sfx"
        ? makeClip(clips, "sfx", timeline.now, { sound: first?.name ?? "", duration: Math.min(1, first?.duration ?? 1) })
        : makeClip(clips, "graphics", timeline.now, {
            template: "KineticTitle",
            template_version: cat?.templates.KineticTitle?.version ?? 0,
            duration: cat?.templates.KineticTitle?.seconds ?? 3,
            props: templateDefaults(cat?.templates.KineticTitle, houseProps(draft)),
          });
    setClips((cs) => [...cs, c]);
    onSelectClip?.(c.id, false);
  };
  // keys for the selected clip (not while typing): Delete, S splits at the playhead, Ctrl+D duplicates, arrows nudge
  const keys = useRef({ doTrim, doSplit, doSplitScene, doDuplicate, doDelete, doCopy, doPaste, sel, selLocked, editable, clips, timeline, open });
  useEffect(() => {
    keys.current = { doTrim, doSplit, doSplitScene, doDuplicate, doDelete, doCopy, doPaste, sel, selLocked, editable, clips, timeline, open };
  });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const k = keys.current;
      const el = e.target as HTMLElement | null;
      if (e.defaultPrevented) return; // the transcript (or another panel) already used this key
      if (el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName))) return; // typing
      const mod = e.ctrlKey || e.metaKey;
      const key = e.key.toLowerCase();
      // the transport works with nothing selected (not on a focused button, where Space presses it)
      if ((key === " " && el?.tagName !== "BUTTON" && !el?.getAttribute("role")) || (key === "k" && !mod)) k.timeline.toggle();
      else if ((key === "j" || key === "l") && !mod) k.timeline.seekTime(Math.max(0, k.timeline.now + (key === "j" ? -1 : 1)));
      else if (key === "?") setShowKeys((s) => !s);
      else if (mod && key === "v" && clipboard.length) k.doPaste();
      else if (mod && key === "a" && k.open && k.clips.length) {
        onSelectClip?.(k.clips[0].id, false);
        setPicked(k.clips.slice(1).map((c) => c.id));
      } else if (key === "s" && !mod && !k.sel) k.doSplitScene();
      else if (!k.sel) return;
      else if (key === "escape") setPicked([]);
      else if (e.key === "Delete" || e.key === "Backspace") k.doDelete(e.shiftKey);
      else if (key === "s" && !mod) k.doSplit();
      else if ((key === "q" || key === "w") && !mod) k.doTrim(key === "q" ? "start" : "end");
      else if (key === "d" && mod) k.doDuplicate();
      else if (key === "c" && mod && !window.getSelection()?.toString()) k.doCopy(); // highlighted text copies as usual
      else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && k.editable.length) {
        const step = (e.shiftKey ? 1 : 0.1) * (e.key === "ArrowLeft" ? -1 : 1);
        setDraft((d) => ({ ...d, clips: nudge(d.clips ?? [], k.editable, step) }));
      } else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setDraft, onSelectClip]);

  function beginClip(e: ReactPointerEvent<HTMLElement>, c: Clip, mode: "move" | "start" | "end") {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    if (e.shiftKey || e.ctrlKey || e.metaKey) {
      // add to / take out of the selection; no drag
      if (!activeClip) onSelectClip?.(c.id, false);
      else if (c.id !== activeClip) setPicked((p) => (p.includes(c.id) ? p.filter((x) => x !== c.id) : [...p, c.id]));
      return;
    }
    if (!picked.includes(c.id)) setPicked([]);
    onSelectClip?.(c.id, false);
    if (trackOf(tracks, c.track).locked) return; // selectable, not editable
    e.currentTarget.setPointerCapture(e.pointerId);
    setDrag({ kind: "clip", id: c.id, mode, x: e.clientX, orig: c, moved: false });
  }

  // Ctrl + wheel zooms around the pointer (native listener: React's wheel handler is passive, so it can't stop page zoom)
  const ppsRef = useRef(pps);
  useEffect(() => {
    ppsRef.current = pps;
  }, [pps]);
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const x = e.clientX - el.getBoundingClientRect().left;
      const t = (x + el.scrollLeft) / ppsRef.current;
      const next = Math.min(200, Math.max(MIN_PPS, ppsRef.current * (e.deltaY < 0 ? 1.2 : 1 / 1.2)));
      setPps(next);
      requestAnimationFrame(() => (el.scrollLeft = Math.max(0, t * next - x)));
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [open]);
  const fit = () => {
    const el = scroller.current;
    if (el) setPps(Math.min(200, Math.max(MIN_PPS, (el.clientWidth - 40) / Math.max(total, 1))));
    if (el) el.scrollLeft = 0;
  };


  const patchScene = (uid: string, patch: (s: DraftScene) => Partial<DraftScene>) =>
    setDraft((d) => ({ ...d, scenes: d.scenes.map((s) => (s.uid === uid ? { ...s, ...patch(s) } : s)) }));

  function timeAt(clientX: number) {
    const el = scroller.current!;
    return Math.max(0, (clientX - el.getBoundingClientRect().left + el.scrollLeft) / pps);
  }

  function begin(e: ReactPointerEvent<HTMLElement>, d: Drag) {
    if (e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.setPointerCapture(e.pointerId);
    setDrag(d);
  }

  function move(e: ReactPointerEvent<HTMLElement>) {
    if (!drag) return;
    if (drag.kind === "scrub") return timeline.seekTime(Math.min(timeAt(e.clientX), total));
    const dt = (e.clientX - drag.x) / pps;
    if (drag.kind === "clip") {
      if (!drag.moved && Math.abs(e.clientX - drag.x) < 4) return; // still a click
      const tol = SNAP_PX / pps;
      const o = drag.orig;
      const targets = snapTargets(clips, o.id, marks);
      const next =
        drag.mode === "move"
          ? moveTo(o, o.start + dt, targets, tol)
          : drag.mode === "start"
            ? trimStart(o, snap(o.start + dt, targets, tol))
            : trimEnd(o, snap(o.start + o.duration + dt, targets, tol), o.track === "sfx" ? soundLength(cat, o.sound) : undefined);
      if (!drag.moved) setDrag({ ...drag, moved: true });
      setClips((cs) => replace(cs, o.id, () => [next]));
    } else if (drag.kind === "slip") {
      patchScene(drag.uid, () => ({ media_start: Math.round(Math.min(Math.max(drag.from + dt, 0), drag.max) * 10) / 10 }));
    } else if (drag.kind === "scene") {
      const t = timeAt(e.clientX);
      const over = segments.findIndex((s) => s.length > 0 && t < s.start + s.length / 2);
      setDrag({ ...drag, over: over < 0 ? segments.length : over });
    } else {
      const round = (v: number) => Math.round(v * 10) / 10;
      patchScene(drag.uid, (s) => ({
        [drag.list]: (s[drag.list] ?? []).map((item, j) =>
          j !== drag.k
            ? item
            : drag.edge
              ? { ...item, ...(drag.list === "broll" && { basis: 0 }), duration: round(Math.min(Math.max(drag.duration + dt, 0.2), drag.max - drag.at)) }
              : { ...item, ...(drag.list === "broll" && { basis: 0 }), at: round(Math.min(Math.max(drag.at + dt, 0), Math.max(drag.max - drag.duration, 0))) },
        ),
      }));
    }
  }

  function end(e: ReactPointerEvent<HTMLElement>) {
    if (!drag) return;
    if (drag.kind === "scene") {
      const from = draft.scenes.findIndex((s) => s.uid === drag.uid);
      let to = drag.over;
      if (Math.abs(e.clientX - drag.x) < 4) onActive(drag.uid); // a click, not a drag
      else if (from >= 0 && to !== from && to !== from + 1) {
        if (to > from) to -= 1;
        setDraft((d) => {
          const scenes = [...d.scenes];
          const [moved] = scenes.splice(from, 1);
          scenes.splice(to, 0, moved);
          return { ...d, scenes };
        });
      }
    } else if (drag.kind === "clip" && !drag.moved) {
      onSelectClip?.(drag.id, true); // a click: jump to it
    } else if (drag.kind === "item" && Math.abs(e.clientX - drag.x) < 4) {
      onSelectItem?.({ uid: drag.uid, list: drag.list, k: drag.k }); // a click, not a drag
    }
    setDrag(null);
  }

  // clips that overlap in time stack in their lane instead of hiding each other (first free row, by start)
  const stacks = Object.fromEntries((["graphics", "sfx"] as const).map((lane) => {
    const ends: number[] = [];
    const row = new Map<string, number>();
    for (const c of clips.filter((x) => x.track === lane).sort((a, b) => a.start - b.start)) {
      let r = ends.findIndex((end) => end <= c.start + 1e-6);
      if (r < 0) r = ends.push(0) - 1;
      ends[r] = c.start + c.duration;
      row.set(c.id, r);
    }
    return [lane, { row, rows: Math.max(1, ends.length) }];
  }));
  const ROW_PX = 24;

  const laneHead = (name: TrackName, cls: string) => {
    const t = trackOf(tracks, name);
    const audio = name !== "graphics";
    const clipLane = name === "graphics" || name === "sfx";
    const label = LANES[name];
    return (
      <div className={`flex items-center gap-0.5 pr-1 ${cls}`}>
        <span className="min-w-0 flex-1 truncate font-semibold text-ink-soft">{label}</span>
        {name === "voice" && langTools("voice", label, draft.lang)}
        {audio && (
          <LaneToggle on={t.mute} label={`Mute ${label.toLowerCase()}`} onClick={() => setTrack(name, { mute: !t.mute })}>
            M
          </LaneToggle>
        )}
        {audio && (
          <LaneToggle on={t.solo} label={`Solo ${label.toLowerCase()} (preview only)`} onClick={() => setTrack(name, { solo: !t.solo })}>
            S
          </LaneToggle>
        )}
        {audio && (
          <input
            type="range"
            min={0}
            max={2}
            step={0.05}
            value={t.volume}
            aria-label={`${label} volume`}
            title={`${label} ${Math.round(t.volume * 100)}%`}
            onChange={(e) => setTrack(name, { volume: Number(e.target.value) })}
            className="w-10 accent-cobalt"
          />
        )}
        {name === "graphics" && (
          <LaneToggle on={t.hidden} label={t.hidden ? "Show the graphics" : "Hide the graphics (left out of the render)"} onClick={() => setTrack(name, { hidden: !t.hidden })}>
            {t.hidden ? <EyeOff className="size-3" /> : <Eye className="size-3" />}
          </LaneToggle>
        )}
        {clipLane && (
          <LaneToggle on={t.locked} label={t.locked ? `Unlock ${label.toLowerCase()}` : `Lock ${label.toLowerCase()}`} onClick={() => setTrack(name, { locked: !t.locked })}>
            {t.locked ? <Lock className="size-3" /> : <LockOpen className="size-3" />}
          </LaneToggle>
        )}
        {clipLane && (
          <LaneToggle on={false} label={name === "graphics" ? "Add a graphic at the playhead" : "Add a sound effect at the playhead"} onClick={() => addClip(name)}>
            <Plus className="size-3" />
          </LaneToggle>
        )}
      </div>
    );
  };
  const width = Math.max(total, 1) * pps + 120;
  const labelEvery = pps >= 60 ? 1 : pps >= 25 ? 5 : pps >= 8 ? 10 : 60;
  const tickEvery = labelEvery === 60 ? 10 : 1; // zoomed far out, a tick a second is just a grey smear
  const ticks = Array.from({ length: Math.floor(total / tickEvery) + 1 }, (_, i) => i * tickEvery);

  return (
    <section aria-label="Timeline" className="shrink-0 border-t border-line bg-panel">
      <div className="flex h-10 items-center gap-2 px-3">
        <Button size="sm" variant="ghost" icon={open ? <ChevronDown className="size-3.5" /> : <ChevronUp className="size-3.5" />} onClick={() => setOpen((o) => !o)}>
          {open ? "Hide timeline" : "Timeline"}
        </Button>
        {open && (
          <>
            {drag?.kind === "slip" && (
              <span className="text-sm text-ink-soft">
                Footage starts {(draft.scenes.find((s) => s.uid === drag.uid)?.media_start ?? 0).toFixed(1)}s into the clip
              </span>
            )}
            {sel && (
              <div role="group" aria-label="Selected clip" className="flex items-center gap-0.5">
                <IconButton label="Split at the playhead (S)" disabled={selLocked} onClick={doSplit}>
                  <Scissors className="size-4" />
                </IconButton>
                <IconButton label="Duplicate (Ctrl+D)" disabled={selLocked} onClick={doDuplicate}>
                  <Copy className="size-4" />
                </IconButton>
                <IconButton label="Delete (Delete key)" tone="danger" disabled={selLocked} onClick={() => doDelete()}>
                  <Trash2 className="size-4" />
                </IconButton>
                <IconButton label="Ripple delete: close the gap (Shift+Delete)" tone="danger" disabled={selLocked} onClick={() => doDelete(true)}>
                  <ArrowLeftToLine className="size-4" />
                </IconButton>
              </div>
            )}
            {!sel && (
              <AtPlayhead timeline={timeline}>
                {() => (
                  <IconButton label="Split the scene at the playhead (S)" disabled={!splitHere()} onClick={doSplitScene}>
                    <Scissors className="size-4" />
                  </IconButton>
                )}
              </AtPlayhead>
            )}
            {group.length > 1 && <span className="text-sm text-ink-soft">{group.length} clips selected</span>}
            <div className="ml-auto flex items-center gap-1">
              {other && hiddenRows.length > 0 && (
                <Button size="sm" variant="ghost" icon={<EyeOff className="size-3.5" />} onClick={() => hideRows([])}>
                  Show {hiddenRows.length} hidden row{hiddenRows.length === 1 ? "" : "s"}
                </Button>
              )}
              <div className="relative">
                <IconButton label="Keyboard shortcuts (?)" aria-expanded={showKeys} onClick={() => setShowKeys((s) => !s)}>
                  <Keyboard className="size-4" />
                </IconButton>
                {showKeys && (
                  <div role="dialog" aria-label="Keyboard shortcuts" className="absolute right-0 bottom-full z-30 mb-2 w-80 rounded-lg border border-line bg-panel p-3 shadow-lg"
                    onKeyDown={(e) => e.key === "Escape" && setShowKeys(false)}>
                    <p className="m-0 mb-2 text-sm font-semibold">Keyboard shortcuts</p>
                    <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
                      {SHORTCUTS.map(([k, what]) => (
                        <div key={k} className="contents">
                          <dt className="font-mono font-semibold whitespace-nowrap">{k}</dt>
                          <dd className="m-0 text-ink-soft">{what}</dd>
                        </div>
                      ))}
                    </dl>
                  </div>
                )}
              </div>
              <IconButton label="Fit the whole video" onClick={fit}>
                <Maximize2 className="size-4" />
              </IconButton>
              <IconButton label="Zoom out" onClick={() => setPps((p) => Math.max(MIN_PPS, p / 1.5))}>
                <ZoomOut className="size-4" />
              </IconButton>
              <input type="range" aria-label="Zoom" min={MIN_PPS} max={200} value={pps} onChange={(e) => setPps(Number(e.target.value))} className="w-24 accent-cobalt" />
              <IconButton label="Zoom in" onClick={() => setPps((p) => Math.min(200, p * 1.5))}>
                <ZoomIn className="size-4" />
              </IconButton>
            </div>
          </>
        )}
      </div>
      {open && (
        <div className="flex">
        {shown.length > 0 && (
          <div role="group" aria-label="Timeline lanes" className="grid w-48 shrink-0 content-start border-r border-line pl-2 text-2xs">
            <div className="h-5" />
            <div className="flex items-center font-semibold text-ink-soft" style={{ height: VIDEO_H }}>Scenes</div>
            <div className="mt-1 flex h-5 items-center font-semibold text-ink-soft">B-roll</div>
            {langHeads("texts", "Text")}
            {langHeads("headline", "Headline")}
            {langHeads("captions", "Captions")}
            <div style={{ height: stacks.graphics.rows * ROW_PX }} className="mt-1">{laneHead("graphics", "h-6")}</div>
            <div style={{ height: stacks.sfx.rows * ROW_PX }} className="mt-1">{laneHead("sfx", "h-6")}</div>
            {hasRow("voice", draft.lang) && laneHead("voice", "mt-1 h-[30px]")}
            {other && hasRow("voice", other.draft.lang) && (
              <div className="mt-1 flex h-[30px] items-center gap-0.5 pr-1">
                <span className="min-w-0 flex-1 truncate font-semibold text-ink-soft">Voice</span>
                {langTools("voice", "Voice", other.draft.lang)}
              </div>
            )}
            {laneHead("music", "mt-1 h-5")}
          </div>
        )}
        <div
          ref={scroller}
          className="relative min-w-0 flex-1 overflow-x-auto overflow-y-hidden px-0 pb-2 select-none"
          onPointerDown={(e) => {
            if (e.button === 0 && e.target === e.currentTarget) timeline.seekTime(timeAt(e.clientX));
          }}
        >
          {!shown.length ? (
            <p className="m-0 px-3 py-6 text-base text-ink-soft">{timeline.loading ? timeline.voiceStatus || "Making the voiceover…" : "Write a voiceover to see the timeline."}</p>
          ) : (
            <div
              className="relative"
              style={{ width }}
              onPointerMove={move}
              onPointerUp={end}
              onPointerDown={(e) => e.button === 0 && e.target === e.currentTarget && timeline.seekTime(timeAt(e.clientX))}
            >
              {/* ruler */}
              <div
                className="relative h-5 cursor-ew-resize"
                title="Click or drag to move the playhead"
                onPointerDown={(e) => {
                  timeline.seekTime(timeAt(e.clientX));
                  begin(e, { kind: "scrub" });
                }}
              >
                {ticks.map((s) => (
                  <span key={s} className="absolute top-0 h-full border-l border-line" style={{ left: s * pps, height: s % labelEvery ? 6 : 12 }}>
                    {s % labelEvery === 0 && <span className="absolute top-0 left-1 font-mono text-2xs text-ink-soft">{s}</span>}
                  </span>
                ))}
              </div>

              {/* video */}
              <div className="relative" style={{ height: VIDEO_H }}>
                {shown.map((seg) => {
                  const s = seg.scene;
                  const strip = seg.footage ? strips[seg.footage] : null;
                  const photo = seg.footage && isImagePath(seg.footage);
                  const speed = s.layout === "split" ? 1 : s.speed || 1;
                  const frameW = strip && strip.duration ? (pps * strip.duration) / strip.frames / speed : 0; // faster footage packs more frames in
                  const dragged = drag?.kind === "scene" && drag.uid === s.uid;
                  return (
                    <div
                      key={s.uid}
                      role="button"
                      tabIndex={0}
                      aria-label={`Scene ${seg.index + 1}, ${seg.length.toFixed(1)} seconds. Drag to reorder.`}
                      onKeyDown={(e) => e.key === "Enter" && onActive(s.uid)}
                      onPointerDown={(e) => begin(e, { kind: "scene", uid: s.uid, x: e.clientX, over: seg.index })}
                      className={`absolute top-0 h-full cursor-grab overflow-hidden rounded-md border-2 bg-[#222b3b] ${
                        s.uid === activeUid ? "border-ink" : "border-panel"
                      } ${dragged ? "opacity-60" : ""}`}
                      style={{
                        left: seg.start * pps,
                        width: Math.max(seg.length * pps - 2, 4),
                        backgroundImage: strip ? `url('${fileUrl(strip.sprite)}')` : undefined,
                        backgroundSize: photo ? "auto 100%" : frameW ? `${frameW * strip!.frames}px 100%` : undefined,
                        backgroundRepeat: "repeat-x",
                        backgroundPositionX: frameW ? -((s.media_start ?? 0) * pps) / speed : 0,
                      }}
                    >
                      <span className="pointer-events-none absolute top-1 left-2 rounded bg-black/60 px-1 text-2xs font-semibold text-white">
                        {seg.index + 1}
                        {s.layout && s.layout !== "fill" ? ` · ${s.layout === "fit" ? "Fit" : "Split"}` : ""}
                        {speed !== 1 ? ` · ${speed}x` : ""}
                        {/* what the render adds that has no lane of its own: the cut into the scene, its sound, its effects */}
                        {seg.index > 0 && s.transition && s.transition !== "cut" ? ` · ${TRANSITIONS.find((x) => x.value === s.transition)?.label ?? s.transition} cut` : ""}
                        {s.sound ? ` · ♪ ${s.sound}` : ""}
                        {s.effects?.length ? ` · ✦ ${s.effects.join(", ")}` : ""}
                      </span>
                      {seg.footage && !photo && (
                        <span
                          role="slider"
                          aria-label="Where the footage starts in the clip"
                          aria-valuenow={s.media_start ?? 0}
                          title="Drag to start the footage later in the clip"
                          onPointerDown={(e) => begin(e, { kind: "slip", uid: s.uid, x: e.clientX, from: s.media_start ?? 0, max: Math.max((strip?.duration ?? 0) - 0.5, 0) })}
                          className="absolute inset-y-0 left-0 w-2 cursor-ew-resize bg-white/80 hover:bg-caption"
                        />
                      )}
                    </div>
                  );
                })}
                {drag?.kind === "scene" && (
                  <span
                    className="pointer-events-none absolute -top-1 h-[calc(100%+8px)] w-0.5 bg-cobalt"
                    style={{ left: (drag.over < segments.length ? segments[drag.over].start : total) * pps - 1 }}
                  />
                )}
              </div>

              {/* B-roll and text */}
              {(["broll", "texts"] as const).filter((list) => list === "broll" || hasRow("texts", draft.lang)).map((list) => (
                <div key={list} className="relative mt-1 h-5">
                  {shown.flatMap((seg) =>
                    (seg.scene[list] ?? []).map((item, k) => {
                      const selected = activeItem?.uid === seg.scene.uid && activeItem.list === list && activeItem.k === k;
                      return (
                      <div
                        key={`${seg.scene.uid}-${k}`}
                        role="button"
                        tabIndex={0}
                        aria-pressed={selected}
                        aria-label={`Scene ${seg.index + 1}, ${list === "broll" ? `B-roll ${k + 1}` : `text “${"text" in item ? item.text : ""}”`}, from ${item.at.toFixed(1)} s for ${item.duration.toFixed(1)} s`}
                        onKeyDown={(e) => {
                          if (e.key !== "Enter" && e.key !== " ") return;
                          e.preventDefault();
                          onSelectItem?.({ uid: seg.scene.uid, list, k });
                        }}
                        title={list === "broll" ? "B-roll: click to select, drag to move, drag the right edge to change its length" : `Text “${"text" in item ? item.text : ""}”: click to select, drag to move`}
                        onPointerDown={(e) =>
                          begin(e, { kind: "item", uid: seg.scene.uid, list, k, x: e.clientX, at: item.at, duration: item.duration, edge: false, max: seg.length })
                        }
                        className={`absolute top-0 h-full cursor-grab overflow-hidden rounded px-1.5 text-2xs leading-5 font-semibold whitespace-nowrap ${
                          list === "broll" ? "bg-cobalt/80 text-white" : "bg-caption text-media"
                        } ${selected ? "z-10 outline-2 outline-offset-1 outline-ink" : ""}`}
                        style={{ left: (seg.start + item.at) * pps, width: Math.max(item.duration * pps, 6) }}
                      >
                        {list === "broll" ? "B-roll" : "text" in item ? item.text || "Text" : ""}
                        <span
                          onPointerDown={(e) =>
                            begin(e, { kind: "item", uid: seg.scene.uid, list, k, x: e.clientX, at: item.at, duration: item.duration, edge: true, max: seg.length })
                          }
                          className="absolute inset-y-0 right-0 w-1.5 cursor-ew-resize bg-black/25"
                        />
                      </div>
                      );
                    }),
                  )}
                </div>
              ))}

              {otherRow("texts", (o, seg, scale) =>
                other!.draft.scenes[seg.index]?.texts?.filter((t) => t.text.trim()).map((t, k) => (
                  <span key={k} className="absolute top-0 h-full overflow-hidden rounded bg-caption px-1.5 text-2xs leading-5 font-semibold whitespace-nowrap text-media" style={{ left: t.at * scale, width: Math.max(t.duration * scale, 6) }}>
                    {t.text}
                  </span>
                )),
              )}

              {/* the headline (scene.on_screen_text) for its whole scene; click to edit that scene */}
              {hasRow("headline", draft.lang) && <div className="relative mt-1 h-5">
                {shown.filter((seg) => seg.scene.on_screen_text?.trim()).map((seg) => (
                  <button
                    key={seg.scene.uid}
                    type="button"
                    title={`Headline “${seg.scene.on_screen_text}”: click to edit it in scene ${seg.index + 1}`}
                    onClick={() => {
                      onActive(seg.scene.uid);
                      timeline.seekTime(seg.start);
                    }}
                    className="absolute top-0 h-full overflow-hidden rounded bg-[#d97706]/85 px-1.5 text-left text-2xs leading-5 font-semibold whitespace-nowrap text-white"
                    style={{ left: seg.start * pps, width: Math.max(seg.length * pps - 2, 6) }}
                  >
                    {seg.scene.on_screen_text}
                  </button>
                ))}
              </div>}
              {otherRow("headline", (o) => o.scene.on_screen_text?.trim() && (
                <span className="block h-full overflow-hidden rounded bg-[#d97706]/85 px-1.5 text-2xs leading-5 font-semibold whitespace-nowrap text-white">{o.scene.on_screen_text}</span>
              ))}

              {/* the spoken captions, grouped as the preview and render show them; click to jump there */}
              {hasRow("captions", draft.lang) && <div className="relative mt-1 h-5">
                {shown.flatMap((seg) => captionBlocks(seg, draft.captions?.words || (draft.lang === "km" ? 1 : 3)).map((b, g) => (
                  <button
                    key={`${seg.scene.uid}-${g}`}
                    type="button"
                    title={`Caption “${b.text}”: click to jump there`}
                    onClick={() => timeline.seekTime(b.start)}
                    className="absolute top-0 h-full overflow-hidden rounded-sm border-r border-panel bg-ink/15 px-1 text-left text-2xs leading-5 whitespace-nowrap text-ink"
                    style={{ left: b.start * pps, width: Math.max((b.end - b.start) * pps, 4) }}
                  >
                    {b.text}
                  </button>
                )))}
              </div>}
              {otherRow("captions", (o, _seg, scale) =>
                captionBlocks(o, other!.draft.captions?.words || (other!.draft.lang === "km" ? 1 : 3)).map((b, g) => (
                  <span key={g} className="absolute top-0 h-full overflow-hidden rounded-sm border-r border-panel bg-ink/15 px-1 text-2xs leading-5 whitespace-nowrap text-ink" style={{ left: (b.start - o.start) * scale, width: Math.max((b.end - b.start) * scale, 4) }}>
                    {b.text}
                  </span>
                )),
              )}

              {/* graphics and sound effects: clips on the video's own clock */}
              {(["graphics", "sfx"] as const).map((lane) => {
                const t = trackOf(tracks, lane);
                return (
                  <div key={lane} className="relative mt-1" style={{ height: stacks[lane].rows * ROW_PX }}>
                    {clips
                      .filter((c) => c.track === lane)
                      .map((c) => {
                        const selected = c.id === activeClip || picked.includes(c.id);
                        const main = c.props.text ?? c.props.title ?? c.props.label ?? c.props.shown ?? c.props.place ?? c.props.left_label ?? ([c.props.kind, c.props.source].filter(Boolean).join(": ") || undefined);
                        const label = lane === "sfx" ? cat?.sounds.find((x) => x.name === c.sound)?.label ?? (c.sound || "No sound") : `${cat?.templates[c.template]?.label ?? (c.template || "Graphic")}${main ? ` · ${main}` : ""}`;
                        const wave = lane === "sfx" ? sfxWaves[c.sound] : null;
                        return (
                          <div
                            key={c.id}
                            role="button"
                            tabIndex={0}
                            aria-pressed={selected}
                            aria-label={`${lane === "sfx" ? "Sound" : "Graphic"} ${label}, from ${c.start.toFixed(1)} s for ${c.duration.toFixed(1)} s${t.locked ? ", locked" : ""}`}
                            title={`${label}\n${t.locked ? "This lane is locked" : "Click to select, drag to move, drag an edge to trim. S splits it at the playhead, Delete removes it."}`}
                            onKeyDown={(e) => {
                              if (e.key !== "Enter" && e.key !== " ") return;
                              e.preventDefault();
                              onSelectClip?.(c.id, true);
                            }}
                            onPointerDown={(e) => beginClip(e, c, "move")}
                            className={`absolute h-6 overflow-hidden rounded text-2xs leading-6 font-semibold whitespace-nowrap ${
                              lane === "sfx" ? "bg-ok/75 text-media" : "bg-[#7c3aed]/85 text-white"
                            } ${t.locked ? "cursor-default" : "cursor-grab"} ${lane === "graphics" && t.hidden ? "opacity-40" : ""} ${
                              selected ? "z-10 outline-2 outline-offset-1 outline-ink" : ""
                            }`}
                            style={{ left: c.start * pps, width: Math.max(c.duration * pps, 6), top: (stacks[lane].row.get(c.id) ?? 0) * ROW_PX }}
                          >
                            {wave && <ClipWave c={c} peaks={wave} pps={pps} />}
                            {c.fade_in > 0 && <span aria-hidden className="pointer-events-none absolute inset-y-0 left-0 bg-gradient-to-r from-black/45 to-transparent" style={{ width: c.fade_in * pps }} />}
                            {c.fade_out > 0 && <span aria-hidden className="pointer-events-none absolute inset-y-0 right-0 bg-gradient-to-l from-black/45 to-transparent" style={{ width: c.fade_out * pps }} />}
                            <span className="pointer-events-none relative px-1.5">{label}</span>
                            {!t.locked && (
                              <>
                                <span aria-hidden onPointerDown={(e) => beginClip(e, c, "start")} className="absolute inset-y-0 left-0 w-1.5 cursor-ew-resize bg-black/25" />
                                <span aria-hidden onPointerDown={(e) => beginClip(e, c, "end")} className="absolute inset-y-0 right-0 w-1.5 cursor-ew-resize bg-black/25" />
                              </>
                            )}
                          </div>
                        );
                      })}
                  </div>
                );
              })}

              {/* voice */}
              {hasRow("voice", draft.lang) && <div className="relative mt-1 h-[30px] text-cobalt/70">
                {shown.map((seg) => {
                  const peaks = seg.voice ? waves[takeOf(seg.voice)] : null;
                  return (
                    <div
                      key={seg.scene.uid}
                      onPointerDown={(e) => e.button === 0 && onActive(seg.scene.uid)}
                      title={`Scene ${seg.index + 1} voiceover: click to select the scene`}
                      className={`absolute top-0 h-full cursor-pointer overflow-hidden rounded ${seg.scene.uid === activeUid ? "bg-cobalt/[0.16]" : "bg-cobalt/[0.06]"}`}
                      style={{ left: seg.start * pps, width: Math.max(seg.length * pps - 2, 4) }}
                    >
                      {peaks && <Waveform seg={seg} peaks={peaks} pps={pps} />}
                    </div>
                  );
                })}
              </div>}
              {otherRow("voice", (o, _seg, scale) => {
                const peaks = o.voice ? waves[takeOf(o.voice)] : null;
                return <div className="h-full rounded bg-cobalt/[0.06] text-cobalt/70">{peaks && <Waveform seg={o} peaks={peaks} pps={scale} />}</div>;
              }, "h-[30px]")}

              {/* music: the background track under the whole video */}
              <div className="relative mt-1 h-5">
                <div
                  className={`absolute top-0 h-full truncate rounded px-1.5 text-2xs leading-5 font-semibold text-ink-soft ${trackOf(tracks, "music").mute ? "bg-ink/[0.03] line-through" : "bg-ink/[0.08]"}`}
                  style={{ left: 0, width: Math.max(total * pps - 2, 4) }}
                >
                  {draft.music === "none" ? "No music" : draft.music || "Music picked at render"}
                </div>
              </div>

              {/* playhead */}
              <Playhead timeline={timeline} pps={pps} scroller={scroller} />
            </div>
          )}
        </div>
        </div>
      )}
    </section>
  );
}

/** Draws `children` from the live playhead: only this part redraws as it moves, not the whole timeline. */
function AtPlayhead({ timeline, children }: { timeline: DraftTimeline; children: (t: DraftTimeline) => ReactNode }) {
  return <>{children(usePlayhead(timeline))}</>;
}

/** The playhead line; keeps itself in view while playing. */
function Playhead({ timeline, pps, scroller }: { timeline: DraftTimeline; pps: number; scroller: RefObject<HTMLDivElement | null> }) {
  const { now, playing } = usePlayhead(timeline);
  useEffect(() => {
    const el = scroller.current;
    if (!el || !playing) return;
    const x = now * pps;
    if (x < el.scrollLeft || x > el.scrollLeft + el.clientWidth - 40) el.scrollTo({ left: Math.max(0, x - 80) });
  }, [now, pps, playing, scroller]);
  return (
    <span className="pointer-events-none absolute top-0 bottom-0 w-0.5 bg-danger" style={{ left: now * pps }}>
      <span aria-hidden className="absolute -top-0.5 -left-[5px] size-3 rotate-45 rounded-sm bg-danger" />
    </span>
  );
}
