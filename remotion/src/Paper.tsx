import type { CSSProperties } from "react";
import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { useFont } from "./font";
import { DROP, LEAF, ripPath, SHADOW, torn } from "./Templates";

// The Wildlife Poster style pack (crcontent/style_packs.py): one graphic per story beat, all in one look: Impact
// capitals, a yellow accent, off-white torn paper. Each draws on a transparent 1080 x 1920 frame; the centred ones
// are moved by Placed (at_x / at_y), the hook, clue, marker and rip draw where they belong. Their props have the
// classic templates' names (Fact, LowerThird, SplitCompare), so a script's Graphic: line maps straight onto them.

const IMPACT = "Impact, 'Arial Narrow Bold', sans-serif";
export const MARKER = "'Segoe Print', 'Comic Sans MS', cursive";
const INK = "#1A1712";
const TORN = torn(1, 4);
export const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

// What makes a flat colour read as paper: faint streaky fibres, a soft uneven tone and edges a little darker and
// warmer than the middle (aged paper). The noise is darks only, so it works over any paper colour; kept faint, or it
// reads as sandstone. The tone is one frame-sized tile, so it never repeats (a repeat shows as a seam).
const FIBRE = { freq: "0.7", octaves: 3, alpha: "0 0 0 -0.75 0.44", seed: 3 };  // fine, every direction, low contrast
const TONE = { freq: "0.006", octaves: 3, alpha: "0 0 0 -0.8 0.45", seed: 8 };
const INKISH = "0 0 0 0 0.28  0 0 0 0 0.21  0 0 0 0 0.12";  // the noise's colour: a warm brown
const NOISE = (n: typeof FIBRE, w: number, h: number) =>
  `url("data:image/svg+xml,${encodeURIComponent(
    `<svg xmlns='http://www.w3.org/2000/svg' width='${w}' height='${h}'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='${n.freq}' numOctaves='${n.octaves}' seed='${n.seed}' stitchTiles='stitch'/>` +
    `<feColorMatrix values='${INKISH}  ${n.alpha}'/></filter><rect width='${w}' height='${h}' filter='url(#n)'/></svg>`)}")`;
const FIBRES = NOISE(FIBRE, 600, 600);
const BLOTCH = NOISE(TONE, 1200, 1920);
const AGED = "radial-gradient(ellipse at 50% 42%, rgba(255,252,240,.18), rgba(255,252,240,0) 60%, rgba(110,78,34,.18) 100%)";
/** A paper surface: the colour, its fibres and tone. Spread it into a style in place of `background: paper`. */
export const paperFace = (paper: string): CSSProperties => ({ backgroundColor: paper, backgroundImage: `${FIBRES}, ${BLOTCH}, ${AGED}` });

/** The same grain for paper drawn in SVG (torn bands): put <PaperDefs /> in the <svg>, then
 *  filter="url(#paper-grain)" on the shape and draw its torn rim under it with filter="url(#paper-rim)". */
export const PaperDefs = () => (
  <defs>
    <filter id="paper-grain" x="0" y="0" width="100%" height="100%">
      <feTurbulence type="fractalNoise" baseFrequency={FIBRE.freq} numOctaves={FIBRE.octaves} seed={FIBRE.seed} result="f" />
      <feTurbulence type="fractalNoise" baseFrequency={TONE.freq} numOctaves={TONE.octaves} seed={TONE.seed} result="b" />
      <feColorMatrix in="f" values={`${INKISH}  ${FIBRE.alpha}`} result="fa" />
      <feColorMatrix in="b" values={`${INKISH}  ${TONE.alpha}`} result="ba" />
      <feMerge result="tex"><feMergeNode in="ba" /><feMergeNode in="fa" /></feMerge>
      <feComposite in="tex" in2="SourceGraphic" operator="in" result="clipped" />
      <feMerge><feMergeNode in="SourceGraphic" /><feMergeNode in="clipped" /></feMerge>
    </filter>
    {/* torn paper shows its white fibrous core along the tear: a lighter copy, its edge frayed by noise */}
    <filter id="paper-rim" x="-5%" y="-5%" width="110%" height="110%">
      <feTurbulence type="fractalNoise" baseFrequency="0.5" numOctaves={2} seed={5} result="t" />
      <feDisplacementMap in="SourceGraphic" in2="t" scale={8} xChannelSelector="R" yChannelSelector="G" />
    </filter>
  </defs>
);
/** The colour of that rim. */
export const RIM = "#FBF7EC";

