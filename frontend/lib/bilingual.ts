import type { Draft } from "@/components/Storyboard";
import type { AltDraft, Clip, EditDecision, Scene, TimelineCatalog } from "./api";

/**
 * One draft in two languages. The draft holds the language being edited as it always did; the other language's words
 * wait beside them: `draft.alt` (title, post text, voice, caption look), and `alt` on every scene, B-roll, text and
 * clip, so reordering, deleting or duplicating one takes both languages along. switchLang() trades the two.
 */
export type Span = { start: number; length: number }; // a scene on one language's video, in seconds
export type TextKeys = (template: string) => string[]; // the props of a graphic that are words (not its design)

const textFields = (cat: TimelineCatalog | null, template: string) => cat?.templates[template]?.fields.filter((f) => f.type === "text") ?? [];
export const textKeysOf = (cat: TimelineCatalog | null): TextKeys => (t) => textFields(cat, t).map((f) => f.key);
/** The most characters a graphic's words may have there (a longer one isn't drawn). */
export const roomOf = (cat: TimelineCatalog | null): Room => (t, key) => textFields(cat, t).find((f) => f.key === key)?.max_len ?? Infinity;
export type Room = (template: string, key: string) => number;
type Time = [start: number, duration: number];

const DRAFT_WORDS = ["lang", "title", "caption", "hashtags", "topic", "voice", "rate", "captions", "facts", "pinned_comment"] as const;
const SCENE_WORDS = ["narration", "on_screen_text", "keywords", "impacts", "cuts", "cuts_key"] as const;
type SceneWords = Partial<Pick<Scene, (typeof SCENE_WORDS)[number]>>;

const pick = <T extends object, K extends keyof T>(o: T, keys: readonly K[]) => Object.fromEntries(keys.map((k) => [k, o[k]])) as Pick<T, K>;
const r = (n: number) => Math.round(n * 100) / 100;

/** The scene with the other language's words in it (blank where it has none yet, like a scene just added). */
export function otherScene<S extends Scene>(s: S): S {
  const blank: SceneWords = { narration: "", on_screen_text: "", keywords: undefined, impacts: undefined, cuts: undefined, cuts_key: undefined };
  return { ...s, ...blank, ...(s.alt as SceneWords) };
}

/** `t` seconds into the video that `from` measures -> the same moment in the one `to` measures: as far into its scene. */
function moment(t: number, from: Span[], to: Span[]) {
  const i = from.findIndex((s) => s.length > 0 && t < s.start + s.length);
  if (i < 0) {
    const end = (l: Span[]) => (l.length ? l[l.length - 1].start + l[l.length - 1].length : 0);
    return Math.max(0, t - end(from) + end(to));
  }
  return to[i].start + (Math.max(0, t - from[i].start) / from[i].length) * to[i].length;
}

/** Trade an item's timing with the other language's: the one it had there, unless it was moved since (`ref` is where
 *  it was here when that was noted), then `moved`. */
function trade(now: Time, alt: { at?: Time; ref?: Time } | undefined, moved: () => Time) {
  const kept = alt?.at && alt.ref && alt.ref[0] === now[0] && alt.ref[1] === now[1];
  const next = kept ? alt.at! : moved();
  return { next, alt: { at: now, ref: next } };
}

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();

/** What `text` (a scene's on-screen line, or one side of its "TOP | line") says in both languages, [here, other]. */
function bothWords(text: string, scenes: Scene[]): [string, string] | null {
  for (const s of scenes) {
    const [here, there] = [s.on_screen_text ?? "", s.alt?.on_screen_text ?? ""];
    const [a, b] = [here.split("|"), there.split("|")];
    for (const [x, y] of [[here, there], ...(a.length === b.length ? a.map((p, i) => [p, b[i]]) : [])])
      if (x.trim() && y.trim() && !same(x, y) && (same(text, x) || same(text, y))) return [x.trim(), y.trim()];
  }
  return null;
}

