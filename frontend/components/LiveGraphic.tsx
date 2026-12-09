"use client";

import { Thumbnail } from "@remotion/player";
import { useEffect, useState, type ComponentType } from "react";
import { api, type CaptionStyle, type Clip, type Lang } from "@/lib/api";
// the render's own templates (remotion/src), so the preview plays exactly what the video gets
import { Fact } from "../../remotion/src/Fact";
import { HISTORY, HISTORY_FIT } from "../../remotion/src/HistoryPaper";
import { PAPER, PAPER_FIT } from "../../remotion/src/Paper";
import { placed } from "../../remotion/src/Placed";
import { TUTORIAL } from "../../remotion/src/Tutorial";
import { WIDE } from "../../remotion/src/Wide";
import {
  Callout, DocumentExcerpt, KineticTitle, LowerThird, Newspaper, Process, SourceLabel, SplitCompare, Spotlight, Timeline, WildlifePoster,
} from "../../remotion/src/Templates";

const FPS = 30;

/** The templates the preview plays live (wrapped in placed(), as remotion/src/Root.tsx does); the maps (d3) and
 *  the Shorts-mode size comparison keep their preview frame. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any -- each template takes its own props, all checked by the engine
const LIVE: Record<string, ComponentType<any>> = Object.fromEntries(
  Object.entries({ Fact, KineticTitle, Callout, LowerThird, Spotlight, SplitCompare, Process, Timeline, DocumentExcerpt, SourceLabel, Newspaper, WildlifePoster })
    // Spotlight fills the frame: fitted in a wide one; the others with a 16:9 design draw it there (Wide.tsx)
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    .map(([id, c]) => [id, placed(c as ComponentType<any>, id === "Spotlight" || id === "WildlifePoster", (WIDE as Record<string, ComponentType<any>>)[id])])
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    .concat([...Object.entries(PAPER), ...Object.entries(HISTORY)].map(([id, c]) => [id, placed(c as ComponentType<any>, PAPER_FIT.has(id) || HISTORY_FIT.has(id))]))
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    .concat(Object.entries(TUTORIAL).map(([id, c]) => [id, placed(c as ComponentType<any>, false, c as ComponentType<any>)])),
);

export const playsLive = (template: string) => template in LIVE;
export const liveComponent = (template: string) => LIVE[template];

/** Remotion's length for a graphic (Root.tsx: seconds at 30 fps, at least 12 frames). */
const frames = (seconds: number) => Math.max(12, Math.round(seconds * FPS));

/** One graphic at `t` seconds into it, drawn by its Remotion template: the motion as the render plays it. */
export function LiveGraphic({ clip, props, house, t, wide = false }: {
  clip: Clip; props: Record<string, unknown>; house: Record<string, string>; t: number;
  wide?: boolean; // a long video's 16:9 frame (Root.tsx's props.wide)
}) {
  const n = frames(clip.duration);
  return (
    <Thumbnail
      component={LIVE[clip.template]}
      compositionWidth={wide ? 1920 : 1080}
      compositionHeight={wide ? 1080 : 1920}
      durationInFrames={n}
      fps={FPS}
      frameToDisplay={Math.min(Math.max(Math.floor(t * FPS), 0), n - 1)}
      inputProps={{ ...props, ...house, seconds: clip.duration }}
      style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none" }}
    />
  );
}

type Live = { house: Record<string, string>; props: Record<string, Record<string, unknown> | { errors: string[] }> };
const propsKey = (c: Clip) => JSON.stringify([c.template, c.template_version ?? 0, c.props]);

/** Checked props of every live-playable graphic and the project's look, asked of the engine shortly after edits stop
 *  (graphic_templates.validate and .house: the same values the render uses). */
export function useLiveGraphics(clips: Clip[], lang: Lang, captions: Partial<CaptionStyle>, pkg = ""): Live {
  const [live, setLive] = useState<Live>({ house: {}, props: {} });
  const graphics = clips.filter((c) => c.track === "graphics" && playsLive(c.template));
  const want = graphics.map(propsKey);
  const key = JSON.stringify([want, lang, captions, pkg]);
  useEffect(() => {
    if (!want.length) return;
    let alive = true;
    const timer = window.setTimeout(async () => {
      try {
        const { house, items } = await api.graphicLive(
          graphics.map((c) => ({ template: c.template, props: c.props, version: c.template_version ?? 0 })), lang, captions, pkg);
        if (alive) setLive({ house, props: Object.fromEntries(want.map((k, i) => [k, "props" in items[i] ? items[i].props : items[i]])) });
      } catch {
        // the preview frames stay: a live graphic is a nicety
      }
    }, 400);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- key captures the clips, language and look
  }, [key]);
  return live;
}

/** A graphic's live props, once the engine has checked them (undefined: not yet, or not valid). */
export function liveProps(live: Live, c: Clip): Record<string, unknown> | undefined {
  const p = live.props[propsKey(c)];
  return p && !("errors" in p) ? p : undefined;
}
