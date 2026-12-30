"use client";

import { useEffect, useState } from "react";
import { api, fileUrl, type Scene } from "@/lib/api";
import { FileInput, Message, Segmented, Spinner } from "./ui";

type Kind = "keep" | "blur" | "color" | "picture";
const kindOf = (b: string): Kind => (!b ? "keep" : b === "blur" ? "blur" : b.startsWith("#") ? "color" : "picture");

/** Background removal: the scene's subject on a blur, a colour or a picture, with one frame of it as a sample. */
export function BackgroundPicker({ scene, footage, landscape, patch }: {
  scene: Scene; footage: string; landscape: boolean; patch: (p: Partial<Scene>) => void;
}) {
  const background = scene.background ?? "";
  const [choosing, setChoosing] = useState(false); // Picture is picked, but there's no picture yet
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const kind = choosing ? "picture" : kindOf(background);
  const choose = (k: Kind) => {
    setError("");
    setChoosing(k === "picture");
    if (k !== "picture") patch({ background: k === "keep" ? "" : k === "blur" ? "blur" : "#1e90ff" });
  };
  const upload = async (file: File) => {
    setUploading(true);
    setError("");
    try {
      patch({ background: (await api.upload(file)).media });
      setChoosing(false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setUploading(false);
    }
  };
  return (
    <div className="grid gap-2">
      <Segmented<Kind> name="scene-background-kind" size="sm" value={kind} onChange={choose} options={[
        { value: "keep", label: "Keep" }, { value: "blur", label: "Blur" }, { value: "color", label: "Colour" }, { value: "picture", label: "Picture" },
      ]} />
      {kind === "color" && (
        <label className="flex items-center gap-2 text-sm text-ink">
          <input type="color" value={background} onChange={(e) => patch({ background: e.target.value })} className="h-8 w-12 cursor-pointer rounded border border-line bg-panel" />
          Background colour
        </label>
      )}
      {kind === "picture" && (
        <FileInput id="scene-background" accept=".jpg,.jpeg,.png,.webp" file={choosing ? "" : "Your picture"} disabled={uploading}
          onFile={(f) => void upload(f)} onReject={setError} />
      )}
      {error && <Message text={error} error />}
      {background && !choosing && <Sample media={footage} start={scene.media_start ?? 0} background={background} fill={scene.layout !== "fit"} landscape={landscape} />}
    </div>
  );
}

/** The scene's first frame cut out by the render's own code, shortly after the choice settles. */
function Sample(body: { media: string; start: number; background: string; fill: boolean; landscape: boolean }) {
  const key = JSON.stringify(body);
  const [got, setGot] = useState<{ key: string; url?: string; found?: boolean; error?: string } | null>(null);
  useEffect(() => {
    let alive = true;
    const timer = window.setTimeout(() => {
      api.sceneCutout(JSON.parse(key))
        .then((m) => alive && setGot({ key, url: fileUrl(m.media), found: m.found }))
        .catch((e) => alive && setGot({ key, error: (e as Error).message }));
    }, 400);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [key]);
  const busy = got?.key !== key;
  if (!busy && got?.error) return <Message text={got.error} error />;
  return (
    <div className="grid gap-1">
      <div className="relative grid min-h-24 place-items-center overflow-hidden rounded-lg bg-media">
        {/* eslint-disable-next-line @next/next/no-img-element -- a local file served by the engine */}
        {got?.url && <img src={got.url} alt="The scene's first frame with its new background" className="max-h-72 w-full object-contain" />}
        {busy && <span className="absolute inset-0 grid place-items-center bg-black/30"><Spinner /></span>}
      </div>
      <p className="m-0 text-xs text-ink-soft" role="status">
        {busy ? "Cutting out the subject… The first time, this downloads a 176 MB model."
          : got?.found ? "The scene's first frame. Clips take a while to cut out when you render."
          : "No clear subject in this frame, so the render keeps the original background. Try another clip or start time."}
      </p>
    </div>
  );
}
