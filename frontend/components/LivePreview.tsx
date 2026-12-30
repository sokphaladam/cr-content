"use client";

import { Crosshair, Pause, Play, RotateCcw, SquareDashed } from "lucide-react";
import { useEyeTrack, useProxyMode, useProxySize, useSafeZone } from "@/lib/appearance";
import { LiveGraphic, liveProps, useLiveGraphics } from "./LiveGraphic";
import { useEffect, useRef, useState, type CSSProperties, type PointerEvent as ReactPointerEvent } from "react";
import { API_BASE, api, DEFAULT_CAPTIONS, TRANSITIONS, fileUrl, keyword, type CaptionStyle, type ChannelProfile, type Clip, type Host, type Lang, type Look, type MotionStyle, type Options, type Scene, type TextOverlay, type TrackName, type TrackState } from "@/lib/api";
import { audible, footageSpeed, trackOf } from "@/lib/clips";
import type { GraphicStill, LongPackage } from "@/lib/api";
import { loadCaptionFonts } from "@/lib/captionFonts";
import { HostItem } from "./HostPanel";
import { LongPackageOverlay } from "./LongPackageOverlay";
import { isImagePath } from "@/lib/format";
import { useMediaSync } from "@/lib/mediaSync";
import { useProxy, type Proxy } from "@/lib/useProxy";
import { MEASURED_CYCLE, MOTION_CYCLE, shotAt, shotTransform } from "@/lib/pacing";
import { cutBefore, usePlayhead, type DraftTimeline, type Segment } from "@/lib/useDraftTimeline";
import { adjustCss, adjustOverlays } from "@/lib/adjust";
import { LOOK_CSS } from "./MusicVideoOptions";
import { clock } from "./Transcript";
import { Button, IconButton, Segmented, Spinner } from "./ui";

// The render's look (crcontent/captions.py), in container units of a 1080 x 1920 frame
const LANG_CAPTION = { en: { size: 92, words: 3 }, km: { size: 100, words: 1 } } as const;
const FULL_CARDS = new Set(["WildlifePoster", "HistEndCard"]); // graphics_templates.FULL_CARDS: no captions while one is on screen
const OWN_HEADLINE = new Set([...FULL_CARDS, "PaperHook", "HistHook", "PaperSteps"]); // graphic_templates.OWN_HEADLINE: they draw the headline
const SIZE = { s: 0.8, m: 1, l: 1.25 } as const;
const OVERLAY_SIZE = { s: 0.6, m: 0.85, l: 1.2 } as const;
if (typeof window !== "undefined") void loadCaptionFonts(); // the app's own caption fonts, for the preview

const cq = (px: number) => `${(px / 1080) * 100}cqw`;
const fontOf = (style: CaptionStyle, lang: Lang) => (style.font ? `"${style.font}"` : lang === "km" ? "var(--font-khmer)" : "Arial, Helvetica, sans-serif");
const headlineFontOf = (style: CaptionStyle, lang: Lang) => (style.headline_font ? `"${style.headline_font}"` : fontOf(style, lang));
/** Dark ink on a light card, light ink on a dark one (styles.is_light). */
export function isLight(hex: string) {
  const v = parseInt(hex.replace("#", ""), 16);
  return 0.2126 * ((v >> 16) & 255) + 0.7152 * ((v >> 8) & 255) + 0.0722 * (v & 255) > 140;
}
const cased = (text: string, style: CaptionStyle, lang: Lang) =>
  lang === "km" ? text : style.case === "upper" ? text.toUpperCase() : style.case === "lower" ? text.toLowerCase() : text;

/** CSS for how caption letters stand off the footage, matching the render's outline choices. */
function letterStyle(style: CaptionStyle, px: number): CSSProperties {
  switch (style.outline) {
    case "box":
      return { background: "rgb(0 0 0 / 0.67)", padding: `0 ${cq(px / 7)}`, boxDecorationBreak: "clone", WebkitBoxDecorationBreak: "clone" };
    case "soft_box": // like the render (captions._soft_box): one rounded see-through near-black box (66%) round the caption
      // Wildlife: full width between the headline's 66 px side margins (its edges line up with the headline and
      // pill); History: fitted to its words, like documentary subtitles
      return { display: style.headline_style === "rule" ? "inline-block" : "block", background: "rgb(8 11 16 / 0.66)", padding: `${cq(px * 0.3)} ${cq(px * 0.7)}`,
        borderRadius: cq(px * (style.headline_style === "rule" ? 0.22 : 0.5)), textShadow: "0 1px 2px rgb(0 0 0 / 0.6)" };
    case "shadow":
      return { textShadow: `${cq(px / 22)} ${cq(px / 22)} ${cq(3)} rgb(0 0 0 / 0.56)` };
    case "glow":
      return { WebkitTextStroke: `${cq((px / 18) * 2)} ${style.highlight}bf`, paintOrder: "stroke fill", textShadow: `0 0 ${cq(10)} ${style.highlight}` };
    default:
      return { WebkitTextStroke: `${cq(Math.round((px * 7) / 92) * 2)} #000`, paintOrder: "stroke fill", textShadow: `${cq(3)} ${cq(3)} 0 rgb(0 0 0 / 0.5)` };
  }
}

/** The caption on screen `t` seconds into a scene's voiceover; when paused between words, the last one shown. */
/** captions.khmer_groups: each spoken phrase (glued words) as one caption, a long one cut into near-equal parts of at
 *  most `most` words, a short one sharing a caption with the one before it (not across a sentence end). */
function khmerGroups<W extends { text: string; glue?: boolean }>(words: W[], most = 5): W[][] {
  const phrases: W[][] = [];
  let cur: W[] = [];
  for (const w of words) {
    cur.push(w);
    if (!w.glue) (phrases.push(cur), (cur = []));
  }
  if (cur.length) phrases.push(cur);
  const out: W[][] = [];
  for (const p of phrases) {
    const size = Math.ceil(p.length / Math.ceil(p.length / most));
    const parts: W[][] = [];
    for (let i = 0; i < p.length; i += size) parts.push(p.slice(i, i + size));
    const last = out.at(-1);
    if (last && Math.min(last.length, parts[0].length) <= 2 && last.length + parts[0].length <= most &&
        !/[។៕!?.]$/.test(last.at(-1)!.text.trimEnd())) last.push(...parts.shift()!);
    out.push(...parts);
  }
  return out;
}

function captionAt(seg: Segment, t: number, perGroup: number, hold: boolean, khmer = false) {
  const v = seg.voice;
  if (!v) return null;
  // the render drops words that fall inside a cut, then groups the rest
  const words = v.words.filter((w) => !seg.cuts.some(([a, b]) => (w.start + w.end) / 2 >= a && (w.start + w.end) / 2 < b));
  const groups: (typeof words)[] = khmer ? khmerGroups(words) : [];
  if (!khmer) for (let i = 0; i < words.length; i += perGroup) groups.push(words.slice(i, i + perGroup));
  if (!groups.length) return null;
  let g = groups.findLastIndex((group) => group[0].start <= t);
  if (g < 0 && hold) g = 0;
  if (g < 0) return null;
  const end = g + 1 < groups.length ? groups[g + 1][0].start : groups[g].at(-1)!.end + 0.15;
  if (t >= end && !hold) return null;
  return { index: g, words: groups[g], spoken: groups[g].findLastIndex((w) => w.start <= t) };
}

/** One clip or photo, kept at `time` seconds in (looped) while the timeline plays or is scrubbed: one video element
 *  that switches source in place, kept on the timeline's clock by useMediaSync (no seek per playhead report). A big
 *  clip or photo plays its preview copy (useProxy) when there is one; `badge` false: another layer shows its badge. */
