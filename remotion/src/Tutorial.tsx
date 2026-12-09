import { AbsoluteFill, Easing, Img, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { MARKER, clamp } from "./Paper";

// The tutorial style packs (crcontent/tutorial.py): the app finds where a screen recording changes (a click, a menu,
// a popup) and points at it: a zoom into the frozen frame, a circle, a box or an arrow, with a step label. Positions
// are fractions of the real frame (9:16 or 16:9), so these draw on the frame itself, not the 1080 x 1920 design.
// look "clean": a product-demo look (rounded box, soft glow, label pill); "marker": a YouTube / Canva look (red
// hand-drawn marker, curved arrow, yellow sticky note).

const SANS = "'Segoe UI', Inter, Arial, sans-serif";
type Look = { look: "clean" | "marker"; accent: string; font?: string; seconds?: number };
type Spot = { spot_x: number; spot_y: number; box_w: number; box_h: number };

const useDraw = (until = 14) => interpolate(useCurrentFrame(), [2, until], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });

/** A hand-drawn loop: an ellipse that runs a little past its start, slightly wobbly (same every frame). */
function markerLoop(cx: number, cy: number, rx: number, ry: number) {
  const pts: string[] = [];
  for (let k = 0; k <= 44; k++) {
    const a = -2.2 + (k / 40) * Math.PI * 2;
    const wob = 1 + 0.04 * Math.sin(k * 1.7) + 0.05 * (k / 44);
    pts.push(`${(cx + Math.cos(a) * rx * wob).toFixed(1)},${(cy + Math.sin(a) * ry * wob).toFixed(1)}`);
  }
  return `M ${pts.join(" L ")}`;
}

function Label({ text, x, y, look, accent, show }: { text: string; x: number; y: number; look: Look["look"]; accent: string; show: number }) {
  const { width } = useVideoConfig();
  if (!text) return null;
  const marker = look === "marker";
  return (
    <div style={{ position: "absolute", left: Math.max(24, Math.min(width - 24, x)), top: y, transform: `translate(-50%, -50%) rotate(${marker ? -3 : 0}deg) scale(${0.7 + 0.3 * show})`,
      opacity: show, whiteSpace: "nowrap", fontFamily: marker ? MARKER : SANS, fontWeight: marker ? 700 : 800, fontSize: Math.round(width * (marker ? 0.042 : 0.036)),
      color: marker ? "#1A1712" : "#fff", background: marker ? "#FDE047" : accent, padding: marker ? "6px 22px" : "8px 26px",
      borderRadius: marker ? 4 : 999, boxShadow: marker ? "3px 5px 0 rgba(0,0,0,0.35)" : `0 6px 24px ${accent}88` }}>{text}</div>
  );
}

/* A circle, box or arrow on the detail that changes, with an optional step label. */
export type TutMarkProps = Look & Spot & { shape: "circle" | "box" | "arrow"; label: string };
export const TutMark = ({ shape, label, spot_x, spot_y, box_w, box_h, look, accent }: TutMarkProps) => {
  const { width, height, fps } = useVideoConfig();
  const frame = useCurrentFrame();
  const draw = useDraw();
  const tag = spring({ frame: frame - 10, fps, config: { damping: 13, stiffness: 180 } });
  const marker = look === "marker";
  const ink = marker ? "#EF2B2B" : accent;
  const sw = Math.round(width * (marker ? 0.011 : 0.008));
  const cx = spot_x * width, cy = spot_y * height;
  const w = Math.max(box_w * width, width * 0.08), h = Math.max(box_h * height, width * 0.08);
  const shadow = marker ? "drop-shadow(2px 3px 0 rgba(0,0,0,0.35))" : `drop-shadow(0 0 10px ${accent})`;
  // the arrow comes in from the side with more room (towards the frame's centre) and stops at the detail's edge
  const dx = cx < width / 2 ? 1 : -1, dy = cy < height / 2 ? 1 : -1;
  const len = Math.min(width, height) * 0.22;
  const tipX = cx + dx * w * 0.5, tipY = cy + dy * h * 0.5;
  const tailX = tipX + dx * len, tailY = tipY + dy * len * 0.8;
  let labelAt = { x: cx, y: cy + dy * (h / 2 + width * 0.06) };
  if (shape === "arrow") labelAt = { x: tailX + dx * width * 0.02, y: tailY + dy * width * 0.05 };
  const head = (a: number) => {
    const ang = Math.atan2(tipY - tailY, tipX - tailX);
    const s = width * 0.035;
    return `${tipX + Math.cos(ang + Math.PI - a) * s},${tipY + Math.sin(ang + Math.PI - a) * s}`;
  };
  return (
    <AbsoluteFill>
      <svg width={width} height={height} style={{ position: "absolute", inset: 0, overflow: "visible", filter: shadow }}>
        <g stroke={ink} strokeWidth={sw} strokeLinecap="round" strokeLinejoin="round" fill="none">
          {shape === "circle" && (marker
            ? <path d={markerLoop(cx, cy, w * 0.62, h * 0.62)} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - draw} />
            : <ellipse cx={cx} cy={cy} rx={w * 0.6} ry={h * 0.6} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - draw} />)}
          {shape === "box" && (
            <rect x={cx - w / 2 - sw} y={cy - h / 2 - sw} width={w + sw * 2} height={h + sw * 2} rx={marker ? 4 : sw * 2}
              pathLength={1} strokeDasharray={1} strokeDashoffset={1 - draw} transform={marker ? `rotate(-1.5 ${cx} ${cy})` : undefined} />
          )}
          {shape === "arrow" && (
            <>
              <path d={marker
                ? `M ${tailX} ${tailY} Q ${(tailX + tipX) / 2 + dy * len * 0.25} ${(tailY + tipY) / 2 - dx * len * 0.25} ${tipX} ${tipY}`
                : `M ${tailX} ${tailY} L ${tipX} ${tipY}`} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - draw} />
              {draw > 0.9 && <polyline points={`${head(0.45)} ${tipX},${tipY} ${head(-0.45)}`} />}
            </>
          )}
        </g>
      </svg>
      <Label text={label} {...labelAt} look={look} accent={accent} show={tag} />
    </AbsoluteFill>
  );
};

