import type { CSSProperties, ReactNode } from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { useHouse, type House } from "./Templates";

// The editor's graphics drawn for a long (16:9) video's 1920 x 1080 frame, in its channel package's look
// (crcontent/longform/package.py, LongPackageOverlay): the same grid (a 112 px margin), title and body fonts, accent
// rules and letter-spaced labels as its own title cards and lower thirds. Field Guide (Wildlife Facts, look "round"):
// Anton capitals, solid accent rules. Case File (Hidden History, look "square"): Cinzel, brass hairlines, labels
// between rules. A video without a package gets the Field Guide layout in the graphic's own accent.
// Each draws at its natural place; Placed moves it from there by how far Across / Down are from the template's
// default (props.home), so a graphic keeps its spot whichever shape the video is.

const W = 1920;
const H = 1080;
const M = 112; // the package's margin (its title, chapter cards and lower thirds)
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const SHADOW = "0 2px 14px rgba(0,0,0,0.55)";

export type WideHouse = House & { ground?: string; headline?: string; accent?: string; font?: string };

// km: a Khmer video: no letter spacing (it tears stacked letters apart), no italics, lines at least 1.5 tall
type Theme = { kase: boolean; km: boolean; title: string; body: string; accent: string; text: string; head: string; ground: string };

/** The package's fonts and colours (graphics_house), else the general look in the graphic's accent. */
function useTheme(font: string | undefined, house: WideHouse, accent: string): Theme {
  const { family, clean } = useHouse(font ?? "", house);
  return {
    kase: !!clean?.square,
    km: !!clean?.km,
    title: clean?.title ?? family,
    body: clean?.body ?? family,
    accent: house.tag_color || accent || "#FFC857",
    text: clean?.ink ?? "#F1F5F9",
    head: house.headline || clean?.ink || "#FFFFFF",
    ground: house.ground || "#0B1018",
  };
}

/** In from below, as the package's own text comes in. */
function useRise(delay = 0, distance = 26): CSSProperties {
  const t = interpolate(useCurrentFrame() - delay, [0, 12], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  return { opacity: t, transform: `translateY(${(1 - t) * distance}px)` };
}

/** 0 -> 1 as a rule draws itself in from the left. */
const useDraw = (delay = 0, frames = 14) =>
  interpolate(useCurrentFrame() - delay, [0, frames], [0, 1], { ...clamp, easing: Easing.inOut(Easing.cubic) });

/** The package's accent rule: solid (Field Guide) or a hairline (Case File), drawn in. */
function Rule({ t, w, delay = 0, style }: { t: Theme; w?: number; delay?: number; style?: CSSProperties }) {
  const d = useDraw(delay);
  return <span style={{ display: "block", width: (w ?? (t.kase ? 80 : 96)) * d, height: t.kase ? 2 : 5, background: t.accent, ...style }} />;
}

/** A letter-spaced capitals label in the accent; a Case File's sits after a hairline. */
function Label({ t, children, size = 22, color, delay = 0 }: { t: Theme; children: ReactNode; size?: number; color?: string; delay?: number }) {
  const rise = useRise(delay, 12);
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 20, ...rise }}>
      {t.kase && <Rule t={t} w={56} delay={delay} />}
      <span style={{ fontFamily: t.body, fontWeight: 700, fontSize: t.km ? size * 1.3 : size, lineHeight: t.km ? 1.5 : undefined, letterSpacing: t.km ? 0 : "0.28em", color: color ?? t.accent, textTransform: "uppercase",
        whiteSpace: "nowrap", textShadow: SHADOW }}>{children}</span>
    </div>
  );
}

/** A title in the package's display face: capitals for the Field Guide, as set for the Case File. */
const titleStyle = (t: Theme, px: number): CSSProperties => ({
  fontFamily: t.title, fontWeight: t.kase && !t.km ? 700 : 400, fontSize: px, lineHeight: t.km ? 1.5 : t.kase ? 1.12 : 1.0, color: t.head,
  textTransform: t.kase ? "none" : "uppercase", letterSpacing: t.km ? 0 : t.kase ? 0.5 : 1, textShadow: SHADOW,
});