function Media({ src, time, playing, className = "", zoom = 1, rate = 1, position, badge = true }: { src: string; time: number; playing: boolean; className?: string; zoom?: number; rate?: number; position?: string; badge?: boolean }) {
  const video = useRef<HTMLVideoElement>(null);
  const slow = useMediaSync(video, time, playing, rate);
  const [mode] = useProxyMode();
  const [size] = useProxySize();
  const proxy = useProxy(src, mode, size);
  const mark = badge && <ProxyBadge proxy={proxy} />;
  if (isImagePath(src)) {
    return (
      <>
        {/* eslint-disable-next-line @next/next/no-img-element -- local engine file */}
        <img src={fileUrl(proxy.file)} alt="" style={{ transform: zoom !== 1 ? `scale(${zoom})` : undefined }} className={`h-full w-full ${className}`} />
        {mark}
      </>
    );
  }
  return (
    <>
      <video
        ref={video}
        src={fileUrl(proxy.file)}
        muted
        loop
        playsInline
        preload="auto"
        style={position ? { objectPosition: position } : undefined}
        className={`h-full w-full ${className}`}
      />
      {slow && <Spinner className="pointer-events-none absolute bottom-2 left-2 size-3 text-white/70" />}
      {mark}
    </>
  );
}

/** The preview copy's state on the picture, and (clicked) make it again or play the original for this clip. The
 *  render always uses the original. */
function ProxyBadge({ proxy }: { proxy: Proxy }) {
  const [open, setOpen] = useState(false);
  const s = proxy.status?.state;
  if (!proxy.original && s !== "ready" && s !== "queued" && s !== "generating" && s !== "failed") return null;
  const label = proxy.original ? "Original" : s === "ready" ? "Proxy" : s === "failed" ? "Proxy failed" : `Proxy ${Math.round((proxy.status?.progress ?? 0) * 100)}%`;
  const item = "block w-full cursor-pointer rounded bg-transparent px-2 py-1 text-left text-[11px] whitespace-nowrap text-white hover:bg-white/15";
  return (
    <div className="absolute right-1.5 bottom-1.5 z-20 flex flex-col-reverse items-end gap-1">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
        title={proxy.original ? "Playing the original clip: you turned its preview copy off." : s === "ready" ? "Previewing a smaller copy of this clip. The render uses the original." : s === "failed" ? proxy.status?.error : "Making a smaller preview copy of this big clip…"}
        className={`cursor-pointer rounded px-1.5 py-0.5 text-[10px] leading-none font-semibold ${s === "failed" ? "bg-danger/80 text-white" : "bg-black/60 text-white/80"}`}>
        {label}
      </button>
      {open && (
        <div className="grid rounded bg-black/85 p-1 shadow-lg">
          {proxy.original ? (
            <button type="button" className={item} onClick={() => { proxy.setOriginal(false); setOpen(false); }}>Use a preview copy again</button>
          ) : (
            <>
              <button type="button" className={item} onClick={() => { proxy.again(); setOpen(false); }}>Make the copy again</button>
              <button type="button" className={item} onClick={() => { proxy.setOriginal(true); setOpen(false); }}>Play the original for this clip</button>
            </>
          )}
        </div>
      )}
    </div>
  );
}

type EyePoint = [number, number, number, number, number];

/** Eye track for a fill video clip (render_scene's tracked crop), fetched when `on`; [] while it loads or when off. */
function useEyePoints(on: boolean, src: string, start: number, length: number, speed: number, landscape: boolean) {
  const key = on && src && !isImagePath(src) ? `${src}|${start}|${length}|${speed}|${landscape}` : "";
  const [got, setGot] = useState<{ key: string; points: EyePoint[] }>({ key: "", points: [] });
  useEffect(() => {
    if (!key) return;
    let live = true;
    const [w, h] = landscape ? [1920, 1080] : [1080, 1920];
    api.eyeTrack(src, start, length, speed, w, h).then((r) => live && setGot({ key, points: r.points }), () => live && setGot({ key, points: [] }));
    return () => { live = false; };
  }, [key, src, start, length, speed, landscape]);
  return got.key === key ? got.points : null; // null: still tracking
}

/** The point at `t` seconds into the shot, in straight lines between samples (like eye_track.expr). */
function eyeAt(points: EyePoint[], t: number): EyePoint {
  const k = points.findIndex((p) => p[0] > t);
  if (k <= 0) return k === 0 ? points[0] : points[points.length - 1];
  const [a, b] = [points[k - 1], points[k]];
  const f = (t - a[0]) / (b[0] - a[0]);
  return a.map((v, i) => v + (b[i] - v) * f) as EyePoint;
}

/** The scene's footage in its layout: fill (cropped), fit (whole clip over a blurred copy) or split (two clips). */
function Footage({ seg, offset, playing, look = "", pace, measured = false, clean = false, eye = false, landscape = false }: {
  seg: Segment; offset: number; playing: boolean; look?: Look | ""; pace?: Pace; measured?: boolean; clean?: boolean; eye?: boolean; landscape?: boolean;
}) {
  const scene = seg.scene;
  const src = seg.footage;
  const rate = footageSpeed(scene);
  const time = offset * rate + (scene.media_start ?? 0);
  const tracked = scene.layout !== "split" && scene.layout !== "fit" && !(scene.broll ?? []).length;
  const points = useEyePoints(eye && tracked, src ?? "", scene.media_start ?? 0, Math.round(seg.length * 100) / 100, rate, landscape);
  const at = points?.length ? eyeAt(points, offset) : null;
  // like crcontent/render.py: the opening scene is lifted (it's the frame people see in the feed), the rest darkened
  // a little so white captions stay readable
  // a project's colour grade (a channel look) replaces both, as render_scene's `look` does
  const grade = look ? "" : clean ? "contrast-[1.05] saturate-[1.1]" : seg.index === 0 ? "brightness-[1.03] contrast-[1.06] saturate-[1.25]" : "brightness-[0.94] saturate-[1.1]";
  if (scene.layout === "split") {
    return (
      <div className="absolute inset-0 grid grid-rows-2">
        <div className="relative overflow-hidden bg-[#222b3b]">{src && <Media src={src} time={time} playing={playing} className={`object-cover ${grade}`} />}</div>
        <div className="relative overflow-hidden bg-[#222b3b]">
          {seg.footage2 && <Media src={seg.footage2} time={offset} playing={playing} className={`object-cover ${grade}`} />}
        </div>
      </div>
    );
  }
  if (!src) return null;
  if (scene.layout === "fit") {
    return (
      <div className="absolute inset-0 overflow-hidden">
        <Media src={src} time={time} rate={rate} playing={playing} className="absolute inset-0 scale-110 object-cover blur-[3cqw] brightness-[0.8]" badge={false} />
        <Media src={src} time={time} rate={rate} playing={playing} className={`absolute inset-0 object-contain ${grade}`} />
      </div>
    );
  }
  // the render's camera: a photo's move (the scene's, else the cycle's), re-framing cuts and hits (punch, shake,
  // flash); a video clip only gets the cuts and hits (render._pace_filter). B-roll scenes aren't re-framed.
  const cycle = measured ? MEASURED_CYCLE : MOTION_CYCLE;
  const move = isImagePath(src) ? scene.motion || cycle[seg.index % cycle.length] : "";
  const shot = shotAt(offset, seg.length, move, pace?.impacts ?? [], pace?.cuts ?? [], scene.hit_style || (clean ? "soft" : ""), clean && !move);
  const photo = !!move; // the colour split and the ring are drawn on photos only, as in the render
  // the colour split: red and blue copies pushed apart, as cq so it scales with the frame like the render's px
  const split = photo && shot.split > 0.5 ? cq(shot.split) : "";
  return (
    <div className="absolute inset-0 overflow-hidden">
      <div className="absolute inset-0" style={{
        transform: shotTransform(shot),
        filter: split ? `drop-shadow(${split} 0 0 rgb(255 0 0 / 0.55)) drop-shadow(-${split} 0 0 rgb(0 140 255 / 0.55))` : undefined,
      }}>
        <Media src={src} time={time} rate={rate} playing={playing} className={`object-cover ${grade}`} position={at ? `${at[1]}% ${at[2]}%` : undefined} />
      </div>
      {eye && tracked && !photo && (
        at ? (
          // where the tracker has the subject: the render's crop keeps it here
          <span aria-hidden="true" className="pointer-events-none absolute size-[9cqw] -translate-x-1/2 -translate-y-1/2 rounded-full border-[0.6cqw] border-caption shadow-[0_0_0_0.4cqw_rgb(0_0_0/0.5)]"
            style={{ left: `${at[3] * 100}%`, top: `${at[4] * 100}%` }}>
            <span className="absolute top-1/2 left-1/2 size-[1.6cqw] -translate-x-1/2 -translate-y-1/2 rounded-full bg-caption" />
          </span>
        ) : (
          <span className="pointer-events-none absolute top-2 left-2 rounded bg-black/60 px-1.5 text-[3cqw] text-white">
            {points ? "Eye track: nothing to follow here" : "Eye track: following the subject…"}
          </span>
        )
      )}
      {photo && shot.ringAlpha > 0.02 && (
        // the shockwave ring racing out from the subject (a little above the middle, as the preview has no depth map)
        <div aria-hidden="true" className="pointer-events-none absolute inset-0" style={{
          background: `radial-gradient(circle at 50% 45%, transparent ${(shot.ring - 0.04) * 178}cqw, rgb(255 255 255 / ${shot.ringAlpha}) ${shot.ring * 178}cqw, transparent ${(shot.ring + 0.04) * 178}cqw)`, // 178 cqw = the frame's height
        }} />
      )}
      {shot.flash > 0.01 && <div aria-hidden="true" className="pointer-events-none absolute inset-0 bg-white" style={{ opacity: shot.flash }} />}
    </div>
  );
}