type Base = { accent: string; paper: string; font?: string; title_font?: string; seconds?: number };

export const KHMER = /[\u1780-\u17FF\u19E0-\u19FF]/;
/** The project's caption face (the `font` prop), for Khmer text: Impact and the marker face have no Khmer letters. */
export const useFace = (font?: string) => useFont(font, "PaperFace", IMPACT);
/** `s` for `text`; Khmer text in `face` without caps or letter spacing (spacing tears its stacked letters apart)
 *  and with room above and below the line for its vowel marks. */
export const kh = (text: string, face: string, s: CSSProperties, weight = 700): CSSProperties =>
  KHMER.test(text) ? { ...s, fontFamily: face, fontWeight: weight, fontStyle: "normal", letterSpacing: 0, textTransform: "none",
    lineHeight: Math.max(Number(s.lineHeight ?? 1.2), 1.5) } : s;

export const usePop = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (at: number, damping = 12) => spring({ frame: frame - at, fps, config: { damping, stiffness: 170 } });
};
export const popStyle = (s: number, deg = 0) => ({ opacity: Math.min(1, s * 1.5), transform: `rotate(${deg}deg) scale(${0.6 + 0.4 * s})` });
export const sizeFor = (text: string, width: number, max: number) => Math.min(max, Math.round(width / Math.max(4, text.length * 0.55)));

/** Two thin rips across the picture, torn in from the left. */
const Rips = ({ paper, tops }: { paper: string; tops: [number, number] }) => {
  const frame = useCurrentFrame();
  const rip = interpolate(frame, [0, 8], [0, 100], { ...clamp, easing: Easing.out(Easing.cubic) });
  return (
    <svg width={1080} height={1920} style={{ position: "absolute", inset: 0, filter: "drop-shadow(0 3px 4px rgba(0,0,0,0.45))",
      clipPath: `inset(0 ${100 - rip}% 0 0)` }}>
      <PaperDefs />
      {([[1, tops[0], -3], [2, tops[1], 1.5]] as const).map(([seed, top, deg]) => (
        <g key={seed} transform={`rotate(${deg} 540 ${top})`}>
          <polygon points={ripPath(seed, top, 16)} fill={RIM} stroke={RIM} strokeWidth={8} filter="url(#paper-rim)" />
          <polygon points={ripPath(seed, top, 16)} fill={paper} filter="url(#paper-grain)" />
        </g>
      ))}
    </svg>
  );
};

/* Setup: the hook (approved design 2026-12-19). A dark fade over the top, the subject's badge (its Latin name in
   italics) and the headline left-aligned under it; the captions stay low. English: the channel's headline face in
   capitals; Khmer: the project's face, no capitals or spacing. */