/* The picture freezes and zooms into the detail, ringed, then zooms back out. `photo`: the frame at the clip's start
 * (the render takes it, as for a freeze-frame spotlight); without it only the ring shows. */
export type TutZoomProps = Look & Spot & { zoom: number; label: string; photo?: string };
export const TutZoom = ({ zoom, label, photo, spot_x, spot_y, box_w, box_h, look, accent }: TutZoomProps) => {
  const { width, height, durationInFrames } = useVideoConfig();
  const frame = useCurrentFrame();
  const ease = { ...clamp, easing: Easing.inOut(Easing.cubic) };
  const z = 1 + (zoom - 1) * Math.min(interpolate(frame, [0, 12], [0, 1], ease), interpolate(frame, [durationInFrames - 10, durationInFrames], [1, 0], ease));
  const cx = spot_x * width, cy = spot_y * height;
  // zooming about the detail keeps it in place; easing it towards the centre too keeps it clear of the frame's edge
  const pull = (z - 1) / Math.max(zoom - 1, 0.01);
  // ...but never so far that the frozen picture's edge comes into the frame
  const keep = (v: number, c: number, size: number) => Math.max(-(z - 1) * (size - c), Math.min((z - 1) * c, v));
  const tx = keep((width / 2 - cx) * 0.6 * pull, cx, width), ty = keep((height / 2 - cy) * 0.6 * pull, cy, height);
  const ring = interpolate(frame, [10, 18], [0, 1], clamp) * interpolate(frame, [durationInFrames - 10, durationInFrames - 4], [1, 0], clamp);
  const rw = Math.max(box_w * width, width * 0.08) * z * 0.62, rh = Math.max(box_h * height, width * 0.08) * z * 0.62;
  const sx = cx + tx, sy = cy + ty; // where the detail ends up (scaled about itself, then moved)
  const marker = look === "marker";
  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      {photo && <Img src={photo} style={{ position: "absolute", inset: 0, width, height, objectFit: "cover",
        transformOrigin: `${cx}px ${cy}px`, transform: `translate(${tx}px, ${ty}px) scale(${z})` }} />}
      <svg width={width} height={height} style={{ position: "absolute", inset: 0, opacity: ring }}>
        {marker
          ? <path d={markerLoop(photo ? sx : cx, photo ? sy : cy, photo ? rw : rw / z, photo ? rh : rh / z)} stroke="#EF2B2B" strokeWidth={width * 0.011} fill="none" strokeLinecap="round" />
          : <ellipse cx={photo ? sx : cx} cy={photo ? sy : cy} rx={photo ? rw : rw / z} ry={photo ? rh : rh / z} stroke={accent} strokeWidth={width * 0.007} fill="none"
            style={{ filter: `drop-shadow(0 0 12px ${accent})` }} />}
      </svg>
      <Label text={label} x={photo ? sx : cx} y={Math.min(height * 0.9, (photo ? sy + rh : cy + rh / z) + width * 0.07)} look={look} accent={accent} show={ring} />
    </AbsoluteFill>
  );
};

export const TUTORIAL = { TutMark, TutZoom };
