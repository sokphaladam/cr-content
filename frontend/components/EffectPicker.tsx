"use client";

import { Player } from "@remotion/player";
import { Sparkles } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, fileUrl, LONG_TRANSITIONS, TRANSITIONS, type CaptionStyle, type Clip, type Effect, type HitStyle, type Lang, type Motion, type Scene, type SceneTransition, type TimelineCatalog } from "@/lib/api";
import type { DraftScene } from "./SceneCard";
import { isImagePath } from "@/lib/format";
import { templateDefaults } from "@/lib/templates";
import { useCatalog } from "./ClipInspector";
import { liveComponent, liveProps, playsLive, useLiveGraphics } from "./LiveGraphic";
import { cutCss, houseOf, type FrameEdits } from "./LivePreview";
import { Spinner } from "./ui";

const ENTER_LABELS: Record<string, string> = { none: "None", fade: "Fade", pop: "Pop", slide_up: "Slide up", slide_left: "Slide in", wipe: "Wipe" };

/** Pick a look by seeing it: under the preview, the selected graphic's template and how it comes in and goes out,
 *  or (no graphic selected) the scene's camera move and effects. Hovering an option plays it in the small preview;
 *  clicking applies it. */
export function EffectPicker({ edit, scene, footage, index, lang }: {
  edit: FrameEdits; scene: DraftScene; footage: string | null; index: number; lang: Lang;
}) {
  const cat = useCatalog();
  // folded by default: open, it takes height from the preview (remembered per viewer)
  const [open, setOpen] = useState(() => {
    try {
      return localStorage.getItem("effect-picker-open") === "1";
    } catch {
      return false;
    }
  });
  const [tab, setTab] = useState<"effects" | "transitions">("effects");
  const toggle = () => {
    setOpen(!open);
    try {
      localStorage.setItem("effect-picker-open", open ? "0" : "1");
    } catch {
      // a private window: it just isn't remembered
    }
  };
  const clip = (edit.clips ?? []).find((c) => c.id === edit.selectedClip && c.track === "graphics");
  const what = clip ? `Graphic: ${cat?.templates[clip.template]?.label ?? clip.template}` : `Scene ${index + 1}: camera and effects`;
  return (
    <div className="flex flex-col gap-1.5">
      <button type="button" aria-expanded={open} onClick={toggle}
        className="flex h-8 cursor-pointer items-center justify-center gap-1.5 rounded-lg text-sm font-semibold text-ink-soft hover:bg-ink/[0.05] hover:text-ink">
        <Sparkles className="size-3.5" />
        {open ? "Hide effects" : `Effects · ${what}`}
      </button>
      {open && (
        <div role="tablist" className="flex gap-1">
          {(["effects", "transitions"] as const).map((t) => (
            <button key={t} type="button" role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
              className={`h-7 cursor-pointer rounded-full px-3 text-sm font-semibold ${tab === t ? "bg-ink text-white" : "text-ink-soft hover:bg-ink/[0.05]"}`}>
              {t === "effects" ? "Effects" : "Transitions"}
            </button>
          ))}
        </div>
      )}
      {open && tab === "transitions" && (
        <TransitionPicker scene={scene} footage={footage} first={index === 0} patch={(p) => edit.patchScene(scene.uid, () => p)} />
      )}
      {open && tab === "effects" && (clip && edit.patchClip
        ? <GraphicPicker clip={clip} cat={cat} lang={lang} captions={edit.captions} patch={(p) => edit.patchClip!(clip.id, p)} />
        : <ScenePicker scene={scene} footage={footage} first={index === 0} look={edit.look ?? ""}
            patch={(p) => edit.patchScene(scene.uid, () => p)} />)}
    </div>
  );
}

function Chip({ on, label, onPick, onHover }: { on: boolean; label: string; onPick: () => void; onHover: (h: boolean) => void }) {
  return (
    <button type="button" aria-pressed={on} onClick={onPick} onPointerEnter={() => onHover(true)} onPointerLeave={() => onHover(false)}
      onFocus={() => onHover(true)} onBlur={() => onHover(false)}
      className={`h-8 shrink-0 cursor-pointer rounded-full border px-3 text-sm font-semibold transition-colors ${
        on ? "border-cobalt bg-cobalt text-white" : "border-ink/15 bg-panel text-ink hover:border-cobalt hover:text-cobalt"}`}>
      {label}
    </button>
  );
}

