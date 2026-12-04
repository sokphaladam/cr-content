import type { CSSProperties } from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame } from "remotion";
import { useFont } from "./font";
import { clamp, MARKER, popStyle, sizeFor, usePop } from "./Paper";

// The History Paper style pack (crcontent/style_packs.py), after the Canva history pages in Hidden History Files'
// palette: crumpled coloured paper, a serif title (the channel's headline face, title_font), a typed case-file
// header, a handwritten tagline, a line drawing (crcontent/drawings.py) and red/gold stamps. The marker circle and
// the rip are the wildlife pack's (PaperMarker, PaperRip) in gold and parchment.

const SERIF = "Georgia, 'Times New Roman', serif";
const TYPE = "'Courier New', Courier, monospace";
const INK = "#1E1A14";
const RED = "#B45D52";
const TEAL = "#315C60";
// crumpled paper: light and dark folds over the paper colour
const CRUMPLE = "linear-gradient(115deg, rgba(255,255,255,.10) 0 12%, transparent 12% 30%, rgba(0,0,0,.10) 30% 38%, transparent 38% 60%, " +
  "rgba(255,255,255,.08) 60% 66%, transparent 66%), linear-gradient(35deg, transparent 0 40%, rgba(0,0,0,.12) 40% 44%, transparent 44% 75%, " +
  "rgba(255,255,255,.07) 75% 80%, transparent 80%)";

type Base = { accent: string; paper: string; font?: string; title_font?: string; seconds?: number };
const useTitle = (title_font?: string) => useFont(title_font, "HouseTitle", SERIF);

/** The case-file header, typed: the channel on the left, date and place on the right. */
const Header = ({ left, right, color }: { left: string; right: string; color: string }) => (
  <div style={{ position: "absolute", top: 110, left: 80, right: 80, display: "flex", justifyContent: "space-between", fontFamily: TYPE,
    fontSize: 30, lineHeight: 1.4, letterSpacing: 2, color, textTransform: "uppercase", whiteSpace: "pre-line" }}>
    <span>{left}</span><span style={{ textAlign: "right" }}>{right}</span>
  </div>
);

/** A round stamp, slammed down. */
const Stamp = ({ text, color, size, at, style }: { text: string; color: string; size: number; at: number; style: CSSProperties }) => {
  const frame = useCurrentFrame();
  const slam = interpolate(frame, [at, at + 5], [2, 1], { ...clamp, easing: Easing.in(Easing.quad) });
  return (
    <div style={{ position: "absolute", width: size, height: size, borderRadius: "50%", border: `${Math.round(size / 22)}px solid ${color}`,
      color, fontFamily: SERIF, fontWeight: 800, fontSize: size / 6.5, lineHeight: 1.15, letterSpacing: 2, textAlign: "center",
      display: "flex", alignItems: "center", justifyContent: "center", textTransform: "uppercase", whiteSpace: "pre-line",
      opacity: interpolate(frame, [at, at + 2], [0, 1], clamp), transform: `rotate(-12deg) scale(${slam})`, ...style }}>{text}</div>
  );
};

/** The topic's line drawing (a white-on-clear PNG), inked in `color` through a mask. */
const Drawing = ({ url, color, style }: { url: string; color: string; style: CSSProperties }) =>
  url ? <div style={{ position: "absolute", background: color, WebkitMaskImage: `url(${url})`, maskImage: `url(${url})`,
    WebkitMaskSize: "contain", maskSize: "contain", WebkitMaskRepeat: "no-repeat", maskRepeat: "no-repeat",
    WebkitMaskPosition: "center", maskPosition: "center", ...style }} /> : null;

