// node --test: a scene's colour sliders
import assert from "node:assert/strict";
import { test } from "node:test";
import { adjustCss, adjustOverlays, setAdjust } from "./adjust.ts";

test("a slider back at 0 is left out", () => {
  assert.deepEqual(setAdjust({ contrast: 10 }, "warmth", 20), { contrast: 10, warmth: 20 });
  assert.deepEqual(setAdjust({ contrast: 10 }, "contrast", 0), {});
});

test("untouched sliders draw nothing", () => {
  assert.equal(adjustCss(undefined), "");
  assert.deepEqual(adjustOverlays({ contrast: 10 }), []);
});

test("sliders become filters and overlays", () => {
  assert.equal(adjustCss({ brightness: 50, saturation: -100 }), "brightness(1.250) saturate(0.000)");
  assert.equal(adjustOverlays({ warmth: -40, vignette: 50 }).length, 2);
});
