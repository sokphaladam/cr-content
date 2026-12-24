import assert from "node:assert/strict";
import { test } from "node:test";
import type { Draft } from "@/components/Storyboard";
import type { EditDecision } from "./api";
import { addLanguage, oneLanguage, pairDecisions, separateWords, sharedWords, switchLang, type Span } from "./bilingual.ts";

const keys = (t: string) => (t === "Fact" ? ["unit"] : []);
const clip = (id: string, start: number, over = {}) => ({ id, track: "graphics", template: "Fact", sound: "", start, duration: 2, props: { unit: "sharks", accent: "#FF0000" }, ...over });
const make = (lang: string, words: string[], clips: unknown[]) =>
  ({
    id: lang, lang, title: `${lang} title`, voice: `${lang}-voice`, music: "a.mp3", alt: null, captions: { font: lang }, facts: [],
    scenes: words.map((w, i) => ({ uid: `s${i}`, narration: w, on_screen_text: w, media: `${i}.mp4`, broll: [{ media: "b", at: 1, duration: 2 }], texts: [{ text: w, at: 2, duration: 1 }] })),
    clips,
  }) as unknown as Draft;
const EN: Span[] = [{ start: 0, length: 10 }, { start: 10, length: 10 }];
const KM: Span[] = [{ start: 0, length: 5 }, { start: 5, length: 20 }];

test("switching trades the words, keeps the footage, and moves clips with their scene", () => {
  const { draft } = addLanguage(make("en", ["one", "two"], [clip("a", 15)]), make("km", ["muoy", "pir"], []), keys, false);
  const km = switchLang(draft, EN, KM, keys);
  assert.deepEqual([km.lang, km.title, km.voice, km.music, km.captions.font], ["km", "km title", "km-voice", "a.mp3", "km"]);
  assert.deepEqual(km.scenes.map((s) => [s.narration, s.media, s.uid]), [["muoy", "0.mp4", "s0"], ["pir", "1.mp4", "s1"]]);
  assert.equal(km.clips[0].start, 15); // halfway into scene 2: 5 + 20 / 2
  assert.deepEqual([km.scenes[0].broll![0].at, km.scenes[1].broll![0].at], [0.5, 2]);
  assert.equal(km.scenes[0].texts![0].text, "muoy");
  const back = switchLang(km, KM, EN, keys);
  const saved = (d: Draft) => JSON.parse(JSON.stringify(oneLanguage(d)));
  assert.deepEqual(saved(back), saved(draft)); // nothing drifts
});

test("another draft of the same video keeps its own timing, until the clip is moved", () => {
  const { draft, dropped } = addLanguage(make("en", ["one", "two"], [clip("a", 15)]), make("km", ["muoy", "pir"], [clip("x", 7.3, { props: { unit: "ត្រី", accent: "#0000FF" } }), clip("y", 1)]), keys, true);
  assert.equal(dropped, 1);
  const km = switchLang(draft, EN, KM, keys);
  assert.equal(km.clips[0].start, 7.3);
  assert.deepEqual(km.clips[0].props, { unit: "ត្រី", accent: "#FF0000" }); // its words, the shared design
  const moved = { ...draft, clips: [{ ...draft.clips[0], start: 10 }] };
  assert.equal(switchLang(moved, EN, KM, keys).clips[0].start, 5); // follows the move, not the old 7.3
});

test("a planned cutaway keeps the length each language planned it for", () => {
  const planned = (lang: string, at: number, basis: number) => {
    const d = make(lang, ["one"], []);
    d.scenes[0].broll = [{ media: "b", at, duration: 3, basis }];
    return d;
  };
  const { draft } = addLanguage(planned("en", 3.1, 6.2), planned("km", 2.7, 5.4), keys, true);
  const km = switchLang(draft, EN, KM, keys);
  assert.deepEqual([km.scenes[0].broll![0].at, km.scenes[0].broll![0].basis], [2.7, 5.4]);
  const en = switchLang(km, KM, EN, keys).scenes[0].broll![0];
  assert.deepEqual([en.at, en.basis], [3.1, 6.2]);
});

test("a scene added in one language is blank in the other", () => {
  const { draft } = addLanguage(make("en", ["one"], []), make("km", ["muoy"], []), keys, false);
  const more = { ...draft, scenes: [...draft.scenes, { ...draft.scenes[0], uid: "new", narration: "three", alt: undefined }] };
  const km = switchLang(more, EN, KM, keys);
  assert.equal(km.scenes[1].narration, "");
  assert.equal(switchLang(km, KM, EN, keys).scenes[1].narration, "three");
});

test("different scene counts or the same language are refused", () => {
  assert.throws(() => addLanguage(make("en", ["one"], []), make("km", ["a", "b"], []), keys, false), /has 1, the other has 2/);
  assert.throws(() => addLanguage(make("en", ["one"], []), make("en", ["one"], []), keys, false), /same language/);
});

test("graphics added while one language was in front get each language's own words", () => {
  const keys = (t: string) => (t === "Paper" ? ["shown", "unit", "label", "note"] : []);
  const { draft } = addLanguage(make("en", ["Up to 9 minutes pass."], []), make("km", ["អាច 9 នាទី ទើបលោត"], []), keys, false);
  draft.scenes[0].on_screen_text = "SOURCE | Reviewed";
  draft.scenes[0].alt!.on_screen_text = "ប្រភព | ពិនិត្យ";
  const props = { shown: "9", unit: "MINUTES", label: "ប្រភព", note: "ពិនិត្យ" };
  const d = { ...draft, clips: [clip("p", 1, { template: "Paper", props, alt: { props } })] } as unknown as Draft;
  const fixed = separateWords(d, keys);
  assert.deepEqual(fixed.clips[0].props, { shown: "9", unit: "MINUTES", label: "SOURCE", note: "Reviewed" });
  assert.deepEqual(fixed.clips[0].alt!.props, { shown: "9", unit: "នាទី", label: "ប្រភព", note: "ពិនិត្យ" });
  assert.equal(separateWords(fixed, keys), fixed); // once; words of their own are left alone
  assert.equal(separateWords(d, keys, () => 3).clips[0].props.label, "ប្រភព"); // too long to be drawn there
  assert.deepEqual([sharedWords(d.clips, keys), sharedWords(fixed.clips, keys)], [1, 0]);
});

test("a style pack planned in both languages puts both on one graphic, by scene", () => {
  const dec = (id: string, scene: number, start: number, unit: string): EditDecision => ({ id, kind: "graphic", scene, reason: "", essential: false, clip: { track: "graphics", template: "Fact", start, duration: 2, props: { unit, accent: "#1" } } });
  const [a, b] = pairDecisions([dec("p1", 0, 1, "one"), dec("p2", 1, 11, "two")], [dec("p1", 0, 6, "pir")], ["s0", "s1"], ["s1"], keys);
  assert.equal(a.clip!.alt, undefined);
  assert.deepEqual(b.clip!.alt, { at: [6, 2], ref: [11, 2], props: { unit: "pir" } });
});
