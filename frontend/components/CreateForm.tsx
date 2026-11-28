"use client";

import type { Options } from "@/lib/api";
import { ScriptVideoForm } from "./ScriptVideoForm";

/** The one Create Video page: paste a script, pick Short or long video. */
export function CreateForm({
  options,
  onLongVideo,
  onDraft,
}: {
  options: Options | null;
  onLongVideo: (jobId: string, title: string) => void;
  onDraft: (id: string, notice: string) => void;
}) {
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto grid max-w-[720px] gap-6 px-4 py-8 sm:px-8 sm:py-14">
        <div className="grid gap-2">
          <h1 className="page-title m-0">Create video</h1>
          <p className="page-intro m-0">
            Paste a finished script and choose a Short or a long video. Lyric videos live under Lyrics in the side rail.
          </p>
        </div>

        <ScriptVideoForm options={options} onDraft={onDraft} onLongVideo={onLongVideo} />
      </div>
    </div>
  );
}
