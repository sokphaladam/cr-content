"use client";

import type { Look, Scene } from "@/lib/api";
import { fileUrl } from "@/lib/api";
import { ADJUST, adjustCss, setAdjust } from "@/lib/adjust";
import { footageSpeed } from "@/lib/clips";
import { isImagePath } from "@/lib/format";
import { useVideoStill } from "@/lib/videoStill";
import type { FrameEdits } from "./LivePreview";
import { LOOK_CSS, SCENE_BG } from "./MusicVideoOptions";
import type { DraftScene } from "./SceneCard";
import { BackgroundPicker } from "./BackgroundPicker";
import { Button } from "./ui";

/** The left panel's Adjust tab: the scene's own filter, colour sliders and clip fixes, for it or every scene. */
export function AdjustPanel({ edit, scenes, scene, footage, index, looks }: {
  edit: FrameEdits; scenes: DraftScene[]; scene: DraftScene; footage: string | null; index: number; looks: Partial<Record<Look, string>>;
}) {
  const patch = (p: Partial<Scene>) => edit.patchScene(scene.uid, () => p);
  const adjust = scene.adjust ?? {};
  const video = !!footage && !isImagePath(footage);
  const split = scene.layout === "split";
  const slowed = footageSpeed(scene) < 1;
  const touched = !!scene.look || Object.keys(adjust).length > 0;
  return (
    <div className="grid gap-4 p-3">
      <p className="m-0 text-sm font-semibold text-ink">Scene {index + 1}</p>
      <section className="grid gap-2">
        <h3 className="group-label m-0">Filter</h3>
        {footage && video
          ? <VideoFilters key={footage} src={fileUrl(footage)} scene={scene} project={edit.look ?? ""} looks={looks} patch={patch} />
          : <Filters picture={footage ? fileUrl(footage) : ""} scene={scene} project={edit.look ?? ""} looks={looks} patch={patch} />}
      </section>
      <section className="grid gap-2">
        <h3 className="group-label m-0">Colour</h3>
        {ADJUST.map(({ key, label, min, renderOnly }) => (
          <label key={key} className="grid grid-cols-[5.5rem_1fr_2.5rem] items-center gap-2 text-sm text-ink" title={renderOnly ? "Shows in the finished video, not in the preview" : "Double-click to reset"}>
            <span>{label}{renderOnly && " *"}</span>
            <input type="range" min={min} max={100} value={adjust[key] ?? 0} className="w-full accent-cobalt"
              onChange={(e) => patch({ adjust: setAdjust(adjust, key, Number(e.target.value)) })}
              onDoubleClick={() => patch({ adjust: setAdjust(adjust, key, 0) })} />
            <span className="text-right text-ink-soft tabular-nums">{adjust[key] ?? 0}</span>
          </label>
        ))}
      </section>
      {footage && (
        <section className="grid gap-2">
          <h3 className="group-label m-0">Background *</h3>
          {split ? <p className="m-0 text-xs text-ink-soft">Not for split scenes.</p>
            : <BackgroundPicker key={scene.uid} scene={scene} footage={footage} landscape={!!edit.landscape} patch={patch} />}
        </section>
      )}
      {video && (
        <section className="grid gap-2">
          <h3 className="group-label m-0">Clip</h3>
          <Fix label="Stabilize *" hint={split ? "Not for split scenes" : "Takes out camera shake"} disabled={split}
            on={!!scene.stabilize} onChange={(stabilize) => patch({ stabilize })} />
          <Fix label="Smooth slow motion *" hint={slowed ? "Draws the in-between frames; the render takes longer" : "Set the scene's speed below 1x first"} disabled={!slowed}
            on={!!scene.smooth} onChange={(smooth) => patch({ smooth })} />
        </section>
      )}
      <p className="m-0 text-xs text-ink-soft">* Shows in the finished video, not in the preview.</p>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" disabled={scenes.length < 2}
          onClick={() => scenes.forEach((s) => edit.patchScene(s.uid, () => ({ look: scene.look, adjust: scene.adjust })))}>
          Use filter and colour on all scenes
        </Button>
        <Button size="sm" variant="ghost" disabled={!touched} onClick={() => patch({ look: "", adjust: {} })}>Reset</Button>
      </div>
    </div>
  );
}

type FilterProps = { scene: Scene; project: Look | ""; looks: Partial<Record<Look, string>>; patch: (p: Partial<Scene>) => void };

function VideoFilters({ src, ...rest }: FilterProps & { src: string }) {
  const still = useVideoStill(src);
  return <Filters picture={still && still !== "failed" ? still : ""} {...rest} />;
}

/** The colour looks as tiles of the scene's own picture; the first one follows the project's look. */
function Filters({ picture, scene, project, looks, patch }: FilterProps & { picture: string }) {
  const tiles: [Look | "", string][] = [["", "Project"], ...(Object.entries(looks) as [Look, string][])];
  return (
    <div className="grid grid-cols-[repeat(auto-fill,minmax(4rem,1fr))] gap-2">
      {tiles.map(([value, label]) => {
        const on = (scene.look ?? "") === value;
        const look = value || project;
        return (
          <button key={value} type="button" aria-pressed={on} onClick={() => patch({ look: value })}
            className="grid cursor-pointer gap-1 bg-transparent p-0 text-2xs font-semibold">
            <span className={`block aspect-square w-full overflow-hidden rounded-lg border-2 ${on ? "border-ink" : "border-transparent"}`}>
              <span className="block h-full w-full bg-cover bg-center" style={{
                backgroundImage: picture ? `url("${picture}")` : SCENE_BG,
                filter: [look && LOOK_CSS[look], adjustCss(scene.adjust)].filter(Boolean).join(" ") || undefined,
              }} />
            </span>
            <span className={`truncate text-center ${on ? "text-ink" : "text-ink-soft"}`}>{label}</span>
          </button>
        );
      })}
    </div>
  );
}

function Fix({ label, hint, on, disabled, onChange }: { label: string; hint: string; on: boolean; disabled: boolean; onChange: (on: boolean) => void }) {
  return (
    <label className={`flex items-start gap-2 text-sm text-ink ${disabled ? "opacity-60" : "cursor-pointer"}`}>
      <input type="checkbox" className="mt-0.5" checked={on} disabled={disabled && !on} onChange={(e) => onChange(e.target.checked)} />
      <span>{label}<span className="block text-xs text-ink-soft">{hint}</span></span>
    </label>
  );
}
