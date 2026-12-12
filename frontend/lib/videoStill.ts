import { useEffect, useState } from "react";

/**
 * One still frame of a video as a small JPEG data URL, grabbed off-screen and kept for the session. A long video's
 * scene list used to show each scene as a live <video>: 70 of them cost the preview ~15 fps in WebView2 (each is a
 * composited layer and a decoder), while a picture costs nothing.
 */
const stills = new Map<string, Promise<string>>();
const LIMIT = 4; // grabs at once: the engine serves the clips, and the preview may be playing
let running = 0;
const waiting: (() => void)[] = [];

export function videoStill(src: string, at = 0.5, height = 160): Promise<string> {
  let p = stills.get(src);
  if (!p) {
    p = (async () => {
      if (running >= LIMIT) await new Promise<void>((go) => waiting.push(go));
      running++;
      try {
        return await grab(src, at, height);
      } finally {
        running--;
        waiting.shift()?.();
      }
    })();
    stills.set(src, p);
    p.catch(() => stills.delete(src)); // a later mount may try again
  }
  return p;
}

function grab(src: string, at: number, height: number): Promise<string> {
  return new Promise((resolve, reject) => {
    const video = document.createElement("video");
    video.crossOrigin = "anonymous"; // the engine sends CORS headers, so the canvas stays readable
    video.muted = true;
    video.preload = "auto";
    const finish = (then: () => void) => {
      window.clearTimeout(timer);
      video.removeAttribute("src"); // let the decoder go now, not at garbage collection
      video.load();
      then();
    };
    const timer = window.setTimeout(() => finish(() => reject(new Error("timed out"))), 20_000);
    video.onloadedmetadata = () => {
      video.currentTime = Math.min(at, Math.max(0, video.duration - 0.05));
    };
    video.onseeked = () => {
      const canvas = document.createElement("canvas");
      canvas.height = height;
      canvas.width = Math.max(1, Math.round((height * video.videoWidth) / Math.max(1, video.videoHeight)));
      canvas.getContext("2d")?.drawImage(video, 0, 0, canvas.width, canvas.height);
      const url = canvas.toDataURL("image/jpeg", 0.8);
      finish(() => resolve(url));
    };
    video.onerror = () => finish(() => reject(new Error("can't read the clip")));
    video.src = src;
  });
}

/** The still for `src` once grabbed: a URL, null while grabbing, or "failed" (show the video instead). */
export function useVideoStill(src: string): string | null {
  const [got, setGot] = useState<{ src: string; still: string } | null>(null);
  useEffect(() => {
    let alive = true;
    videoStill(src).then(
      (still) => alive && setGot({ src, still }),
      () => alive && setGot({ src, still: "failed" }),
    );
    return () => {
      alive = false;
    };
  }, [src]);
  return got?.src === src ? got.still : null;
}