export type PaperHookProps = Base & { badge: string; headline: string };
export const PaperHook = ({ badge, headline, accent, font, title_font }: PaperHookProps) => {
  const pop = usePop();
  const face = useFace(font);
  const title = useFont(title_font, "PaperTitle", IMPACT);
  const [b, h] = [pop(4), pop(8)];
  const [name, latin] = (() => { const m = badge.match(/^(.*?)\s*\(([^)]+)\)\s*$/); return m ? [m[1], m[2]] : [badge, ""]; })();
  const km = KHMER.test(headline);
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{ background: "linear-gradient(180deg, rgba(6,10,8,0.72), rgba(6,10,8,0) 46%)" }} />
      <div style={{ position: "absolute", top: 180, left: 72, right: 72, display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 30 }}>
        {badge && <div style={kh(name, face, { fontFamily: face, fontWeight: 700, fontSize: 40, letterSpacing: 3, color: "#14301B", background: accent,
          padding: "10px 28px", borderRadius: 10, textTransform: "uppercase", ...popStyle(b, 0), transformOrigin: "left" })}>
          {name}{latin && <span style={{ fontFamily: "Georgia, serif", fontStyle: "italic", fontWeight: 400, textTransform: "none", letterSpacing: 0, marginLeft: 14 }}>{latin}</span>}
        </div>}
        <div style={kh(headline, face, { fontFamily: title, fontSize: km ? sizeFor(headline, 1900, 120) : sizeFor(headline, 1900, 150), lineHeight: 1.05,
          color: "#fff", maxWidth: 936, textTransform: "uppercase", textShadow: "0 6px 24px rgba(0,0,0,0.6)", opacity: Math.min(1, h * 1.5),
          transform: `translateY(${(1 - h) * 50}px)` })}>{headline}</div>
      </div>
    </AbsoluteFill>
  );
};

/* Setup: the curiosity gap. The viewer's question on a paper note, a "?" sticker on its corner. */
export type PaperQuestionProps = Base & { question: string };
export const PaperQuestion = ({ question, accent, paper, font }: PaperQuestionProps) => {
  const pop = usePop();
  const face = useFace(font);
  const [n, q] = [pop(0, 14), pop(7)];
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ position: "relative", filter: DROP, ...popStyle(n, -2) }}>
        <div style={kh(question, face, { width: 860, boxSizing: "border-box", padding: "46px 50px", ...paperFace(paper), color: INK, clipPath: TORN,
          fontFamily: IMPACT, fontSize: sizeFor(question, 4200, 84), lineHeight: 1.08, textTransform: "uppercase" })}>{question}</div>
        <div style={{ position: "absolute", top: -54, right: -30, width: 120, height: 120, borderRadius: "50%", background: accent,
          color: "#14301B", fontFamily: IMPACT, fontSize: 86, display: "flex", alignItems: "center", justifyContent: "center",
          boxShadow: "0 8px 20px rgba(0,0,0,0.5)", ...popStyle(q, 12) }}>?</div>
      </div>
    </AbsoluteFill>
  );
};

/* Setup: context. The species on a small paper tag, a leaf beside it (LowerThird's props). */
export type PaperTagProps = Base & { title: string; subtitle: string };
export const PaperTag = ({ title, subtitle, paper, font }: PaperTagProps) => {
  const pop = usePop();
  const face = useFace(font);
  const [t, l] = [pop(0, 14), pop(6)];
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ position: "relative", ...popStyle(t, -1.5) }}>
        <div style={{ ...paperFace(paper), color: INK, padding: "22px 34px", boxShadow: SHADOW }}>
          <div style={kh(title, face, { fontFamily: IMPACT, fontSize: 68, lineHeight: 1, textTransform: "uppercase" })}>{title}</div>
          {subtitle && <div style={kh(subtitle, face, { fontFamily: "Georgia, serif", fontStyle: "italic", fontSize: 36, marginTop: 8 })}>{subtitle}</div>}
        </div>
        <svg width={110} height={110} viewBox="-60 -60 120 120" style={{ position: "absolute", top: -44, right: -64, transform: `rotate(${30 - (1 - l) * 40}deg) scale(${l})` }}>
          <path d={LEAF} fill="#3FA34D" stroke="#256B30" strokeWidth={5} />
        </svg>
      </div>
    </AbsoluteFill>
  );
};

