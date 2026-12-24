"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, type HostPreview, type HostPreviewRequest } from "./api";

export type HostPreviewState =
  | { state: "idle" }
  | { state: "running"; text: string; progress: number | null }
  | { state: "ready"; result: HostPreview; key: string } // key: what it was made from; another one now = it's outdated
  | { state: "failed"; error: string };

/** The Host tab's animated preview: one job at a time, followed and stopped here, so it goes on when the tab is closed. */
export function useHostPreview(draft: string | null | undefined) {
  const [preview, setPreview] = useState<HostPreviewState>({ state: "idle" });
  const run = useRef({ n: 0, job: "" }); // n: the newest run; an older one's answers are dropped
  const drop = useCallback(() => {
    run.current.n++;
    if (run.current.job) api.cancelJob(run.current.job).catch(() => {}); // ended already, say
    run.current.job = "";
  }, []);
  const cancel = useCallback(() => {
    drop();
    setPreview({ state: "idle" });
  }, [drop]);
  // another draft, or the editor closed
  const [shown, setShown] = useState(draft);
  if (shown !== draft) {
    setShown(draft);
    setPreview({ state: "idle" });
  }
  useEffect(() => drop, [draft, drop]);

  const start = async (request: HostPreviewRequest, key: string) => {
    drop();
    const mine = run.current.n;
    const old = () => run.current.n !== mine;
    setPreview({ state: "running", text: "Starting…", progress: null });
    try {
      const { id } = await api.hostPreview(request);
      if (old()) return void api.cancelJob(id).catch(() => {});
      run.current.job = id;
      for (;;) {
        const job = await api.hostPreviewJob(id);
        if (old()) return;
        if (job.status === "done") {
          run.current.job = "";
          return setPreview({ state: "ready", result: job.result!, key });
        }
        if (job.status === "error") throw new Error(job.error || "It failed.");
        setPreview({ state: "running", text: job.detail || "Working…", progress: job.progress ?? null });
        await new Promise((r) => setTimeout(r, 500));
      }
    } catch (e) {
      if (old()) return;
      run.current.job = "";
      setPreview({ state: "failed", error: (e as Error).message });
    }
  };
  return { preview, start, cancel };
}
