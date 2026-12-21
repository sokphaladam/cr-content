import { AbsoluteFill, Easing, Img, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { useFont } from "./font";

// The editor's graphics templates (attention roadmap M5). Each draws around the frame's centre (540, 960) on a
// transparent 1080 x 1920 frame; Placed moves, scales and animates it in and out. Their props are checked against
// crcontent/graphic_templates.py before they get here.

const C = { x: 540, y: 960 };
const SIDE = 66; // px from the frame edge to left-aligned text: the clean headline's (captions.CLEAN_SIDE), so they line up
const WIDE_SIDE = 112; // a long (16:9) video's: its package text's margin (crcontent/longform/package.py)
/** The left margin from the frame's own left edge: a wide frame holds this 1080-wide design centred (Placed). */
const useSide = () => {
  const { width, height } = useVideoConfig();
  return width > height ? WIDE_SIDE - (width - 1080) / 2 : SIDE;
};
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const stroke = (px: number) => ({ WebkitTextStroke: `${px}px #111`, paintOrder: "stroke fill" as const });

/** What every template gets besides its own props (graphic_templates.house): a channel's clean look, "round" (Wildlife
 *  Facts) or "square" (Hidden History Files), its headline font and caption colours. No look = the general Shorts
 *  look these templates always had (thick outlines, accent-filled tags). */
export type House = { look?: string; title_font?: string; tag_font?: string; ink?: string; tag_color?: string; lang?: string };

/** A clean look's tokens, after the approved mockups: see-through near-black panels, no outlines, the headline font
 *  for titles and numbers, small letter-spaced labels; round corners and pills, or near-square ones. */
export type Clean = { title: string; body: string; tagFace: string; ink: string; tag: string; panel: string; radius: number; pill: number; shadow: string; square: boolean; km: boolean };

export function useHouse(font: string, h: House): { family: string; clean: Clean | null } {
  const body = useFont(font);
  const title = useFont(h.title_font, "HouseTitle", body);
  const tagFace = useFont(h.tag_font, "HouseTag", body);
  if (!h.look) return { family: body, clean: null };
  const round = h.look === "round";
  return { family: body, clean: { title, body, tagFace, square: !round, ink: h.ink || "#F8FAFC", tag: h.tag_color || "#42C7D9",
    panel: round ? "rgba(8,11,16,0.66)" : "rgba(10,12,16,0.68)", radius: round ? 28 : 6, pill: round ? 999 : 4,
    shadow: "0 4px 18px rgba(0,0,0,0.6)", km: h.lang === "km" } };
}

/** A clean look's small label: letter-spaced caps on a see-through pill (round) or tag (square). */
export const cleanTag = (c: Clean, size = 42) => ({ fontFamily: c.body, fontWeight: 700, fontSize: size, letterSpacing: c.km ? 0 : size * 0.12,
  color: c.ink, background: c.panel, padding: `${size * 0.35}px ${size * 0.8}px`, borderRadius: c.pill, textTransform: "uppercase" as const });
/** A clean look's title: the headline font as drawn (no fake bold), a soft shadow instead of an outline. */
export const cleanTitle = (c: Clean, size: number) => ({ fontFamily: c.title, fontWeight: 400, fontSize: size, color: c.ink,
  textShadow: c.shadow, textTransform: "uppercase" as const, lineHeight: c.km ? 1.5 : 1.05 });

/* ---------- Kinetic title: a hook or section headline, word by word ---------- */

export type KineticTitleProps = { text: string; style: "bold" | "box" | "outline"; accent: string; font: string; seconds?: number } & House;

export const KineticTitle = ({ text, style, accent, font, ...house }: KineticTitleProps) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { family, clean } = useHouse(font, house);
  const words = text.trim().split(/\s+/).filter(Boolean);
  const size = text.length <= 12 ? 140 : text.length <= 26 ? 104 : 78;
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "center", gap: "0 24px", maxWidth: 960, textAlign: "center" }}>
        {words.map((w, k) => {
          const s = spring({ frame: frame - k * 3, fps, config: { damping: 11, stiffness: 190 } });
          return (
            <span
              key={k}
              style={{
                fontFamily: family, fontWeight: 900, fontSize: size, lineHeight: 1.1, textTransform: "uppercase",
                display: "inline-block", opacity: Math.min(1, s * 1.5), transform: `translateY(${(1 - s) * 60}px) scale(${0.7 + 0.3 * s})`,
                ...(clean
                  ? {
                      ...cleanTitle(clean, size), lineHeight: 1.1,
                      ...(style === "box"
                        ? { background: clean.panel, padding: "6px 22px", borderRadius: clean.radius / 2, margin: "6px 0", textShadow: "none",
                            color: k === words.length - 1 ? accent : clean.ink }
                        : style === "outline"
                          ? { color: "transparent", WebkitTextStroke: `4px ${accent}`, textShadow: "none" }
                          : { color: k === words.length - 1 ? accent : clean.ink }),
                    }
                  : style === "box"
                    ? { background: accent, color: "#111", padding: "4px 18px", borderRadius: 10, margin: "6px 0" }
                    : style === "outline"
                      ? { color: "transparent", WebkitTextStroke: `5px ${accent}` }
                      : { color: k === words.length - 1 ? accent : "#fff", ...stroke(12) }),
              }}
            >
              {w}
            </span>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

/* ---------- Callout: a circle, arrow or box drawing attention to something, with a label ---------- */

export type CalloutProps = { shape: "circle" | "arrow" | "box"; label: string; size: number; accent: string; font: string; seconds?: number } & House;

export const Callout = ({ shape, label, size, accent, font, ...house }: CalloutProps) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { family, clean } = useHouse(font, house);
  const draw = interpolate(frame, [0, 14], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  const tag = spring({ frame: frame - 10, fps, config: { damping: 13, stiffness: 180 } });
  const r = size;
  const w = shape === "box" ? r * 2.2 : r * 2;
  const h = shape === "box" ? r * 1.5 : r * 2;
  const perimeter = shape === "circle" ? 2 * Math.PI * r : 2 * (w + h);
  return (
    <AbsoluteFill>
      <svg width={1080} height={1920} style={{ position: "absolute", inset: 0, overflow: "visible" }}>
        {shape === "arrow" ? (
          <g stroke={accent} strokeWidth={16} strokeLinecap="round" fill="none" style={{ filter: "drop-shadow(0 4px 6px #0009)" }}>
            <line x1={C.x} y1={C.y - r * 2.4} x2={C.x} y2={C.y - r * 2.4 + (r * 2.4 - 20) * draw} />
            {draw > 0.85 && <polyline points={`${C.x - 46},${C.y - 66} ${C.x},${C.y - 18} ${C.x + 46},${C.y - 66}`} />}
          </g>
        ) : shape === "circle" ? (
          <circle cx={C.x} cy={C.y} r={r} stroke={accent} strokeWidth={14} fill="none" strokeDasharray={perimeter}
            strokeDashoffset={perimeter * (1 - draw)} transform={`rotate(-90 ${C.x} ${C.y})`} style={{ filter: "drop-shadow(0 4px 6px #0009)" }} />
        ) : (
          <rect x={C.x - w / 2} y={C.y - h / 2} width={w} height={h} rx={24} stroke={accent} strokeWidth={14} fill="none"
            strokeDasharray={perimeter} strokeDashoffset={perimeter * (1 - draw)} style={{ filter: "drop-shadow(0 4px 6px #0009)" }} />
        )}
      </svg>
      {label && (
        <div style={{
          position: "absolute", left: 0, right: 0, top: shape === "arrow" ? C.y - r * 2.4 - 110 : C.y + h / 2 + 28,
          display: "flex", justifyContent: "center", opacity: tag, transform: `translateY(${(1 - tag) * 24}px)`,
        }}>
          <span style={clean ? { ...cleanTag(clean, 44), maxWidth: 900, textAlign: "center" }
            : { fontFamily: family, fontWeight: 900, fontSize: 58, color: "#111", background: accent, padding: "8px 24px", borderRadius: 14, textTransform: "uppercase", maxWidth: 900, textAlign: "center" }}>
            {label}
          </span>
        </div>
      )}
    </AbsoluteFill>
  );
};

/* ---------- Lower third: a subject, species or place, with a short line under it ---------- */

export type LowerThirdProps = { title: string; subtitle: string; accent: string; font: string; seconds?: number } & House;

export const LowerThird = ({ title, subtitle, accent, font, ...house }: LowerThirdProps) => {
  const frame = useCurrentFrame();
  const { family, clean } = useHouse(font, house);
  const side = useSide();
  const text = interpolate(frame, [4, 14], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  // History's look (its evidence-beat mockup): the name on a solid accent tag in its condensed face, the line under
  // it on a dark tag beside it, square, like its source tags; never Wildlife's pill
  if (clean?.square) return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: side, top: C.y, transform: "translateY(-50%)", maxWidth: 900, display: "flex",
        alignItems: "center", gap: 21, opacity: text }}>
        <span style={{ fontFamily: clean.tagFace, fontSize: 42, letterSpacing: 6, color: "#101419", background: accent,
          padding: "6px 18px", textTransform: "uppercase", whiteSpace: "nowrap" }}>{title}</span>
        {subtitle && <span style={{ fontFamily: clean.body, fontWeight: 500, fontSize: 39, color: clean.ink, background: clean.panel,
          padding: "6px 18px", lineHeight: 1.2, minWidth: 0 }}>{subtitle}</span>}
      </div>
    </AbsoluteFill>
  );
  // Wildlife's (its mockup): the subject pill ("LEAFY SEADRAGON  Phycodurus eques"), its centre on the frame's centre
  // line so at_y places the pill itself (the accent prop stays in the template's fields; the pill doesn't use it)
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: side, top: C.y, transform: "translateY(-50%)", maxWidth: 840, display: "flex",
        alignItems: "baseline", gap: 21, background: clean?.panel ?? "rgba(8,11,16,0.62)", padding: "15px 30px",
        borderRadius: clean?.pill ?? 999, opacity: text }}>
        <span style={{ fontFamily: family, fontWeight: 800, fontSize: 43, letterSpacing: 4.5, color: clean?.ink ?? "#F8FAFC", textTransform: "uppercase", whiteSpace: "nowrap" }}>{title}</span>
        {subtitle && <span style={{ fontFamily: family, fontSize: 39, fontStyle: "italic", color: clean?.ink ?? "#D5DEE6", opacity: clean ? 0.85 : 1, lineHeight: 1.2, minWidth: 0 }}>{subtitle}</span>}
      </div>
    </AbsoluteFill>
  );
};