/** Drag something on the frame: reports its position as fractions of the frame (snapped to the middle lines). */
function useDrag(frame: React.RefObject<HTMLDivElement | null>, onMove: (x: number, y: number) => void) {
  const [dragging, setDragging] = useState(false);
  const snap = (v: number) => (Math.abs(v - 0.5) < 0.02 ? 0.5 : v);
  return {
    dragging,
    handlers: {
      onPointerDown(e: ReactPointerEvent<HTMLElement>) {
        if (e.button !== 0) return;
        e.preventDefault();
        e.stopPropagation();
        e.currentTarget.setPointerCapture(e.pointerId);
        setDragging(true);
      },
      onPointerMove(e: ReactPointerEvent<HTMLElement>) {
        const box = frame.current?.getBoundingClientRect();
        if (!dragging || !box) return;
        onMove(snap((e.clientX - box.left) / box.width), snap((e.clientY - box.top) / box.height));
      },
      onPointerUp(e: ReactPointerEvent<HTMLElement>) {
        e.currentTarget.releasePointerCapture(e.pointerId);
        setDragging(false);
      },
    },
  };
}

function Draggable({
  frame,
  onMove,
  className,
  style,
  label,
  children,
  selected = false,
  onSelect,
}: {
  frame: React.RefObject<HTMLDivElement | null>;
  onMove?: (x: number, y: number) => void;
  className: string;
  style: CSSProperties;
  label: string;
  children: React.ReactNode;
  selected?: boolean;
  onSelect?: () => void; // pressing it also selects it (timeline and inspector follow)
}) {
  const drag = useDrag(frame, onMove ?? (() => {}));
  if (!onMove)
    return (
      <div className={className} style={style}>
        {children}
      </div>
    );
  return (
    <div
      {...drag.handlers}
      onPointerDownCapture={(e) => e.button === 0 && onSelect?.()}
      title={label}
      className={`${className} cursor-grab touch-none rounded outline-offset-2 hover:outline hover:outline-2 hover:outline-dashed hover:outline-white/70 ${drag.dragging ? "cursor-grabbing outline outline-2 outline-dashed outline-white" : selected ? "outline outline-2 outline-cobalt" : ""}`}
      style={style}
    >
      {children}
    </div>
  );
}

/** A clip inside a scene: its k-th B-roll or text. With the active scene, it's the editor's one selection, shared
 *  by the timeline, the preview and the inspector. */
export type ItemRef = { uid: string; list: "broll" | "texts"; k: number };

export interface FrameEdits {
  captions: CaptionStyle;
  setCaptions: (patch: Partial<CaptionStyle>) => void;
  look?: Look | ""; // the footage colour grade, drawn like the render
  patchScene: (uid: string, patch: (s: Scene) => Partial<Scene>) => void;
  selected?: ItemRef | null;
  onSelect?: (item: ItemRef) => void;
  // the timeline's global clips (M4): graphics shown where they'll be drawn, sounds played in time
  clips?: Clip[];
  tracks?: Partial<Record<TrackName, TrackState>>;
  selectedClip?: string | null;
  onSelectClip?: (id: string) => void;
  patchClip?: (id: string, patch: Partial<Clip>) => void; // the effect picker under the preview
  host?: Host | null; // the talking character, drawn as a still (it talks in the render)
  patchHost?: (patch: Partial<Host>) => void;
  motion?: MotionStyle; // the project's motion style (a measured edit: every scene calm unless switched off)
  longPackage?: LongPackage | null; // a long video's channel package: its text drawn in place of the Shorts captions
  landscape?: boolean; // a long 16:9 video: its graphics are drawn on the wide frame
  building?: boolean; // a long video still being made: footage is on its way
}

type Pace = { impacts: number[]; cuts: number[] };

/** Each scene's hits and re-framing cuts, asked of the engine (pacing.py, as the render works them out) shortly
 *  after the words, lengths or calm settings change; by segment index. */
function usePacing(segments: Segment[], motion: string): Pace[] {
  const [pace, setPace] = useState<Pace[]>([]);
  const body = segments.map((s) => ({
    words: (s.voice?.words ?? []).map((w) => ({ text: w.text, start: w.start })),
    impacts: s.scene.impacts ?? [],
    length: s.length,
    calm: s.scene.calm ?? "",
    still: !!s.footage && isImagePath(s.footage),
    broll: (s.scene.broll ?? []).length > 0,
  }));
  const key = JSON.stringify([body, motion]);
  useEffect(() => {
    let alive = true;
    const timer = window.setTimeout(() => {
      api.pacing(body, motion).then((r) => alive && setPace(r.scenes)).catch(() => {}); // without it: no hits, as before
    }, 600);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- key captures every input
  }, [key]);
  return pace;
}

