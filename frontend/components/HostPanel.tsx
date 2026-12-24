"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import { api, fileUrl, HOST_PLACES, newHost, type Host, type HostPlace, type HostRuntime, type Lang } from "@/lib/api";
import { motionOf, withMotion, withPreset, type MotionKey, type MotionPreset } from "@/lib/hostMotion";
import type { HostPreviewState } from "@/lib/useHostPreview";
import { Button, Field, Segmented } from "./ui";

const CHARACTERS: { value: Host["character"]; label: string }[] = [{ value: "jackdaw", label: "Jackdaw" }, { value: "raven", label: "Raven detective" }];
const still = (character: Host["character"]) => `/host-${character}.webp`; // made by crcontent/host/<character>/build.py
const SIZE = { min: 0.15, max: 2.5 }; // crcontent/script.py HostPlace
const between = (v: number, min: number, max: number) => Math.min(Math.max(v, min), max);

/** The host on the preview: drag it to move it, drag its handle to resize it. A still: it talks in the render. */
export function HostItem({ character, place, frame, onMove }: {
  character: Host["character"];
  place: HostPlace;
  frame: RefObject<HTMLDivElement | null>;
  onMove?: (place: HostPlace) => void;
}) {
  const grab = useRef<{ x: number; y: number; from: HostPlace; resize: boolean } | null>(null);
  const start = (e: React.PointerEvent<HTMLElement>, resize: boolean) => {
    if (e.button !== 0 || !onMove) return;
    e.preventDefault();
    e.stopPropagation();
    e.currentTarget.setPointerCapture(e.pointerId);
    grab.current = { x: e.clientX, y: e.clientY, from: place, resize };
  };
  const move = (e: React.PointerEvent<HTMLElement>) => {
    const box = frame.current?.getBoundingClientRect();
    const g = grab.current;
    if (!g || !box) return;
    e.stopPropagation();
    const dx = (e.clientX - g.x) / box.width, dy = (e.clientY - g.y) / box.height;
    onMove?.(
      g.resize // right or up = bigger, around its middle
        ? { ...g.from, size: between(g.from.size + 2 * (dx - (dy * box.height) / box.width), SIZE.min, SIZE.max) }
        : { ...g.from, x: between(g.from.x + dx, -0.5, 1.5), y: between(g.from.y + dy, -0.5, 1.5) },
    );
  };
  const drag = { onPointerMove: move, onPointerUp: () => { grab.current = null; }, onPointerCancel: () => { grab.current = null; } };
  // the bird fills only the middle of its square picture: the rest shouldn't catch the mouse
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden">
      <div className="absolute aspect-square -translate-x-1/2 -translate-y-1/2"
        style={{ left: `${place.x * 100}%`, top: `${place.y * 100}%`, width: `${place.size * 100}%` }}>
        {/* eslint-disable-next-line @next/next/no-img-element -- a static still */}
        <img src={still(character)} alt="" draggable={false} className="h-full w-full" />
        {onMove && (
          <div {...drag} onPointerDown={(e) => start(e, false)} title="Drag to move the host"
            className="pointer-events-auto absolute inset-x-[23%] inset-y-[4%] cursor-grab touch-none rounded hover:outline hover:outline-2 hover:outline-dashed hover:outline-white/70 active:cursor-grabbing">
            <span {...drag} onPointerDown={(e) => start(e, true)} title="Drag to resize the host"
              className="absolute top-0 right-0 size-[4cqw] cursor-nesw-resize touch-none rounded-sm border border-white bg-cobalt" />
          </div>
        )}
      </div>
    </div>
  );
}

const PRESETS: { value: MotionPreset; label: string }[] = [{ value: "calm", label: "Calm" }, { value: "natural", label: "Natural" }, { value: "expressive", label: "Expressive" }];
const MOTIONS: { key: MotionKey; label: string }[] = [
  { key: "head_motion", label: "Head movement" },
  { key: "gaze_motion", label: "Glances away" },
  { key: "gesture_intensity", label: "Gesture size" },
  { key: "gesture_frequency", label: "How often it gestures" },
  { key: "idle_motion", label: "Idle sway" },
  { key: "blink_rate", label: "Blinking" },
];