function Row({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-2">
      <span className="w-20 shrink-0 text-xs font-semibold tracking-wide text-ink-soft uppercase">{title}</span>
      <div className="flex min-w-0 flex-1 gap-1.5 overflow-x-auto pb-1">{children}</div>
    </div>
  );
}

/* ---------- the cut into a scene ---------- */

function TransitionPicker({ scene, footage, first, patch }: {
  scene: Scene; footage: string | null; first: boolean; patch: (p: Partial<Scene>) => void;
}) {
  if (first) return <p className="m-0 rounded-xl border border-ink/10 bg-paper p-2.5 text-xs text-ink-soft">The first scene has no cut into it. Pick a later scene to set its transition.</p>;
  // a long video's scene (it carries its job scene number) cuts the way the long render can (as SceneCard's Cut in)
  const long = scene.source_n !== undefined;
  const options: { value: string; label: string }[] = long ? LONG_TRANSITIONS : TRANSITIONS;
  const current = scene.transition || "cut";
  return (
    <div className="flex flex-col gap-1.5 rounded-xl border border-ink/10 bg-paper p-2.5">
      <p className="m-0 text-xs text-ink-soft">How the cut into this scene looks. Hover to play it, click to use it.</p>
      <div className="flex flex-wrap gap-2">
        {options.map((o) => (
          <MiniCut key={o.value} kind={o.value} label={o.label} footage={footage} on={current === o.value}
            onPick={() => patch({ transition: (o.value === "cut" && !long ? "" : o.value) as SceneTransition })} />
        ))}
      </div>
    </div>
  );
}

/** A tile that plays cut style `kind` slowed down while hovered: a dark "scene before" cutting to this scene. */
function MiniCut({ kind, label, footage, on, onPick }: { kind: string; label: string; footage: string | null; on: boolean; onPick: () => void }) {
  const [phase, setP] = useState(0.6);
  const [playing, setPlaying] = useState(false);
  const p = playing ? phase : 0.6; // -1..1 through the cut; at rest, just after it
  const raf = useRef(0);
  useEffect(() => {
    if (!playing) return;
    const start = performance.now();
    const tick = (now: number) => {
      const t = ((now - start) / 1000) % 1.8; // 1.2 s through the cut, then a short hold
      setP(Math.min(1, t / 0.6 - 1));
      raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf.current);
  }, [playing]);
  const after = p >= 0 || kind === "dissolve";
  const opacity = kind === "dissolve" ? (p + 1) / 2 : 1;
  const url = footage ? fileUrl(footage) : "";
  return (
    <button type="button" aria-pressed={on} onClick={onPick} onPointerEnter={() => setPlaying(true)} onPointerLeave={() => setPlaying(false)}
      onFocus={() => setPlaying(true)} onBlur={() => setPlaying(false)}
      className="flex w-16 cursor-pointer flex-col items-center gap-1 text-[11px] font-semibold text-ink">
      <span className={`relative aspect-[9/16] w-full overflow-hidden rounded-lg border-2 bg-[linear-gradient(160deg,#1e3c72,#2a5298_45%,#6a11cb)] ${on ? "border-cobalt" : "border-transparent"}`}>
        <span className="absolute inset-0" style={cutCss(kind, p)}>
          {after && url && (isImagePath(footage!)
            // eslint-disable-next-line @next/next/no-img-element -- a local file served by the engine
            ? <img src={url} alt="" className="h-full w-full object-cover" style={{ opacity }} />
            : <video src={url} muted playsInline className="h-full w-full object-cover" style={{ opacity }} />)}
        </span>
      </span>
      <span className={`w-full truncate text-center ${on ? "text-cobalt" : ""}`}>{label}</span>
    </button>
  );
}

/* ---------- a graphic: its template, entrance and exit ---------- */