/* Tension: stakes. A torn paper banner across the frame, a red marker line under it. */
export type PaperBannerProps = Base & { text: string };
export const PaperBanner = ({ text, paper, font }: PaperBannerProps) => {
  const frame = useCurrentFrame();
  const pop = usePop();
  const face = useFace(font);
  const b = pop(0, 14);
  const line = interpolate(frame, [8, 18], [0, 1], clamp);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ filter: DROP, opacity: Math.min(1, b * 1.5), transform: `rotate(-4deg) translateX(${(1 - b) * -300}px)` }}>
        <div style={kh(text, face, { width: 1180, padding: "34px 0", ...paperFace(paper), color: INK, textAlign: "center", fontFamily: IMPACT,
          fontSize: sizeFor(text, 1700, 130), lineHeight: 1, textTransform: "uppercase", clipPath: torn(2, 7) })}>{text}</div>
      </div>
      <div style={{ position: "absolute", top: 1060, left: 260, width: 560 * line, height: 14, background: "#E5484D", borderRadius: 7, transform: "rotate(-4deg)", transformOrigin: "left" }} />
    </AbsoluteFill>
  );
};

/* Tension: evidence. The number the voice says on a torn sticker (Fact's props). */
export type PaperFactProps = Base & { shown: string; unit: string; label?: string; note?: string };
export const PaperFact = ({ shown, unit, label = "", note = "", accent, paper, font }: PaperFactProps) => {
  const pop = usePop();
  const face = useFace(font);
  const s = pop(0);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ filter: DROP, ...popStyle(s, 3) }}>
        <div style={{ ...paperFace(paper), color: INK, padding: "34px 64px 30px", textAlign: "center", clipPath: TORN,
          display: "flex", flexDirection: "column", alignItems: "center" }}>
          {label && <div style={kh(label, face, { fontFamily: face, fontWeight: 800, fontSize: 34, letterSpacing: 4, color: "#9A3B2A", textTransform: "uppercase", marginBottom: 6 })}>{label}</div>}
          <div style={kh(shown, face, { fontFamily: IMPACT, fontSize: sizeFor(shown, 1500, 230), lineHeight: 1 })}>{shown}</div>
          {/* a unit symbol keeps its case: "nm" is nanometres, "NM" nautical miles */}
          {unit && <div style={kh(unit, face, { fontFamily: IMPACT, fontSize: 44, letterSpacing: 5, textTransform: unit.length <= 3 ? "none" : "uppercase", marginTop: 6 })}>{unit}</div>}
          {note && <div style={kh(note, face, { fontFamily: face, fontWeight: 800, fontSize: 34, letterSpacing: 2, background: accent, padding: "4px 22px",
            borderRadius: 6, textTransform: "uppercase", marginTop: 14 })}>{note}</div>}
        </div>
      </div>
    </AbsoluteFill>
  );
};

/* Tension: escalation. A marker circle drawn round the detail, a handwritten pointer beside it. */
export type PaperMarkerProps = Base & { label: string; spot_x: number; spot_y: number; size: number };
export const PaperMarker = ({ label, spot_x, spot_y, size, accent, font }: PaperMarkerProps) => {
  const frame = useCurrentFrame();
  const face = useFace(font);
  const draw = interpolate(frame, [0, 14], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  const [cx, cy, r] = [spot_x * 1080, spot_y * 1920, size];
  const len = 2 * Math.PI * r * 1.1;
  const left = cx > 540;
  return (
    <AbsoluteFill>
      <svg width={1080} height={1920} style={{ position: "absolute", inset: 0, filter: "drop-shadow(0 3px 5px rgba(0,0,0,0.6))" }}>
        <ellipse cx={cx} cy={cy} rx={r * 1.2} ry={r} fill="none" stroke={accent} strokeWidth={14} strokeLinecap="round"
          strokeDasharray={len} strokeDashoffset={len * (1 - draw)} transform={`rotate(-8 ${cx} ${cy})`} />
      </svg>
      <div style={kh(label, face, { position: "absolute", top: Math.max(80, cy - r - 150), [left ? "right" : "left"]: 60, maxWidth: 640,
        fontFamily: MARKER, fontWeight: 700, fontSize: 64, color: accent, transform: "rotate(-6deg)", textShadow: "0 3px 8px #000",
        opacity: interpolate(frame, [10, 16], [0, 1], clamp) })}>{label}</div>
    </AbsoluteFill>
  );
};

/* Tension: contrast. Two paper cards side by side (SplitCompare's props). */
export type PaperCompareProps = Base & { title: string; left_label: string; left_value: string; right_label: string; right_value: string };
export const PaperCompare = ({ title, left_label, left_value, right_label, right_value, accent, paper, font }: PaperCompareProps) => {
  const pop = usePop();
  const face = useFace(font);
  const card = (label: string, value: string, bg: string, deg: number, s: number) => (
    <div style={{ width: 400, padding: "30px 20px", ...paperFace(bg), color: INK, textAlign: "center", boxShadow: SHADOW, ...popStyle(s, deg) }}>
      <div style={kh(label, face, { fontFamily: IMPACT, fontSize: 40, letterSpacing: 3, textTransform: "uppercase" })}>{label}</div>
      <div style={kh(value, face, { fontFamily: IMPACT, fontSize: sizeFor(value, 700, 170), lineHeight: 1.05 })}>{value}</div>
    </div>
  );
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", gap: 30 }}>
      {title && <div style={kh(title, face, { fontFamily: IMPACT, fontSize: 64, color: "#fff", textTransform: "uppercase", textShadow: "0 4px 14px #000" })}>{title}</div>}
      <div style={{ display: "flex", gap: 36 }}>{card(left_label, left_value, paper, -2, pop(0))}{card(right_label, right_value, accent, 2, pop(6))}</div>
    </AbsoluteFill>
  );
};