/** The word after a number ("9 minutes"), in both languages, from the scene that says it. */
function bothUnits(shown: string, unit: string, scenes: Scene[]): [string, string] | null {
  const after = (text = "") => text.split(/\s+/).flatMap((w, i, all) => (w === shown && all[i + 1] ? [all[i + 1].replace(/[.,!?។]+$/, "")] : []))[0];
  for (const s of scenes) {
    const [x, y] = [after(s.narration), after(s.alt?.narration)];
    // a long one is a whole Khmer phrase (no spaces), not a unit
    if (x && y && !same(x, y) && x.length <= 12 && y.length <= 12) {
      if (same(unit, x)) return [unit, y];
      if (same(unit, y)) return [x, unit];
    }
  }
  return null;
}

/** Graphics that show the same words in both languages (added while one was in front) get each language's own, where
 *  the scenes have them. Words that already differ are never touched. Returns `d` itself when nothing changes. */
export function separateWords(d: Draft, textKeys: TextKeys, room: Room = () => Infinity): Draft {
  if (!d.alt) return d;
  let changed = false;
  const clips = d.clips.map((c) => {
    const [ours, theirs] = [{ ...c.props }, { ...c.alt?.props }];
    let mine = false;
    for (const k of textKeys(c.template)) {
      const now = String(c.props[k] ?? "");
      if (!now.trim() || (theirs[k] !== undefined && theirs[k] !== c.props[k])) continue;
      const found = k === "unit" ? bothUnits(String(c.props.shown ?? ""), now, d.scenes) : bothWords(now, d.scenes);
      if (!found || found.some((w) => [...w].length > room(c.template, k))) continue;
      [ours[k], theirs[k]] = found;
      mine = true;
    }
    if (!mine) return c;
    changed = true;
    return { ...c, props: ours, alt: { ...c.alt, props: theirs } };
  });
  return changed ? { ...d, clips } : d;
}

/** How many graphics still show the same words in both languages (names, handles and numbers may, on purpose). */
export function sharedWords(clips: Clip[], textKeys: TextKeys): number {
  const words = (v: unknown) => /\p{L}/u.test(String(v ?? "")) && !String(v).startsWith("@");
  return clips.filter((c) => textKeys(c.template).some((k) => words(c.props[k]) && (c.alt?.props?.[k] ?? c.props[k]) === c.props[k])).length;
}

/** A style pack's graphics with the other language's words and timing on them: `theirs` is the same pack planned on
 *  that language's script. Scenes are matched by uid (each plan numbers the scenes its own video keeps). */
export function pairDecisions<T extends EditDecision>(ours: T[], theirs: T[], uids: string[], theirUids: string[], textKeys: TextKeys): T[] {
  const left = [...theirs];
  return ours.map((dec) => {
    const c = dec.clip;
    const k = left.findIndex((o) => o.clip && c && o.clip.template === c.template && theirUids[o.scene] === uids[dec.scene]);
    if (!c || k < 0) return dec;
    const o = left.splice(k, 1)[0].clip!;
    const props = pick(o.props ?? {}, textKeys(c.template!).filter((key) => key in (o.props ?? {})));
    return { ...dec, clip: { ...c, alt: { at: [o.start!, o.duration!], ref: [r(c.start!), c.duration!], props } } };
  });
}

