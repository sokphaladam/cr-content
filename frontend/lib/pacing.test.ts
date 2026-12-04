// node --test: the preview's camera, mirroring crcontent/fx.py render_shot
import assert from "node:assert/strict";
import { test } from "node:test";
import { PAD, scenePad, shotAt } from "./pacing.ts";

test("a hit punches in with a flash and is gone in under half a second", () => {
  const on = shotAt(0.6, 5, "", [0.6], []);
  assert.ok(Math.abs(on.zoom - 1.07) < 1e-9 && on.flash > 0.9);
  const after = shotAt(1.2, 5, "", [0.6], []);
  assert.ok(after.zoom < 1.002 && after.flash < 0.01);
  assert.deepEqual(shotAt(0.3, 5, "", [0.6], []), { zoom: 1, x: 0, y: 0, flash: 0, split: 0, ring: 0, ringAlpha: 0 }); // nothing before it
});

test("a cut steps to the next framing and holds it; the frame never leaves the picture", () => {
  assert.equal(shotAt(1, 5, "", [], [2]).zoom, 1);
  const cut = shotAt(2.5, 5, "", [], [2]);
  assert.equal(cut.zoom, 1.18);
  assert.ok(Math.abs(cut.y - -0.1) < 1e-9); // pulled to the subject
  for (const t of [0, 1, 2.5, 4.9]) {
    const s = shotAt(t, 5, "pan_left", [2.5], [1]);
    assert.ok(Math.abs(s.x) <= 1 - 1 / s.zoom + 1e-9 && Math.abs(s.y) <= 1 - 1 / s.zoom + 1e-9);
  }
});

test("a photo's move eases across the scene", () => {
  assert.equal(shotAt(0, 4, "push_in", [], []).zoom, 1);
  assert.ok(Math.abs(shotAt(4, 4, "push_in", [], []).zoom - 1.08) < 1e-9);
  assert.ok(shotAt(0, 4, "pan_left", [], []).x > 0 && shotAt(4, 4, "pan_left", [], []).x < 0);
});

test("hit styles change only how a hit looks", () => {
  const none = shotAt(0.6, 5, "", [0.6], [], "none");
  assert.ok(none.zoom === 1 && none.flash === 0 && none.split === 0);
  const glitch = shotAt(0.6, 5, "", [0.6], [], "glitch");
  assert.ok(glitch.split === 40 && glitch.flash === 0);
  assert.ok(shotAt(0.65, 5, "", [0.6], [], "shockwave").ring > 0.12 && shotAt(0.65, 5, "", [0.6], [], "soft").ring === 0);
  assert.deepEqual(shotAt(0.6, 5, "", [0.6], [], "punch"), shotAt(0.6, 5, "", [0.6], [], "")); // "" = punch, as before
});

test("the breath after a line matches the engine's pacing.scene_pad", () => {
  assert.equal(scenePad("Your cat is lying to you.", 0, 6), PAD.hook);
  assert.equal(scenePad("It hunts at night.", 2, 6), PAD.flow);
  assert.equal(scenePad("Why would it do that?", 2, 6), PAD.land);
  assert.equal(scenePad("It sleeps 16 hours a day.", 2, 6), PAD.land);
  assert.equal(scenePad("It actually sees in ultraviolet.", 2, 6), PAD.land);
  assert.equal(scenePad("វាដេក ១៦ ម៉ោង។", 2, 6), PAD.land);
  assert.equal(scenePad("And that's the loop.", 5, 6), PAD.end);
  assert.equal(scenePad("  ", 2, 6), 0);
});
