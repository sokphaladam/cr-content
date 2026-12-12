import { useEffect, useState } from "react";
import { fileUrl } from "./api";
import { isImagePath } from "./format";

/** Whether a Short renders 16:9: at least half its scenes (`media`, one per scene) show a landscape upload, and more
 *  than show a portrait one (pipeline.script_aspect, the same rule; the browser reads each file's size). Stock and AI
 *  pictures don't count. */
export function useUploadsLandscape(media: string[]): boolean {
  const uploads = [...new Set(media.filter((m) => m.startsWith("uploads/")))];
  const key = uploads.join("|");
  const scenes = media.join("|"); // which scene shows which file (a file used twice counts twice)
  const [wide, setWide] = useState(false);
  useEffect(() => {
    let live = true;
    const size = (m: string) =>
      new Promise<[number, number]>((done) => {
        if (isImagePath(m)) {
          const img = new Image();
          img.onload = () => done([img.naturalWidth, img.naturalHeight]);
          img.onerror = () => done([0, 0]);
          img.src = fileUrl(m);
        } else {
          const v = document.createElement("video");
          v.preload = "metadata";
          v.onloadedmetadata = () => done([v.videoWidth, v.videoHeight]);
          v.onerror = () => done([0, 0]);
          v.src = fileUrl(m);
        }
      });
    const files = key ? key.split("|") : [];
    void Promise.all(files.map(size)).then((sizes) => {
      const shape = new Map(files.map((f, i) => {
        const [w, h] = sizes[i];
        return [f, w > h * 1.05 ? "wide" : h > w * 1.05 ? "tall" : ""] as const;
      }));
      const all = scenes ? scenes.split("|") : [];
      const across = all.filter((m) => shape.get(m) === "wide").length;
      const tall = all.filter((m) => shape.get(m) === "tall").length;
      if (live) setWide(across > tall && across * 2 >= all.length);
    });
    return () => {
      live = false;
    };
  }, [key, scenes]);
  return wide;
}