/** The package's scrim: its ground colour fading out to the right, so text reads on any picture. */
function Scrim({ t, top, height, width = 1180 }: { t: Theme; top: number; height: number; width?: number }) {
  const o = interpolate(useCurrentFrame(), [0, 10], [0, 1], clamp);
  return <div style={{ position: "absolute", left: 0, top, width, height, opacity: o, filter: "blur(28px)",
    background: `linear-gradient(90deg, ${t.ground}D9 0%, ${t.ground}99 50%, ${t.ground}00 100%)` }} />;
}

/** A block on the margin, its middle at `y` px. */
const Block = ({ y, children, width, gap = 22 }: { y: number; children: ReactNode; width?: number; gap?: number }) => (
  <div style={{ position: "absolute", left: M, top: y, transform: "translateY(-50%)", width, display: "flex", flexDirection: "column", gap }}>{children}</div>
);

/* ---------- Lower third: the subject, with a line under it ---------- */
// top left, under the chapter label: the package's own lower third (the scene's headline) owns the bottom left

type LowerThirdProps = { title: string; subtitle: string; accent: string; font: string } & WideHouse;

export const WideLowerThird = ({ title, subtitle, accent, font, ...house }: LowerThirdProps) => {
  const t = useTheme(font, house, accent);
  const head = useRise(3);
  const under = useRise(7, 14);
  const y = 230;
  return (
    <AbsoluteFill>
      <Scrim t={t} top={y - 110} height={220} width={1000} />
      <Block y={y} gap={14}>
        {t.kase && <Rule t={t} />}
        <span style={{ ...titleStyle(t, t.kase ? 52 : 60), ...head }}>{title}</span>
        {subtitle && <span style={{ fontFamily: t.body, fontStyle: t.kase || t.km ? "normal" : "italic", fontWeight: 500, fontSize: 30, color: t.text,
          letterSpacing: t.kase && !t.km ? "0.12em" : 0, textTransform: t.kase ? "uppercase" : "none", textShadow: SHADOW, ...under }}>{subtitle}</span>}
        {!t.kase && <Rule t={t} delay={5} />}
      </Block>
    </AbsoluteFill>
  );
};

/* ---------- Fact: a figure counting up, its unit under it ---------- */

type FactProps = { shown: string; value: number | null; unit: string; accent: string; font: string } & WideHouse;

