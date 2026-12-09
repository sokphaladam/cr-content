import { useEffect, useState } from "react";
import { fileUrl } from "./api";
import { isImagePath } from "./format";

/** Whether a Short renders 16:9: most of its scenes' uploaded clips and photos are landscape (pipeline.script_aspect,
 *  the same rule; the browser reads each file's size). Stock and AI pictures don't count. */
export function useUploadsLandscape(media: string[]): boolean {
  const uploads = [...new Set(media.filter((m) => m.startsWith("uploads/")))];
  const key = uploads.join("|");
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
    void Promise.all(key ? key.split("|").map(size) : []).then((sizes) => {
      const across = sizes.filter(([w, h]) => w > h * 1.05).length;
      const tall = sizes.filter(([w, h]) => h > w * 1.05).length;
      if (live) setWide(across > tall);
    });
    return () => {
      live = false;
    };
  }, [key]);
  return wide;
}