/** The frame at the playhead, drawn like the render. With `edit`, captions, headline and text can be dragged. */
export function LiveFrame({ timeline: tl, lang, edit }: { timeline: DraftTimeline; lang: Lang; edit?: FrameEdits }) {
  const timeline = usePlayhead(tl);
  const frame = useRef<HTMLDivElement>(null);
  const [safe] = useSafeZone();
  const [eye] = useEyeTrack();
  const stills = useGraphicStills(edit?.clips ?? [], lang, { ...DEFAULT_CAPTIONS, ...edit?.captions });
  const live = useLiveGraphics(edit?.clips ?? [], lang, houseOf({ ...DEFAULT_CAPTIONS, ...edit?.captions }), edit?.longPackage?.id);
  const { segments, pos, playing } = timeline;
  const pace = usePacing(segments, edit?.motion ?? "");
  const seg = segments[pos.i] ?? segments[0];
  // the next scene's clip gets its preview copy made now, so it's usually ready when the playhead gets there
  const [proxyMode] = useProxyMode();
  const [proxySize] = useProxySize();
  useProxy(segments[pos.i + 1]?.footage ?? "", proxyMode, proxySize);
  const style = { ...DEFAULT_CAPTIONS, ...edit?.captions };
  if (!seg) return null;
  const scene = seg.scene;
  const offset = pos.t - cutBefore(seg.cuts, pos.t);
  const px = LANG_CAPTION[lang].size * SIZE[style.size];
  const font = fontOf(style, lang);
  const headFont = headlineFontOf(style, lang);
  const long = edit?.longPackage ?? null;
  // a long video draws its own text (LongPackageOverlay): no Shorts headline or word-by-word captions
  const lane = !trackOf(edit?.tracks, "graphics").hidden ? (edit?.clips ?? []).filter((c) => c.track === "graphics") : [];
  // a paper hook (or end card) on this scene draws the headline itself: the render leaves the captions' one out (pipeline.py)
  // 0.1 s: a hook that ends on the cut (rounding) mustn't take the next scene's headline too
  const ownHead = lane.some((c) => OWN_HEADLINE.has(c.template) && c.start < seg.start + seg.length - 0.1 && seg.start < c.start + c.duration - 0.1);
  const headline = long || ownHead ? "" : scene.on_screen_text.trim(); // emoji included: the render draws them in colour
  const spoken = captionAt(seg, pos.t, style.words || LANG_CAPTION[lang].words, !playing, lang === "km" && !style.words);
  // a full-frame card (the wildlife poster) owns the caption band: the render leaves its words out too (pipeline.py)
  const poster = lane.some((c) => FULL_CARDS.has(c.template) && timeline.now >= c.start && timeline.now < c.start + c.duration);
  const caption = long || poster ? null : spoken;
  const keys = new Set(scene.keywords ?? []);
  const clean = !!style.headline_style && style.headline_style !== "box";
  const counted = segments.filter((s) => s.length > 0);
  const brollK = (scene.broll ?? []).findIndex((b) => offset >= b.at && offset < b.at + b.duration);
  const broll = brollK >= 0 ? scene.broll![brollK] : undefined;
  const sel = edit?.selected?.uid === scene.uid ? edit.selected : null;
  const cutLook = cutStyle(segments, pos.i, offset, seg.length);
  // when the host shows, and where (crcontent/host windows())
  const last = segments[segments.length - 1];
  const total = last.start + last.length;
  const card = lane.filter((c) => FULL_CARDS.has(c.template) && c.start > 0 && c.start + c.duration >= total - 1).sort((a, b) => a.start - b.start)[0];
  const host = long || edit?.landscape ? null : edit?.host;
  const onCard = !!card && timeline.now >= card.start;
  const hostAt = host && (onCard ? (host.end === "hide" ? null : host.end === "sign" ? "end_place" : "place")
    : host.show === "all" || timeline.now < segments[0].length ? "place" : null);
  const hostItem = host && hostAt && (
    <HostItem character={host.character} place={host[hostAt]} frame={frame} onMove={edit?.patchHost && ((place) => edit.patchHost!({ [hostAt]: place }))} />
  );
  const texts = (scene.texts ?? []).map((t, k) => ({ t, k })).filter(({ t }) => t.text.trim() && offset >= t.at && offset < t.at + t.duration);
  const moveText = (k: number) => (x: number, y: number) =>
    edit?.patchScene(scene.uid, (s) => ({ texts: (s.texts ?? []).map((t, j) => (j === k ? { ...t, x, y } : t)) }));

  // the scene's own filter over the project's look, then its sliders (render_scene's `look` and `adjust`)
  const look = scene.look || edit?.look;
  const graded = { filter: [look && LOOK_CSS[look], adjustCss(scene.adjust)].filter(Boolean).join(" ") || undefined };

  return (
    <div ref={frame} className="absolute inset-0">
      {/* the picture (footage and B-roll) as one layer, so a styled cut can draw over it like the render's */}
      <div className="absolute inset-0" style={cutLook}>
      {seg.footage || scene.layout === "split" ? (
        <div className="absolute inset-0" style={graded}>
          <Footage seg={seg} offset={offset} playing={playing} look={look} pace={pace[seg.index]} measured={edit?.motion === "measured"} clean={edit?.motion === "clean"}
            eye={!!edit && eye} landscape={!!edit?.landscape} />
        </div>
      ) : (
        <div className="absolute inset-0 bg-[linear-gradient(160deg,#1e3c72,#2a5298_45%,#6a11cb)]">
          <p className="absolute inset-x-0 bottom-[14%] px-[8cqw] text-center text-[3.6cqw] leading-snug text-white/70">
            {timeline.findingFootage || edit?.building ? "Getting footage…" : scene.media ? "" : `No stock clip for “${scene.visual_query}” yet. The render draws a background instead.`}
          </p>
        </div>
      )}
      {broll && (
        <div className="absolute inset-0 overflow-hidden">
          <div className="absolute inset-0" style={graded}>
            <Media src={broll.media} time={(offset - broll.at) * (broll.speed || 1) + (broll.start ?? 0)} rate={broll.speed || 1} playing={playing} className={`object-cover ${look ? "" : edit?.motion === "clean" ? "contrast-[1.05] saturate-[1.1]" : "brightness-[0.94] saturate-[1.1]"}`} />
          </div>
          {sel?.list === "broll" && sel.k === brollK && (
            <span className="pointer-events-none absolute inset-0 border-4 border-cobalt">
              <span className="absolute top-2 left-2 rounded bg-cobalt px-1.5 text-[3cqw] font-semibold text-white">B-roll {brollK + 1}</span>
            </span>
          )}
        </div>
      )}
      {(seg.footage || broll) && adjustOverlays(scene.adjust).map((o, k) => <div key={k} aria-hidden="true" className="pointer-events-none absolute inset-0" style={o} />)}
      </div>
      {/* graphics sit on the picture, under the headline, texts and captions: the render burns those in after */}
      {!trackOf(edit?.tracks, "graphics").hidden &&
        (edit?.clips ?? [])
          .filter((c) => c.track === "graphics" && timeline.now >= c.start && timeline.now < c.start + c.duration)
          .sort((a, b) => a.layer - b.layer)
          .map((c) => {
            // played live by its own Remotion template where it can be (the render's motion, in step with the
            // playhead); otherwise Remotion's still of it (settled, before it goes out)
            const still = stills[stillKey(c, JSON.stringify(houseOf(style)))];
            const props = liveProps(live, c);
            const selected = c.id === edit?.selectedClip;
            const status = props
              ? "Plays as in the render"
              : !still
              ? "Drawing the preview…"
              : "errors" in still
                ? `Won't render: ${still.errors.join(" ")}`
                : "failed" in still
                  ? `No preview: ${still.failed}`
                  : "Preview frame (motion plays in the render)";
            return (
              // a long (16:9) video plays its graphics on the wide frame (Root.tsx props.wide); a still preview frame
              // (maps, size comparison: drawn fitted to the height in the render) is a 9:16 one, so a centred panel
              <div key={c.id} className={edit?.landscape && !props ? "absolute inset-y-0 left-1/2 aspect-[9/16] -translate-x-1/2" : "absolute inset-0"}>
                {props ? (
                  <LiveGraphic clip={c} props={props} house={live.house} t={timeline.now - c.start} wide={edit?.landscape} />
                ) : still && "url" in still && (
                  // eslint-disable-next-line @next/next/no-img-element -- the engine's cached PNG
                  <img src={`${API_BASE}${still.url}`} alt="" className="pointer-events-none absolute inset-0 h-full w-full" />
                )}
                {selected && <span className="pointer-events-none absolute inset-0 border-4 border-cobalt" />}
                <button
                  type="button"
                  onPointerDown={(e) => {
                    e.stopPropagation();
                    edit?.onSelectClip?.(c.id);
                  }}
                  title={status}
                  className={`absolute top-[1.5cqw] left-[1.5cqw] max-w-[80%] cursor-pointer truncate rounded px-[1.4cqw] py-[0.4cqw] text-[2.6cqw] font-semibold text-white ${
                    still && ("errors" in still || "failed" in still) ? "bg-danger" : selected ? "bg-cobalt" : "bg-black/60"
                  }`}
                >
                  {c.template} · {status}
                </button>
              </div>
            );
          })}
      {host?.front === false && hostItem}
      {!host && style.headline_style && style.headline_style !== "box" && (
        // the clean look's dark fade from a little above the captions to the bottom, under them (captions.build_ass)
        <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 bottom-0"
          style={{ top: `${(style.y - 0.1) * 100}%`, background: "linear-gradient(rgb(5 8 12 / 0), rgb(5 8 12 / 0.7))" }} />
      )}
      {headline && style.headline_style && style.headline_style !== "box" && (
        <>
          <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 top-0"
            style={{ height: `${(style.headline_y + 0.2) * 100}%`, background: "linear-gradient(rgb(5 8 12 / 0.85), rgb(5 8 12 / 0))" }} />
          <Draggable
            frame={frame}
            label="Drag to move the headlines"
            onMove={edit && ((_, y) => edit.setCaptions({ headline_y: Math.min(Math.max(y - 0.02, 0.03), 0.85) }))}
            className={style.headline_style === "kicker" ? "absolute max-w-[76%]" : "absolute left-1/2 w-[88%] -translate-x-1/2"}
            style={{ top: `${style.headline_y * 100}%`, left: style.headline_style === "kicker" ? cq(66) : undefined }}
          >
            <CleanHeadline text={headline} style={style} px={px} font={headFont} hook={seg.index === 0} lang={lang} keys={keys}
              labelFont={style.headline_style === "rule" && style.emphasis_font ? `"${style.emphasis_font}"` : font} />
          </Draggable>
        </>
      )}
      {headline && (!style.headline_style || style.headline_style === "box") && (
        <Draggable
          frame={frame}
          label="Drag to move the headlines"
          onMove={edit && ((_, y) => edit.setCaptions({ headline_y: Math.min(Math.max(y - 0.02, 0.03), 0.85) }))}
          className="absolute left-1/2 w-max max-w-[85%] -translate-x-1/2"
          style={{ top: `${style.headline_y * 100}%` }}
        >
          {/* the opening scene's headline is the hook: bigger, on a card in hook_fill (the render's Hook style) */}
          <span
            lang={lang}
            style={
              seg.index === 0
                ? { fontFamily: headFont, fontSize: cq(px * 0.8 * 1.3), padding: `${cq(px * 1.04 * 0.12)} ${cq(px * 1.04 * 0.3)}`,
                    background: style.hook_fill, color: isLight(style.hook_fill) ? "#141414" : "#F8FAFC" }
                : { fontFamily: headFont, fontSize: cq(px * 0.8), padding: `${cq(px * 0.8 * 0.15)} ${cq(px * 0.8 * 0.35)}`,
                    background: `${style.headline_background}E6`, color: style.headline_color }
            }
            className={`block text-center leading-tight font-bold uppercase ${
              seg.index === 0 ? "animate-[caption-pop_120ms_ease-out]" : ""
            }`}
          >
            {headline}
          </span>
        </Draggable>
      )}
      {texts.map(({ t, k }) => (
        <TextItem
          key={k}
          t={t}
          lang={lang}
          font={font}
          frame={frame}
          onMove={edit && moveText(k)}
          selected={sel?.list === "texts" && sel.k === k}
          onSelect={edit?.onSelect && (() => edit.onSelect!({ uid: scene.uid, list: "texts", k }))}
        />
      ))}
      {caption && (
        <Draggable
          frame={frame}
          label="Drag to move the captions"
          onMove={edit && ((_, y) => edit.setCaptions({ y: Math.min(Math.max(y, 0.08), 0.92) }))}
          className="absolute inset-x-0 -translate-y-1/2"
          style={{ top: `${style.y * 100}%`, paddingInline: cq(style.outline === "soft_box" ? 66 : 90) }}
        >
          <p
            key={`${seg.index}-${caption.index}`}
            lang={lang}
            style={{ fontFamily: font, fontSize: cq(px), color: style.color }}
            className="m-0 animate-[caption-pop_90ms_ease-out] text-center leading-tight font-bold"
          >
            <span style={letterStyle(style, px)}>
              {caption.words.map((w, j) => (
                <span
                  key={j}
                  style={{
                    // a clean look (the mockups): only the spoken word lights up (captions.build_ass)
                    color: j === caption.spoken && (playing || pos.t >= w.start) ? style.highlight : keys.has(keyword(w.text)) ? style.keyword : undefined,
                    fontFamily: !clean && style.emphasis_font && keys.has(keyword(w.text)) ? `"${style.emphasis_font}"` : undefined,
                  }}
                >
                  {cased(w.caption ?? w.text, style, lang)}
                  {j < caption.words.length - 1 && !w.glue ? " " : ""}
                </span>
              ))}
            </span>
          </p>
        </Draggable>
      )}
      {host?.front !== false && hostItem}
      {long && (
        <LongPackageOverlay pkg={long} segments={segments} seg={seg} offset={offset} now={timeline.now} graphics={lane}
          caption={spoken ? spoken.words.map((w) => (w.caption ?? w.text) + (w.glue ? "" : " ")).join("").trim() : null} />
      )}
      {edit && safe && !long && <SafeZone />}
      {counted.length > 0 && (
        <span className="pointer-events-none absolute top-[3.5cqw] right-[4cqw] rounded-full bg-black/55 px-[2.2cqw] py-[0.8cqw] text-[3.4cqw] font-semibold">
          {counted.indexOf(seg) + 1 || "–"} / {counted.length}
        </span>
      )}
    </div>
  );
}

