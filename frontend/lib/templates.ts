import type { TemplateDef, TemplateField } from "./api";

/** A graphics template's defaults: what a new graphic of it starts with. `house`: a channel's accent and entrance
 *  (houseProps), used where the template has that field and allows the value. */
export function templateDefaults(def: TemplateDef | undefined, house: Record<string, string> = {}): Record<string, string | number> {
  return Object.fromEntries(
    (def?.fields ?? []).map((f) => {
      const h = house[f.key];
      return [f.key, h !== undefined && (f.type !== "choice" || f.options?.includes(h)) ? h : f.default];
    }),
  );
}

/** The house props of a channel project's new graphics, like crcontent/profiles.house_props ({} for General). */
export function houseProps(d: { channel?: string; motion?: string; captions: { highlight: string } }): Record<string, string> {
  if (!d.channel) return {};
  return { accent: d.captions.highlight, ...(d.motion === "measured" ? { enter: "fade" } : {}) };
}

/** What's wrong with one field's value, in plain words ("" = fine). The same checks as
 *  crcontent/graphic_templates.py validate(), so the editor shows them before the render would refuse. */
export function fieldError(f: TemplateField, value: string | number | undefined): string {
  const v = value ?? f.default;
  if (f.type === "number") {
    const n = typeof v === "number" ? v : Number(v);
    if (v === "" || !Number.isFinite(n)) return "Not a number.";
    if ((f.min !== undefined && n < f.min) || (f.max !== undefined && n > f.max)) return `Between ${f.min} and ${f.max}.`;
  } else if (f.type === "choice") {
    if (!f.options?.includes(String(v))) return `One of ${f.options?.join(", ")}.`;
  } else if (f.type === "color") {
    if (!/^#[0-9A-Fa-f]{6}$/.test(String(v))) return "A colour like #FACC15.";
  } else {
    const s = String(v);
    if (f.required && !s.trim()) return "Needed.";
    if (f.max_len !== undefined && shownLength(s) > f.max_len) return `${shownLength(s)} characters, at most ${f.max_len}.`;
  }
  return "";
}

/** Every field's problem, keyed by field ({} = the graphic can render). */
export function templateErrors(def: TemplateDef | undefined, props: Record<string, string | number>): Record<string, string> {
  if (!def) return { template: "Unknown template." };
  return Object.fromEntries(def.fields.map((f) => [f.key, fieldError(f, props[f.key])]).filter(([, e]) => e));
}

/** A text's length as seen: Khmer marks drawn above or below a letter take no room (graphic_templates.shown_len). */
export function shownLength(s: string): number {
  return s.replace(/\u17D2.|[\u17B7-\u17BD\u17C6-\u17D1\u17DD\u200B]/gu, "").length;
}
