import type { Adjust } from "./api";

/** A scene's colour sliders, with the ranges of crcontent/styles.py ADJUST. */
export const ADJUST: { key: keyof Adjust; label: string; min: number; renderOnly?: boolean }[] = [
  { key: "brightness", label: "Brightness", min: -100 },
  { key: "contrast", label: "Contrast", min: -100 },
  { key: "saturation", label: "Saturation", min: -100 },
  { key: "warmth", label: "Warmth", min: -100 },
  { key: "fade", label: "Fade", min: 0 },
  { key: "vignette", label: "Vignette", min: 0 },
  { key: "sharpen", label: "Sharpen", min: 0, renderOnly: true },
];

/** `adjust` with one slider moved; back at 0 it's left out. */
export function setAdjust(adjust: Adjust | undefined, key: keyof Adjust, value: number): Adjust {
  const next = { ...adjust, [key]: value };
  if (!value) delete next[key];
  return next;
}

/** The sliders as a CSS filter: a stand-in for styles.adjust_filter ("" when none of these is moved). */
export function adjustCss(a: Adjust = {}): string {
  const out: string[] = [];
  if (a.brightness) out.push(`brightness(${(1 + a.brightness / 200).toFixed(3)})`);
  if (a.contrast) out.push(`contrast(${(1 + a.contrast / 200).toFixed(3)})`);
  if (a.saturation) out.push(`saturate(${(1 + a.saturation / 100).toFixed(3)})`);
  if (a.fade) out.push(`contrast(${(1 - a.fade / 400).toFixed(3)}) brightness(${(1 + a.fade / 1000).toFixed(3)})`);
  return out.join(" ");
}

/** What CSS filters can't do, drawn over the picture: the warm or cool tint and the dark corners. */
export function adjustOverlays(a: Adjust = {}): { background: string; mixBlendMode?: "soft-light" }[] {
  const out: { background: string; mixBlendMode?: "soft-light" }[] = [];
  if (a.warmth) out.push({ background: `rgb(${a.warmth > 0 ? "255 130 0" : "0 110 255"} / ${(Math.abs(a.warmth) / 200).toFixed(3)})`, mixBlendMode: "soft-light" });
  if (a.vignette) out.push({ background: `radial-gradient(ellipse at center, transparent 35%, rgb(0 0 0 / ${(a.vignette / 125).toFixed(3)}))` });
  return out;
}
