/** The preview's proxies (crcontent/proxies.py, docs/CR-CONTENT-NVIDIA-GPU-ACCELERATION-IMPLEMENTATION.md M3). */
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { api, type ProxyStatus } from "./api";
import type { ProxyMode, ProxySize } from "./appearance";

const POLL_MS = 1500;
const SKIP_KEY = "shorts-studio.proxy-skip"; // clips you chose to preview as they are

const listeners = new Set<() => void>();
let skipCache: string | null = null;
function skipped(): string[] {
  if (typeof localStorage === "undefined") return [];
  skipCache ??= localStorage.getItem(SKIP_KEY) ?? "[]";
  try {
    return JSON.parse(skipCache) as string[];
  } catch {
    return [];
  }
}
function setSkipped(paths: string[]) {
  skipCache = JSON.stringify(paths.slice(-500));
  localStorage.setItem(SKIP_KEY, skipCache);
  listeners.forEach((l) => l());
}
function useSkipped(src: string) {
  return useSyncExternalStore(
    (l) => (listeners.add(l), () => listeners.delete(l)),
    () => skipped().includes(src),
    () => false,
  );
}

export interface Proxy {
  file: string; // what to preview: the proxy when ready, else the original
  status: ProxyStatus | null;
  original: boolean; // you chose to preview this clip as it is
  again: () => void; // make this clip's proxy again
  setOriginal: (on: boolean) => void;
}

/** The file to preview for `src`: its proxy once one is ready (asked for, and made in the background, when `mode`
 *  wants one), else `src` itself. Only the preview uses this; drafts and renders keep the original. */
export function useProxy(src: string, mode: ProxyMode, size: ProxySize): Proxy {
  const original = useSkipped(src);
  const [got, setGot] = useState<{ src: string; status: ProxyStatus } | null>(null);
  const [round, setRound] = useState(0); // bumped by again(): ask once more
  const pending = useRef(false); // that next ask deletes the proxy first and makes a new one
  const ask = original || !src ? "off" : mode;
  useEffect(() => {
    if (!src) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const poll = () =>
      api.proxy(src, ask, size, pending.current).then(
        (status) => {
          pending.current = false;
          if (!live) return;
          setGot({ src, status });
          if (status.state === "queued" || status.state === "generating") timer = setTimeout(poll, POLL_MS);
        },
        () => live && setGot({ src, status: { state: "original" } }),
      );
    poll();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [src, ask, size, round]);
  const status = got?.src === src ? got.status : null;
  const again = useCallback(() => {
    pending.current = true;
    setRound((r) => r + 1);
  }, []);
  const setOriginal = useCallback(
    (on: boolean) => {
      const rest = skipped().filter((p) => p !== src);
      setSkipped(on ? [...rest, src] : rest);
      if (on) void api.deleteProxy(src).catch(() => {});
    },
    [src],
  );
  return { file: status?.state === "ready" && status.proxy ? status.proxy : src, status, original, again, setOriginal };
}
