"use client";

import { useCallback, useEffect, useMemo, useState, useSyncExternalStore, type Dispatch, type SetStateAction } from "react";
import type { DraftScene } from "@/components/SceneCard";
import { api, takeOf, type SceneVoice } from "./api";
import { TimelinePlayer } from "./timelinePlayer";

/** A scene's voiceover and what it was made from (it's stale once the narration, voice or speed changes). */
export type Voiced = SceneVoice & { narration: string; sig: string };

/** One scene on the video's timeline. `voice` is null for silent scenes and while the voiceover is being made. */
export interface Segment {
  index: number;
  scene: DraftScene;
  start: number; // seconds into the video
  length: number; // 0 = not in the video (no voiceover yet, or nothing to say)
  voice: Voiced | null;
  cuts: [number, number][]; // seconds of `voice` that the render cuts out
  footage: string | null; // the scene's own media, else the clip the render picks automatically (null = none found)
  footage2: string | null; // split layout: the clip below, chosen or picked automatically
}

import { cutBefore } from "./clips";
export { cutBefore };

/** Seconds into a scene's voiceover for `offset` seconds of the scene on the video (cut stretches are skipped). */
function audioTime(seg: Segment, offset: number) {
  let t = offset;
  for (const [a, b] of [...seg.cuts].sort((x, y) => x[0] - y[0])) if (t >= a) t += b - a;
  return seg.voice ? Math.min(t, seg.voice.duration) : t;
}

/** Scenes the render keeps: those with a voiceover or a silent beat's length. */
const rendered = (s: DraftScene) => !!s.narration.trim() || !!s.seconds;

/**
 * The open draft as a playable timeline, shared by the transcript editor and the live preview: each scene's
 * voiceover (made by the engine and cached, the render reuses it), the footage the render will show, and one player
 * with its playhead. Nothing is fetched until activate() (opening the transcript, or pressing play in the preview).
 */