/* ---------- Freeze-frame spotlight: the picture holds still, everything but the subject dims ---------- */

export type SpotlightProps = { photo: string; spot_x: number; spot_y: number; radius: number; dim: number; label: string; accent: string; font: string; seconds?: number } & House;

export const Spotlight = ({ photo, spot_x, spot_y, radius, dim, label, accent, font, ...house }: SpotlightProps) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { family, clean } = useHouse(font, house);
  const open = spring({ frame, fps, config: { damping: 15, stiffness: 120 } });
  const cx = spot_x * 1080;
  const cy = spot_y * 1920;
  const r = radius * 1080 * (0.6 + 0.4 * open);
  return (
    <AbsoluteFill>
      {photo && <Img src={photo} style={{ position: "absolute", inset: 0, width: 1080, height: 1920, objectFit: "cover" }} />}
      <div style={{ position: "absolute", inset: 0, background: `radial-gradient(circle at ${cx}px ${cy}px, transparent ${r}px, rgba(0,0,0,${dim * open}) ${r + 24}px)` }} />
      <div style={{ position: "absolute", left: cx - r, top: cy - r, width: r * 2, height: r * 2, borderRadius: "50%", border: `${clean ? 5 : 8}px solid ${accent}`, opacity: open, boxShadow: clean ? clean.shadow : `0 0 30px ${accent}` }} />
      {label && (
        <div style={{ position: "absolute", left: 0, right: 0, top: Math.min(cy + r + 30, 1700), display: "flex", justifyContent: "center", opacity: open }}>
          <span style={clean ? cleanTag(clean, 44) : { fontFamily: family, fontWeight: 900, fontSize: 60, color: "#111", background: accent, padding: "8px 24px", borderRadius: 14, textTransform: "uppercase" }}>{label}</span>
        </div>
      )}
    </AbsoluteFill>
  );
};