/** The page: header, title, gold underline, tagline, drawing, stamp (the hook's and the end card's). */
const Page = ({ bg, ink, line, header, headline, tagline, drawing_url, stamp, family }: {
  bg: string; ink: string; line: string; header: [string, string]; headline: string; tagline: string; drawing_url: string; stamp: string;
  family: string }) => {
  const frame = useCurrentFrame();
  const pop = usePop();
  const under = interpolate(frame, [8, 18], [0, 1], clamp);
  return (
    <AbsoluteFill style={{ backgroundColor: bg, backgroundImage: CRUMPLE }}>
      <Header left={header[0]} right={header[1]} color={ink} />
      {/* title, underline and tagline stack, so a long title pushes them down instead of running through them */}
      <div style={{ position: "absolute", top: 250, left: 80, right: 80, display: "flex", flexDirection: "column", gap: 18 }}>
        <div style={{ fontFamily: family, fontWeight: 800, color: ink, fontSize: sizeFor(headline, 2600, 132), lineHeight: 1.06,
          opacity: Math.min(1, pop(2, 14) * 1.5) }}>{headline}</div>
        <svg width={760} height={30} viewBox="0 0 760 30">
          <path d="M4 20 C220 -10 480 45 724 6" stroke={line} strokeWidth={9} fill="none" strokeLinecap="round"
            strokeDasharray={760} strokeDashoffset={760 * (1 - under)} />
        </svg>
        {tagline && <div style={{ alignSelf: "flex-end", marginRight: 10, fontFamily: MARKER, fontWeight: 700, fontSize: 70, color: line,
          transform: "rotate(-4deg)", opacity: interpolate(frame, [14, 22], [0, 1], clamp) }}>{tagline}</div>}
      </div>
      <Drawing url={drawing_url} color={ink} style={{ left: 200, right: 200, top: 1000, height: 760, opacity: interpolate(frame, [6, 20], [0, 0.95], clamp) }} />
      {stamp && <Stamp text={stamp} color={line} size={250} at={20} style={{ right: 70, top: 1080 }} />}
    </AbsoluteFill>
  );
};

/* Setup: the hook. The Canva page for the first ~1.8 s, then it tears open onto the footage; the title stays small. */
export type HistHookProps = Base & { header: string; headline: string; tagline: string; stamp: string; drawing_url?: string };
export const HistHook = ({ header, headline, tagline, stamp, drawing_url = "", accent, title_font }: HistHookProps) => {
  const frame = useCurrentFrame();
  const family = useTitle(title_font);
  const open = interpolate(frame, [54, 68], [0, 1], { ...clamp, easing: Easing.in(Easing.cubic) }); // 1.8 s -> 2.27 s
  const small = interpolate(frame, [62, 72], [0, 1], clamp);
  const page = <Page bg={TEAL} ink="#F0E8D8" line={accent} header={["Hidden History\nFiles", header]} headline={headline}
    tagline={tagline} drawing_url={drawing_url} stamp={stamp} family={family} />;
  const tear = (side: "l" | "r") => side === "l"
    ? "polygon(0 0, 54% 0, 47% 9%, 55% 21%, 46% 34%, 54% 48%, 45% 61%, 53% 74%, 46% 87%, 52% 100%, 0 100%)"
    : "polygon(54% 0, 100% 0, 100% 100%, 52% 100%, 46% 87%, 53% 74%, 45% 61%, 54% 48%, 46% 34%, 55% 21%, 47% 9%)";
  return (
    <AbsoluteFill>
      {open < 1 && (["l", "r"] as const).map((s) => (
        <AbsoluteFill key={s} style={{ clipPath: tear(s), transform: `translateX(${(s === "l" ? -1 : 1) * open * 640}px) rotate(${(s === "l" ? -1 : 1) * open * 4}deg)` }}>
          {page}
        </AbsoluteFill>
      ))}
      {small > 0 && <>
        <AbsoluteFill style={{ background: "linear-gradient(180deg, rgba(16,20,25,.85), transparent 22%)", opacity: small }} />
        <div style={{ position: "absolute", top: 120, left: 70, right: 70, fontFamily: family, fontWeight: 800, color: "#F0E8D8", fontSize: 64,
          lineHeight: 1.08, textShadow: "0 4px 16px rgba(0,0,0,.7)", opacity: small }}>{headline}</div>
      </>}
    </AbsoluteFill>
  );
};

/* Setup: the curiosity gap. The question on a taped parchment note, a gold "?" seal. */
export type HistQuestionProps = Base & { question: string };
export const HistQuestion = ({ question, accent, paper }: HistQuestionProps) => {
  const pop = usePop();
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ position: "relative", ...popStyle(pop(0, 14), -2) }}>
        <div style={{ width: 840, boxSizing: "border-box", padding: "44px 50px", backgroundColor: paper, backgroundImage: CRUMPLE, color: INK,
          boxShadow: "0 20px 60px rgba(0,0,0,0.6)" }}>
          <div style={{ fontFamily: TYPE, fontSize: 30, letterSpacing: 4, color: "#7A6A4F" }}>OPEN QUESTION</div>
          <div style={{ fontFamily: SERIF, fontWeight: 700, fontSize: sizeFor(question, 3600, 78), lineHeight: 1.12, marginTop: 12 }}>{question}</div>
        </div>
        <div style={{ position: "absolute", top: -26, left: 330, width: 180, height: 50, background: "rgba(237,227,204,.7)", transform: "rotate(-4deg)",
          boxShadow: "0 2px 4px rgba(0,0,0,.35)" }} />
        <div style={{ position: "absolute", top: -60, right: -34, width: 120, height: 120, borderRadius: "50%", background: accent, color: "#101419",
          fontFamily: SERIF, fontWeight: 800, fontSize: 80, display: "flex", alignItems: "center", justifyContent: "center", ...popStyle(pop(7), 10) }}>?</div>
      </div>
    </AbsoluteFill>
  );
};