/** The picture's look at `offset` into segment `i` if a styled cut is running there (shorts/edit.py _cut): the cut
 *  into this scene, or, for dip and blur (eased both sides), the next scene's cut just ahead. */
function cutStyle(segments: Segment[], i: number, offset: number, length: number): CSSProperties | undefined {
  const at = (k: number) => TRANSITIONS.find((t) => t.value === segments[k]?.scene.transition);
  const into = i > 0 ? at(i) : undefined;
  const next = at(i + 1);
  let kind = "", d = 0; // signed distance from the cut
  if (into && offset < into.around) [kind, d] = [into.value, offset / into.around];
  else if (next && ["dip", "blur", "rip", "shutter", "zoom", "grid"].includes(next.value) && length - offset < next.around) [kind, d] = [next.value, (offset - length) / next.around];
  return kind ? cutCss(kind, d) : undefined;
}

// the grid cut: the picture shrunk on black, split into 3x2 cards by thin gaps (the render draws them white)
const gap = (at: string) => `transparent calc(${at} - 0.4cqw) calc(${at} + 0.4cqw)`;
const GRID_CUT: CSSProperties = {
  transform: "scale(0.86)",
  maskImage: `linear-gradient(90deg, #000 0, #000 calc(33.33% - 0.4cqw), ${gap("33.33%")}, #000 0, #000 calc(66.67% - 0.4cqw), ${gap("66.67%")}, #000 0), `
    + `linear-gradient(#000 0, #000 calc(50% - 0.4cqw), ${gap("50%")}, #000 0)`,
  maskComposite: "intersect",
};

/** How cut style `kind` looks at `d` (-1..1, signed distance from the cut in its own lengths). */
export function cutCss(kind: string, d: number): CSSProperties | undefined {
  const k = 1 - Math.abs(d);
  // the rip and shutter only roughly: the render draws the torn paper sweep and the black frame for real
  if (kind === "rip") return { filter: `sepia(${k}) brightness(${1 + 0.6 * k})` };
  if (kind === "shutter") return { filter: d < 0 ? "brightness(0)" : `brightness(${1 + 0.7 * k})` }; // closed, then opens bright
  if (kind === "flash") { const f = Math.exp(-3 * Math.max(0, d)); return { filter: `brightness(${1 + 2 * f}) saturate(${1 - 0.85 * f})` }; } // blows out, then fades
  if (kind === "dip") return { filter: `brightness(${1 - (1 - d * d)})` };
  if (kind === "blur") return { filter: `blur(${(20 / 1080) * 100 * (1 - d * d)}cqw)`, transform: `scaleX(${1 + 0.06 * (1 - d * d)})` }; // the render blurs sideways
  if (kind === "glitch") return { filter: `hue-rotate(${40 * k}deg) saturate(${1 + k})`, transform: `translateX(${k * 4 * Math.sin(d * 60)}%)` }; // the render tears bands of rows
  if (kind === "zoom") return { transform: `scale(${1 + 0.3 * k})` };
  if (kind === "grid") return GRID_CUT;
  if (kind === "shake") return { transform: `translate(${3.5 * Math.sin(d * 40)}%, ${3.5 * Math.cos(d * 33)}%) scale(1.08)` };
  return undefined;
}