/* ---------- Split comparison: two subjects, sizes or states side by side ---------- */

export type SplitCompareProps = { title: string; left_label: string; left_value: string; right_label: string; right_value: string; accent: string; font: string; seconds?: number } & House;

export const SplitCompare = ({ title, left_label, left_value, right_label, right_value, accent, font, ...house }: SplitCompareProps) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { family, clean } = useHouse(font, house);
  const l = spring({ frame, fps, config: { damping: 14, stiffness: 150 } });
  const r = spring({ frame: frame - 5, fps, config: { damping: 14, stiffness: 150 } });
  const vs = spring({ frame: frame - 12, fps, config: { damping: 8, stiffness: 220 } });
  const panel = (label: string, value: string, s: number, side: number, colour: string) => (
    <div style={{
      width: 430, minHeight: 360, borderRadius: clean?.radius ?? 28, background: clean?.panel ?? "rgba(10,12,18,0.85)",
      border: clean ? `2px solid ${colour}` : `6px solid ${colour}`,
      display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 14, padding: 24,
      opacity: s, transform: `translateX(${(1 - s) * 160 * side}px)`,
    }}>
      <div style={clean ? { ...cleanTitle(clean, value.length > 3 ? 72 : 110), color: colour, textAlign: "center", textShadow: "none" }
        : { fontFamily: family, fontWeight: 900, fontSize: 92, color: colour, textAlign: "center", lineHeight: 1 }}>{value}</div>
      <div style={clean ? { fontFamily: clean.body, fontWeight: 700, fontSize: 36, letterSpacing: 4, color: clean.ink, textAlign: "center", textTransform: "uppercase" }
        : { fontFamily: family, fontWeight: 800, fontSize: 46, color: "#fff", textAlign: "center", textTransform: "uppercase" }}>{label}</div>
    </div>
  );
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", gap: 30 }}>
      {title && <div style={{ ...(clean ? cleanTitle(clean, 72) : { fontFamily: family, fontWeight: 900, fontSize: 64, color: "#fff", textTransform: "uppercase", ...stroke(10) }), opacity: l }}>{title}</div>}
      <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
        {panel(left_label, left_value, l, -1, accent)}
        {panel(right_label, right_value, r, 1, clean?.ink ?? "#FFFFFF")}
      </div>
      <div style={{
        position: "absolute", left: C.x - (clean ? 44 : 60), top: C.y - (clean ? 44 : 60) + (title ? 47 : 0), width: clean ? 88 : 120, height: clean ? 88 : 120, borderRadius: clean?.pill ?? "50%",
        background: clean ? "#0B0F14" : accent, border: clean ? `2px solid ${accent}` : undefined, display: "grid", placeItems: "center", transform: `scale(${vs})`,
        fontFamily: clean?.title ?? family, fontWeight: clean ? 400 : 900, fontSize: clean ? 40 : 52, color: clean ? accent : "#111",
      }}>VS</div>
    </AbsoluteFill>
  );
};

