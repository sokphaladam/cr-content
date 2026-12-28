// node --test: the timeline clip edits (M4)
import assert from "node:assert/strict";
import { test } from "node:test";
import type { Clip } from "./api.ts";
import { audible, captionBlocks, clampStart, duplicate, duplicateIn, makeClip, moveTo, newId, nudge, pasteAt, replace, rippleDelete, snap, snapTargets, speedToEnd, split, splitAt, trimEnd, trimStart } from "./clips.ts";

const sound = (over: Partial<Clip> = {}) => makeClip([], "sfx", 2, { sound: "impact", duration: 1, ...over });

test("new clips get unique ids and sensible lengths", () => {
  const a = makeClip([], "graphics", 1.234);
  assert.equal(a.id, "clip-1");
  assert.equal(a.start, 1.23);
  assert.equal(a.duration, 3);
  const b = makeClip([a, { ...a, id: "clip-2" }], "sfx", 0);
  assert.equal(b.id, "clip-3");
  assert.equal(newId([]), "clip-1");
});

test("snap sticks to the nearest target within the tolerance", () => {
  assert.equal(snap(4.93, [5, 10], 0.1), 5);
  assert.equal(snap(4.7, [5, 10], 0.1), 4.7);
  assert.equal(snap(5.04, [4.98, 5.05], 0.1), 5.05);
  const clips = [sound(), { ...sound(), id: "o", start: 6 }];
  assert.deepEqual(snapTargets(clips, "clip-1", [0.5]), [0.5, 6, 7]);
});

test("moving snaps by either edge and never goes before 0", () => {
  const c = sound();
  assert.equal(moveTo(c, 4.95, [5], 0.1).start, 5); // start onto 5
  assert.equal(moveTo(c, 3.96, [5], 0.1).start, 4); // end onto 5
  assert.equal(moveTo(c, -3, [], 0.1).start, 0);
});

test("trimming the head moves into the sound; the tail stops at the file's end", () => {
  const c = sound({ start: 2, duration: 1, source_in: 0.2 });
  const t = trimStart(c, 2.5);
  assert.deepEqual([t.start, t.duration, t.source_in], [2.5, 0.5, 0.7]);
  assert.equal(trimStart(c, 1).start, 1.8); // only 0.2 s of sound before it
  assert.equal(trimStart(c, 9).duration, 0.1); // never shorter than MIN_LEN
  assert.equal(trimEnd(c, 9, 1.5).duration, 1.3); // 1.5 s file, starting 0.2 s in
  const g = makeClip([], "graphics", 1);
  assert.equal(trimEnd(g, 9).duration, 8); // a graphic can be as long as you like
  assert.equal(trimStart(g, 0).source_in, 0);
});

test("split carries the sound on and keeps fades on the outer ends", () => {
  const c = sound({ start: 2, duration: 2, source_in: 0.5, fade_in: 0.3, fade_out: 0.4 });
  const [a, b] = split(c, 3, "clip-9")!;
  assert.deepEqual([a.start, a.duration, a.fade_in, a.fade_out], [2, 1, 0.3, 0]);
  assert.deepEqual([b.id, b.start, b.duration, b.source_in, b.fade_in, b.fade_out], ["clip-9", 3, 1, 1.5, 0, 0.4]);
  assert.equal(split(c, 2.05, "x"), null); // too close to an edge
  assert.equal(split(c, 5, "x"), null);
});

test("duplicate and replace", () => {
  const c = makeClip([], "graphics", 1, { template: "Fact", props: { shown: "3" } });
  const d = duplicate(c, [c]);
  assert.deepEqual([d.id, d.start], ["clip-2", 4]);
  d.props.shown = "9";
  assert.equal(c.props.shown, "3"); // props copied, not shared
  assert.deepEqual(replace([c, d], c.id, () => []).map((x) => x.id), ["clip-2"]);
  assert.deepEqual(replace([c], c.id, (x) => split(x, 2, "s")!).map((x) => x.id), ["clip-1", "s"]);
});

test("solo and mute decide what the preview plays", () => {
  assert.equal(audible({}, "sfx"), true);
  assert.equal(audible({ sfx: { mute: true, solo: false, volume: 1, locked: false, hidden: false } }, "sfx"), false);
  const soloVoice = { voice: { mute: false, solo: true, volume: 1, locked: false, hidden: false } };
  assert.equal(audible(soloVoice, "voice"), true);
  assert.equal(audible(soloVoice, "music"), false);
});