export function useDraftTimeline(
  scenes: DraftScene[] | null,
  voice: string,
  rate: string,
  // voiceovers made elsewhere (a long video job's), by scene uid, and the pause after each scene: used as they are
  // wait: scenes whose voiceover is still being made elsewhere (not voiced here)
  preset: { voices: Record<string, Omit<Voiced, "sig">>; pad: number; wait?: string[] } | null = null,
  // two languages share one store of takes, so switching has both at once; voicesOnly: the language not being edited
  // (no footage search: it's the same footage)
  { takes, voicesOnly = false, cutPauses = false }: { takes?: [Record<string, Voiced>, Dispatch<SetStateAction<Record<string, Voiced>>>]; voicesOnly?: boolean; cutPauses?: boolean } = {},
) {
  const sig = `${voice}|${rate}`;
  const [active, setActive] = useState(false);
  const own = useState<Record<string, Voiced>>({});
  const [voices, setVoices] = takes ?? own;
  const at = (uid: string, s = sig) => `${uid}|${s}`; // a scene's take in this voice
  const [pad, setPad] = useState(0.25);
  const [seeded, setSeeded] = useState(preset);
  if (seeded !== preset) {
    setSeeded(preset);
    if (preset) {
      setVoices((all) => ({ ...all, ...Object.fromEntries(Object.entries(preset.voices).map(([uid, v]) => [at(uid), { ...v, sig }])) }));
      setPad(preset.pad);
    } else setPad(0.25); // a Short's own (config.SCENE_PAD_SEC)
  }
  const [loading, setLoading] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState(""); // "Voiced 2 of 6 scenes…" while loading
  const [revoicing, setRevoicing] = useState<string | null>(null); // the scene (uid) getting a new take
  const [error, setError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);
  const [auto, setAuto] = useState<{ key: string; media: Record<string, string | null> }>({ key: "", media: {} });
  // the playhead (scene index, seconds into its voiceover) lives outside React state: it moves ~20 times a second,
  // and only the parts that draw it subscribe (usePlayhead), not the whole editor
  const [store] = useState(() => new PlayheadStore());
  const [playing, setPlaying] = useState(false);
  const [playWhenReady, setPlayWhenReady] = useState(false);
  const [player] = useState(
    () =>
      new TimelinePlayer(
        api.voiceoverUrl,
        (i, t) => store.set(i, t),
        (on) => {
          setPlaying(on);
          if (on) setPlayWhenReady(false);
        },
      ),
  );
  const list = useMemo(() => scenes ?? [], [scenes]);
  const open = scenes !== null;

  // closing the draft stops everything; the next one starts idle
  const [wasOpen, setWasOpen] = useState(open);
  if (wasOpen !== open) {
    setWasOpen(open);
    if (!open) {
      setActive(false);
      setPlayWhenReady(false);
    }
  }
  useEffect(() => {
    if (!open) {
      player.stop();
      store.set(0, 0);
    }
  }, [open, player, store]);
  useEffect(() => () => player.stop(), [player]);

  // ---------- voiceover: (re)made for scenes whose narration, voice or speed changed ----------
  const stale = list
    .filter((s) => {
      const v = voices[at(s.uid)];
      return s.narration.trim() && !(v && v.narration === s.narration && v.sig === sig) && !preset?.wait?.includes(s.uid);
    })
    .map((s) => ({ uid: s.uid, narration: s.narration }));
  const staleKey = stale.map((s) => `${s.uid}:${s.narration}`).join("\n");

  useEffect(() => {
    if (!active || !staleKey) return;
    const timer = window.setTimeout(async () => {
      setLoading(true);
      try {
        const res = await api.voiceover(
          stale.map((s) => s.narration),
          voice,
          rate,
          (text) => setVoiceStatus(text),
        );
        setPad(res.pad);
        setVoices((all) => {
          const next = { ...all };
          stale.forEach((s, k) => {
            const made = res.scenes[k];
            if (made) next[at(s.uid)] = { ...made, narration: s.narration, sig };
          });
          return next;
        });
        setError(null);
      } catch (e) {
        setError((e as Error).message);
      } finally {
        setLoading(false);
        setVoiceStatus("");
      }
    }, 600);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- staleKey and sig capture everything `stale` depends on
  }, [active, staleKey, sig, retry]);

  // ---------- automatic footage: the clips the render will pick, in its order ----------
  // (every scene's own clip first, then the second clips of split scenes, like crcontent/pipeline.py)
  const kept = list.filter(rendered);
  const autoScenes = [
    ...kept.filter((s) => !s.media).map((s) => ({ key: s.uid, query: s.visual_query })),
    ...kept.filter((s) => s.layout === "split" && !s.media2).map((s) => ({ key: `${s.uid}:2`, query: s.visual_query })),
  ];
  // a long video's footage comes from its own job (its footage step), never this search
  const autoKey = preset || voicesOnly ? "" : autoScenes.map((s) => `${s.key}:${s.query}`).join("\n");
  const [findingFootage, setFindingFootage] = useState(false);
  useEffect(() => {
    if (!active || !autoKey || auto.key === autoKey) return;
    const todo = autoScenes;
    const timer = window.setTimeout(async () => {
      setFindingFootage(true);
      try {
        const { media } = await api.autoFootage(
          todo.map((s) => s.query),
          !!kept[0] && todo[0]?.key === kept[0].uid, // the opening scene's own clip, picked like the render does
        );
        setAuto({ key: autoKey, media: Object.fromEntries(todo.map((s, k) => [s.key, media[k] ?? null])) });
      } catch {
        setAuto({ key: autoKey, media: {} }); // the preview falls back to the gradient; the render still picks
      } finally {
        setFindingFootage(false);
      }
    }, 800);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- autoKey captures everything `autoScenes` depends on
  }, [active, autoKey]);

  // ---------- timeline ----------
  const segments = useMemo(() => {
    const out: Segment[] = [];
    let start = 0;
    for (const [index, scene] of list.entries()) {
      const v = voices[`${scene.uid}|${sig}`];
      const voiceNow = scene.narration.trim() && v && v.narration === scene.narration && v.sig === sig ? v : null;
      // the creator's own cuts for this take, else its long pauses (as crcontent/pipeline.py voice_scenes)
      const cuts = !voiceNow ? [] : scene.cuts_key === voiceNow.key ? (scene.cuts ?? []) : cutPauses ? (voiceNow.pauses ?? []) : [];
      const length = scene.narration.trim() ? (voiceNow ? voiceNow.duration - cutBefore(cuts, voiceNow.duration) + pad : 0) : (scene.seconds ?? 0);
      const footage = scene.media || auto.media[scene.uid] || null;
      const footage2 = scene.layout === "split" ? scene.media2 || auto.media[`${scene.uid}:2`] || null : null;
      out.push({ index, scene, start, length, voice: voiceNow, cuts, footage, footage2 });
      start += length;
    }
    return out;
  }, [list, voices, sig, pad, auto, cutPauses]);
  const total = segments.reduce((sum, s) => sum + s.length, 0);

  useEffect(() => {
    player.update(
      segments.map((s) => ({ length: s.length, key: s.voice ? takeOf(s.voice) : null, duration: s.voice?.duration ?? 0, cuts: s.cuts })),
      pad,
    );
  }, [player, segments, pad]);

  // "play" pressed before the voiceover existed: start as soon as the first scene is voiced
  const ready = segments.some((s) => s.length > 0);
  useEffect(() => {
    if (playWhenReady && !loading && ready) player.play(store.pos.i, store.pos.t); // playing clears playWhenReady
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when it becomes ready
  }, [playWhenReady, loading, ready]);

  return {
    active,
    activate: useCallback(() => setActive(true), []),
    segments,
    total,
    /** The playhead when read (handlers); to draw it, use usePlayhead. */
    get now() {
      return nowOf(segments, store.pos);
    },
    get pos() {
      return store.pos;
    },
    store,
    playing,
    loading,
    voiceStatus,
    findingFootage,
    error,
    retry: () => setRetry((r) => r + 1),
    pending: playWhenReady,
    toggle() {
      if (playing) return player.stop();
      setActive(true);
      if (ready && !loading) player.play(store.pos.i, store.pos.t);
      else setPlayWhenReady((p) => !p);
    },
    stop: () => player.stop(),
    pad,
    revoicing,
    /** A new take of a scene's voiceover in place of the one it has (kept if this fails, which throws).
     *  make: how a long video's scene is voiced (into its own job). */
    async revoice(uid: string, narration: string, make?: () => ReturnType<typeof api.voiceover>) {
      player.stop();
      setRevoicing(uid);
      try {
        const res = await (make ? make() : api.voiceover([narration], voice, rate, undefined, true));
        const made = res.scenes[0];
        setPad(res.pad);
        if (made) setVoices((all) => ({ ...all, [at(uid)]: { ...made, narration, sig } }));
      } finally {
        setRevoicing(null);
      }
    },
    /** Voiceovers made already, by scene uid (a split scene's halves keep their pieces of its take: no new voice). */
    adoptVoices: useCallback(
      (given: Record<string, Omit<Voiced, "sig">>) =>
        setVoices((all) => ({ ...all, ...Object.fromEntries(Object.entries(given).map(([uid, v]) => [`${uid}|${sig}`, { ...v, sig }])) })),
      [sig, setVoices],
    ),
    /** The voice lane's preview level, 0-1. */
    setVoiceVolume: useCallback((v: number) => player.setVolume(v), [player]),
    /** Jump to `t` seconds into scene `i`'s voiceover (keeps playing if it was). */
    seek: (i: number, t: number) => player.seek(i, t),
    /** Jump to `sec` seconds into the video. */
    seekTime(sec: number) {
      const seg = segments.find((s) => s.length > 0 && sec < s.start + s.length) ?? segments.findLast((s) => s.length > 0);
      if (seg) player.seek(seg.index, audioTime(seg, Math.max(0, sec - seg.start)));
    },
    /** Jump to the start of a scene. */
    seekScene: (uid: string) => {
      const seg = segments.find((s) => s.scene.uid === uid);
      if (seg) player.seek(seg.index, 0);
    },
  };
}