/* ---------- Process: a few steps in order, one after another ---------- */

export type ProcessProps = { title: string; steps: string; accent: string; font: string; seconds?: number } & House;

export const Process = ({ title, steps, accent, font, ...house }: ProcessProps) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const { family, clean } = useHouse(font, house);
  const items = steps.split(/[;\n]/).map((s) => s.trim()).filter(Boolean).slice(0, 5);
  const every = Math.max(6, Math.floor((durationInFrames * 0.6) / Math.max(items.length, 1)));
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ width: 900, display: "flex", flexDirection: "column", gap: 26 }}>
        {title && <div style={clean ? cleanTitle(clean, 72) : { fontFamily: family, fontWeight: 900, fontSize: 66, color: "#fff", textTransform: "uppercase", ...stroke(10) }}>{title}</div>}
        {items.map((step, k) => {
          const s = spring({ frame: frame - k * every, fps, config: { damping: 14, stiffness: 170 } });
          return (
            <div key={k} style={{ display: "flex", alignItems: "center", gap: 24, opacity: s, transform: `translateX(${(1 - s) * -60}px)` }}>
              <div style={clean
                ? { width: 84, height: 84, flexShrink: 0, borderRadius: clean.pill, background: "#0B0F14", border: `2px solid ${accent}`, display: "grid", placeItems: "center", fontFamily: clean.title, fontSize: 48, color: accent }
                : { width: 92, height: 92, flexShrink: 0, borderRadius: "50%", background: accent, display: "grid", placeItems: "center", fontFamily: family, fontWeight: 900, fontSize: 52, color: "#111" }}>{k + 1}</div>
              <div style={clean
                ? { fontFamily: clean.body, fontWeight: 700, fontSize: 48, color: clean.ink, background: clean.panel, padding: "16px 30px", borderRadius: clean.radius / 1.5, lineHeight: clean.km ? 1.6 : 1.2 }
                : { fontFamily: family, fontWeight: 800, fontSize: 54, color: "#fff", background: "rgba(10,12,18,0.82)", padding: "14px 26px", borderRadius: 16, lineHeight: 1.1 }}>{step}</div>
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

/* ---------- Timeline (Hidden History H6): dated events along a line, one after another ---------- */

export type TimelineProps = { title: string; events: string; source: string; accent: string; font: string; seconds?: number } & House;

export const Timeline = ({ title, events, source, accent, font, ...house }: TimelineProps) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const { family, clean } = useHouse(font, house);
  // "802: Jayavarman II crowned; 1177: Cham raid" -> [date, what]
  const items = events.split(/[;\n]/).map((s) => s.trim()).filter(Boolean).slice(0, 5)
    .map((s) => { const k = s.indexOf(":"); return k > 0 ? [s.slice(0, k).trim(), s.slice(k + 1).trim()] : [s, ""]; });
  const every = Math.max(6, Math.floor((durationInFrames * 0.6) / Math.max(items.length, 1)));
  const line = interpolate(frame, [0, every * Math.max(items.length - 1, 1) + 10], [0, 1], clamp);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ width: 900, display: "flex", flexDirection: "column", gap: 22, position: "relative" }}>
        {title && <div style={clean ? cleanTitle(clean, 66) : { fontFamily: family, fontWeight: 900, fontSize: 60, color: "#fff", textTransform: "uppercase", ...stroke(10) }}>{title}</div>}
        <div style={{ position: "relative", display: "flex", flexDirection: "column", gap: 26 }}>
          <div style={{ position: "absolute", left: 22, top: 20, width: clean ? 3 : 6, height: `calc(${line * 100}% - 40px)`, background: accent, borderRadius: 3 }} />
          {items.map(([date, what], k) => {
            const s = spring({ frame: frame - k * every, fps, config: { damping: 14, stiffness: 170 } });
            return (
              <div key={k} style={{ display: "flex", alignItems: "center", gap: 26, opacity: s, transform: `translateX(${(1 - s) * -50}px)` }}>
                <div style={{ width: clean ? 30 : 50, height: clean ? 30 : 50, marginInline: clean ? 10 : 0, flexShrink: 0, borderRadius: "50%", background: accent, border: "6px solid #101419" }} />
                <div style={{ background: clean?.panel ?? "rgba(16,20,25,0.86)", padding: "12px 24px", borderRadius: clean ? clean.radius / 1.5 : 14, display: "flex", flexDirection: "column" }}>
                  <span style={clean ? { fontFamily: clean.title, fontSize: 50, color: accent, letterSpacing: 2 } : { fontFamily: family, fontWeight: 900, fontSize: 50, color: accent, letterSpacing: 2 }}>{date}</span>
                  {what && <span style={{ fontFamily: family, fontWeight: clean ? 600 : 700, fontSize: 40, color: clean?.ink ?? "#F3EBDD", lineHeight: 1.15 }}>{what}</span>}
                </div>
              </div>
            );
          })}
        </div>
        {source && <div style={clean ? { fontFamily: clean.body, fontSize: 36, letterSpacing: 2, color: clean.tag, textShadow: clean.shadow }
          : { fontFamily: family, fontSize: 34, color: "#F3EBDD", opacity: 0.85, ...stroke(4) }}>Source: {source}</div>}
      </div>
    </AbsoluteFill>
  );
};