/* Setup: context. The place and the date on a parchment tag with a gold edge (LowerThird's props). */
export type HistTagProps = Base & { title: string; subtitle: string };
export const HistTag = ({ title, subtitle, accent, paper, title_font }: HistTagProps) => {
  const family = useTitle(title_font);
  const pop = usePop();
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ background: paper, color: INK, padding: "24px 36px", borderLeft: `14px solid ${accent}`, boxShadow: "0 14px 40px rgba(0,0,0,0.55)",
        ...popStyle(pop(0, 14), -1.5) }}>
        <div style={{ fontFamily: family, fontWeight: 800, fontSize: 66, lineHeight: 1, textTransform: "uppercase" }}>{title}</div>
        {subtitle && <div style={{ fontFamily: TYPE, fontSize: 30, letterSpacing: 3, marginTop: 10, textTransform: "uppercase" }}>{subtitle}</div>}
      </div>
    </AbsoluteFill>
  );
};

/* Tension: stakes. A red band across the frame. */
export type HistBannerProps = Base & { text: string };
export const HistBanner = ({ text, title_font }: HistBannerProps) => {
  const family = useTitle(title_font);
  const s = usePop()(0, 14);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ width: 1200, padding: "34px 0", background: RED, color: "#F0E8D8", textAlign: "center", fontFamily: family, fontWeight: 800,
        fontSize: sizeFor(text, 1900, 100), lineHeight: 1.05, textTransform: "uppercase", boxShadow: "0 20px 50px rgba(0,0,0,0.55)",
        opacity: Math.min(1, s * 1.5), transform: `rotate(-3deg) translateX(${(1 - s) * -300}px)` }}>{text}</div>
    </AbsoluteFill>
  );
};

/* Tension: evidence. The figure the voice says, typed on a taped file card, with its source (never without one). */
export type HistEvidenceProps = Base & { shown: string; unit: string; source: string };
export const HistEvidence = ({ shown, unit, source, accent, paper, title_font }: HistEvidenceProps) => {
  const family = useTitle(title_font);
  const pop = usePop();
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ position: "relative", width: 760, boxSizing: "border-box", padding: "40px 44px 30px", backgroundColor: paper, backgroundImage: CRUMPLE,
        color: INK, textAlign: "center", boxShadow: "0 20px 60px rgba(0,0,0,0.6)", ...popStyle(pop(0), 1.5) }}>
        <div style={{ fontFamily: family, fontWeight: 800, fontSize: sizeFor(shown, 1400, 190), lineHeight: 1 }}>{shown}</div>
        {unit && <div style={{ fontFamily: TYPE, fontSize: 38, letterSpacing: 4, textTransform: "uppercase", marginTop: 8 }}>{unit}</div>}
        <div style={{ fontFamily: "Arial, sans-serif", fontWeight: 700, fontSize: 24, color: "#5B4C36", marginTop: 22, paddingTop: 10,
          borderTop: `3px solid ${accent}`, textAlign: "left" }}>SOURCE · {source}</div>
        <div style={{ position: "absolute", top: -24, right: 90, width: 170, height: 46, background: "rgba(237,227,204,.7)", transform: "rotate(6deg)" }} />
      </div>
    </AbsoluteFill>
  );
};

