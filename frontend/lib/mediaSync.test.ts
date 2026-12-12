// node --test: how the preview keeps a video on the timeline clock (mediaSync.planSync)
import assert from "node:assert/strict";
import { test } from "node:test";
import { FRAME, HARD_DRIFT, planSync } from "./mediaSync.ts";

test("a playing video close to the clock is left alone", () => {
  assert.deepEqual(planSync(10, 10.05, true, 1, false), { seek: null, rate: 1 });
});

test("small drift is eased with speed, never a seek", () => {
  const behind = planSync(10, 10.3, true, 1, false);
  assert.equal(behind.seek, null);
  assert.ok(behind.rate > 1 && behind.rate <= 1.1);
  const ahead = planSync(10.3, 10, true, 2, false);
  assert.ok(ahead.seek === null && ahead.rate < 2 && ahead.rate >= 1.8);
});

test("big drift seeks once, not again while that seek runs", () => {
  assert.deepEqual(planSync(10, 10 + HARD_DRIFT + 0.1, true, 1, false), { seek: 10.6, rate: 1 });
  assert.equal(planSync(10, 12, true, 1, true).seek, null);
});

test("scrubbing seeks to the frame asked for, one seek at a time", () => {
  assert.equal(planSync(3, 4, false, 1, false).seek, 4);
  assert.equal(planSync(3, 4, false, 1, true).seek, null); // the seeked handler catches up to the latest time
  assert.equal(planSync(3, 3 + FRAME / 4, false, 1, false).seek, null); // already on that frame
});
