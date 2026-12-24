"use client";

import { useRef, type RefObject } from "react";
import { HOST_PLACES, newHost, type Host, type HostPlace } from "@/lib/api";
import { useArtStatus } from "./ArtControls";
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

const ENERGY = [{ value: "0.6", label: "Calm" }, { value: "1", label: "Normal" }, { value: "1.4", label: "Lively" }];

/** The Host tab: a talking bird over the Short. */
export function HostPanel({ host, suggested, onChange }: {
  host: Host | null;
  suggested: Host["character"]; // the channel's own character
  onChange: (host: Host | null) => void;
}) {
  const { status } = useArtStatus();
  const addon = status?.addon;
  const missing = addon?.needed && (
    <p role="status" className="m-0 text-sm text-danger">
      The host needs the AI add-on (one-time, {addon.size}). Install it in Settings → AI features, or videos render without the host.
    </p>
  );
  if (!host)
    return (
      <div className="grid gap-3 p-3">
        <p className="m-0 text-base text-ink-soft">A talking bird that says your voiceover, with gestures and glances.</p>
        {missing}
        <Button onClick={() => onChange(newHost(suggested))}>Add the host</Button>
      </div>
    );
  const set = (patch: Partial<Host>) => onChange({ ...host, ...patch });
  const size = (label: string, key: "place" | "end_place") => (
    <Field label={label} hint={`${Math.round(host[key].size * 100)}% of the width`} htmlFor={`host-${key}`}>
      <input id={`host-${key}`} type="range" min={SIZE.min} max={SIZE.max} step={0.01} value={host[key].size} className="w-full accent-cobalt"
        onChange={(e) => set({ [key]: { ...host[key], size: Number(e.target.value) } })} />
    </Field>
  );
  return (
    <div className="grid gap-4 p-3">
      {missing}
      <p className="m-0 text-sm text-ink-soft">
        Drag the bird on the preview to move it. It stands still there; in the finished video it talks and gestures, and its face follows your script: curious at questions, surprised at big numbers and hit words, serious at danger. Rendering takes a few minutes longer.
      </p>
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
        <Segmented name="host-energy" size="sm" value={String(host.energy)} onChange={(v) => set({ energy: Number(v) })} options={ENERGY} />
      </Field>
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
