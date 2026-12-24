"use client";

import type { CSSProperties, ReactNode } from "react";
import type { Clip, LongPackage } from "@/lib/api";
import type { Segment } from "@/lib/useDraftTimeline";

/** Sizes as the render draws them on a 1920 x 1080 frame (crcontent/longform/package.py), in container units. */
const u = (px: number) => `${px / 19.2}cqw`;
const RANK = /^#(\d{1,3})\s+(.+)$/;

const roman = (n: number) =>
  [[1000, "M"], [900, "CM"], [500, "D"], [400, "CD"], [100, "C"], [90, "XC"], [50, "L"], [40, "XL"], [10, "X"], [9, "IX"], [5, "V"], [4, "IV"], [1, "I"]]
    .reduce<[string, number]>(([out, left], [v, s]) => {
      while (left >= (v as number)) [out, left] = [out + s, left - (v as number)];
      return [out, left];
    }, ["", n])[0];

function Label({ pkg, children, track = 0.26, size = 24, color, style }: { pkg: LongPackage; children: ReactNode; track?: number; size?: number; color?: string; style?: CSSProperties }) {
  return (
    <span style={{ fontFamily: `"${pkg.body_font}"`, fontWeight: 700, fontSize: u(size * pkg.label_scale), letterSpacing: pkg.lang === "km" ? 0 : `${track}em`, color: color ?? pkg.accent, whiteSpace: "nowrap", ...style }}>
      {children}
    </span>
  );
}

/** A label between two hairlines (Case File). */
function RuledLabel({ pkg, children }: { pkg: LongPackage; children: ReactNode }) {
  const line = <span style={{ width: u(80), height: u(2), background: pkg.accent }} />;
  return (
    <div style={{ display: "flex", alignItems: "center", gap: u(28) }}>
      {line}
      <Label pkg={pkg} size={22} track={0.4}>{children}</Label>
      {line}
    </div>
  );
}

const Rule = ({ pkg, w = 144, h = 6 }: { pkg: LongPackage; w?: number; h?: number }) => <span style={{ display: "block", width: u(w), height: u(h), background: pkg.accent }} />;
const Frame = ({ pkg }: { pkg: LongPackage }) => <div aria-hidden="true" style={{ position: "absolute", inset: u(44), border: `${u(2)} solid ${pkg.accent}73` }} />;

/**
 * A long video's burned-in text in its channel's package, at the playhead: the opening title, chapter cards, the
 * chapter label, lower thirds, captions and the end card, placed and timed like the render (package.package_ass).
 * Motion (fades, rises, rules drawing in) plays only in the render.
 */