// the edges a Short's text stays inside (crcontent/highlights/covers.py SAFE): the apps draw over the rest
const SAFE = { left: 0.055, right: 0.85, top: 0.08, bottom: 0.8 };

/** Guides over the preview: shaded where YouTube / TikTok draw their header, buttons and caption. */
function SafeZone() {
  const shade = "absolute bg-danger/25";
  const pct = (f: number) => `${f * 100}%`;
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0">
      <div className={`${shade} inset-x-0 top-0`} style={{ height: pct(SAFE.top) }} />
      <div className={`${shade} inset-x-0 bottom-0`} style={{ height: pct(1 - SAFE.bottom) }} />
      <div className={`${shade} left-0`} style={{ top: pct(SAFE.top), bottom: pct(1 - SAFE.bottom), width: pct(SAFE.left) }} />
      <div className={`${shade} right-0`} style={{ top: pct(SAFE.top), bottom: pct(1 - SAFE.bottom), width: pct(1 - SAFE.right) }} />
      <div className="absolute border-2 border-dashed border-white/80"
        style={{ left: pct(SAFE.left), right: pct(1 - SAFE.right), top: pct(SAFE.top), bottom: pct(1 - SAFE.bottom) }} />
      <span className="absolute left-1/2 -translate-x-1/2 text-[2.6cqw] font-semibold text-white/90" style={{ bottom: pct((1 - SAFE.bottom) / 2) }}>
        Title, caption and music line
      </span>
      <span className="absolute right-[1cqw] text-[2.4cqw] font-semibold text-white/90 [writing-mode:vertical-rl]" style={{ top: pct(0.45) }}>
        Like · comment · share
      </span>
    </div>
  );
}

function TextItem({
  t,
  lang,
  font,
  frame,
  onMove,
  selected,
  onSelect,
}: {
  t: TextOverlay;
  lang: Lang;
  font: string;
  frame: React.RefObject<HTMLDivElement | null>;
  onMove?: (x: number, y: number) => void;
  selected?: boolean;
  onSelect?: () => void;
}) {
  const px = LANG_CAPTION[lang].size * OVERLAY_SIZE[t.size];
  const look: CSSProperties = t.box
    ? { background: "rgb(0 0 0 / 0.8)", padding: `0 ${cq((px * 14) / 92)}` }
    : { WebkitTextStroke: `${cq(((px * 6) / 92) * 2)} #000`, paintOrder: "stroke fill", textShadow: `${cq(2)} ${cq(2)} 0 rgb(0 0 0 / 0.5)` };
  return (
    <Draggable
      frame={frame}
      label="Drag to move this text"
      onMove={onMove}
      selected={selected}
      onSelect={onSelect}
      className="absolute w-max max-w-[90%] -translate-x-1/2 -translate-y-1/2"
      style={{ left: `${t.x * 100}%`, top: `${t.y * 100}%` }}
    >
      <span lang={lang} style={{ fontFamily: font, fontSize: cq(px), color: t.color, ...look }} className="block text-center leading-tight font-bold">
        {t.text.trim()}
      </span>
    </Draggable>
  );
}

/** Background music the way the render mixes it in (looped, at a quarter volume; the render also ducks it under the voice). */
/** The caption style fields a graphic draws with (graphic_templates.house): the fonts and a channel's clean look. */
export const houseOf = (s: CaptionStyle) => ({ font: s.font, headline_font: s.headline_font, headline_style: s.headline_style, color: s.color, keyword: s.keyword });
const stillKey = (c: Clip, house: string) => JSON.stringify([c.template, c.template_version ?? 0, c.props, Math.round(c.duration * 100) / 100, house]);
const stillCache = new Map<string, GraphicStill>(); // kept across drafts: the engine caches the PNGs too

/** Preview frames of every graphic clip, fetched in one batch (shortly after edits stop) and kept by everything that
 *  changes them, so an edit shows a new frame and an unchanged graphic isn't drawn again. */
function useGraphicStills(clips: Clip[], lang: Lang, style: CaptionStyle): Record<string, GraphicStill> {
  const [known, setKnown] = useState<Record<string, GraphicStill>>({});
  const captions = houseOf(style);
  const house = JSON.stringify(captions);
  const key = (c: Clip) => stillKey(c, house);
  const graphics = clips.filter((c) => c.track === "graphics");
  const missing = graphics.filter((c) => !stillCache.has(key(c)));
  const missingKey = missing.map(key).join("\n");
  useEffect(() => {
    if (!missingKey) return;
    let live = true;
    const todo = missing.slice(0, 20);
    const timer = window.setTimeout(async () => {
      try {
        const { items } = await api.graphicStills(
          todo.map((c) => ({ template: c.template, props: c.props, seconds: c.duration, version: c.template_version ?? 0 })),
          lang,
          captions,
        );
        todo.forEach((c, k) => items[k] && stillCache.set(key(c), items[k]));
      } catch (e) {
        todo.forEach((c) => stillCache.set(key(c), { failed: (e as Error).message }));
      }
      if (live) setKnown(Object.fromEntries(stillCache));
    }, 500);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- missingKey captures the clips to fetch
  }, [missingKey, lang]);
  return { ...known, ...Object.fromEntries(graphics.flatMap((c) => (stillCache.has(key(c)) ? [[stillKey(c, house), stillCache.get(key(c))!]] : []))) };
}

/** The timeline's sound clips, played with the preview (trimmed, at their gain and fades, under the lane's level). */
function useSfx(clips: Clip[], tracks: Partial<Record<TrackName, TrackState>> | undefined, timeline: DraftTimeline) {
  const els = useRef(new Map<string, HTMLAudioElement>());
  const { playing, now } = timeline;
  useEffect(() => {
    const on = playing && audible(tracks, "sfx");
    const lane = trackOf(tracks, "sfx").volume;
    const live = new Set<string>();
    for (const c of clips) {
      const t = now - c.start;
      if (!on || c.track !== "sfx" || !c.sound || t < 0 || t >= c.duration) continue;
      let el = els.current.get(c.id);
      if (!el || el.dataset.sound !== c.sound) {
        el?.pause();
        el = new Audio(api.sfxUrl(c.sound));
        el.dataset.sound = c.sound;
        els.current.set(c.id, el);
      }
      const want = c.source_in + t;
      if (el.duration && want >= el.duration) continue; // past the end of the sound
      live.add(c.id);
      const fade = Math.min(1, c.fade_in ? t / c.fade_in : 1, c.fade_out ? (c.duration - t) / c.fade_out : 1);
      el.volume = Math.min(1, Math.max(0, c.gain * lane * 0.8 * fade));
      if (el.paused || Math.abs(el.currentTime - want) > 0.25) {
        el.currentTime = want;
        el.play().catch(() => {});
      }
    }
    for (const [id, el] of els.current) if (!live.has(id)) el.pause();
  }, [playing, now, clips, tracks]);
  useEffect(() => {
    const all = els.current;
    return () => all.forEach((el) => el.pause());
  }, []);
}

function useMusic(file: string, timeline: DraftTimeline, level = 1) {
  const audio = useRef<HTMLAudioElement | null>(null);
  const { playing, now } = timeline;
  const pick = file && file !== "none" ? file : "";
  useEffect(() => {
    if (!pick) return;
    const el = new Audio(fileUrl(`assets/music/${pick}`));
    el.loop = true;
    el.volume = 0; // the effect below sets the lane's level
    audio.current = el;
    return () => {
      el.pause();
      audio.current = null;
    };
  }, [pick]);
  useEffect(() => {
    const el = audio.current;
    if (!el) return;
    el.volume = Math.min(0.25 * level, 1);
    if (!playing || !level) return void el.pause();
    const want = el.duration ? now % el.duration : now;
    if (Math.abs(el.currentTime - want) > 0.5) el.currentTime = want;
    if (el.paused) el.play().catch(() => {});
  }, [playing, now, level]);
}

