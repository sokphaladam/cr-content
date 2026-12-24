"use client";

import { ClipboardCheck, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type FactProblem, type Lang, type FixSuggestion, type QualityCheck, type QualityReport, type VideoScript } from "@/lib/api";
import { QualityReportView } from "./QualityInspector";
import { Button, Spinner, useToast } from "./ui";

const QUICK_DELAY_MS = 1200; // quick checks re-run this long after the last edit

function Header({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid gap-1">
      <h3 className="block-title flex items-center gap-1.5">
        <ClipboardCheck className="size-4 text-cobalt" aria-hidden /> Pre-render check
        <span className="rounded bg-sunken px-1.5 text-2xs font-semibold tracking-wide text-ink-soft uppercase">Project</span>
      </h3>
      <p className="m-0 text-sm text-ink-soft">{children}</p>
    </div>
  );
}

/** Preview Inspector for a Shorts draft: quick checks follow your edits; the full check also probes every media file.
 *  A full report isn't replaced by quick ones: it's marked outdated when the project changes. */
const DISMISS = [{ value: "dismissed" as const, label: "Dismiss" }];

export function ShortsPreviewCheck({ script, draftId, planStamp = "", aspect = "9:16", hostPreview = "", lang, music, lengths, total, onIssue, onApply, onFacts, fixIn, onUseSuggestion }: {
  script: VideoScript;
  draftId?: string; // its Director Plan feeds the story-beat checks
  planStamp?: string; // changes when that plan changes, so the report is re-made or marked outdated
  aspect?: "9:16" | "16:9"; // 16:9: a long video, with no Shorts length limit
  hostPreview?: "" | "current" | "outdated"; // the animated preview of the talking host, if one was made
  lang: Lang;
  music: string;
  lengths: number[];
  total: number;
  onIssue: (c: QualityCheck) => void;
  onApply?: (c: QualityCheck) => void;
  onFacts?: (notes: string[]) => void; // auto fact-check: add these to Post → Fact check → Notes
  fixIn?: (c: QualityCheck) => { label: string; go: () => void } | undefined;
  onUseSuggestion?: (s: FixSuggestion) => void;
}) {
  const toast = useToast();
  const [factStatus, setFactStatus] = useState(""); // "Checking claims 9-16 of 23 against sources…"
  const [problems, setProblems] = useState<FactProblem[]>([]);

  async function factCheck() {
    setFactStatus("Starting…");
    try {
      const r = await api.factCheck(script, (text) => setFactStatus(text));
      if (r.notes.length) onFacts?.(r.notes);
      setProblems(r.problems);
      toast(`Added ${r.notes.length} fact-check note${r.notes.length === 1 ? "" : "s"}` +
        (r.problems.length ? `; ${r.problems.length} claim${r.problems.length === 1 ? "" : "s"} need${r.problems.length === 1 ? "s" : ""} your fix (listed below the checks).` : "."), "success");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setFactStatus("");
    }
  }
  const [report, setReport] = useState<QualityReport | null>(null);
  // hidden for this session only: the project and the evidence are untouched (ids are stable across re-runs)
  const [dismissed, setDismissed] = useState<Set<string>>(() => new Set());
  const [madeFrom, setMadeFrom] = useState("");
  const [busy, setBusy] = useState(false);
  const body = JSON.stringify({ script, lang, music, lengths, draft: draftId ?? "", aspect, host_preview: hostPreview });
  const key = `${body}\n${planStamp}`; // JSON never holds a raw newline: the body is everything before it

  async function run(full: boolean, from: string) {
    if (full) setBusy(true);
    try {
      const r = await api.previewShort({ ...JSON.parse(from.split("\n")[0]), full });
      setReport(r);
      setMadeFrom(from);
    } catch (e) {
      if (full) toast((e as Error).message, "error");
    } finally {
      if (full) setBusy(false);
    }
  }

  const fullShown = report?.mode === "full";
  useEffect(() => {
    if (fullShown) return; // keep the full report; it shows as outdated instead
    const t = window.setTimeout(() => void run(false, key), QUICK_DELAY_MS);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` carries everything run() reads
  }, [key, fullShown]);

  return (
    <section aria-label="Pre-render check" className="grid gap-3 card p-3.5">
      <Header>
        Checks this draft before rendering: media files, timing, text placement, captions, audio and structure. Quick
        checks update as you edit.
      </Header>
      <div className="flex gap-2">
        <Button size="sm" variant="primary" loading={busy} onClick={() => run(true, key)}>Full check</Button>
        {fullShown && <Button size="sm" variant="ghost" onClick={() => run(false, key)}>Back to quick checks</Button>}
      </div>
      {report ? (
        <QualityReportView
          key={report.created}
          report={{
            ...report,
            outdated: madeFrom !== key,
            checks: report.checks.map((c) => (dismissed.has(c.id) ? { ...c, disposition: "dismissed" } : c)),
          }}
          total={total}
          onSelect={onIssue}
          marks={DISMISS}
          onReview={(c, d) =>
            setDismissed((s) => {
              const next = new Set(s);
              if (d === "dismissed") next.add(c.id);
              else next.delete(c.id);
              return next;
            })
          }
          onApply={async (c) => {
            if (c.fix?.factcheck) return void (factStatus || factCheck());
            if (!c.fix?.licence) return onApply?.(c);
            try {
              await api.markPublicDomain(c.fix.licence);
              toast("Marked as public domain.", "success");
              await run(fullShown, key); // the warning goes once the check sees the new record
            } catch (e) {
              toast((e as Error).message, "error");
            }
          }}
          fixIn={fixIn}
          suggest={(c) => api.suggestFix({ script, lang, issue: c })}
          onUseSuggestion={onUseSuggestion}
        />
      ) : (
        <p className="m-0 text-sm text-ink-soft">Checking…</p>
      )}
      {factStatus && (
        <p role="status" aria-live="polite" className="m-0 flex items-center gap-1.5 text-sm text-ink-soft">
          <Spinner className="size-3.5" /> {factStatus}
        </p>
      )}
      {problems.length > 0 && (
        <div className="grid gap-1.5 rounded-lg border border-line p-2.5">
          <div className="flex items-center justify-between gap-2">
            <span className="field-label">Claims the sources don&apos;t back: fix or soften the wording</span>
            <Button size="sm" variant="ghost" onClick={() => setProblems([])}>Close</Button>
          </div>
          {problems.map((p, k) => (
            <p key={k} className="m-0 text-xs text-ink-soft">
              <b className="text-ink">“{p.claim}”</b> <span className="font-semibold uppercase text-danger">{p.verdict}</span>: {p.says}
              {p.source && ` (${p.source})`}
            </p>
          ))}
        </div>
      )}
      <StoryReview script={script} lang={lang} total={total} onIssue={onIssue} fixIn={fixIn} />
      <FootageReview script={script} lengths={lengths} total={total} onIssue={onIssue} fixIn={fixIn} />
    </section>
  );
}

/** Preview Inspector for a Lyric Studio song folder (the saved song: save your edits first). */
export function SongPreviewCheck({ slug, stamp, duration, onSeek }: {
  slug: string;
  stamp: string; // changes when the song is saved or its pictures change, so the outdated flag is re-read
  duration: number;
  onSeek: (t: number) => void;
}) {
  const toast = useToast();
  const [report, setReport] = useState<QualityReport | null>(null);
  const [busy, setBusy] = useState<"" | "quick" | "full">("");

  useEffect(() => {
    api.previewSong(slug).then((r) => setReport(r.report)).catch(() => setReport(null));
  }, [slug, stamp]);

  async function run(full: boolean) {
    setBusy(full ? "full" : "quick");
    try {
      setReport(await api.checkSong(slug, full));
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy("");
    }
  }

  return (
    <section aria-label="Pre-render check" className="card grid gap-3 p-4">
      <Header>
        Checks the saved song before rendering: the song file, lyric timing (order, quick flashes, gaps, duplicates,
        long lines), pictures and upload details. The full check also measures every line with the video&apos;s font.
      </Header>
      <div className="flex gap-2">
        <Button size="sm" variant="secondary" loading={busy === "quick"} disabled={!!busy} onClick={() => run(false)}>Quick check</Button>
        <Button size="sm" variant="primary" loading={busy === "full"} disabled={!!busy} onClick={() => run(true)}>Full check</Button>
      </div>
      {report && <QualityReportView key={report.created} report={report} total={duration} onSelect={(c) => c.start !== undefined && onSeek(c.start)} />}
    </section>
  );
}

/** Optional, AI-assisted editorial review of the script. Sends text only, and only when you ask. */
function StoryReview({ script, lang, total, onIssue, fixIn }: { script: VideoScript; lang: Lang; total: number; onIssue: (c: QualityCheck) => void; fixIn?: (c: QualityCheck) => { label: string; go: () => void } | undefined }) {
  const toast = useToast();
  const [report, setReport] = useState<QualityReport | null>(null);
  const [madeFrom, setMadeFrom] = useState("");
  const [busy, setBusy] = useState(false);
  const key = JSON.stringify(script);

  async function run() {
    setBusy(true);
    try {
      setReport(await api.storyReview({ script, lang }));
      setMadeFrom(key);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-2 border-t border-line pt-3">
      <div className="flex items-center justify-between gap-2">
        <span className="field-label">Story review <span className="font-normal">optional, AI</span></span>
        <Button size="sm" variant="secondary" icon={<Sparkles className="size-3.5" />} loading={busy} onClick={run}>
          {report ? "Review again" : "Send to Gemini"}
        </Button>
      </div>
      <p className="m-0 text-2xs text-ink-soft">
        Sends the script text (title, narration, headlines) to Gemini with your API key. No video, pictures
        or audio. You get advice on the hook, payoff, structure and ending, not a prediction of views.
      </p>
      {report && <QualityReportView key={report.created} report={{ ...report, outdated: madeFrom !== key }} total={total} onSelect={onIssue} fixIn={fixIn} />}
    </div>
  );
}

/** Optional, AI-assisted check that each scene's footage shows what its narration says. Sends frames, only when you ask. */
function FootageReview({ script, lengths, total, onIssue, fixIn }: { script: VideoScript; lengths: number[]; total: number; onIssue: (c: QualityCheck) => void; fixIn?: (c: QualityCheck) => { label: string; go: () => void } | undefined }) {
  const toast = useToast();
  const [report, setReport] = useState<QualityReport | null>(null);
  const [madeFrom, setMadeFrom] = useState("");
  const [busy, setBusy] = useState(false);
  const key = JSON.stringify({ script, lengths });

  async function run() {
    setBusy(true);
    try {
      setReport(await api.footageReview({ script, lengths }));
      setMadeFrom(key);
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-2 border-t border-line pt-3">
      <div className="flex items-center justify-between gap-2">
        <span className="field-label">Footage vs narration <span className="font-normal">optional, AI</span></span>
        <Button size="sm" variant="secondary" icon={<Sparkles className="size-3.5" />} loading={busy} onClick={run}>
          {report ? "Check again" : "Check footage with Gemini"}
        </Button>
      </div>
      <p className="m-0 text-2xs text-ink-soft">
        Sends three frames of each scene&apos;s footage (the part shown) and its voiceover text to Gemini with your API key.
        Cutaways and footage picked at render aren&apos;t checked. Answers are kept, so checking again only asks about changed scenes.
      </p>
      {report && <QualityReportView key={report.created} report={{ ...report, outdated: madeFrom !== key }} total={total} onSelect={onIssue} fixIn={fixIn} />}
    </div>
  );
}