export type DraftTimeline = ReturnType<typeof useDraftTimeline>;

type Pos = { i: number; t: number };

class PlayheadStore {
  pos: Pos = { i: 0, t: 0 };
  private subs = new Set<() => void>();
  set(i: number, t: number) {
    if (i === this.pos.i && t === this.pos.t) return;
    this.pos = { i, t };
    this.subs.forEach((f) => f());
  }
  subscribe = (f: () => void) => {
    this.subs.add(f);
    return () => void this.subs.delete(f);
  };
}

/** Seconds into the video at a playhead position. */
export function nowOf(segments: Segment[], pos: Pos) {
  const cur = segments[pos.i];
  return cur ? cur.start + pos.t - cutBefore(cur.cuts, pos.t) : 0;
}

/** The timeline with a live playhead: the calling component redraws whenever it moves. */
export function usePlayhead(timeline: DraftTimeline): DraftTimeline {
  const pos = useSyncExternalStore(timeline.store.subscribe, () => timeline.store.pos, () => timeline.store.pos);
  return useMemo(() => ({ ...timeline, pos, now: nowOf(timeline.segments, pos) }), [timeline, pos]);
}

/** The scene under the playhead: redraws only when the playhead crosses into another scene. */
export function usePlayheadScene(timeline: DraftTimeline | null | undefined): number {
  const none = () => 0;
  return useSyncExternalStore(timeline?.store.subscribe ?? noSub, timeline ? () => timeline.store.pos.i : none, timeline ? () => timeline.store.pos.i : none);
}
const noSub = () => () => {};