/** Play/pause, a scrubber over the whole video and the timeline's status, under the phone frame. */
export function LiveControls({ timeline: tl, music, edit, compact = false }: {
  timeline: DraftTimeline; music: string; edit?: FrameEdits;
  compact?: boolean; // the editor's stage: only the transport (and errors), no hints, so the picture gets the height
}) {
  const timeline = usePlayhead(tl);
  const tracks = edit?.tracks;
  const lane = (n: TrackName) => (audible(tracks, n) ? trackOf(tracks, n).volume : 0);
  // a sound marked to dip the music, playing now: the music drops like the render's ducking (roughly: the render
  // also dips it under the voice, which the preview doesn't)
  const ducked = (edit?.clips ?? []).some((c) => c.track === "sfx" && c.duck && timeline.now >= c.start && timeline.now < c.start + c.duration);
  useMusic(music, timeline, lane("music") * (ducked ? 1 - 0.65 * (trackOf(tracks, "music").duck ?? 1) : 1));
  useSfx(edit?.clips ?? [], tracks, timeline);
  const voiceLevel = lane("voice");
  const { setVoiceVolume } = timeline;
  useEffect(() => setVoiceVolume(voiceLevel), [setVoiceVolume, voiceLevel]);
  const { playing, now, total, loading, pending, error } = timeline;
  const [safe, setSafe] = useSafeZone();
  const [eye, setEye] = useEyeTrack();
  return (
    <div className="grid gap-2">
      <div className="flex items-center gap-2">
        <Button
          size="sm"
          variant="secondary"
          className="rounded-full"
          aria-label={playing ? "Pause preview" : "Play preview"}
          loading={pending && loading}
          icon={playing ? <Pause className="size-3.5 fill-current" /> : <Play className="size-3.5 fill-current" />}
          onClick={timeline.toggle}
        />
        <input
          type="range"
          aria-label="Position in the video"
          min={0}
          max={Math.max(total, 0.01)}
          step={0.01}
          value={Math.min(now, total)}
          disabled={!total}
          onChange={(e) => timeline.seekTime(Number(e.target.value))}
          className="h-1.5 min-w-0 flex-1 cursor-pointer accent-cobalt"
        />
        <span className="shrink-0 font-mono text-xs text-ink-soft tabular-nums"
          title={music === "" && timeline.active ? "Music is picked at random when rendering, so it isn't previewed." : undefined}>
          {clock(now)} / {clock(total)}
        </span>
        {edit && (
          <IconButton label={safe ? "Hide the safe zone" : "Show the safe zone (where the apps draw over the video)"} aria-pressed={safe} onClick={() => setSafe(!safe)}
            className={safe ? "text-caption" : ""}>
            <SquareDashed className="size-4" />
          </IconButton>
        )}
        {edit && (
          <IconButton label={eye ? "Hide eye track" : "Show eye track (where the render's crop follows the subject)"} aria-pressed={eye} onClick={() => setEye(!eye)}
            className={eye ? "text-caption" : ""}>
            <Crosshair className="size-4" />
          </IconButton>
        )}
      </div>
      {error ? (
        <p role="alert" className="m-0 flex items-center gap-2 text-sm text-danger">
          {error}
          <button type="button" className="cursor-pointer bg-transparent p-0 font-semibold text-danger underline" onClick={timeline.retry}>
            Try again
          </button>
        </p>
      ) : loading ? (
        <p role="status" className="m-0 flex items-center gap-1.5 text-sm text-ink-soft">
          <Spinner className="size-3" /> {timeline.voiceStatus || "Making the voiceover…"}
        </p>
      ) : compact ? null : (
        <p className="m-0 text-center text-sm text-ink-soft">
          {timeline.active ? "Drag the captions, headline or text on the preview to move them." : "Press play to preview the whole video with its voiceover."}
          {music === "" && timeline.active && " Music is picked at random when rendering, so it isn't previewed."}
        </p>
      )}
    </div>
  );
}

const OUTLINE_LABELS: Record<CaptionStyle["outline"], string> = { outline: "Outline", box: "Box", shadow: "Shadow", glow: "Glow", soft_box: "Soft box" };
const HEADLINE_LABELS: Record<NonNullable<CaptionStyle["headline_style"]>, string> = {
  box: "On a box", kicker: "Clean: label above, left", rule: "Clean: centred, rule and stamp" };

/** The headline word in the highlight colour: the first keyword in it, else its longest (4+ letters); captions.accent_word. */
function accentWord(title: string, keys: Set<string>) {
  const words = title.split(" ");
  const long = words.filter((w) => keyword(w).length >= 4);
  return words.find((w) => keys.has(keyword(w))) ?? long.reduce((a, w) => (keyword(w).length > keyword(a).length ? w : a), long[0] ?? "");
}

/** A clean headline (styles.HEADLINE_STYLES, captions._clean_headline): "label | title", a dark fade over the top. */
function CleanHeadline({ text, style, px, font, labelFont, hook, lang, keys }: {
  text: string; style: CaptionStyle; px: number; font: string; labelFont: string; hook: boolean; lang: Lang; keys: Set<string> }) {
  const cut = text.lastIndexOf("|");
  const label = cut >= 0 ? text.slice(0, cut).trim() : "";
  const title = (cut >= 0 ? text.slice(cut + 1) : text).trim();
  const kicker = style.headline_style === "kicker";
  const accent = kicker ? accentWord(title, keys) : ""; // the History mockup's centred title has no accent word
  // sizes as the render draws them (libass sizes by line height, so its numbers differ; matched by eye)
  const base = px * 0.8;
  const size = base * (kicker ? (hook ? 1.2 : 0.95) : hook ? 0.85 : 0.7);
  const small = base * 0.45;
  const labelEl = label && (
    // no letter spacing on Khmer: it pulls the stacked vowels and subscripts off their letters (as captions._label_spacing)
    // kicker (Wildlife): the paper hook's badge, dark ink on the highlight colour (captions._clean_headline)
    <span lang={lang} style={{ fontFamily: labelFont, fontSize: cq(small), letterSpacing: lang === "km" ? 0 : "0.22em",
      ...(kicker ? { color: "#14301B", background: style.highlight, padding: `${cq(small * 0.18)} ${cq(small * 0.5)}`, borderRadius: cq(small * 0.25), marginBottom: cq(small * 0.4) } : { color: style.keyword }) }}
      className={`${kicker ? "inline-block" : "block"} font-bold whitespace-nowrap uppercase`}>{label}</span>
  );
  return (
    <span className={`flex flex-col gap-[0.6cqw] ${kicker ? "items-start text-left" : "items-center text-center"}`}>
      {kicker && labelEl}
      <span lang={lang} style={{ fontFamily: font, fontSize: cq(size), color: style.headline_color, textShadow: "0 2px 10px rgb(0 0 0 / 0.55)" }}
        className={`block uppercase ${lang === "km" ? "leading-[1.5]" : "leading-[1.08]"}`}>
        {title.split(" ").map((w, i) => (
          <span key={i} style={w === accent ? { color: style.highlight } : undefined}>{i ? " " : ""}{w}</span>
        ))}
      </span>
      {!kicker && <span className="my-[1cqw] block h-px w-[15.5cqw]" style={{ background: style.highlight }} />}
      {!kicker && labelEl}
    </span>
  );
}

/** Caption look for the whole video: a preset, then font, size, colours, outline, case and words per caption. */
/** A channel profile's caption look with its first installed fonts (profiles.theme_captions). */
export function themeCaptions(profile: ChannelProfile, fonts: string[]): Partial<CaptionStyle> {
  const pick = (prefs: string[]) => prefs.find((f) => fonts.includes(f)) ?? "";
  return { ...profile.caption_defaults, font: pick(profile.caption_font_preferences), headline_font: pick(profile.headline_font_preferences), emphasis_font: pick(profile.emphasis_font_preferences ?? []) };
}

