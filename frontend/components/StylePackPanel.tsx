"use client";

import { Palette } from "lucide-react";
import { useState } from "react";
import { STYLE_PACKS, type PackPlan, type VideoScript } from "@/lib/api";
import { Button, useToast } from "./ui";

const PHASE = {
  setup: "bg-sky-900/60 text-sky-100",
  tension: "bg-orange-900/60 text-orange-100",
  payoff: "bg-green-900/60 text-green-100",
  "": "bg-line text-ink-soft",
} as const;
const roleName = (r: string) => (r === "pattern_interrupt" ? "hook" : r.replace(/_/g, " "));

/** Style packs (crcontent/style_packs.py): one look for the whole Short, each scene's graphic picked by its story
 *  beat. Shown per scene, ticked per scene, applied as one undoable edit; applying again replaces only its own. */
export function StylePackPanel({
  script,
  makePlan,
  hasPackEdits,
  onApply,
  onScene,
}: {
  script: VideoScript;
  makePlan: (pack: string, endCard: boolean, onStatus: (text: string, progress: number | null) => void) => Promise<PackPlan>;
  hasPackEdits: boolean; // graphics a pack added earlier are in the draft
  onApply: (plan: PackPlan, picked: Set<string>) => { skipped: number; note: string }; // skipped: how many a locked lane left out
  onScene: (index: number) => void;
}) {
  const toast = useToast();
  // the channel's own pack first (Hidden History Files: History Paper)
  const [pack, setPack] = useState<string>((STYLE_PACKS.find((p) => p.channel === script.channel) ?? STYLE_PACKS[0]).value);
  const [endCard, setEndCard] = useState(true);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ text: string; progress: number | null } | null>(null);
  const tutorial = pack.startsWith("tutorial"); // marks what changes in the scene's video, not story beats
  const [plan, setPlan] = useState<PackPlan | null>(null);
  const [off, setOff] = useState<Set<number>>(new Set()); // scenes unticked

  async function run() {
    setBusy(true);
    setStatus({ text: "Starting…", progress: null });
    try {
      setPlan(await makePlan(pack, endCard,
        (text, progress) => setStatus({ text, progress })));
      setOff(new Set());
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
      setStatus(null);
    }
  }

  const picked = new Set((plan?.decisions ?? []).filter((d) => !off.has(d.scene)).map((d) => d.id));
  const scenesOn = new Set((plan?.decisions ?? []).filter((d) => picked.has(d.id)).map((d) => d.scene)).size;
  const apply = (which: Set<string>, done: string) => {
    const { skipped, note } = onApply(plan ?? { beats: [], decisions: [], gaps: [], notes: [] }, which);
    toast(skipped ? `${done} ${skipped} left out: the graphics lane is locked.${note}` : done + note, "success");
    setPlan(null);
  };

  return (
    <section aria-label="Style pack" className="grid gap-2 border-t border-line pt-3">
      <h3 className="block-title">Style pack</h3>
      <p className="m-0 text-xs text-ink-soft">
        {tutorial ? "For screen recordings and how-tos: each scene's video is scanned for what changes (a click, a menu), and that spot gets a zoom, circle, box or arrow with a step number."
          : "One look for the whole Short. Each scene gets the graphic its story beat calls for, filled with its own words."}
        Your own graphics are never changed.
      </p>
      <div className="grid grid-cols-2 gap-1.5" role="radiogroup" aria-label="Pack">
        {STYLE_PACKS.map((p) => (
          <button key={p.value} type="button" role="radio" aria-checked={pack === p.value} onClick={() => setPack(p.value)}
            className={`grid cursor-pointer gap-0.5 rounded-lg border bg-transparent p-2 text-left ${pack === p.value ? "border-cobalt" : "border-line"}`}>
            <span className="text-sm font-semibold text-ink">{p.label}</span>
            <span className="text-2xs text-ink-soft">{p.hint}</span>
          </button>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="secondary" loading={busy} icon={<Palette className="size-3.5" />} onClick={() => void run()}>
          {hasPackEdits ? "Fill every scene again" : "Fill every scene"}
        </Button>
        {!tutorial && <label className="flex items-center gap-1.5 text-xs text-ink-soft">
          <input type="checkbox" className="size-3.5 accent-cobalt" checked={endCard} onChange={(e) => setEndCard(e.target.checked)} />
          End card poster
        </label>}
        {hasPackEdits && !plan && (
          <Button size="sm" variant="ghost" onClick={() => apply(new Set(), "The pack's graphics were removed (Ctrl+Z brings them back).")}>
            Remove its graphics
          </Button>
        )}
      </div>
      {status && (
        <div role="status" aria-live="polite" className="grid gap-1">
          <span className="text-xs text-ink-soft">{status.text}</span>
          <div className="h-1 overflow-hidden rounded bg-line">
            <div className={`h-full bg-cobalt transition-[width] ${status.progress == null ? "w-1/3 animate-pulse" : ""}`}
              style={status.progress == null ? undefined : { width: `${Math.max(4, status.progress * 100)}%` }} />
          </div>
        </div>
      )}

      {plan && (
        <div className="grid gap-2">
          {plan.notes.map((n, k) => <p key={k} className="m-0 text-xs text-ink-soft">{n}</p>)}
          <ul className="m-0 grid list-none gap-0 overflow-hidden rounded-lg border border-line p-0">
            {plan.beats.map((b) => {
              const mine = plan.decisions.filter((d) => d.scene === b.scene);
              return (
                <li key={b.scene} className="flex items-start gap-2 border-b border-line p-2 last:border-b-0">
                  <input type="checkbox" className="mt-1 size-4 accent-cobalt" disabled={!mine.length} aria-label={`Apply to scene ${b.scene + 1}`}
                    checked={mine.length > 0 && !off.has(b.scene)}
                    onChange={() => setOff((o) => (o.has(b.scene) ? new Set([...o].filter((x) => x !== b.scene)) : new Set([...o, b.scene])))} />
                  <button type="button" onClick={() => onScene(b.scene)} className="grid flex-1 cursor-pointer gap-0.5 bg-transparent p-0 text-left">
                    <span className="flex flex-wrap items-center gap-1.5 text-xs">
                      <b className="text-ink">Scene {b.scene + 1}</b>
                      {b.source !== "video" && <>
                        <span className={`rounded px-1.5 py-px text-2xs font-bold uppercase tracking-wide ${PHASE[b.phase]}`}>{b.phase || "?"}</span>
                        <span className="text-ink-soft">{roleName(b.role)} · tension {b.tension}{b.source === "guess" ? " · guessed" : ""}</span>
                      </>}
                    </span>
                    <span className="text-sm font-semibold text-cobalt">{b.gets || "No graphic"}</span>
                    <span className="text-2xs text-ink-soft">{b.skipped ? `Skipped: ${b.skipped}` : mine[0]?.reason ?? ""}</span>
                  </button>
                </li>
              );
            })}
          </ul>
          <div className="flex gap-1.5">
            <Button size="sm" variant="primary" disabled={!picked.size}
              onClick={() => apply(picked, `Applied the pack to ${scenesOn} scene${scenesOn === 1 ? "" : "s"}.`)}>
              Apply to {scenesOn} scene{scenesOn === 1 ? "" : "s"}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setPlan(null)}>Close</Button>
          </div>
          <p className="m-0 text-2xs text-ink-soft">Applying replaces the pack&apos;s earlier graphics (not the ones you changed). Ctrl+Z undoes it.</p>
        </div>
      )}
    </section>
  );
}