/* Payoff: a mini payoff. A small clue tag in the top corner, so the final answer still lands. */
export type PaperClueProps = Base & { label: string; text: string };
export const PaperClue = ({ label, text, paper, font }: PaperClueProps) => {
  const pop = usePop();
  const face = useFace(font);
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", top: 260, right: 60, maxWidth: 560, ...paperFace(paper), color: INK, padding: "20px 28px",
        boxShadow: SHADOW, ...popStyle(pop(0, 14), 3) }}>
        <div style={kh(label, face, { fontFamily: IMPACT, fontSize: 44, letterSpacing: 4, color: "#15803D", textTransform: "uppercase" })}>✓ {label}</div>
        <div style={kh(text, face, { fontFamily: "Arial, sans-serif", fontWeight: 700, fontSize: 44, lineHeight: 1.2, marginTop: 6 })}>{text}</div>
      </div>
    </AbsoluteFill>
  );
};

/* Payoff: the final answer. A green stamp slams down over the answer line. */
export type PaperAnswerProps = Base & { stamp: string; answer: string };
export const PaperAnswer = ({ stamp, answer, paper, font }: PaperAnswerProps) => {
  const frame = useCurrentFrame();
  const pop = usePop();
  const face = useFace(font);
  const slam = interpolate(frame, [4, 9], [2.2, 1], { ...clamp, easing: Easing.in(Easing.quad) });
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", gap: 40 }}>
      <div style={kh(stamp, face, { border: "12px solid #4ADE80", color: "#4ADE80", fontFamily: IMPACT, fontSize: 110, padding: "0 40px", borderRadius: 18, textTransform: "uppercase",
        background: "rgba(11,26,16,0.8)", opacity: interpolate(frame, [4, 6], [0, 1], clamp), transform: `rotate(-8deg) scale(${slam})` })}>{stamp}</div>
      {answer && <div style={kh(answer, face, { ...paperFace(paper), color: INK, fontFamily: "Arial, sans-serif", fontWeight: 800, fontSize: 52, lineHeight: 1.2,
        padding: "20px 36px", maxWidth: 860, textAlign: "center", boxShadow: SHADOW, ...popStyle(pop(12, 14), 1) })}>{answer}</div>}
    </AbsoluteFill>
  );
};