/* ---------- Document excerpt (H6): a short quoted passage with where it comes from ---------- */

export type ExcerptProps = { quote: string; source: string; date: string; accent: string; font: string; seconds?: number };

export const DocumentExcerpt = ({ quote, source, date, accent, font }: ExcerptProps) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const family = useFont(font);
  const s = spring({ frame, fps, config: { damping: 16, stiffness: 140 } });
  const shown = Math.round(interpolate(frame, [6, 6 + quote.length * 0.6], [0, quote.length], clamp));
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ width: 880, padding: "44px 52px", background: "#E9DFC8", color: "#1E1A14", borderRadius: 6, opacity: s,
        transform: `translateY(${(1 - s) * 40}px) rotate(${(1 - s) * -2}deg)`, boxShadow: "0 18px 50px rgba(0,0,0,0.55)",
        borderLeft: `14px solid ${accent}` }}>
        <div style={{ fontFamily: "Georgia, 'Times New Roman', serif", fontSize: 50, lineHeight: 1.3, fontStyle: "italic" }}>
          “{quote.slice(0, shown)}<span style={{ opacity: 0 }}>{quote.slice(shown)}</span>”
        </div>
        <div style={{ marginTop: 26, fontFamily: family, fontWeight: 800, fontSize: 39, letterSpacing: 1, textTransform: "uppercase", color: "#4A3F2E" }}>
          — {source}{date ? `, ${date}` : ""}
        </div>
      </div>
    </AbsoluteFill>
  );
};