/** Whether the host can be drawn on this computer; if not, why, and a button to install what it lacks. */
function RuntimeNotice({ character }: { character: Host["character"] }) {
  const [runtime, setRuntime] = useState<HostRuntime | null>(null);
  const [error, setError] = useState("");
  const installing = !!runtime?.installing;
  useEffect(() => {
    let gone = false;
    const load = () =>
      api.hostRuntime(character).then((r) => {
        if (!gone) setRuntime(r);
      }).catch(() => {}); // the engine is restarting, say
    load();
    const timer = installing ? setInterval(load, 1000) : undefined;
    return () => {
      gone = true;
      clearInterval(timer);
    };
  }, [character, installing]);
  if (!runtime) return null;
  if (installing) return <p role="status" className="m-0 text-sm text-ink-soft">{runtime.stage || "Installing"}…</p>;
  if (runtime.state === "ready") return <p role="status" className="m-0 text-sm text-ink-soft">Host ready on this computer.</p>;
  const label = runtime.state === "no_libraries" ? "Install host runtime" : runtime.state === "no_lipsync" ? "Install lip-sync program" : "";
  const problem = error || runtime.error;
  return (
    <div role="status" className="grid gap-2 text-sm text-danger">
      <p className="m-0">
        {runtime.message}
        {runtime.state !== "no_lipsync" && " Until then, videos render without the host."}
      </p>
      {problem && <p className="m-0 break-words">{problem}</p>}
      {label && (
        <Button size="sm" className="justify-self-start" onClick={() => {
          setError("");
          api.installHostRuntime(character).then(setRuntime).catch((e: Error) => setError(e.message));
        }}>
          {problem ? "Try again" : label}
        </Button>
      )}
    </div>
  );
}

const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/** What the Host tab needs to show the host moving (lib/useHostPreview.ts). */
export interface HostPreviewProps {
  preview: HostPreviewState;
  outdated: boolean; // the draft changed since it was made
  blocked: string; // why it can't be made now ("" = it can)
  onStart: () => void;
  onCancel: () => void;
  onPlay: () => void; // the sample starts playing: the editor's own preview should stop
}

/** A few seconds of the video with the host really moving, made by the render's own code. */
function PreviewCard({ preview, outdated, blocked, onStart, onCancel, onPlay }: HostPreviewProps) {
  if (preview.state === "running")
    return (
      <div className="grid gap-2">
        <p role="status" className="m-0 text-sm text-ink-soft">
          {preview.text}{preview.progress !== null && ` ${Math.round(preview.progress * 100)}%`}
        </p>
        <Button size="sm" className="justify-self-start" onClick={onCancel}>Cancel</Button>
      </div>
    );
  const made = preview.state === "ready" ? preview.result : null;
  return (
    <div className="grid gap-2">
      {made && (
        <>
          <video key={made.video} src={fileUrl(made.video)} controls playsInline onPlay={onPlay}
            aria-label={`Host preview from ${clock(made.start)} to ${clock(made.start + made.seconds)}`}
            className={`aspect-[9/16] w-full max-w-60 justify-self-center rounded bg-black ${outdated ? "opacity-50" : ""}`} />
          <p role="status" className={`m-0 text-sm ${outdated ? "text-danger" : "text-ink-soft"}`}>
            {outdated ? "Outdated: the video changed since. Preview again to see it now."
              : `${clock(made.start)} to ${clock(made.start + made.seconds)}. The render moves the host the same way; scene effects, cuts between scenes, music and sounds are left out here.`}
          </p>
          {made.notes.map((n, i) => <p key={i} className="m-0 break-words text-sm text-ink-soft">{n}</p>)}
        </>
      )}
      {preview.state === "failed" && <p role="alert" className="m-0 break-words text-sm text-danger">{preview.error}</p>}
      <Button size="sm" className="justify-self-start" disabled={!!blocked} onClick={onStart}>
        {preview.state === "failed" ? "Try again" : made ? "Preview again" : "Preview animation"}
      </Button>
      <p className="m-0 text-sm text-ink-soft">{blocked || "5 seconds from the playhead. Takes about half a minute."}</p>
    </div>
  );
}

