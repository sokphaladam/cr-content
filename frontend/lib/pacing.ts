/** Where the render's virtual camera is over a scene's picture at a moment, so the live preview moves like the
 *  video: crcontent/fx.py render_shot (photos: the camera move, re-framing cuts, hits) and render._pace_filter
 *  (video clips: re-framing cuts and hits only). Same numbers as the engine. */

/** fx.FRAMINGS / render.CUT_ZOOMS: (zoom, how far toward the subject) for each framing a cut steps to. */
const FRAMINGS: [number, number][] = [[1.0, 0.0], [1.18, 1.0], [1.08, 0.6], [1.25, 1.0], [1.12, 0.8]];
/** pipeline.MOTION_CYCLE / MEASURED_CYCLE: a photo's move when its scene doesn't pick one. */
export const MOTION_CYCLE = ["dolly_3d", "pan_left", "push_in", "orbit_3d", "pull_out", "pan_right", "rise_3d", "tilt_up"];
export const MEASURED_CYCLE = ["push_in", "pan_left", "pull_out", "pan_right"];
// fx._subject without a depth map: a little above the middle (the engine finds the real subject; the preview can't)
const FOCUS: [number, number] = [0, -0.1];

const ease = (t: number) => 0.5 - 0.5 * Math.cos(Math.PI * Math.min(Math.max(t, 0), 1));

/** fx._camera: (zoom, centre x, centre y) at progress p, in the picture's -1..1 grid units. 3D moves are drawn
 *  flat (no depth layers in the preview).
 *  shortcut: room = 0 (a picture as tall as the frame); a wide picture pans further in the render. */
function camera(motion: string, p: number): [number, number, number] {
  const e = ease(p);
  const reach = Math.min(1 - 1 / 1.08, 0.6) * 0.9;
  switch (motion) {
    case "push_in": return [1 + 0.08 * e, 0, 0];
    case "pull_out": return [1.08 - 0.08 * e, 0, 0];
    case "pan_left": return [1.08, reach * (1 - 2 * e), 0];
    case "pan_right": return [1.08, -reach * (1 - 2 * e), 0];
    case "tilt_up": return [1.08, 0, reach * (1 - 2 * e)];
    case "tilt_down": return [1.08, 0, -reach * (1 - 2 * e)];
    case "orbit_3d": return [1.12, 0.05 * (1 - 2 * e), 0];
    case "dolly_3d": return [1.04 + 0.1 * e, 0, 0];
    case "rise_3d": return [1.12, 0, 0.05 * (1 - 2 * e)];
    default: return [1.04 + 0.02 * e, 0, 0];
  }
}

/** crcontent/pacing.py HIT_STYLES: zoom punch, shake (x the base), white flash, colour split (px at 1080 wide),
 *  shockwave ring. "" or unknown = punch. */
export const HIT_STYLES: Record<string, { zoom: number; shake: number; flash: number; split: number; ring: number }> = {
  punch: { zoom: 0.07, shake: 1.0, flash: 0.92, split: 14, ring: 0.7 },
  soft: { zoom: 0.04, shake: 0, flash: 0, split: 0, ring: 0 },
  flash: { zoom: 0.025, shake: 0, flash: 0.92, split: 0, ring: 0 },
  shake: { zoom: 0.02, shake: 1.8, flash: 0, split: 0, ring: 0 },
  glitch: { zoom: 0.05, shake: 1.3, flash: 0, split: 40, ring: 0 },
  shockwave: { zoom: 0.05, shake: 0, flash: 0.25, split: 0, ring: 1.0 },
  none: { zoom: 0, shake: 0, flash: 0, split: 0, ring: 0 },
};

export interface Shot {
  zoom: number;
  x: number; // the view's centre, -1..1 of the picture
  y: number;
  flash: number; // white over the frame, 0..1
  split: number; // colour split, px at 1080 wide
  ring: number; // the shockwave ring: 0 = none, else its size (fraction of the frame's height) ...
  ringAlpha: number; // ... and strength
}

/** The camera at `t` seconds into a scene of `length`. motion: a photo's move ("" for a video clip, which has its
 *  own); impacts / cuts: from the engine's pacing (seconds into the scene). */
export function shotAt(t: number, length: number, motion: string, impacts: number[], cuts: number[], style = ""): Shot {
  const hs = HIT_STYLES[style] ?? HIT_STYLES.punch;
  let [zoom, x, y] = motion ? camera(motion, t / Math.max(length, 0.1)) : [1, 0, 0];
  if (cuts.length) {
    const [fz, pull] = FRAMINGS[cuts.filter((c) => t >= c).length % FRAMINGS.length];
    zoom *= fz;
    x += (FOCUS[0] - x) * pull;
    y += (FOCUS[1] - y) * pull;
  }
  const since = impacts.filter((b) => t >= b).map((b) => t - b);
  const strike = since.length ? Math.exp(-Math.min(...since) * 7) : 0; // 1 on the hit, gone in ~0.4 s
  let flash = 0;
  let split = 0;
  let ring = 0;
  let ringAlpha = 0;
  if (strike > 0.01) {
    zoom *= 1 + hs.zoom * strike;
    x += (hs.shake * 0.021 * strike * Math.sin(t * 91 + 1.3)) / zoom; // shake
    y += (hs.shake * 0.018 * strike * Math.sin(t * 73)) / zoom;
    flash = hs.flash * strike ** 4; // a white flash: 2-3 frames
    split = hs.split * strike;
    const age = Math.min(...since);
    if (hs.ring && age < 0.4) [ring, ringAlpha] = [0.12 + age * 3.2, hs.ring * strike]; // racing out from the subject
  }
  // keep the frame inside the picture (punch-ins and shakes can push it past an edge)
  const room = 1 - 1 / zoom;
  return { zoom, x: Math.min(Math.max(x, -room), room), y: Math.min(Math.max(y, -room), room), flash, split, ring, ringAlpha };
}

/** CSS for a picture filling the frame (object-cover), seen through that camera. */
export const shotTransform = (s: Shot) => `scale(${s.zoom}) translate(${-s.x * 50}%, ${-s.y * 50}%)`;

/** crcontent/pacing.py scene_pad: the silence after a scene's line, so the edit breathes unevenly like a person's.
 *  Fast out of the hook, a beat longer after a question, a number or a reveal so it lands. Same numbers as the engine. */
export const PAD = { hook: 0.12, flow: 0.2, land: 0.5, end: 0.25 };
const QUESTION = /[?？]['"”’)]*\s*$/;
const NUMBER = /[0-9០-៩]/;
const REVEAL = /\b(actually|turns out|in fact|the (real )?reason|that'?s why|the truth|secret|here'?s the (thing|twist|catch)|no one knows|nobody knows|which means|it'?s not)\b/i;

/** Seconds of silence after scene `index` (among the `count` scenes the render keeps). */
export function scenePad(narration: string, index: number, count: number): number {
  const text = narration.trim();
  if (!text) return 0;
  if (index >= count - 1) return PAD.end;
  if (index === 0) return PAD.hook;
  return QUESTION.test(text) || NUMBER.test(text) || REVEAL.test(text) ? PAD.land : PAD.flow;
}