test("array-level split and duplicate", () => {
  const c = makeClip([], "sfx", 0, { duration: 2 });
  assert.deepEqual(splitAt([c], c.id, 1).map((x) => [x.id, x.start]), [["clip-1", 0], ["clip-2", 1]]);
  assert.equal(splitAt([c], c.id, 5).length, 1);
  assert.equal(splitAt([c], "missing", 1).length, 1);
  assert.deepEqual(duplicateIn([c], c.id).map((x) => x.start), [0, 2]);
  // after a split, the copy of the first half skips past the second half instead of covering it
  const halves = splitAt([c], c.id, 1);
  assert.deepEqual(duplicateIn(halves, "clip-1").map((x) => x.start), [0, 1, 2]);
  const other = makeClip([], "graphics", 2, { id: "g", duration: 5 });
  assert.equal(duplicateIn([c, other], c.id)[2].start, 2); // another lane's clip doesn't count
});

test("paste keeps the copied spacing at the playhead, with new ids and no director origin", () => {
  const a = sound({ id: "clip-1", start: 2, origin: "director" });
  const b = sound({ id: "clip-2", start: 3.5 });
  const [out, ids] = pasteAt([a, b], [a, b], 10);
  assert.equal(out.length, 4);
  assert.deepEqual(ids, ["clip-3", "clip-4"]);
  assert.deepEqual(out.slice(2).map((c) => c.start), [10, 11.5]);
  assert.equal(out[2].origin, undefined);
});

test("nudge moves a group together and stops it at 0 s", () => {
  const a = sound({ id: "clip-1", start: 0.3 });
  const b = sound({ id: "clip-2", start: 2 });
  const c = sound({ id: "clip-3", start: 5 });
  assert.deepEqual(nudge([a, b, c], ["clip-1", "clip-2"], 1).map((x) => x.start), [1.3, 3, 5]);
  assert.deepEqual(nudge([a, b, c], ["clip-1", "clip-2"], -1).map((x) => x.start), [0, 1.7, 5]);
});

test("ripple delete closes the gap on the deleted clips' lane only", () => {
  const a = sound({ id: "a", start: 0, duration: 2 });
  const b = sound({ id: "b", start: 1, duration: 2 }); // overlaps a: 0-3 is gone, counted once
  const c = sound({ id: "c", start: 5, duration: 1 });
  const g = makeClip([], "graphics", 5, { id: "g" });
  const out = rippleDelete([a, b, c, g], ["a", "b"]);
  assert.deepEqual(out.map((x) => [x.id, x.start]), [["c", 2], ["g", 5]]);
  assert.deepEqual(rippleDelete([a, c], ["c"]).map((x) => [x.id, x.start]), [["a", 0]]);
});

test("captions on the timeline: grouped like the preview, cut words dropped, shifted past the cut", () => {
  const w = (text: string, start: number) => ({ text, start, end: start + 0.3 });
  const seg = { start: 10, cuts: [[1, 2]] as [number, number][], voice: { words: [w("a", 0), w("b", 0.5), w("gone", 1.2), w("c", 2.1), w("d", 2.6)] } };
  const blocks = captionBlocks(seg, 2);
  assert.deepEqual(blocks.map((b) => b.text), ["a b", "c d"]);
  assert.equal(blocks[0].start, 10);
  assert.ok(Math.abs(blocks[0].end - 11.1) < 1e-9); // "c" at 2.1 s, less the 1 s cut
  assert.ok(Math.abs(blocks[1].end - 12.05) < 1e-9); // 0.15 s past "d"
  assert.deepEqual(captionBlocks({ start: 0, cuts: [], voice: null }, 3), []);
});

test("a scene's footage start and end stay inside the clip and the speed range", () => {
  assert.equal(clampStart(11, 3, 47), 11);
  assert.equal(clampStart(46, 3, 47), 44); // else it would loop back to the clip's first frames
  assert.equal(clampStart(1, 3, 2), 0); // a clip shorter than the scene
  assert.equal(speedToEnd(11, 14, 3), 1);
  assert.equal(speedToEnd(11, 17, 3), 2);
  assert.equal(speedToEnd(11, 40, 3), 3);
  assert.equal(speedToEnd(11, 5, 3), 0.25); // an end before the start
});