/* ---------- Source label (visual intelligence 2.2): what the picture is, and where it's from ---------- */

export type SourceLabelProps = { kind: string; source: string; accent: string; font: string; seconds?: number } & House;

export const SourceLabel = ({ kind, source, accent, font, ...house }: SourceLabelProps) => {
  const frame = useCurrentFrame();
  const { family, clean } = useHouse(font, house);
  const side = useSide();
  const t = interpolate(frame, [0, 8], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  // the approved mockup's evidence beat: the kind on a solid accent tag, where it's from on a dark one beside it,
  // left-aligned just above the captions (at_y places the tags' middle)
  if (clean) return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: side, top: C.y, transform: "translateY(-50%)", display: "flex", alignItems: "center", gap: 21, opacity: t, maxWidth: 900 }}>
        <span style={{ fontFamily: clean.square ? clean.tagFace : family, fontWeight: clean.square ? 400 : 700, fontSize: 39, letterSpacing: 6, color: "#101419", background: accent, padding: "6px 18px",
          borderRadius: clean.pill === 999 ? 999 : 0, whiteSpace: "nowrap" }}>{kind.toUpperCase()}</span>
        {source && <span style={{ fontFamily: family, fontWeight: 500, fontSize: 39, color: clean.ink, background: clean.panel, padding: "6px 18px",
          borderRadius: clean.pill === 999 ? 999 : 0, lineHeight: 1.2, minWidth: 0 }}>{source}</span>}
      </div>
    </AbsoluteFill>
  );
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 16, padding: "12px 22px", background: "rgba(16,20,25,0.78)",
        border: `2px solid ${accent}`, borderRadius: 4, opacity: t, maxWidth: 940 }}>
        <span style={{ fontFamily: family, fontWeight: 800, fontSize: 39, letterSpacing: 3, color: accent, whiteSpace: "nowrap" }}>{kind.toUpperCase()}</span>
        {source && <span style={{ fontFamily: family, fontWeight: 600, fontSize: 36, color: "#EDE6D6", opacity: 0.92 }}>{source}</span>}
      </div>
    </AbsoluteFill>
  );
};

/* ---------- Newspaper clipping: a real headline with its masthead, date and source ---------- */

export type NewspaperProps = { masthead: string; date: string; headline: string; deck: string; source: string; accent: string; font: string; seconds?: number };

export const Newspaper = ({ masthead, date, headline, deck, source, accent, font }: NewspaperProps) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const family = useFont(font);
  const s = spring({ frame, fps, config: { damping: 18, stiffness: 120 } });
  const serif = "Georgia, 'Times New Roman', serif";
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ filter: DROP, opacity: s, transform: `translateY(${(1 - s) * 50}px) rotate(${-1.5 + (1 - s) * -3}deg)` }}>
      <div style={{ width: 900, padding: "34px 44px 28px", background: "#EFE8D6", color: "#1A1712", clipPath: torn(4, 1.6) }}>
        <div style={{ fontFamily: serif, fontWeight: 700, fontSize: 46, textAlign: "center", letterSpacing: 1 }}>{masthead}</div>
        <div style={{ borderTop: "3px solid #1A1712", borderBottom: "1px solid #1A1712", margin: "12px 0 18px", padding: "5px 0",
          fontFamily: family, fontSize: 29, letterSpacing: 2, textAlign: "center", textTransform: "uppercase" }}>{date}</div>
        <div style={{ fontFamily: serif, fontWeight: 900, fontSize: 64, lineHeight: 1.08, textAlign: "center" }}>{headline}</div>
        {deck && <div style={{ fontFamily: serif, fontStyle: "italic", fontSize: 44, lineHeight: 1.3, textAlign: "center", marginTop: 14 }}>{deck}</div>}
        <div style={{ marginTop: 22, fontFamily: family, fontWeight: 700, fontSize: 29, letterSpacing: 1, color: "#4A3F2E",
          borderLeft: `8px solid ${accent}`, paddingLeft: 12 }}>Source: {source}</div>
      </div>
      </div>
    </AbsoluteFill>
  );
};