function GraphicPicker({ clip, cat, lang, captions, patch }: {
  clip: Clip; cat: TimelineCatalog | null; lang: Lang; captions: CaptionStyle; patch: (p: Partial<Clip>) => void;
}) {
  const [trial, setTrial] = useState<{ template?: string; props?: Record<string, string | number> } | null>(null);
  const def = cat?.templates[clip.template];
  const choices = (key: string) => def?.fields.find((f) => f.key === key)?.options ?? [];
  // a template switch keeps the text and settings both templates share
  const switched = (t: string) => {
    const next = cat!.templates[t];
    const keep = Object.fromEntries(Object.entries(clip.props).filter(([k]) => next.fields.some((f) => f.key === k)));
    return { template: t, template_version: next.version, props: { ...templateDefaults(next), ...keep } };
  };
  const shown: Clip = trial?.template ? { ...clip, ...switched(trial.template) } : { ...clip, props: { ...clip.props, ...trial?.props } };
  const hover = (t: typeof trial) => (h: boolean) => setTrial(h ? t : null);
  return (
    <div className="flex gap-3 rounded-xl border border-ink/10 bg-paper p-2.5">
      <MiniGraphic clip={shown} lang={lang} captions={captions} />
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <p className="m-0 text-xs text-ink-soft">Hover to see it, click to use it.</p>
        {["enter", "exit"].map((key) => choices(key).length > 0 && (
          <Row key={key} title={key === "enter" ? "Comes in" : "Goes out"}>
            {choices(key).map((o) => (
              <Chip key={o} label={ENTER_LABELS[o] ?? o} on={clip.props[key] === o} onPick={() => patch({ props: { ...clip.props, [key]: o } })}
                onHover={hover({ props: { [key]: o } })} />
            ))}
          </Row>
        ))}
        <Row title="Graphic">
          {Object.entries(cat?.templates ?? {}).filter(([t]) => playsLive(t)).map(([t, d]) => (
            <Chip key={t} label={d.label} on={clip.template === t} onPick={() => t !== clip.template && patch(switched(t))} onHover={hover({ template: t })} />
          ))}
        </Row>
      </div>
    </div>
  );
}

/** The graphic playing on a loop, in the project's look (the render's own template, live). */
function MiniGraphic({ clip, lang, captions }: { clip: Clip; lang: Lang; captions: CaptionStyle }) {
  const live = useLiveGraphics([clip], lang, houseOf(captions));
  const props = liveProps(live, clip);
  const frames = Math.max(12, Math.round(clip.duration * 30));
  return (
    <div className="relative aspect-[9/16] w-20 shrink-0 overflow-hidden rounded-lg bg-[linear-gradient(160deg,#1e3c72,#2a5298_45%,#6a11cb)]">
      {props && playsLive(clip.template) ? (
        <Player component={liveComponent(clip.template)} inputProps={{ ...props, ...live.house, seconds: clip.duration }}
          compositionWidth={1080} compositionHeight={1920} durationInFrames={frames} fps={30} autoPlay loop
          style={{ width: "100%", height: "100%" }} />
      ) : (
        <span className="absolute inset-0 grid place-items-center"><Spinner /></span>
      )}
    </div>
  );
}

/* ---------- a scene: its camera move and effects (photos), or its calm and speed (video clips) ---------- */

