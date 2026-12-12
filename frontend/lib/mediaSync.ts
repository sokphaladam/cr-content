/** Keeps a preview <video> on the timeline clock (TimelinePlayer stays the master; docs/CR-CONTENT-NVIDIA-GPU-
 *  ACCELERATION-IMPLEMENTATION.md, M2). Playing: the video runs on its own, small drift is eased out with its speed
 *  and only a big one seeks. Scrubbing: one seek at a time, and when it lands, one more to wherever the playhead is
 *  by then; the positions in between are dropped, so seeks never pile up and the last frame stays on screen. */
import { useEffect, useRef, useState, type RefObject } from "react";

export const SOFT_DRIFT = 0.08; // s: below this a playing video is left alone
export const HARD_DRIFT = 0.5; // s: above this easing would take too long, so it seeks
export const FRAME = 1 / 30;
const MAX_NUDGE = 0.1; // a playing video runs at most 10% fast or slow while it catches up
const SLOW_SEEK_MS = 250; // a seek slower than this shows the loading mark

export interface SyncAction {
  seek: number | null; // where to seek, or null: don't
  rate: number; // the playbackRate to run at
}

/** What to do with a video at `current` seconds when the timeline wants it at `want`. */
export function planSync(current: number, want: number, playing: boolean, rate: number, seeking: boolean): SyncAction {
  const drift = want - current; // > 0: the video is behind
  if (!playing) return { seek: !seeking && Math.abs(drift) > FRAME / 2 ? want : null, rate };
  if (Math.abs(drift) > HARD_DRIFT) return { seek: seeking ? null : want, rate };
  if (Math.abs(drift) > SOFT_DRIFT) return { seek: null, rate: rate * (1 + Math.max(-MAX_NUDGE, Math.min(MAX_NUDGE, drift))) };
  return { seek: null, rate };
}

/** Preview playback numbers for this session (Settings → Performance), counted where the work happens. */
export const previewMetrics = {
  seeks: 0, // seeks issued
  skipped: 0, // seek requests dropped because one was already in flight
  seekMs: 0, // total time seeks took
  slowSeeks: 0,
  eased: 0, // drift corrections done by speed instead of a seek
  frames: 0, // frames presented by videos that have closed
  dropped: 0,
};

/** Drive `ref`'s video to `time` (seconds into the clip, looped) at `rate`. Returns true while a slow seek is
 *  waiting for its frame (the caller can show a quiet loading mark; the last frame stays up). */
export function useMediaSync(ref: RefObject<HTMLVideoElement | null>, time: number, playing: boolean, rate: number): boolean {
  const latest = useRef({ time, playing, rate });
  const started = useRef(0);
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    latest.current = { time, playing, rate };
    const el = ref.current;
    if (!el || !el.duration) return;
    const want = time % el.duration;
    const act = planSync(el.currentTime, want, playing, rate, el.seeking);
    if (act.rate !== rate) previewMetrics.eased += el.playbackRate === rate ? 1 : 0;
    if (Math.abs(el.playbackRate - act.rate) > 1e-3) el.playbackRate = act.rate;
    if (act.seek != null) {
      previewMetrics.seeks++;
      started.current = performance.now();
      el.currentTime = act.seek;
    } else if (el.seeking && Math.abs(el.currentTime - want) > FRAME) previewMetrics.skipped++;
    if (playing && el.paused) el.play().catch(() => {});
    if (!playing && !el.paused) el.pause();
  }, [ref, time, playing, rate]);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const onSeeking = () => {
      clearTimeout(timer);
      timer = setTimeout(() => setSlow(true), SLOW_SEEK_MS);
    };
    const onSeeked = () => {
      clearTimeout(timer);
      setSlow(false);
      if (started.current) {
        const ms = performance.now() - started.current;
        previewMetrics.seekMs += ms;
        if (ms > SLOW_SEEK_MS) previewMetrics.slowSeeks++;
        started.current = 0;
      }
      // the playhead moved on while that seek ran: go to where it is now (one seek, not every step in between)
      const { time: t, playing: p } = latest.current;
      if (!p && el.duration && Math.abs(el.currentTime - (t % el.duration)) > FRAME / 2) {
        previewMetrics.seeks++;
        started.current = performance.now();
        el.currentTime = t % el.duration;
      }
    };
    const onLoaded = () => {
      // a new clip: start where the timeline is, then play only once it can
      el.currentTime = latest.current.time % el.duration;
      el.playbackRate = latest.current.rate;
    };
    const onCanPlay = () => {
      if (latest.current.playing && el.paused) el.play().catch(() => {});
    };
    el.addEventListener("seeking", onSeeking);
    el.addEventListener("seeked", onSeeked);
    el.addEventListener("loadedmetadata", onLoaded);
    el.addEventListener("canplay", onCanPlay);
    return () => {
      clearTimeout(timer);
      el.removeEventListener("seeking", onSeeking);
      el.removeEventListener("seeked", onSeeked);
      el.removeEventListener("loadedmetadata", onLoaded);
      el.removeEventListener("canplay", onCanPlay);
      const q = el.getVideoPlaybackQuality?.();
      if (q) {
        previewMetrics.frames += q.totalVideoFrames;
        previewMetrics.dropped += q.droppedVideoFrames;
      }
      el.pause(); // the outgoing clip lets go of its decoder now, not when it's collected
    };
  }, [ref]);

  return slow;
}