/* ---------- Wildlife poster: torn paper over the footage, a badge, a huge headline, leaves ---------- */

export type WildlifePosterProps = { badge: string; headline: string; body: string; footer: string; accent: string; paper: string; font: string; seconds?: number };

/** A torn edge: points along a line, jittered the same way every render (seeded, so the tear doesn't flicker). */
/** A thin rip across the photo: a slow wave both edges share, a width that swells and thins, and fine fibres on
 *  each edge (seeded, so the tear doesn't flicker); wider than the frame so a tilt never shows its ends. */
export const ripPath = (seed: number, y: number, thick: number, n = 160) => {
  const rnd = (i: number, k: number) => { const r = Math.sin((i + 1) * 12.9898 + (seed + k) * 78.233) * 43758.5453; return r - Math.floor(r) - 0.5; };
  const at = (i: number) => {
    const x = -40 + (1160 * i) / n;
    const mid = y + Math.sin(i / 11 + seed) * 10 + Math.sin(i / 4.3 + seed * 2) * 3;
    const half = thick * (0.35 + 0.65 * Math.abs(Math.sin(i / 17 + seed * 3))) / 2;
    return [x, mid - half - Math.abs(rnd(i, 0)) * 7, mid + half + Math.abs(rnd(i, 1)) * 7];
  };
  const pts = Array.from({ length: n + 1 }, (_, i) => at(i));
  return [...pts.map(([x, top]) => `${x.toFixed(1)},${top.toFixed(1)}`),
    ...pts.reverse().map(([x, , low]) => `${x.toFixed(1)},${low.toFixed(1)}`)].join(" ");
};

/** A CSS clip-path for a sheet torn along its top and bottom: many small irregular steps (a few long straight
 *  segments read as cut card, not torn paper). `depth`: how far the tear bites in, as % of the height. */
export const torn = (seed = 1, depth = 3) => {
  const rnd = (i: number) => { const r = Math.sin((i + 1) * 12.9898 + seed * 78.233) * 43758.5453; return r - Math.floor(r); };
  const edge = (i: number, x: number) => depth * (0.45 + 0.3 * Math.sin(x / 11 + seed) + 0.25 * rnd(i));
  const xs = Array.from({ length: 81 }, (_, i) => i * 1.25);
  const top = xs.map((x, i) => `${x}% ${edge(i, x).toFixed(2)}%`);
  const bottom = xs.map((x, i) => `${x}% ${(100 - edge(i + 200, x)).toFixed(2)}%`).reverse();
  return `polygon(${[...top, ...bottom].join(", ")})`;
};
// a sheet lying on the picture: a tight contact shadow under a soft wide one (one big blur alone looks pasted on).
// SHADOW for box-shadow; DROP as a filter for a clipped (torn) sheet, set on a wrapper: clip-path cuts a box-shadow off
export const SHADOW = "0 2px 3px rgba(0,0,0,.32), 0 18px 46px rgba(0,0,0,.42)";
export const DROP = "drop-shadow(0 2px 2px rgba(0,0,0,.35)) drop-shadow(0 14px 22px rgba(0,0,0,.4))";

export const LEAF ="M0,-60 C34,-40 40,10 0,60 C-40,10 -34,-40 0,-60 Z M0,-52 L0,56";