/** The draft with its other language in front. `from` / `to`: each scene's place in the current / other language's video. */
export function switchLang(draft: Draft, from: Span[], to: Span[], textKeys: TextKeys, room?: Room): Draft {
  const d = separateWords(draft, textKeys, room);
  if (!d.alt) return d;
  return {
    ...d,
    ...d.alt,
    alt: pick(d, DRAFT_WORDS),
    scenes: d.scenes.map((s, i) => {
      const scale = from[i]?.length && to[i]?.length ? to[i].length / from[i].length : 1;
      const scaled = (t: Time) => (): Time => [r(t[0] * scale), r(t[1] * scale)];
      return {
        ...otherScene(s),
        alt: pick(s, SCENE_WORDS),
        broll: s.broll?.map((b) => {
          const now: Time = [b.at, b.duration];
          const t = trade(now, b.alt, b.basis ? () => now : scaled(now)); // a planned one: the render fits it to the voice
          const basis = t.next === b.alt?.at ? b.alt.basis : b.basis;
          return { ...b, at: t.next[0], duration: t.next[1], basis, alt: { ...t.alt, basis: b.basis } };
        }),
        texts: s.texts?.map((x) => {
          const now: Time = [x.at, x.duration];
          const t = trade(now, x.alt, scaled(now));
          return { ...x, at: t.next[0], duration: t.next[1], text: x.alt?.text ?? x.text, alt: { ...t.alt, text: x.text } };
        }),
      };
    }),
    clips: d.clips.map((c) => {
      const t = trade([c.start, c.duration], c.alt, () => [r(moment(c.start, from, to)), c.duration]);
      const words = pick(c.props, textKeys(c.template).filter((k) => k in c.props));
      const theirs = Object.fromEntries(Object.entries(c.alt?.props ?? {}).filter(([k]) => k in words));
      return { ...c, start: t.next[0], duration: t.next[1], props: { ...c.props, ...theirs }, alt: { ...t.alt, props: words } };
    }),
  };
}

/**
 * `d` with `other`'s language added (or replaced): its words, voice and caption look; the footage, effects, music and
 * sounds stay `d`'s. `timings`: also take when its cutaways, texts and clips play (another draft of the same video;
 * a translation has none of its own). `dropped`: its graphics and sounds that `d` has no match for.
 */
export function addLanguage(d: Draft, other: Draft, textKeys: TextKeys, timings: boolean): { draft: Draft; dropped: number } {
  if (other.lang === d.lang) throw new Error("That script is in the same language as this draft.");
  if (other.scenes.length !== d.scenes.length)
    throw new Error(`Both languages need the same scenes: this draft has ${d.scenes.length}, the other has ${other.scenes.length}.`);
  const when = (theirs: Time, ours: Time) => (timings ? { at: theirs, ref: ours } : {});
  const left = [...other.clips];
  const match = (c: Clip) => {
    const k = left.findIndex((o) => o.track === c.track && o.template === c.template && o.sound === c.sound);
    return k < 0 ? undefined : left.splice(k, 1)[0];
  };
  const draft: Draft = {
    ...d,
    alt: pick(other, DRAFT_WORDS) as AltDraft,
    scenes: d.scenes.map((s, i) => {
      const o = other.scenes[i];
      const same = o.broll?.length === s.broll?.length;
      const extra = (o.texts ?? []).slice(s.texts?.length ?? 0);
      return {
        ...s,
        alt: pick(o, SCENE_WORDS),
        broll: s.broll?.map((b, k) => ({ ...b, alt: same ? { ...when([o.broll![k].at, o.broll![k].duration], [b.at, b.duration]), basis: o.broll![k].basis } : undefined })),
        texts: [
          ...(s.texts ?? []).map((x, k) => {
            const y = o.texts?.[k];
            return { ...x, alt: y ? { ...when([y.at, y.duration], [x.at, x.duration]), text: y.text } : { text: "" } };
          }),
          // a text only the other language has: blank (not drawn) in this one
          ...extra.map((y) => ({ ...y, text: "", alt: { text: y.text } })),
        ],
      };
    }),
    clips: d.clips.map((c) => {
      const o = match(c);
      return { ...c, alt: o && { ...when([o.start, o.duration], [c.start, c.duration]), props: pick(o.props, textKeys(o.template).filter((k) => k in o.props)) } };
    }),
  };
  return { draft, dropped: left.length };
}

/** A copy without the other language: what one language's render and checks get. */
export function oneLanguage(d: Draft): Draft {
  const bare = <T extends { alt?: unknown }>(o: T): T => ({ ...o, alt: undefined });
  return { ...d, alt: null, scenes: d.scenes.map((s) => ({ ...bare(s), broll: s.broll?.map(bare), texts: s.texts?.map(bare) })), clips: d.clips.map(bare) };
}