export function LongPackageOverlay({ pkg, segments, seg, offset, now, caption, graphics = [] }: {
  pkg: LongPackage;
  graphics?: Clip[]; // the graphics lane: one showing the scene's words replaces its lower third (video.said_by_graphic)
  segments: Segment[];
  seg: Segment;
  offset: number; // seconds into this scene
  now: number; // seconds into the video
  caption: string | null; // the spoken words now, when the render burns captions in
}) {
  const shown = segments.filter((s) => s.length > 0);
  const total = shown.reduce((sum, s) => sum + s.length, 0);
  const endStart = total > 30 ? total - pkg.end_seconds : total;
  const titleEnd = Math.min(pkg.title_seconds, total);
  const ranks = shown.filter((s) => RANK.test(s.scene.on_screen_text.trim()));
  const rank = seg.scene.on_screen_text.trim().match(RANK);
  const chapter = segments.slice(0, seg.index + 1).reverse().find((s) => s.scene.chapter)?.scene.chapter ?? "";
  const kase = pkg.style === "case";
  const titleFont = `"${pkg.title_font}"`;
  const tu = (px: number) => u(px * pkg.title_scale); // the render sizes a font by its height, CSS by its em
  const km = pkg.lang === "km";
  const heavy = km ? 400 : 700; // no fake bold on the Khmer title face
  const box: CSSProperties = { position: "absolute", inset: 0, pointerEvents: "none" };
  const scrim = <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: "48%", background: `linear-gradient(to top, ${pkg.ground}C8, ${pkg.ground}00)` }} />;

  let layer: ReactNode = null;
  if (now >= 0.3 && now < titleEnd) {
    layer = kase ? (
      <div style={{ ...box, background: "rgb(0 0 0 / 0.65)" }}>
        <Frame pkg={pkg} />
        <div style={{ ...box, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: u(36), padding: `0 ${u(240)}`, textAlign: "center" }}>
          <RuledLabel pkg={pkg}>{pkg.label}</RuledLabel>
          <span style={{ fontFamily: titleFont, fontWeight: heavy, fontSize: tu(100), lineHeight: pkg.title_line, color: pkg.headline }}>{pkg.video_title}</span>
        </div>
      </div>
    ) : (
      <div style={box}>
        {scrim}
        {[[0, 0], [1, 0], [0, 1], [1, 1]].map(([r, b]) => (
          <span key={`${r}${b}`} style={{ position: "absolute", width: u(52), height: u(52), [r ? "right" : "left"]: u(56), [b ? "bottom" : "top"]: u(56),
            [`border${b ? "Bottom" : "Top"}`]: `${u(4)} solid rgb(255 255 255 / 0.7)`, [`border${r ? "Right" : "Left"}`]: `${u(4)} solid rgb(255 255 255 / 0.7)` }} />
        ))}
        <Label pkg={pkg} size={22} track={0.28} color={pkg.text} style={{ position: "absolute", top: u(84), left: u(112) }}>{pkg.name.toUpperCase()}</Label>
        <div style={{ position: "absolute", left: u(112), bottom: u(112), width: "66%", display: "flex", flexDirection: "column", gap: u(24) }}>
          <Label pkg={pkg}>{pkg.label}</Label>
          <span style={{ fontFamily: titleFont, fontSize: tu(124), lineHeight: pkg.title_line, textTransform: "uppercase", color: pkg.headline }}>{pkg.video_title}</span>
          <Rule pkg={pkg} />
        </div>
      </div>
    );
  } else if (rank && offset >= 0.15 && offset < 0.15 + pkg.card_seconds && now < endStart) {
    const n = Number(rank[1]);
    const index = ranks.indexOf(seg) + 1;
    layer = kase ? (
      <div style={{ ...box, background: "rgb(0 0 0 / 0.7)" }}>
        <Frame pkg={pkg} />
        <span style={{ position: "absolute", right: u(140), top: "50%", transform: "translateY(-50%)", fontFamily: titleFont, fontSize: tu(520), lineHeight: 1, color: `${pkg.accent}38` }}>{roman(n)}</span>
        <div style={{ position: "absolute", left: u(144), top: 0, bottom: 0, width: u(1120), display: "flex", flexDirection: "column", justifyContent: "center", gap: u(32) }}>
          <div style={{ display: "flex", alignItems: "center", gap: u(28) }}>
            <Label pkg={pkg} track={0.36}>{pkg.chapter} {String(n).padStart(2, "0")}</Label>
            <Rule pkg={pkg} w={112} h={2} />
          </div>
          <span style={{ fontFamily: titleFont, fontWeight: heavy, fontSize: tu(104), lineHeight: pkg.title_line, color: pkg.headline }}>{titleCase(rank[2])}</span>
        </div>
      </div>
    ) : (
      <div style={{ ...box, background: `${pkg.ground}8C` }}>
        <div style={{ position: "absolute", left: u(112), top: 0, bottom: 0, display: "flex", alignItems: "center", gap: u(56) }}>
          <span style={{ fontFamily: titleFont, fontSize: tu(440), lineHeight: 1, color: "transparent", WebkitTextStroke: `${u(4)} ${pkg.accent}` }}>{String(n).padStart(2, "0")}</span>
          <div style={{ display: "flex", flexDirection: "column", gap: u(24), maxWidth: u(880) }}>
            <Label pkg={pkg}>{pkg.chapter} {index} {pkg.of} {ranks.length}</Label>
            <span style={{ fontFamily: titleFont, fontSize: tu(128), lineHeight: pkg.title_line, textTransform: "uppercase", color: pkg.headline }}>{rank[2]}</span>
            <Rule pkg={pkg} />
          </div>
        </div>
        <div style={{ position: "absolute", left: u(112), right: u(112), bottom: u(80), display: "flex", gap: u(12) }}>
          {ranks.map((r, j) => (
            <span key={r.scene.uid} style={{ flex: 1, height: u(6), background: j === index - 1 ? pkg.accent : `rgb(255 255 255 / ${j < index - 1 ? 0.7 : 0.3})` }} />
          ))}
        </div>
      </div>
    );
  } else if (now >= endStart && endStart < total) {
    const thanks = pkg.end_layout === "subscribe";
    layer = (
      <div style={{ ...box, background: `${pkg.ground}C8` }}>
        {kase ? (
          <>
            <Frame pkg={pkg} />
            <div style={{ position: "absolute", left: 0, right: 0, top: thanks ? "30%" : u(96), display: "flex", flexDirection: "column", alignItems: "center", gap: u(28) }}>
              <RuledLabel pkg={pkg}>{pkg.end_label}</RuledLabel>
              <span style={{ fontFamily: titleFont, fontWeight: heavy, fontSize: tu(thanks ? 96 : 80), color: pkg.headline }}>{thanks ? pkg.thanks : pkg.end_title}</span>
            </div>
          </>
        ) : thanks ? (
          <div style={{ position: "absolute", left: 0, right: 0, top: "28%", display: "flex", flexDirection: "column", alignItems: "center", gap: u(24) }}>
            <Label pkg={pkg}>{pkg.name.toUpperCase()}</Label>
            <span style={{ fontFamily: titleFont, fontSize: tu(116), color: pkg.headline }}>{pkg.thanks}</span>
            <Rule pkg={pkg} />
          </div>
        ) : (
          <div style={{ position: "absolute", left: u(112), top: u(112), display: "flex", flexDirection: "column", gap: u(20) }}>
            <Label pkg={pkg}>{pkg.end_label}</Label>
            <span style={{ fontFamily: titleFont, fontSize: tu(92), lineHeight: pkg.title_line, color: pkg.headline }}>{pkg.end_title}</span>
            <Rule pkg={pkg} />
          </div>
        )}
      </div>
    );
  } else if (!rank) {
    const text = seg.scene.on_screen_text.trim();
    const from = Math.max(0.45, seg.start < titleEnd ? titleEnd + 0.3 - seg.start : 0);
    const said = graphics.some((c) => c.start < seg.start + seg.length && seg.start < c.start + c.duration && Object.values(c.props).map(String).includes(text));
    const lower = text && !said && offset >= from && offset < from + pkg.lower_third_seconds;
    layer = (
      <div style={box}>
        {chapter && (
          <span style={{ position: "absolute", top: u(64), [kase ? "right" : "left"]: u(80), fontFamily: `"${pkg.body_font}"`, fontWeight: 700, fontSize: u(22 * pkg.label_scale), letterSpacing: km ? 0 : "0.24em", whiteSpace: "nowrap" }}>
            <span style={{ color: pkg.accent }}>{chapter.toUpperCase()}</span>
            <span style={{ color: pkg.text, opacity: 0.8 }}>{"   —   "}{pkg.name.toUpperCase()}</span>
          </span>
        )}
        {lower && (
          <>
            {scrim}
            <div style={{ position: "absolute", left: u(112), bottom: u(pkg.captions ? 264 : 200), display: "flex", flexDirection: "column", gap: u(20) }}>
              {kase && <Rule pkg={pkg} w={80} h={2} />}
              <span style={kase
                ? { fontFamily: titleFont, fontWeight: heavy, fontSize: tu(52), color: pkg.headline }
                : { fontFamily: `"${pkg.body_font}"`, fontWeight: 700, fontSize: u(56 * pkg.body_scale), color: pkg.text }}>{text}</span>
              {!kase && <Rule pkg={pkg} w={96} h={4} />}
            </div>
          </>
        )}
      </div>
    );
  }

  return (
    <>
      {layer}
      {caption && pkg.captions && (
        <p style={{ position: "absolute", left: u(160), right: u(160), bottom: u(48), margin: 0, textAlign: "center", fontFamily: `"${pkg.body_font}"`, fontSize: u(44 * pkg.body_scale), color: pkg.headline,
          textShadow: "0 0.15cqw 0.4cqw rgb(0 0 0 / 0.8), 0 0 0.1cqw rgb(0 0 0 / 0.9)", pointerEvents: "none" }}>
          {caption}
        </p>
      )}
    </>
  );
}

const titleCase = (s: string) => s.toLowerCase().replace(/\b\p{L}/gu, (c) => c.toUpperCase());