function ScenePicker({ scene, footage, first, look, patch }: {
  scene: Scene; footage: string | null; first: boolean; look: string; patch: (p: Partial<Scene>) => void;
}) {
  const photo = !!footage && isImagePath(footage);
  const [labels, setLabels] = useState<{ motions: Record<string, string>; effects: Record<string, string>; hits: Record<string, string> } | null>(null);
  const [trial, setTrial] = useState<{ motion?: Motion | ""; effects?: Effect[]; hit?: HitStyle } | null>(null);
  useEffect(() => {
    if (labels) return;
    api.artStatus().then((s) => setLabels({ motions: s.motions, effects: s.effects, hits: s.hit_styles ?? {} }))
      .catch(() => setLabels({ motions: {}, effects: {}, hits: {} }));
  }, [labels]);
  const effects = scene.effects ?? [];
  const toggled = (e: Effect) => (effects.includes(e) ? effects.filter((x) => x !== e) : [...effects, e]);
  const hover = (t: typeof trial) => (h: boolean) => setTrial(h ? t : null);
  const hitStyle = scene.hit_style || "punch";
  // how its hits look (pacing.HIT_STYLES): hovering one on a photo plays a hit in the small preview
  const hitRow = (
    <Row title="Hit look">
      {Object.entries(labels?.hits ?? {}).map(([h, label]) => (
        <Chip key={h} label={label} on={hitStyle === h} onPick={() => patch({ hit_style: h as HitStyle })}
          onHover={photo ? hover({ hit: h as HitStyle }) : () => {}} />
      ))}
    </Row>
  );

  if (!photo) {
    // a video clip: the render moves it with its own motion; the scene's calm and speed are what change it
    const speed = scene.speed ?? 1;
    const calm = scene.calm === "on" || scene.calm === "auto";
    return (
      <div className="flex flex-col gap-1.5 rounded-xl border border-ink/10 bg-paper p-2.5">
        <p className="m-0 text-xs text-ink-soft">This scene is a video clip: its own motion plays. Camera moves and effects are for photos.</p>
        <Row title="Hits">
          <Chip label="Punchy (zoom hits, flash)" on={!calm} onPick={() => patch({ calm: "off" })} onHover={() => {}} />
          <Chip label="Calm" on={calm} onPick={() => patch({ calm: "on" })} onHover={() => {}} />
        </Row>
        {hitRow}
        <Row title="Speed">
          {[1, 0.75, 0.5].map((v) => (
            <Chip key={v} label={v === 1 ? "Normal" : v === 0.5 ? "Slow motion" : "Slower"} on={speed === v} onPick={() => patch({ speed: v })} onHover={() => {}} />
          ))}
        </Row>
      </div>
    );
  }
  const motion = trial?.motion ?? scene.motion ?? "";
  const shownEffects = trial?.effects ?? effects;
  return (
    <div className="flex gap-3 rounded-xl border border-ink/10 bg-paper p-2.5">
      <MiniShot media={footage!} motion={motion} effects={shownEffects} first={first} look={look} hit={trial?.hit ?? ""} />
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <p className="m-0 text-xs text-ink-soft">Hover to see it (made by the render, a few seconds), click to use it.</p>
        <Row title="Camera">
          <Chip label="Auto" on={!scene.motion} onPick={() => patch({ motion: "" })} onHover={hover({ motion: "" })} />
          {Object.entries(labels?.motions ?? {}).filter(([m]) => m !== "breathe").map(([m, label]) => (
            <Chip key={m} label={label} on={scene.motion === m} onPick={() => patch({ motion: m as Motion })} onHover={hover({ motion: m as Motion })} />
          ))}
        </Row>
        {hitRow}
        <Row title="Effects">
          {Object.entries(labels?.effects ?? {}).filter(([e]) => e !== "vignette").map(([e, label]) => (
            <Chip key={e} label={label} on={effects.includes(e as Effect)} onPick={() => patch({ effects: toggled(e as Effect) })}
              onHover={hover({ effects: toggled(e as Effect) })} />
          ))}
        </Row>
      </div>
    </div>
  );
}

/** The scene's photo moving as the render will move it: a short clip the engine makes (cached), shortly after the
 *  hovered or chosen option settles. */
function MiniShot({ media, motion, effects, first, look, hit }: {
  media: string; motion: Motion | ""; effects: Effect[]; first: boolean; look: string; hit: HitStyle | "";
}) {
  const [clip, setClip] = useState<{ key: string; url: string } | null>(null);
  const [error, setError] = useState("");
  const key = JSON.stringify([media, motion, effects, first, look, hit]);
  useEffect(() => {
    let alive = true;
    const timer = window.setTimeout(() => {
      setError("");
      api.previewSceneShot({ media, motion, effects, first, look, hit_style: hit })
        .then((m) => alive && setClip({ key, url: fileUrl(m.media) }))
        .catch((e) => alive && setError((e as Error).message));
    }, 350);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- key captures every input
  }, [key]);
  return (
    <div className="relative aspect-[9/16] w-20 shrink-0 overflow-hidden rounded-lg bg-media">
      {clip && <video key={clip.url} src={clip.url} autoPlay loop muted playsInline className="h-full w-full object-cover" />}
      {(!clip || clip.key !== key) && !error && <span className="absolute inset-0 grid place-items-center bg-black/30"><Spinner /></span>}
      {error && <span className="absolute inset-0 grid place-items-center p-1 text-center text-[10px] text-white">{error}</span>}
    </div>
  );
}