/** `channel`: the project's channel profile id. With `onApplyChannel`, any project (General too) can take a channel's
 * look on a deliberate click; with `onLook`, the footage colour grade can be changed. */
export function CaptionPanel({ style, onChange, options, lang, channel = "", look = "", onLook, motion = "", onMotion, onApplyChannel }: {
  style: CaptionStyle; onChange: (patch: Partial<CaptionStyle>) => void; options: Options; lang: Lang; channel?: string;
  look?: Look | ""; onLook?: (look: Look | "") => void;
  motion?: MotionStyle; onMotion?: (motion: MotionStyle) => void;
  onApplyChannel?: (profile: ChannelProfile) => void;
}) {
  const presets = options.captions?.presets ?? {};
  const fonts = options.styles?.fonts[lang] ?? [];
  const words = style.words || LANG_CAPTION[lang].words;
  const [profiles, setProfiles] = useState<ChannelProfile[]>([]);
  const offer = Boolean(channel || onApplyChannel);
  useEffect(() => {
    if (offer) api.profiles().then(setProfiles, () => setProfiles([]));
  }, [offer]);
  const [picked, setPicked] = useState("");
  const profile = profiles.find((p) => p.id === (picked || channel)) ?? (onApplyChannel ? profiles[0] : undefined);
  const looks = options.styles?.looks;
  return (
    <section aria-labelledby="caption-style" className="grid gap-3 card p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-1">
        <h3 id="caption-style" className="block-title">
          Captions
        </h3>
        {profile && onApplyChannel && profiles.length > 1 && (
          <select aria-label="Channel style" className="field-input ml-auto h-7 w-auto py-0 text-sm" value={profile.id} onChange={(e) => setPicked(e.target.value)}>
            {profiles.map((p) => (
              <option key={p.id} value={p.id}>
                {p.display_name}
              </option>
            ))}
          </select>
        )}
        {profile && (
          <Button
            size="sm"
            variant="ghost"
            className={onApplyChannel && profiles.length > 1 ? "" : "ml-auto"}
            title="Replaces the caption, headline and footage look with the channel's; your words, footage and timing stay"
            onClick={() => {
              onChange(themeCaptions(profile, fonts));
              if (onLook) onLook(profile.look);
              if (onMotion) onMotion(profile.motion);
              onApplyChannel?.(profile);
            }}
          >
            Apply {profile.display_name} style
          </Button>
        )}
        <IconButton label="Put captions and headlines back in place" onClick={() => onChange({ y: DEFAULT_CAPTIONS.y, headline_y: DEFAULT_CAPTIONS.headline_y })}>
          <RotateCcw className="size-3.5" />
        </IconButton>
      </div>
      <div className="flex flex-wrap gap-1.5">
        {Object.entries(presets).map(([name, p]) => {
          const { label, ...look } = p;
          return (
            <button
              key={name}
              type="button"
              aria-pressed={style.preset === name}
              onClick={() => onChange({ ...look, font: look.font && fonts.includes(look.font) ? look.font : "", preset: name })}
              className={`h-7 cursor-pointer rounded-full border px-3 text-sm font-semibold ${
                style.preset === name ? "border-line-strong bg-select text-ink" : "border-line bg-panel text-ink-soft hover:border-line-strong hover:text-ink"
              }`}
            >
              {label}
            </button>
          );
        })}
      </div>
      <div className="grid grid-cols-[repeat(2,minmax(0,1fr))] gap-2">
        <label className="grid gap-1">
          <span className="field-label">Font</span>
          <select className="field-input h-8 py-0 text-sm" value={style.font} onChange={(e) => onChange({ font: e.target.value })}>
            <option value="">Default</option>
            {fonts.map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1">
          <span className="field-label">Outline</span>
          <select className="field-input h-8 py-0 text-sm" value={style.outline} onChange={(e) => onChange({ outline: e.target.value as CaptionStyle["outline"] })}>
            {Object.entries(OUTLINE_LABELS).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1">
          <span className="field-label">Headline</span>
          <select className="field-input h-8 py-0 text-sm" value={style.headline_style ?? "box"}
            title="Clean headlines: write “label | title” for the small line"
            onChange={(e) => onChange({ headline_style: e.target.value as CaptionStyle["headline_style"] })}>
            {Object.entries(HEADLINE_LABELS).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
        {onMotion && (
          <label className="grid gap-1">
            <span className="field-label">Motion</span>
            <select className="field-input h-8 py-0 text-sm" value={motion} onChange={(e) => onMotion(e.target.value as MotionStyle)}>
              <option value="">Punchy: hits, flashes, 3D moves</option>
              <option value="clean">Clean: matched colour, no flashes or whooshes</option>
              <option value="measured">Measured: calm, slow moves</option>
            </select>
          </label>
        )}
        {onLook && looks && (
          <label className="grid gap-1">
            <span className="field-label">Footage look</span>
            <select className="field-input h-8 py-0 text-sm" value={look} onChange={(e) => onLook(e.target.value as Look | "")}>
              <option value="">Clean</option>
              {Object.entries(looks).map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </select>
          </label>
        )}
        <label className="grid gap-1">
          <span className="field-label">Headline font</span>
          <select className="field-input h-8 py-0 text-sm" value={style.headline_font} onChange={(e) => onChange({ headline_font: e.target.value })}>
            <option value="">Same as captions</option>
            {fonts.map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1">
          <span className="field-label">Emphasis font</span>
          <select className="field-input h-8 py-0 text-sm" value={style.emphasis_font ?? ""} onChange={(e) => onChange({ emphasis_font: e.target.value })}>
            <option value="">Same as captions</option>
            {fonts.map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1">
          <span className="field-label">Words at a time</span>
          <select className="field-input h-8 py-0 text-sm" value={words} onChange={(e) => onChange({ words: Number(e.target.value) })}>
            {[1, 2, 3, 4, 5].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
        <div className="grid gap-1">
          <span className="field-label">Size</span>
          <Segmented
            name="caption-size"
            size="sm"
            value={style.size}
            onChange={(v) => onChange({ size: v })}
            options={[
              { value: "s", label: "S" },
              { value: "m", label: "M" },
              { value: "l", label: "L" },
            ]}
          />
        </div>
      </div>
      {lang !== "km" && (
        <Segmented
          name="caption-case"
          size="sm"
          value={style.case}
          onChange={(v) => onChange({ case: v })}
          options={[
            { value: "as_is", label: "As written" },
            { value: "upper", label: "UPPER" },
            { value: "lower", label: "lower" },
          ]}
        />
      )}
      <div className="flex flex-wrap gap-3">
        {(
          [
            ["color", "Text"],
            ["highlight", "Spoken word"],
            ["keyword", "Keywords"],
            ["headline_color", "Headline"],
            ["headline_background", "Headline box"],
            ["hook_fill", "Hook card"],
          ] as const
        ).map(([key, label]) => (
          <label key={key} className="flex items-center gap-1.5 text-sm font-semibold">
            <input type="color" className="size-7 cursor-pointer rounded border border-line bg-panel p-0.5" value={style[key]} onChange={(e) => onChange({ [key]: e.target.value.toUpperCase() })} />
            {label}
          </label>
        ))}
      </div>
      {/* the four roles side by side, as the render draws them */}
      <div aria-hidden className="grid gap-1.5 rounded bg-[#1f2937] p-2 text-center text-sm font-bold">
        <span className="mx-auto px-2 uppercase" style={{ fontFamily: headlineFontOf(style, lang), background: style.headline_background, color: style.headline_color }}>
          Headline
        </span>
        <span style={{ fontFamily: fontOf(style, lang) }}>
          <span style={{ color: style.color }}>Normal </span>
          <span style={{ color: style.highlight }}>spoken </span>
          <span style={{ color: style.keyword }}>keyword</span>
        </span>
      </div>
    </section>
  );
}