export const WideFact = ({ shown, value, unit, accent, font, ...house }: FactProps) => {
  const frame = useCurrentFrame();
  const t = useTheme(font, house, accent);
  const counts = value !== null && value >= 10 && value <= 1e9;
  const p = interpolate(frame, [2, 20], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  const figure = counts && p < 1 ? Math.round((value as number) * p).toLocaleString("en-US") : shown;
  const y = 430;
  return (
    <AbsoluteFill>
      <Scrim t={t} top={y - 200} height={400} width={1100} />
      <Block y={y} gap={10}>
        <span style={{ fontFamily: t.title, fontWeight: t.kase && !t.km ? 700 : 400, fontSize: t.kase ? 190 : 230, lineHeight: 0.95, color: t.kase ? t.head : t.accent,
          letterSpacing: t.kase ? 2 : 3, textShadow: SHADOW, fontVariantNumeric: "tabular-nums", ...useRise(0, 40) }}>{figure}</span>
        {unit && <Label t={t} size={34} color={t.kase ? t.accent : t.text} delay={6}>{unit}</Label>}
        <Rule t={t} w={t.kase ? 120 : 144} delay={10} style={{ marginTop: 10 }} />
      </Block>
    </AbsoluteFill>
  );
};

/* ---------- Kinetic title: a headline whose words come in one by one ---------- */

type KineticProps = { text: string; style: "bold" | "box" | "outline"; accent: string; font: string } & WideHouse;

export const WideKineticTitle = ({ text, style, accent, font, ...house }: KineticProps) => {
  const frame = useCurrentFrame();
  const t = useTheme(font, house, accent);
  const words = text.split(/\s+/).filter(Boolean);
  const px = Math.max(84, Math.min(t.kase ? 112 : 136, 2400 / Math.max(text.length, 1)));
  const y = 330;
  return (
    <AbsoluteFill>
      <Scrim t={t} top={y - 190} height={380} width={1500} />
      <Block y={y} width={1460} gap={20}>
        <div style={{ display: "flex", flexWrap: "wrap", columnGap: px * 0.28, rowGap: 8 }}>
          {words.map((w, k) => {
            const s = interpolate(frame - k * 4, [0, 9], [0, 1], { ...clamp, easing: Easing.out(Easing.back(1.6)) });
            const base = titleStyle(t, px);
            const look: CSSProperties = style === "box"
              ? { background: t.accent, color: t.ground, padding: "0 18px", textShadow: "none" }
              : style === "outline" ? { color: "transparent", WebkitTextStroke: `3px ${t.accent}`, textShadow: "none" } : {};
            return <span key={k} style={{ ...base, ...look, opacity: s, transform: `translateY(${(1 - s) * 34}px) scale(${0.92 + 0.08 * s})`,
              transformOrigin: "left bottom", display: "inline-block" }}>{w}</span>;
          })}
        </div>
        <Rule t={t} w={t.kase ? 120 : 144} delay={words.length * 4} />
      </Block>
    </AbsoluteFill>
  );
};

/* ---------- Process: numbered steps down the left, one after another ---------- */

type ProcessProps = { title: string; steps: string; accent: string; font: string } & WideHouse;

const ROMAN = ["I", "II", "III", "IV", "V"];

export const WideProcess = ({ title, steps, accent, font, ...house }: ProcessProps) => {
  const { durationInFrames } = useVideoConfig();
  const t = useTheme(font, house, accent);
  const items = steps.split(/[;\n]/).map((s) => s.trim()).filter(Boolean).slice(0, 5);
  const every = Math.max(6, Math.floor((durationInFrames * 0.55) / Math.max(items.length, 1)));
  const y = 470;
  return (
    <AbsoluteFill>
      <Scrim t={t} top={y - 330} height={660} width={1250} />
      <Block y={y} width={1000} gap={0}>
        {title && <div style={{ marginBottom: 26 }}><Label t={t} size={24}>{title}</Label></div>}
        {items.map((step, k) => <Step key={k} t={t} n={k} text={step} delay={4 + k * every} last={k === items.length - 1} />)}
      </Block>
    </AbsoluteFill>
  );
};

function Step({ t, n, text, delay, last }: { t: Theme; n: number; text: string; delay: number; last: boolean }) {
  const rise = useRise(delay, 18);
  const line = useDraw(delay + 4, 16);
  return (
    <div style={{ ...rise, display: "flex", flexDirection: "column" }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: 30, padding: "16px 0" }}>
        <span style={{ fontFamily: t.title, fontWeight: t.kase && !t.km ? 700 : 400, fontSize: t.kase ? 44 : 56, color: t.accent, width: 86, flexShrink: 0,
          textShadow: SHADOW }}>{t.kase ? ROMAN[n] : String(n + 1).padStart(2, "0")}</span>
        <span style={{ fontFamily: t.body, fontWeight: 600, fontSize: 42, lineHeight: t.km ? 1.5 : 1.2, color: t.head, textShadow: SHADOW }}>{text}</span>
      </div>
      {!last && <span style={{ height: t.kase ? 1 : 2, width: `${line * 100}%`, background: t.kase ? `${t.accent}66` : "rgba(255,255,255,0.22)" }} />}
    </div>
  );
}

/* ---------- Split comparison: two sides across the frame ---------- */

type SplitProps = { title: string; left_label: string; left_value: string; right_label: string; right_value: string; accent: string; font: string } & WideHouse;