export const WildlifePoster = ({ badge, headline, body, footer, accent, paper, font }: WildlifePosterProps) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const family = useFont(font);
  const pop = (at: number) => spring({ frame: frame - at, fps, config: { damping: 12, stiffness: 170 } });
  const rip = interpolate(frame, [0, 8], [0, 100], { ...clamp, easing: Easing.out(Easing.cubic) }); // the strips tear in from the left
  const size = Math.min(260, Math.round(1750 / Math.max(4, headline.length))); // Impact's caps are ~0.55 em wide: fits 1020 px
  // Khmer: Impact, Arial and letter spacing have no Khmer (system fallback, torn letters): the project's font instead
  const kh = (t = "") => /[\u1780-\u17FF]/.test(t) ? { fontFamily: family, letterSpacing: 0, lineHeight: 1.5, textTransform: "none" as const } : {};
  const km = /[\u1780-\u17FF]/.test(headline);
  // Khmer: its length as seen (marks above/below a letter take no room), and it may wrap between words
  const shown = headline.replace(/\u17D2.|[\u17B7-\u17BD\u17C6-\u17D1\u17DD\u200B]/gu, "").length;
  const [b, h, l1, l2, t, f] = [pop(5), pop(9), pop(14), pop(18), pop(20), pop(26)];
  const leaf = (x: number, y: number, deg: number, s: number) => (
    <g transform={`translate(${x} ${y}) rotate(${deg + (1 - s) * -40}) scale(${s})`}>
      <path d={LEAF} fill="#3FA34D" stroke="#256B30" strokeWidth={5} strokeLinejoin="round" />
    </g>
  );
  return (
    <AbsoluteFill>
      {/* the lower half darkens so the white text reads on any footage */}
      <AbsoluteFill style={{ background: "linear-gradient(180deg, transparent 46%, rgba(6,10,8,0.72) 62%, rgba(6,10,8,0.92) 100%)" }} />
      <svg width={1080} height={1920} style={{ position: "absolute", inset: 0, filter: "drop-shadow(0 3px 4px rgba(0,0,0,0.45))", clipPath: `inset(0 ${100 - rip}% 0 0)` }}>
        <polygon points={ripPath(1, 190, 16)} fill={paper} transform="rotate(-3 540 190)" />
        <polygon points={ripPath(2, 800, 16)} fill={paper} transform="rotate(1.5 540 800)" />
      </svg>
      <svg width={1080} height={1920} style={{ position: "absolute", inset: 0 }}>
        {leaf(150, 1050, -35, l1)}
        {leaf(940, 1030, 30, l2)}
      </svg>
      <div style={{ position: "absolute", top: 1010, width: 1080, display: "flex", flexDirection: "column", alignItems: "center" }}>
        {badge && (
          <div style={{ fontFamily: family, fontWeight: 900, fontSize: 52, letterSpacing: 3, textTransform: "uppercase", color: "#14301B",
            background: accent, padding: "10px 34px", borderRadius: 16, opacity: Math.min(1, b * 1.5),
            transform: `rotate(-2deg) scale(${0.6 + 0.4 * b})`, ...kh(badge) }}>{badge}</div>
        )}
        <div style={{ fontFamily: "Impact, 'Arial Narrow', sans-serif", fontSize: size, lineHeight: 1, marginTop: 18, color: "#FFFFFF",
          textTransform: "uppercase", letterSpacing: 2, whiteSpace: "nowrap", textShadow: "0 6px 24px rgba(0,0,0,0.55)", textAlign: "center", maxWidth: 1020,
          opacity: Math.min(1, h * 1.5), transform: `translateY(${(1 - h) * 70}px) scale(${0.85 + 0.15 * h})`,
          ...kh(headline), ...(km ? { fontWeight: 700, whiteSpace: "normal" as const, fontSize: Math.min(150, Math.round(1500 / Math.max(4, shown))) } : {}) }}>{headline}</div>
        {body && (
          <div style={{ fontFamily: "Arial, system-ui, sans-serif", fontWeight: 600, fontSize: 40, lineHeight: 1.3, color: "#F1F5F2",
            textAlign: "center", maxWidth: 820, marginTop: 30, opacity: t, transform: `translateY(${(1 - t) * 30}px)`, ...kh(body) }}>{body}</div>
        )}
        {footer && (
          <div style={{ fontFamily: family, fontWeight: 800, fontSize: 39, letterSpacing: 4, color: accent, marginTop: 44,
            textTransform: "uppercase", opacity: f, ...kh(footer) }}>{footer}</div>
        )}
      </div>
    </AbsoluteFill>
  );
};
