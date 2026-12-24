"use client";

import { useState } from "react";
import { api, type DraftSummary, type Lang, type Options, type VideoScript } from "@/lib/api";
import { addLanguage, oneLanguage, roomOf, separateWords, sharedWords, textKeysOf } from "@/lib/bilingual";
import { useCatalog } from "./ClipInspector";
import { themeCaptions } from "./LivePreview";
import { toDraft, type Draft } from "./Storyboard";
import { Button, Drawer, Field, useToast } from "./ui";

/** Add the draft's second language (or replace it): translate, paste a script, or take the words of another draft. */
export function AddLanguage({ draft, setDraft, script, lang, options, drafts, open, onClose }: {
  draft: Draft;
  setDraft: (update: (d: Draft) => Draft) => void;
  script: VideoScript; // what a translation is made from
  lang: Lang; // the language to add
  options: Options;
  drafts: DraftSummary[];
  open: boolean;
  onClose: () => void;
}) {
  const toast = useToast();
  const cat = useCatalog();
  const [busy, setBusy] = useState<"" | "translate" | "paste" | "draft">("");
  const [text, setText] = useState("");
  const [from, setFrom] = useState("");
  const name = options.langs[lang].name;
  const sameVideo = drafts.filter((d) => d.kind === "script" && d.lang === lang && d.id !== draft.id && d.scenes === draft.scenes.length);
  const textKeys = textKeysOf(cat);
  const join = (d: Draft, o: Draft, timings: boolean) => {
    const r = addLanguage(d, o, textKeys, timings);
    return { ...r, draft: separateWords(r.draft, textKeys, roomOf(cat)) };
  };

  /** A new script in the channel's voice for this language, and this draft's caption look in fonts that can write it. */
  async function dressed(words: VideoScript): Promise<Draft> {
    const profile = (await api.profiles().catch(() => [])).find((p) => p.id === draft.channel);
    const { font = "", headline_font = "", emphasis_font = "" } = profile ? themeCaptions(profile, options.styles?.fonts[lang] ?? []) : {};
    return {
      ...toDraft(words, lang, words.title, { rate: draft.rate, voice: (lang === "km" ? profile?.voice_km : profile?.voice) ?? "" }),
      captions: { ...draft.captions, font, headline_font, emphasis_font },
      facts: words.facts?.length ? words.facts : draft.facts,
    };
  }

  async function add(how: "translate" | "paste" | "draft", get: () => Promise<Draft>) {
    setBusy(how);
    try {
      const other = await get();
      const { draft: check, dropped } = join(draft, other, how === "draft"); // throws when they don't fit
      setDraft((d) => {
        if (d === draft) return check;
        // edited (or undone) meanwhile: add it to what's there now, unless it no longer fits
        return d.lang === draft.lang && d.scenes.length === other.scenes.length ? join(d, other, how === "draft").draft : d;
      });
      const shared = sharedWords(check.clips, textKeys);
      toast(
        `${name} added to this draft.` +
          (how === "draft" ? " The other draft is still in Drafts." : "") +
          (dropped ? ` ${dropped} of its graphics or sounds had no match here and were left out.` : "") +
          (shared ? ` ${shared} graphic${shared === 1 ? " shows" : "s show"} the same words in both languages: check ${shared === 1 ? "it" : "them"} in each.` : ""),
        "success",
      );
      setText("");
      onClose();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy("");
    }
  }

  return (
    <Drawer open={open} side="right" onClose={onClose} label={draft.alt ? `Change ${name}` : `Add ${name}`}>
      <div className="grid gap-6 p-4">
        <p className="m-0 text-base text-ink-soft">
          One draft, two languages: the footage, effects, music and sounds are shared. The voiceover, texts, captions and post text are each language&apos;s own.
        </p>
        <section className="grid gap-2">
          <h3 className="block-title">Translate this script</h3>
          <p className="m-0 text-sm text-ink-soft">Also translates the words in the graphics. Uses Gemini credit.</p>
          <Button
            variant="primary"
            loading={busy === "translate"}
            disabled={!cat || !!busy || !script.scenes.length}
            onClick={() =>
              void add("translate", async () => {
                // every scene, so the languages line up; the scenes without words stay as they are
                const all = { ...script, scenes: oneLanguage(draft).scenes.map(({ uid: _, ...s }) => s) }; // eslint-disable-line @typescript-eslint/no-unused-vars
                return dressed(await api.translate(all, lang));
              })
            }
          >
            Translate to {name}
          </Button>
        </section>
        <section className="grid gap-2">
          <Field label={`Or paste the ${name} script`} hint={`${draft.scenes.length} scenes, like this one`} htmlFor="other-script">
            <textarea id="other-script" lang={lang} rows={8} className="field-input resize-y" value={text} onChange={(e) => setText(e.target.value)} />
          </Field>
          <Button
            loading={busy === "paste"}
            disabled={!cat || !!busy || !text.trim()}
            onClick={() =>
              void add("paste", async () => {
                const r = await api.importScript(text);
                if (r.lang !== lang) throw new Error(`That script isn't in ${name}.`);
                return dressed(r.script);
              })
            }
          >
            Use this script
          </Button>
        </section>
        <section className="grid gap-2">
          <Field label={`Or use a ${name} draft you made`} hint="same video, same scenes" htmlFor="other-draft">
            <select id="other-draft" className="field-input" value={from} onChange={(e) => setFrom(e.target.value)}>
              <option value="">{sameVideo.length ? "Choose a draft…" : `No ${name} draft with ${draft.scenes.length} scenes`}</option>
              {sameVideo.map((d) => (
                <option key={d.id} value={d.id}>{d.title}</option>
              ))}
            </select>
          </Field>
          <Button
            loading={busy === "draft"}
            disabled={!cat || !!busy || !sameVideo.some((d) => d.id === from)}
            onClick={() =>
              void add("draft", async () => {
                const d = await api.draft(from);
                return toDraft(d.script, d.lang, d.topic, { voice: d.voice, rate: d.rate });
              })
            }
          >
            Add its words, voice and timing
          </Button>
        </section>
        {draft.alt && (
          <Button
            variant="danger"
            disabled={!!busy}
            onClick={() => {
              setDraft(oneLanguage);
              toast(`${name} removed from this draft. Undo brings it back.`);
              onClose();
            }}
          >
            Remove {name} from this draft
          </Button>
        )}
      </div>
    </Drawer>
  );
}