export const WideSplitCompare = ({ title, left_label, left_value, right_label, right_value, accent, font, ...house }: SplitProps) => {
  const t = useTheme(font, house, accent);
  const divider = useDraw(4, 16);
  const rises = [useRise(4, 30), useRise(9, 30)];
  const y = 470;
  const side = (label: string, value: string, k: number) => (
    <div style={{ width: 620, display: "flex", flexDirection: "column", alignItems: "center", gap: 10, ...rises[k] }}>
      {value && <span style={{ fontFamily: t.title, fontWeight: t.kase && !t.km ? 700 : 400, fontSize: t.kase ? 140 : 168, lineHeight: t.km ? 1.5 : 1, color: t.kase ? t.head : t.accent,
        textShadow: SHADOW }}>{value}</span>}
      <span style={{ fontFamily: t.body, fontWeight: 700, fontSize: 32, lineHeight: t.km ? 1.5 : undefined, letterSpacing: t.km ? 0 : "0.22em", color: t.text, textTransform: "uppercase", textAlign: "center",
        textShadow: SHADOW }}>{label}</span>
    </div>
  );
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: 0, right: 0, top: y - 280, height: 560, filter: "blur(30px)",
        background: `radial-gradient(ellipse at center, ${t.ground}CC 0%, ${t.ground}80 55%, ${t.ground}00 80%)` }} />
      <div style={{ position: "absolute", left: 0, right: 0, top: y, transform: "translateY(-50%)", display: "flex", flexDirection: "column", alignItems: "center", gap: 40 }}>
        {title && <Label t={t} size={24}>{title}</Label>}
        <div style={{ display: "flex", alignItems: "center", gap: 40 }}>
          {side(left_label, left_value, 0)}
          <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 16, height: 260, justifyContent: "center" }}>
            <span style={{ width: t.kase ? 1 : 3, height: 90 * divider, background: t.accent }} />
            <span style={{ fontFamily: t.body, fontWeight: 700, fontSize: 24, letterSpacing: "0.2em", color: t.accent, opacity: divider }}>VS</span>
            <span style={{ width: t.kase ? 1 : 3, height: 90 * divider, background: t.accent }} />
          </div>
          {side(right_label, right_value, 1)}
        </div>
      </div>
    </AbsoluteFill>
  );
};

/* ---------- Timeline: dated events along a line across the frame ---------- */

type TimelineProps = { title: string; events: string; source: string; accent: string; font: string } & WideHouse;

export const WideTimeline = ({ title, events, source, accent, font, ...house }: TimelineProps) => {
  const { durationInFrames } = useVideoConfig();
  const t = useTheme(font, house, accent);
  // "802: Jayavarman II crowned; 1177: Cham raid" -> [date, what]
  const items = events.split(/[;\n]/).map((s) => s.trim()).filter(Boolean).slice(0, 5)
    .map((s) => { const k = s.indexOf(":"); return k > 0 ? [s.slice(0, k).trim(), s.slice(k + 1).trim()] : [s, ""]; });
  const every = Math.max(6, Math.floor((durationInFrames * 0.55) / Math.max(items.length, 1)));
  const span = W - 2 * M - 160;
  const step = items.length > 1 ? span / (items.length - 1) : 0;
  const line = useDraw(0, every * Math.max(items.length - 1, 1) + 10);
  const y = 560;
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: 0, right: 0, top: y - 300, height: 560, filter: "blur(30px)",
        background: `linear-gradient(180deg, ${t.ground}00 0%, ${t.ground}B3 30%, ${t.ground}B3 70%, ${t.ground}00 100%)` }} />
      {title && <div style={{ position: "absolute", left: M, top: y - 230 }}><Label t={t} size={24}>{title}</Label></div>}
      <span style={{ position: "absolute", left: M + 80, top: y - (t.kase ? 1 : 2), width: span * line, height: t.kase ? 2 : 4, background: t.accent }} />
      {items.map(([date, what], k) => (
        <Event key={k} t={t} x={M + 80 + (items.length > 1 ? k * step : span / 2)} y={y} date={date} what={what} delay={k * every}
          width={Math.min(items.length > 1 ? step - 40 : 600, 520)} />
      ))}
      {source && <div style={{ position: "absolute", left: M, top: y + 200 }}><Label t={t} size={18} color={t.text} delay={10}>{`${t.km ? "ប្រភព៖" : "Source:"} ${source}`}</Label></div>}
    </AbsoluteFill>
  );
};

function Event({ t, x, y, date, what, delay, width }: { t: Theme; x: number; y: number; date: string; what: string; delay: number; width: number }) {
  const rise = useRise(delay, 16);
  const dot = interpolate(useCurrentFrame() - delay, [0, 8], [0, 1], { ...clamp, easing: Easing.out(Easing.back(2)) });
  return (
    <>
      <span style={{ position: "absolute", left: x - 11, top: y - 11, width: 22, height: 22, borderRadius: t.kase ? 0 : "50%",
        transform: `scale(${dot}) rotate(${t.kase ? 45 : 0}deg)`, background: t.accent, boxShadow: `0 0 0 6px ${t.ground}` }} />
      <div style={{ position: "absolute", left: x - width / 2, width, bottom: H - y + 34, textAlign: "center", ...rise }}>
        <span style={{ ...titleStyle(t, t.kase ? 50 : 58), color: t.kase ? t.head : t.accent }}>{date}</span>
      </div>
      {what && <div style={{ position: "absolute", left: x - width / 2, width, top: y + 34, textAlign: "center", fontFamily: t.body, fontWeight: 600,
        fontSize: 30, lineHeight: t.km ? 1.5 : 1.25, color: t.text, textShadow: SHADOW, ...rise }}>{what}</div>}
    </>
  );
}