/* Tension: contrast. Legend vs. record (or any two things) on two paper cards (SplitCompare's props). */
export type HistCompareProps = Base & { title: string; left_label: string; left_value: string; right_label: string; right_value: string };
export const HistCompare = ({ title, left_label, left_value, right_label, right_value, paper, title_font }: HistCompareProps) => {
  const family = useTitle(title_font);
  const pop = usePop();
  const card = (label: string, value: string, bg: string, deg: number, s: number) => (
    <div style={{ width: 410, padding: "30px 22px", background: bg, color: INK, textAlign: "center", boxShadow: "0 18px 50px rgba(0,0,0,0.55)", ...popStyle(s, deg) }}>
      <div style={{ fontFamily: family, fontWeight: 800, fontSize: 38, letterSpacing: 2, textTransform: "uppercase" }}>{label}</div>
      <div style={{ fontFamily: SERIF, fontWeight: 700, fontSize: sizeFor(value, 900, 120), lineHeight: 1.1, marginTop: 10 }}>{value}</div>
    </div>
  );
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", gap: 30 }}>
      {title && <div style={{ fontFamily: family, fontWeight: 800, fontSize: 60, color: "#F0E8D8", textTransform: "uppercase", textShadow: "0 4px 14px #000" }}>{title}</div>}
      <div style={{ display: "flex", gap: 36 }}>{card(left_label, left_value, paper, -2, pop(0))}{card(right_label, right_value, "#76AFA7", 2, pop(6))}</div>
    </AbsoluteFill>
  );
};

/* Payoff: a mini payoff. A small evidence tag in the top corner. */
export type HistClueProps = Base & { label: string; text: string };
export const HistClue = ({ label, text, paper }: HistClueProps) => {
  const pop = usePop();
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", top: 260, right: 60, maxWidth: 560, background: paper, color: INK, padding: "20px 28px",
        borderTop: "8px solid #76AFA7", boxShadow: "0 14px 40px rgba(0,0,0,0.55)", ...popStyle(pop(0, 14), 3) }}>
        <div style={{ fontFamily: TYPE, fontSize: 28, letterSpacing: 4, color: TEAL, textTransform: "uppercase" }}>{label}</div>
        <div style={{ fontFamily: "Arial, sans-serif", fontWeight: 700, fontSize: 44, lineHeight: 1.2, marginTop: 6 }}>{text}</div>
      </div>
    </AbsoluteFill>
  );
};

/* Payoff: the answer. A red seal says how sure it is (never SOLVED unless the research is), the answer under it. */
export type HistVerdictProps = Base & { verdict: string; answer: string };
export const HistVerdict = ({ verdict, answer, paper }: HistVerdictProps) => {
  const pop = usePop();
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ position: "relative", width: 900, height: 900 }}>
        <Stamp text={verdict.replace(" ", "\n")} color={RED} size={420} at={4}
          style={{ left: 240, top: 60, background: "rgba(16,20,25,0.6)", fontSize: 64 }} />
        {answer && <div style={{ position: "absolute", top: 540, left: 70, right: 70, background: paper, color: INK, fontFamily: SERIF, fontWeight: 700,
          fontSize: 54, lineHeight: 1.2, padding: "22px 36px", textAlign: "center", boxShadow: "0 14px 40px rgba(0,0,0,0.55)",
          ...popStyle(pop(14, 14), 1) }}>{answer}</div>}
      </div>
    </AbsoluteFill>
  );
};

/* The last scene: the Canva page again, on gold paper, as the closing card ("case file closed"). Captions step aside. */
export type HistEndCardProps = Base & { headline: string; tagline: string; handle: string; drawing_url?: string };
export const HistEndCard = ({ headline, tagline, handle, drawing_url = "", title_font }: HistEndCardProps) => {
  const family = useTitle(title_font);
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{ opacity: interpolate(frame, [0, 8], [0, 1], clamp) }}>
      <Page bg="#B99A60" ink="#101419" line={TEAL} header={["Hidden History\nFiles", "New file\nevery week"]} headline={headline} tagline={tagline}
        drawing_url={drawing_url} stamp={"Case\nfile\nclosed"} family={family} />
      {handle && <div style={{ position: "absolute", bottom: 90, left: 0, right: 0, textAlign: "center", fontFamily: TYPE, fontSize: 34, letterSpacing: 4,
        color: "#101419", textTransform: "uppercase" }}>{handle}</div>}
    </AbsoluteFill>
  );
};

export const HISTORY = { HistHook, HistQuestion, HistTag, HistBanner, HistEvidence, HistCompare, HistClue, HistVerdict, HistEndCard };
// drawn where they belong on the 9:16 frame: Placed scales them to a wide frame's height
export const HISTORY_FIT = new Set(["HistHook", "HistClue", "HistEndCard"]);