/* High tension: a thick torn band sweeps across the cut into the next scene. No words. */
export type PaperRipProps = Base;
export const PaperRip = ({ paper }: PaperRipProps) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const x = interpolate(frame, [0, durationInFrames], [-1500, 1500], { ...clamp, easing: Easing.inOut(Easing.cubic) });
  return (
    <AbsoluteFill>
      <svg width={1080} height={1920} style={{ position: "absolute", inset: 0, filter: "drop-shadow(0 8px 12px rgba(0,0,0,0.6))" }}>
        <PaperDefs />
        <g transform={`translate(${x} 0) rotate(-62 540 960)`}>
          <g transform="translate(540 960) scale(2.2 1) translate(-540 -960)">
            <polygon points={ripPath(5, 960, 300)} fill={RIM} stroke={RIM} strokeWidth={14} filter="url(#paper-rim)" />
            <polygon points={ripPath(5, 960, 300)} fill={paper} filter="url(#paper-grain)" />
          </g>
        </g>
      </svg>
    </AbsoluteFill>
  );
};

/* Tension: explanation. Up to five steps on a paper card, one after another (Process's props). title "4 retina
   layers | Humans: 1": a leading number drawn big, the part after | small on the right. The last step is
   the accent one. */
export type PaperStepsProps = Base & { title: string; steps: string };
export const PaperSteps = ({ title, steps, accent, paper, font }: PaperStepsProps) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const pop = usePop();
  const face = useFace(font);
  const items = steps.split(/[;\n]/).map((x) => x.trim()).filter(Boolean).slice(0, 5);
  const every = Math.max(6, Math.floor((durationInFrames * 0.6) / Math.max(items.length, 1)));
  const [head, side] = title.split("|").map((x) => x.trim());
  const m = (head || "").match(/^(.*?)(\d[\d,.]*)(.*)$/);  // "រីទីន 4 ស្រទាប់" / "4 retina layers": the number apart
  const [num, rest] = m ? [m[2], `${m[1]} ${m[3]}`.trim()] : ["", head || ""];
  const card = pop(0, 14);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ width: 900, boxSizing: "border-box", ...paperFace(paper), color: INK, borderRadius: 12, padding: "38px 44px 44px",
        boxShadow: SHADOW, display: "flex", flexDirection: "column", gap: 24, ...popStyle(card, -1) }}>
        {(num || rest || side) && <>
          <div style={{ display: "flex", alignItems: "baseline", gap: 20 }}>
            {num && <span style={{ fontFamily: IMPACT, fontSize: 100, lineHeight: 1 }}>{num}</span>}
            {rest && <span style={kh(rest, face, { fontFamily: face, fontWeight: 800, fontSize: 42, letterSpacing: 1, textTransform: "uppercase" })}>{rest}</span>}
            {side && <span style={kh(side, face, { fontFamily: face, fontWeight: 600, fontSize: 32, color: "#4B5A4D", marginLeft: "auto" })}>{side}</span>}
          </div>
          <div style={{ height: 3, background: "#C9C1AC" }} />
        </>}
        {items.map((step, k) => {
          const s = interpolate(frame, [k * every, k * every + 8], [0, 1], clamp);
          const last = k === items.length - 1 && items.length > 1;
          return (
            <div key={k} style={{ display: "flex", alignItems: "center", gap: 26, opacity: s, transform: `translateX(${(1 - s) * -40}px)` }}>
              <span style={{ width: 64, height: 64, flexShrink: 0, borderRadius: "50%", display: "grid", placeItems: "center", fontFamily: IMPACT,
                fontSize: 40, background: last ? accent : "#14301B", color: last ? "#14301B" : paper }}>{k + 1}</span>
              <span style={kh(step, face, { fontFamily: face, fontWeight: 700, fontSize: 44, lineHeight: 1.25 })}>{step}</span>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

export const PAPER = { PaperHook, PaperSteps, PaperQuestion, PaperTag, PaperBanner, PaperFact, PaperMarker, PaperCompare, PaperClue, PaperAnswer, PaperRip };
// the ones Placed scales to a wide frame's height: they draw where they belong on the 9:16 frame
export const PAPER_FIT = new Set(["PaperHook", "PaperMarker", "PaperClue", "PaperRip"]);
