import type { Host, HostPerformance } from "./api";

export type MotionKey = Exclude<keyof HostPerformance, "preset">;
export type MotionPreset = HostPerformance["preset"];

/** The presets' settings, as crcontent/host/motion.py PRESETS has them (tests/test_host_performance.py compares them). */
export const MOTION_PRESETS: Record<MotionPreset, Record<MotionKey, number>> = {
  calm: { head_motion: 0.6, gaze_motion: 0.6, gesture_intensity: 0.6, gesture_frequency: 0.6, idle_motion: 0.6, blink_rate: 1 },
  natural: { head_motion: 1, gaze_motion: 1, gesture_intensity: 1, gesture_frequency: 1, idle_motion: 1, blink_rate: 1 },
  expressive: { head_motion: 1.4, gaze_motion: 1.3, gesture_intensity: 1.3, gesture_frequency: 1.5, idle_motion: 1.2, blink_rate: 1 },
};

/** How a host moves now: its preset, each setting's value, and whether any differs from the preset's. An older host has
 *  only `energy`, which sets how far everything moves (motion.py settings()). */
export function motionOf(host: Host): { preset: MotionPreset; values: Record<MotionKey, number>; changed: boolean } {
  const p = host.performance;
  const preset = p?.preset ?? (host.energy < 0.8 ? "calm" : host.energy > 1.2 ? "expressive" : "natural");
  const base = MOTION_PRESETS[preset];
  const values = p
    ? (Object.fromEntries(Object.entries(base).map(([k, v]) => [k, p[k as MotionKey] ?? v])) as Record<MotionKey, number>)
    : { ...MOTION_PRESETS.natural, head_motion: host.energy, gesture_intensity: host.energy, idle_motion: host.energy, gaze_motion: host.energy ? 1 : 0 };
  return { preset, values, changed: Object.entries(base).some(([k, v]) => values[k as MotionKey] !== v) };
}

/** A preset as it comes. Natural is how a host without settings moves, so it's stored as none. */
export const withPreset = (preset: MotionPreset): Partial<Host> => ({ energy: 1, performance: preset === "natural" ? null : { preset } });

/** One setting changed; the others keep how the host moves now. */
export function withMotion(host: Host, key: MotionKey, value: number): Partial<Host> {
  const { preset, values } = motionOf(host);
  const own = Object.entries({ ...values, [key]: value }).filter(([k, v]) => v !== MOTION_PRESETS[preset][k as MotionKey]);
  return own.length ? { energy: 1, performance: { preset, ...Object.fromEntries(own) } } : withPreset(preset);
}