/** The Host tab: a talking bird over the Short. */
export function HostPanel({ host, lang, suggested, sample, onChange }: {
  host: Host | null;
  lang: Lang;
  suggested: Host["character"]; // the channel's own character
  sample: HostPreviewProps;
  onChange: (host: Host | null) => void;
}) {
  const runtime = <RuntimeNotice character={host?.character ?? suggested} />;
  if (!host)
    return (
      <div className="grid gap-3 p-3">
        <p className="m-0 text-base text-ink-soft">A talking bird that says your voiceover, with gestures and glances.</p>
        {runtime}
        <Button onClick={() => onChange(newHost(suggested))}>Add the host</Button>
      </div>
    );
  const set = (patch: Partial<Host>) => onChange({ ...host, ...patch });
  const motion = motionOf(host);
  const size = (label: string, key: "place" | "end_place") => (
    <Field label={label} hint={`${Math.round(host[key].size * 100)}% of the width`} htmlFor={`host-${key}`}>
      <input id={`host-${key}`} type="range" min={SIZE.min} max={SIZE.max} step={0.01} value={host[key].size} className="w-full accent-cobalt"
        onChange={(e) => set({ [key]: { ...host[key], size: Number(e.target.value) } })} />
    </Field>
  );
  return (
    <div className="grid gap-4 p-3">
      {runtime}
      <p className="m-0 text-sm text-ink-soft">
        Drag the bird on the preview to move it. It stands still there; in the finished video it talks and gestures, and its face follows your script: curious at questions, surprised at big numbers and hit words, serious at danger. Its wings move on the words that matter. Rendering takes a few minutes longer.
      </p>
      {lang === "km" && (
        <p className="m-0 text-sm text-ink-soft">In Khmer the mouth follows the sounds it hears, not the words, so some shapes are only close.</p>
      )}
      <PreviewCard {...sample} />
      <Field label="Character">
        <Segmented name="host-character" size="sm" value={host.character} onChange={(character) => set({ character, ...HOST_PLACES[character] })} options={CHARACTERS} />
      </Field>
      <Field label="Show it">
        <Segmented name="host-show" size="sm" value={host.show} onChange={(show) => set({ show })}
          options={[{ value: "all", label: "Whole video" }, { value: "ends", label: "Hook and ending" }]} />
      </Field>
      {size("Size", "place")}
      <Field label="Captions and headlines">
        <Segmented name="host-front" size="sm" value={host.front === false ? "behind" : "front"} onChange={(v) => set({ front: v === "front" })}
          options={[{ value: "front", label: "Host in front" }, { value: "behind", label: "Text in front" }]} />
      </Field>
      <Field label="Movement">
        <Segmented name="host-motion" size="sm" value={motion.preset} onChange={(preset) => set(withPreset(preset))} options={PRESETS} />
      </Field>
      <details className="text-sm">
        <summary className="cursor-pointer text-ink-soft">Fine-tune the movement{motion.changed && " (changed)"}</summary>
        <div className="grid gap-3 pt-3">
          {MOTIONS.map(({ key, label }) => (
            <Field key={key} label={label} hint={motion.values[key] ? `${Math.round(motion.values[key] * 100)}%` : "Off"} htmlFor={`host-${key}`}>
              <input id={`host-${key}`} type="range" min={0} max={2} step={0.1} value={motion.values[key]} className="w-full accent-cobalt"
                onChange={(e) => set(withMotion(host, key, Number(e.target.value)))} />
            </Field>
          ))}
          {motion.changed && (
            <Button size="sm" className="justify-self-start" onClick={() => set(withPreset(motion.preset))}>
              Back to {PRESETS.find((p) => p.value === motion.preset)?.label}
            </Button>
          )}
        </div>
      </details>
      <Field label="On a full-screen end card">
        <Segmented name="host-end" size="sm" value={host.end} onChange={(end) => set({ end })}
          options={[{ value: "sign", label: "Land on the card" }, { value: "stay", label: "Stay" }, { value: "hide", label: "Leave" }]} />
      </Field>
      {host.end === "sign" && size("Size on the end card", "end_place")}
      <div className="flex flex-wrap gap-2">
        <Button size="sm" onClick={() => set(HOST_PLACES[host.character])}>Reset position</Button>
        <Button size="sm" variant="ghost" onClick={() => onChange(null)}>Remove the host</Button>
      </div>
    </div>
  );
}
