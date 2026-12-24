import assert from "node:assert/strict";
import { test } from "node:test";
import type { Host } from "./api";
import { MOTION_PRESETS, motionOf, withMotion, withPreset } from "./hostMotion.ts";

const host = (over: Partial<Host> = {}) => ({ energy: 1, ...over }) as Host;

test("an older host shows how its energy moves it, and keeps that when one setting changes", () => {
  const old = host({ energy: 0.6 });
  assert.equal(motionOf(old).preset, "calm");
  assert.deepEqual(motionOf(old).values, { ...MOTION_PRESETS.natural, head_motion: 0.6, gesture_intensity: 0.6, idle_motion: 0.6 });
  const now = host({ ...old, ...withMotion(old, "blink_rate", 0.5) });
  assert.deepEqual(motionOf(now).values, { ...motionOf(old).values, blink_rate: 0.5 });
  assert.equal(motionOf(host()).changed, false);
});

test("a changed setting is kept next to its preset, and going back to the preset's drops it", () => {
  const calm = host(withPreset("calm"));
  const more = host({ ...calm, ...withMotion(calm, "head_motion", 1.2) });
  assert.deepEqual(more.performance, { preset: "calm", head_motion: 1.2 });
  assert.equal(motionOf(more).changed, true);
  assert.deepEqual(withMotion(more, "head_motion", 0.6).performance, { preset: "calm" });
  assert.equal(withMotion(host(), "head_motion", 1).performance, null);
  assert.equal(motionOf(host({ ...calm, ...withMotion(calm, "gaze_motion", 0) })).values.gaze_motion, 0);
});
