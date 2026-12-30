import type { Clip, Scene, TrackName, TrackState } from "./api";

/** The timeline's global clips (graphics, sound effects): pure edits, so a drag or a key press is one draft update
 *  (and one undo step). Times in seconds from the video's start, rounded to 1/100 s like the render reads them. */

export const MIN_LEN = 0.1;
export const SNAP_PX = 8; // how close (on screen) an edge must come to a snap point to stick to it
export const DEFAULT_TRACK: TrackState = { mute: false, solo: false, volume: 1, locked: false, hidden: false };

const r = (v: number) => Math.round(v * 100) / 100;

/** Seconds of a voiceover cut out (`cuts`) before its second `t`. */
export const cutBefore = (cuts: [number, number][], t: number) => cuts.reduce((sum, [a, b]) => sum + Math.min(Math.max(t - a, 0), b - a), 0);

type Spoken = { start: number; end: number; text: string; caption?: string };
/** A scene's captions on the video's clock: its words (less those inside a cut) in groups of `perGroup`, each on
 *  screen until the next starts, the last 0.15 s past its final word (LivePreview captionAt). */
export function captionBlocks(seg: { start: number; cuts: [number, number][]; voice?: { words: Spoken[] } | null }, perGroup: number) {
  const words = (seg.voice?.words ?? []).filter((w) => !seg.cuts.some(([a, b]) => (w.start + w.end) / 2 >= a && (w.start + w.end) / 2 < b));
  const at = (t: number) => seg.start + t - cutBefore(seg.cuts, t);
  const out: { start: number; end: number; text: string }[] = [];
  for (let i = 0; i < words.length; i += perGroup) {
    const group = words.slice(i, i + perGroup);
    const next = words[i + perGroup];
    out.push({ start: at(group[0].start), end: next ? at(next.start) : at(group.at(-1)!.end + 0.15), text: group.map((w) => w.caption ?? w.text).join(" ") });
  }
  return out;
}

export const trackOf = (tracks: Partial<Record<TrackName, TrackState>> | undefined, name: TrackName): TrackState => ({
  ...DEFAULT_TRACK,
  ...tracks?.[name],
});

/** Whether a lane is heard in the preview: not muted, and soloed when any lane is (solo is monitoring only). */
export function audible(tracks: Partial<Record<TrackName, TrackState>> | undefined, name: TrackName): boolean {
  const t = trackOf(tracks, name);
  const anySolo = (["voice", "music", "sfx"] as TrackName[]).some((n) => trackOf(tracks, n).solo);
  return !t.mute && (!anySolo || t.solo);
}

export function newId(clips: Clip[]): string {
  let n = clips.length + 1;
  while (clips.some((c) => c.id === `clip-${n}`)) n++;
  return `clip-${n}`;
}

export function makeClip(clips: Clip[], track: Clip["track"], start: number, over: Partial<Clip> = {}): Clip {
  return {
    id: newId(clips),
    track,
    start: r(Math.max(0, start)),
    duration: track === "sfx" ? 1 : 3,
    source_in: 0,
    sound: "",
    template: "",
    props: {},
    gain: 1,
    fade_in: 0,
    fade_out: 0,
    layer: 0,
    ...over,
  };
}

/** `t` moved onto the nearest of `targets` within `tolerance` seconds (else unchanged). */
export function snap(t: number, targets: number[], tolerance: number): number {
  let best = t;
  let gap = tolerance;
  for (const x of targets) {
    if (Math.abs(x - t) <= gap) {
      gap = Math.abs(x - t);
      best = x;
    }
  }
  return best;
}

/** Where clip edges stick: the other clips' starts and ends, plus `extra` (the playhead, scene cuts, words). */
export function snapTargets(clips: Clip[], except: string, extra: number[]): number[] {
  return [...extra, ...clips.filter((c) => c.id !== except).flatMap((c) => [c.start, c.start + c.duration])];
}

/** The clip moved so it starts at `start` (or, snapped by its end, ends at a target). */
export function moveTo(c: Clip, start: number, targets: number[], tolerance: number): Clip {
  const byStart = snap(start, targets, tolerance);
  const byEnd = snap(start + c.duration, targets, tolerance) - c.duration;
  const s = byStart !== start ? byStart : byEnd !== start ? byEnd : start;
  return { ...c, start: r(Math.max(0, s)) };
}

/** Its head trimmed to `at` (the end stays put). A sound starts later into its file; it can't go before the file's start. */
export function trimStart(c: Clip, at: number): Clip {
  const end = c.start + c.duration;
  let s = Math.min(Math.max(at, 0), end - MIN_LEN);
  if (c.track === "sfx") s = Math.max(s, c.start - c.source_in);
  const delta = s - c.start;
  return { ...c, start: r(s), duration: r(end - s), source_in: c.track === "sfx" ? r(c.source_in + delta) : c.source_in };
}

/** Its tail trimmed (or extended) to `at`. A sound can't run past the end of its file (`sourceLength`, when known). */
export function trimEnd(c: Clip, at: number, sourceLength?: number): Clip {
  let d = Math.max(at - c.start, MIN_LEN);
  if (c.track === "sfx" && sourceLength) d = Math.min(d, Math.max(sourceLength - c.source_in, MIN_LEN));
  return { ...c, duration: r(d) };
}