/* ---------- Source label: what the picture is, in the corner the chapter label leaves free ---------- */

type SourceLabelProps = { kind: string; source: string; accent: string; font: string } & WideHouse;

export const WideSourceLabel = ({ kind, source, accent, font, ...house }: SourceLabelProps) => {
  const t = useTheme(font, house, accent);
  const rise = useRise(0, 10);
  // the chapter label sits top left in a Field Guide, top right in a Case File (LongPackageOverlay)
  const side: CSSProperties = t.kase ? { left: 80 } : { right: 80 };
  return (
    <div style={{ position: "absolute", top: 120, ...side, display: "flex", alignItems: "center", gap: 14, flexDirection: t.kase ? "row" : "row-reverse", ...rise }}>
      <span style={{ fontFamily: t.body, fontWeight: 700, fontSize: t.km ? 24 : 20, letterSpacing: t.km ? 0 : "0.26em", color: t.ground, background: t.accent, padding: "7px 14px 7px 18px",
        textTransform: "uppercase", whiteSpace: "nowrap" }}>{kind}</span>
      {source && <span style={{ fontFamily: t.body, fontWeight: 500, fontSize: 22, color: t.text, background: `${t.ground}C0`, padding: "7px 16px", whiteSpace: "nowrap",
        maxWidth: 760, overflow: "hidden", textOverflow: "ellipsis" }}>{source}</span>}
    </div>
  );
};

/* ---------- Document excerpt: a quoted passage on a document card ---------- */

type ExcerptProps = { quote: string; source: string; date: string; accent: string; font: string } & WideHouse;

export const WideDocumentExcerpt = ({ quote, source, date, accent, font, ...house }: ExcerptProps) => {
  const frame = useCurrentFrame();
  const t = useTheme(font, house, accent);
  const card = useRise(0, 30);
  // a Khmer quote shows whole: cut anywhere, its letters lose the vowels and subscripts stacked on them
  const shown = t.km ? quote.length : Math.round(interpolate(frame, [8, 8 + quote.length * 0.5], [0, quote.length], clamp)); // typed out, as the Short's
  const y = 470;
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: (W - 1180) / 2, top: y, transform: card.transform + " translateY(-50%)", opacity: card.opacity, width: 1180,
        background: `${t.ground}E6`, padding: "64px 88px 56px", boxShadow: "0 18px 60px rgba(0,0,0,0.5)", display: "flex", flexDirection: "column", gap: 30 }}>
        <span style={{ position: "absolute", inset: 14, border: `1px solid ${t.accent}66`, pointerEvents: "none" }} />
        <span style={{ position: "absolute", left: 48, top: -6, fontFamily: "Georgia, 'Times New Roman', serif", fontSize: 220, lineHeight: 1, color: `${t.accent}55` }}>“</span>
        <span style={{ position: "relative", fontFamily: t.km ? t.body : "Georgia, 'Times New Roman', serif", fontStyle: t.km ? "normal" : "italic", fontSize: 48, lineHeight: t.km ? 1.6 : 1.35, color: t.head }}>
          {quote.slice(0, shown)}<span style={{ opacity: 0 }}>{quote.slice(shown)}</span>
        </span>
        <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
          <Rule t={t} w={64} delay={10} />
          <span style={{ fontFamily: t.body, fontWeight: 700, fontSize: t.km ? 28 : 22, letterSpacing: t.km ? 0 : "0.22em", color: t.accent, textTransform: "uppercase" }}>
            {source}{date ? `  ·  ${date}` : ""}
          </span>
        </div>
      </div>
    </AbsoluteFill>
  );
};

/** The 16:9 design of each template that has one (Root.tsx, LiveGraphic): the rest draw their 9:16 design. */
export const WIDE = {
  LowerThird: WideLowerThird, Fact: WideFact, KineticTitle: WideKineticTitle, Process: WideProcess,
  SplitCompare: WideSplitCompare, Timeline: WideTimeline, SourceLabel: WideSourceLabel, DocumentExcerpt: WideDocumentExcerpt,
} as const;
