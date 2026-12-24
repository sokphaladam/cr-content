"use client";

import { useEffect, useState } from "react";
import { api, type ChannelProfile, type Lang, type Options, type VideoSummary } from "@/lib/api";
import { REGION, voiceName } from "./Storyboard";
import { Button, Drawer, Field, useToast } from "./ui";

/** A long video's second language: made as a linked video with the same footage, or one you already made, linked. */
export function AddLongLanguage({ lang, linked, channel, options, videos, onLanguage, open, onClose }: {
  lang: Lang; // the other language
  linked: boolean;
  channel: string;
  options: Options;
  videos: VideoSummary[];
  onLanguage: (make: (name: string) => Promise<string | null>) => Promise<void>;
  open: boolean;
  onClose: () => void;
}) {
  const toast = useToast();
  const [busy, setBusy] = useState("");
  const [text, setText] = useState("");
  const [other, setOther] = useState("");
  const [voice, setVoice] = useState("");
  const [profiles, setProfiles] = useState<ChannelProfile[]>([]);
  useEffect(() => {
    if (open) api.profiles().then(setProfiles, () => {});
  }, [open]);
  const name = options.langs[lang].name;
  const { voices } = options.langs[lang];
  const profile = profiles.find((p) => p.id === channel);
  const usual = (lang === "km" ? profile?.voice_km : profile?.voice) || voices[0];
  const theirs = videos.filter((v) => v.lang === lang);

  async function run(what: string, make: (video: string) => Promise<string | null>, said: string) {
    setBusy(what);
    try {
      await onLanguage(make);
      toast(said, "success");
      setText("");
      onClose();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy("");
    }
  }
  const add = (what: string, script: string) =>
    run(what, async (video) => (await api.addLongLanguage(video, lang, script, voice || usual)).id, `Making the ${name} version. It opens here once its script is ready.`);

  return (
    <Drawer open={open} side="right" onClose={onClose} label={linked ? "Two languages" : `Add ${name}`}>
      <div className="grid gap-6 p-4">
        <p className="m-0 text-base text-ink-soft">
          Footage, scene order, sounds, graphics and music are shared: change them in one language and the other follows. The script, voiceover, timing, captions and post text are each language&apos;s own.
        </p>
        {linked ? (
          <section className="grid gap-2">
            <p className="m-0 text-sm text-ink-soft">To add, split or delete scenes, unlink the languages first. Both videos are kept, but changes in one no longer reach the other.</p>
            <Button loading={busy === "unlink"} disabled={!!busy} onClick={() => void run("unlink", async (video) => (await api.unlinkLong(video), null), "Unlinked. Both videos are still in the library.")}>
              Unlink {name}
            </Button>
          </section>
        ) : (
          <>
            <Field label="Narrator" hint="Gemini voices use credit for the whole script" htmlFor="long-voice">
              <select id="long-voice" className="field-input" value={voice || usual} onChange={(e) => setVoice(e.target.value)}>
                {voices.map((v) => (
                  <option key={v} value={v}>{voiceName(v)} · {REGION[v.split("-").slice(0, 2).join("-")] ?? name}{v === usual ? " ★" : ""}</option>
                ))}
              </select>
            </Field>
            <section className="grid gap-2">
              <h3 className="block-title">Translate this script</h3>
              <p className="m-0 text-sm text-ink-soft">Also translates the words in the graphics. Uses Gemini credit.</p>
              <Button variant="primary" loading={busy === "translate"} disabled={!!busy} onClick={() => void add("translate", "")}>
                Translate to {name}
              </Button>
            </section>
            <section className="grid gap-2">
              <Field label={`Or paste the ${name} script`} hint="the same scenes as this video" htmlFor="long-script">
                <textarea id="long-script" lang={lang} rows={8} className="field-input resize-y" value={text} onChange={(e) => setText(e.target.value)} />
              </Field>
              <Button loading={busy === "paste"} disabled={!!busy || !text.trim()} onClick={() => void add("paste", text)}>
                Use this script
              </Button>
            </section>
            <section className="grid gap-2">
              <Field label={`Or link a ${name} long video you made`} hint="same script, same scenes" htmlFor="long-other">
                <select id="long-other" className="field-input" value={other} onChange={(e) => setOther(e.target.value)}>
                  <option value="">{theirs.length ? "Choose a video…" : `No ${name} long videos yet`}</option>
                  {theirs.map((v) => (
                    <option key={v.name} value={v.name}>{v.title}</option>
                  ))}
                </select>
              </Field>
              <Button loading={busy === "link"} disabled={!!busy || !other} onClick={() => void run("link", async (video) => (await api.linkLong(video, other), null), `Linked. Switch with EN | ខ្មែរ at the top.`)}>
                Link it
              </Button>
            </section>
          </>
        )}
      </div>
    </Drawer>
  );
}