/** Two clips cut at `at`, or null when `at` isn't inside it. The sound carries on from where it was cut. */
export function split(c: Clip, at: number, id: string): [Clip, Clip] | null {
  if (at <= c.start + MIN_LEN || at >= c.start + c.duration - MIN_LEN) return null;
  const first = { ...c, duration: r(at - c.start), fade_out: 0 };
  const second = {
    ...c,
    id,
    start: r(at),
    duration: r(c.start + c.duration - at),
    source_in: c.track === "sfx" ? r(c.source_in + at - c.start) : c.source_in,
    fade_in: 0,
  };
  return [first, second];
}

/** A copy with a new id, in the first gap on its lane after it (never on top of another clip of that lane). */
export function duplicate(c: Clip, clips: Clip[]): Clip {
  let start = c.start + c.duration;
  for (let moved = true; moved; ) {
    moved = false;
    for (const o of clips) {
      if (o.track === c.track && o.start < start + c.duration - 1e-6 && o.start + o.duration > start + 1e-6) {
        start = o.start + o.duration;
        moved = true;
      }
    }
  }
  return { ...c, id: newId(clips), start: r(start), props: { ...c.props } };
}

/** `clips` with the clip `id` replaced by `make(it)` (several clips, e.g. after a split; none, to delete it). */
export function replace(clips: Clip[], id: string, make: (c: Clip) => Clip[]): Clip[] {
  return clips.flatMap((c) => (c.id === id ? make(c).map(touched) : [c]));
}

/** An Edit Director clip the creator changed is theirs from then on: re-planning keeps it. */
/** Made by the Edit Director, so Remove / Direct again replace it: its own clips, and a long video's graphics taken
 *  from the script's Graphic: lines (made "director" since; older ones have no origin, only their id). */
export const isDirectors = (c: Clip): boolean => c.origin === "director" || (!c.origin && c.id.startsWith("script-gfx-"));
export const touched = (c: Clip): Clip => (isDirectors(c) || c.origin === "pack" ? { ...c, origin: "edited" } : c);

/** The clip `id` split at `at` (unchanged when `at` isn't inside it). */
export function splitAt(clips: Clip[], id: string, at: number): Clip[] {
  const c = clips.find((x) => x.id === id);
  const parts = c && split(c, at, newId(clips));
  return parts ? replace(clips, id, () => parts) : clips;
}

/** A copy of the clip `id` added right after it (it's the last clip of the result). */
export function duplicateIn(clips: Clip[], id: string): Clip[] {
  const c = clips.find((x) => x.id === id);
  return c ? [...clips, touched(duplicate(c, clips))] : clips;
}

/** `copied` pasted with its own spacing, the earliest one starting at `at`; new ids, and the creator's from now on
 *  (never "director"). Returns the clips with them added, and their ids. */
export function pasteAt(clips: Clip[], copied: Clip[], at: number): [Clip[], string[]] {
  const first = Math.min(...copied.map((c) => c.start));
  const out = [...clips];
  const ids: string[] = [];
  for (const c of copied) {
    const id = newId(out);
    out.push({ ...c, id, start: r(Math.max(0, at + c.start - first)), props: { ...c.props }, origin: undefined });
    ids.push(id);
  }
  return [out, ids];
}

/** The clips `ids` moved by `step` seconds together (none before 0 s: the group stops at the start). */
export function nudge(clips: Clip[], ids: string[], step: number): Clip[] {
  const group = clips.filter((c) => ids.includes(c.id));
  if (!group.length) return clips;
  const by = Math.max(step, -Math.min(...group.map((c) => c.start)));
  return clips.map((c) => (ids.includes(c.id) ? touched({ ...c, start: r(c.start + by) }) : c));
}

/** CapCut's ripple delete: the clips `ids` removed, and every later clip on their lane slides left to close the gap
 *  (by the deleted time before it; overlapping deleted clips count their shared time once). */
export function rippleDelete(clips: Clip[], ids: string[]): Clip[] {
  const gone = clips.filter((c) => ids.includes(c.id));
  return clips
    .filter((c) => !ids.includes(c.id))
    .map((c) => {
      const spans = gone.filter((g) => g.track === c.track && g.start + g.duration <= c.start + 1e-6).map((g) => [g.start, g.start + g.duration]).sort((a, b) => a[0] - b[0]);
      let shift = 0;
      let reach = -Infinity;
      for (const [a, b] of spans) {
        shift += Math.max(0, b - Math.max(a, reach));
        reach = Math.max(reach, b);
      }
      return shift ? touched({ ...c, start: r(Math.max(0, c.start - shift)) }) : c;
    });
}

/** The latest a scene's footage can start and still fill the scene before its clip runs out (and loops). */
export const clampStart = (at: number, window: number, clip: number): number => r(Math.max(0, Math.min(at, clip - window)));

/** The Speed menu's choices, slowest first. */
export const SPEEDS = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3];
export const MIN_SPEED = SPEEDS[0];
export const MAX_SPEED = SPEEDS[SPEEDS.length - 1];

/** How fast a scene's footage plays: the render retimes fill / fit footage only (render_scene's setpts), so a split
 *  plays at normal speed. */
export const footageSpeed = (scene: Pick<Scene, "layout" | "speed">): number => (scene.layout === "split" ? 1 : scene.speed || 1);

/** The speed that makes a scene `length` seconds long end at `end` in its clip, within the Speed menu's range. */
export const speedToEnd = (start: number, end: number, length: number): number => r(Math.min(MAX_SPEED, Math.max(MIN_SPEED, (end - start) / length)));
