"use client";

import { CircleAlert } from "lucide-react";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
  type CSSProperties,
} from "react";
import {
  API_BASE,
  api,
  outputUrl,
  type Aspect,
  type DraftSummary,
  type Job,
  type Lang,
  type LongPackage,
  type MusicVideoSettings,
  type Options,
  type SongScript,
  type VideoDetail,
  type VideoSummary,
} from "@/lib/api";
import { CreateForm } from "@/components/CreateForm";
import { DirectorPlanPanel } from "@/components/DirectorPlanPanel";
import { Library, type LibraryTab } from "@/components/Library";
import {
  ExportCards,
  PreviewPane,
  settingsOf,
  type PreviewView,
} from "@/components/PreviewPane";
import type { ItemRef } from "@/components/LivePreview";
import { LyricsTiming } from "@/components/LyricsTiming";
import { NavRail, type AppView } from "@/components/NavRail";
import { Settings } from "@/components/Settings";
import { LyricVideo } from "@/components/LyricVideo";
import { SongEditor } from "@/components/SongEditor";
import {
  Storyboard,
  draftVoice,
  toDraft,
  toDraftData,
  type Draft,
  type SaveState,
} from "@/components/Storyboard";
import { TopBar } from "@/components/TopBar";
import { UpdateNotice } from "@/components/UpdateNotice";
import { Button, Drawer, ResizeHandle, ToastProvider, useToast } from "@/components/ui";
import { usePaneWidth } from "@/lib/appearance";
import { useCatalog } from "@/components/ClipInspector";
import { otherScene, roomOf, separateWords, switchLang, textKeysOf } from "@/lib/bilingual";
import { touched } from "@/lib/clips";
import { DraftHistory } from "@/lib/draftHistory";
import { useDraftTimeline, usePlayheadScene, type Voiced } from "@/lib/useDraftTimeline";
import { useUploadsLandscape } from "@/lib/useUploadShape";

const AUTOSAVE_MS = 800;

/** Retry a few times: the engine may be (re)starting when the page loads. */
async function withRetry<T>(fn: () => Promise<T>, tries = 4): Promise<T> {
  for (let i = 1; ; i++) {
    try {
      return await fn();
    } catch (e) {
      if (i >= tries) throw e;
      await new Promise((r) => setTimeout(r, 1000 * Math.min(i, 3)));
    }
  }
}

export default function Page() {
  return (
    <ToastProvider>
      <Studio />
    </ToastProvider>
  );
}

/** A long video's state for the editor from its draft (voices by scene uid, what's still being made). */
function longState(name: string, d: Awaited<ReturnType<typeof api.longDraft>>, scenes: Draft["scenes"], jobId?: string) {
  const uidOf = new Map(scenes.map((s) => [s.source_n, s.uid]));
  const voices = Object.fromEntries(
    d.script.scenes.flatMap((s, k) => {
      const uid = uidOf.get(s.source_n);
      return uid && d.voices[k] ? [[uid, { ...d.voices[k]!, narration: s.narration }]] : [];
    }),
  );
  const waiting = d.waiting;
  return {
    name, title: d.title, pair: d.pair ?? null, voices, pad: d.pad, pkg: d.package, building: d.building, jobId, stopped: d.stopped,
    waiting: waiting ? { voice: waiting.voice.length, footage: waiting.footage.length, total: d.script.scenes.length } : null,
    // stopped part way: its scenes are voiced by finishing the video, not one by one here
    wait: d.stopped
      ? d.script.scenes.flatMap((s, k) => (!d.voices[k] && s.source_n !== undefined && uidOf.get(s.source_n)) || [])
      : (waiting?.voice ?? []).flatMap((n) => uidOf.get(n) ?? []),
  };
}

function Studio() {
  const toast = useToast();
  const [options, setOptions] = useState<Options | null>(null);
  const [engineError, setEngineError] = useState("");
  const [videos, setVideos] = useState<VideoSummary[] | null>(null);
  const [drafts, setDrafts] = useState<DraftSummary[] | null>(null);
  const [libraryTab, setLibraryTab] = useState<LibraryTab>("drafts");
  const [draft, setDraftState] = useState<Draft | null>(null);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  // a long (16:9) video job open in the editor: its own voiceovers play; edits aren't saved or rendered (plan phase 1)
  // building: Create Video is still making it (waiting: scenes without a voiceover / footage yet); wait: their uids
  const [longVideo, setLongVideo] = useState<{
    name: string; title: string; pair: { name: string; lang: Lang } | null; voices: Record<string, Omit<Voiced, "sig">>; pad: number; pkg: LongPackage | null;
    building: boolean; waiting: { voice: number; footage: number; total: number } | null; wait: string[]; jobId?: string; stopped?: string;
  } | null>(null);
  // a Short of landscape uploads (a screen recording) renders 16:9, so its preview is wide too; a channel's stays 9:16
  const uploadsWide = useUploadsLandscape(draft?.scenes.map((s) => s.media) ?? []);
  const landscape = !!longVideo || (uploadsWide && !draft?.channel);
  const longVideoRef = useRef(longVideo);
  const longNotes = useRef(""); // what the last save of a long video couldn't use (said once, not on every save)
  const saveError = useRef(""); // the last save's error, shown once
  useEffect(() => {
    longVideoRef.current = longVideo;
  }, [longVideo]);
  const [activeUid, setActiveUid] = useState<string | null>(null);
  // a B-roll / text clip of a scene, selected in the timeline or the preview (null: the scene itself)
  const [activeItem, setActiveItem] = useState<ItemRef | null>(null);
  // a graphic / sound clip on the timeline (M4); selecting a scene or a scene's clip clears it
  const [activeClip, setActiveClip] = useState<string | null>(null);
  const [selectedVideo, setSelectedVideo] = useState<string | null>(null);
  const [detail, setDetail] = useState<VideoDetail | null>(null);
  const [previewView, setPreviewView] = useState<PreviewView>("scene");
  const [job, setJob] = useState<Job | null>(null);
  const [jobTitle, setJobTitle] = useState("");
  const [libraryOpen, setLibraryOpen] = useState(false); // slide-over below laptop width
  const [libraryHidden, setLibraryHidden] = useState(false); // collapsed from the rail at laptop width and up
  // the draft editor uses the whole width: its library column only shows when opened from the rail
  const [libraryInEditor, setLibraryInEditor] = useState(false);
  // the library and preview panes can be dragged wider or narrower; the widths are remembered
  const libraryPane = usePaneWidth("library", 288, 240, 440);
  const previewPane = usePaneWidth("preview", 340, 300, 560);
  const [view, setView] = useState<AppView>("studio");
  const [showPlan, setShowPlan] = useState(false); // a long video's Director Plan instead of its storyboard page
  const [previewOpen, setPreviewOpen] = useState(false);
  // Song being edited (not autosaved; composing writes song.json into its output folder)
  const [song, setSongState] = useState<{
    song: SongScript;
    lang: Lang;
    topic: string;
  } | null>(null);
  const setSong = useCallback(
    (update: (s: SongScript) => SongScript) =>
      setSongState((cur) => (cur ? { ...cur, song: update(cur.song) } : cur)),
    [],
  );
  // Song whose lyric timing is open in the editor (its output folder); the version remounts it after a re-sync.
  // It keeps its own copy of the song's details so the preview can show a rendered version meanwhile.
  const [timing, setTiming] = useState<{
    name: string;
    version: number;
    title: string;
    lang: Lang;
    aspect: Aspect;
    sections: string[];
    settings: MusicVideoSettings;
  } | null>(null);
  const poll = useRef<ReturnType<typeof setTimeout> | null>(null);

  // the open draft as a playable timeline, shared by the transcript editor and the live preview
  const takes = useState<Record<string, Voiced>>({});
  const { voice: draftVoiceName, rate: draftRate } =
    draft && options ? draftVoice(draft, options) : { voice: "", rate: "" };
  const timeline = useDraftTimeline(
    draft?.scenes ?? null,
    draftVoiceName,
    draftRate,
    longVideo,
    { takes, cutPauses: draft?.cut_pauses },
  );
  // a two-language draft's other language, voiced once the open one is: its rows on the timeline, and its timing
  const alt = draft?.alt ?? null;
  // a long video's other language is a video of its own: read from it, never voiced from here
  const pairName = longVideo?.pair?.name ?? null;
  const [pairView, setPairView] = useState<{ name: string; draft: Draft; long: ReturnType<typeof longState> } | null>(null);
  const pair = pairView && pairView.name === pairName ? pairView : null;
  const rendered = job?.status === "done"; // a render voices what was edited: read it again
  useEffect(() => {
    if (!pairName) return;
    let stop = false;
    let timer = 0;
    const read = async () => {
      try {
        const d = await api.longDraft(pairName);
        if (stop) return;
        const opened = toDraft(d.script, d.lang, d.title, { id: pairName, voice: d.voice, rate: d.rate, music: d.music });
        const long = longState(pairName, d, opened.scenes);
        setPairView({ name: pairName, draft: opened, long: { ...long, wait: opened.scenes.map((s) => s.uid) } });
        if (d.building && !d.stopped) timer = window.setTimeout(read, 5000);
      } catch {
        if (!stop) timer = window.setTimeout(read, 5000); // the engine is busy for a moment: try again
      }
    };
    void read();
    return () => {
      stop = true;
      window.clearTimeout(timer);
    };
  }, [pairName, rendered]);
  const shownAlt = alt ?? pair?.draft ?? null;
  const altVoice = shownAlt && options ? draftVoice(shownAlt, options) : { voice: "", rate: "" };
  const draftScenes = draft?.scenes;
  const altScenes = useMemo(() => {
    if (!draftScenes) return null;
    if (alt) return draftScenes.map(otherScene);
    if (!pair) return null;
    const byN = new Map(pair.draft.scenes.map((s) => [s.source_n, s])); // in the open one's order
    const found = draftScenes.flatMap((s) => byN.get(s.source_n) ?? []);
    return found.length === draftScenes.length ? found : null;
  }, [alt, pair, draftScenes]);
  const altTimeline = useDraftTimeline(altScenes, altVoice.voice, altVoice.rate, pair?.long ?? null, { takes, voicesOnly: true, cutPauses: draft?.cut_pauses });
  const activateAlt = altTimeline.activate;
  const mainVoiced = timeline.segments.every((s) => s.length > 0 || !s.scene.narration.trim());
  const altVoiced = altTimeline.segments.every((s) => s.length > 0 || !s.scene.narration.trim());
  useEffect(() => {
    if (alt && timeline.active && !timeline.loading && (mainVoiced || timeline.error)) activateAlt();
  }, [alt, timeline.active, timeline.loading, timeline.error, mainVoiced, activateAlt]);
  const catalog = useCatalog();
  const other = useMemo(
    () =>
      draft?.alt && catalog
        ? {
            // shortcut: without both voices nothing moves (that timing sticks); re-time on the next switch if it ever matters
            draft: switchLang(draft, timeline.segments, mainVoiced && altVoiced ? altTimeline.segments : timeline.segments, textKeysOf(catalog), roomOf(catalog)),
            segments: altTimeline.segments,
            ready: mainVoiced && altVoiced, // before that, when its clips play isn't known
            status: altTimeline.voiceStatus,
            error: timeline.error ?? altTimeline.error,
          }
        : pair && altScenes
          ? { draft: { ...pair.draft, scenes: altScenes }, segments: altTimeline.segments, ready: !pair.long.building, status: "", error: pair.long.stopped ?? null }
          : null,
    [draft, pair, altScenes, catalog, timeline.segments, timeline.error, altTimeline.segments, altTimeline.voiceStatus, altTimeline.error, mainVoiced, altVoiced],
  );
  // while it plays, the scene being played is the one highlighted in the storyboard
  const sceneAt = usePlayheadScene(timeline);
  const playheadUid = timeline.playing ? (draft?.scenes[sceneAt]?.uid ?? null) : null;
  useEffect(() => {
    if (playheadUid) setActiveUid(playheadUid);
  }, [playheadUid]);
  /** Select a scene's B-roll / text clip: its scene becomes the active one and the inspector shows it; `seek` also
   *  moves the playhead to where the clip starts (not when it was picked on the preview, where it already shows). */
  function selectItem(item: ItemRef, seek: boolean) {
    setActiveUid(item.uid);
    setActiveItem(item);
    setActiveClip(null);
    setPreviewView("scene");
    const seg = timeline.segments.find((g) => g.scene.uid === item.uid);
    const clip = draft?.scenes.find((s) => s.uid === item.uid)?.[item.list]?.[item.k];
    if (seek && seg && clip) timeline.seekTime(seg.start + Math.min(clip.at + 0.05, Math.max(seg.length - 0.05, 0)));
  }

  /** Select a graphic / sound clip; `seek` also moves the playhead to where it starts. */
  function selectClip(id: string, seek: boolean) {
    setActiveClip(id);
    setActiveItem(null);
    setPreviewView("scene");
    const clip = draft?.clips.find((c) => c.id === id);
    if (seek && clip) timeline.seekTime(clip.start + 0.01);
  }

  // Autosave bookkeeping. Saves run one after another so a burst of edits can't create duplicate drafts.
  const draftId = useRef<string | null>(null);
  const lastSaved = useRef<string>(""); // serialized content last written to disk
  const saveQueue = useRef<Promise<void>>(Promise.resolve());
  const currentDraft = useRef<Draft | null>(null);
  useEffect(() => {
    currentDraft.current = draft;
  }, [draft]);

  // undo/redo of draft edits (saving the new id after a first save isn't an edit, so it goes around this)
  const [history] = useState(() => new DraftHistory<Draft>());
  const historyFlags = useSyncExternalStore(
    history.subscribe,
    history.flags,
    () => "00",
  );
  const setDraft = useCallback(
    (update: (d: Draft) => Draft) =>
      setDraftState((d) => {
        if (!d) return d;
        const next = update(d);
        // a long video in two languages: both need the same scenes, so none is added, split or deleted in one of them
        const numbers = (x: Draft) => x.scenes.map((s) => s.source_n ?? "new").sort().join();
        if (longVideoRef.current?.pair && next.scenes !== d.scenes && numbers(next) !== numbers(d)) {
          queueMicrotask(() => toast("This video has two languages, and both need the same scenes. Unlink the languages first (the button beside EN | ខ្មែរ).", "error"));
          return d;
        }
        if (next !== d) history.record(d);
        return next;
      }),
    [history, toast],
  );
  const step = useCallback(
    (dir: "undo" | "redo") => {
      const cur = currentDraft.current;
      const to =
        cur && (dir === "undo" ? history.undo(cur) : history.redo(cur));
      if (cur && to) setDraftState({ ...to, id: cur.id });
    },
    [history],
  );
  // Ctrl+Z / Ctrl+Shift+Z / Ctrl+Y, except in text fields, which undo their own typing
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || !currentDraft.current) return;
      const el = e.target as HTMLElement | null;
      if (
        el &&
        (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName))
      )
        return;
      const key = e.key.toLowerCase();
      if (key === "z" || key === "y") {
        e.preventDefault();
        step(key === "y" || e.shiftKey ? "redo" : "undo");
      }
    };
    window.addEventListener("keydown", onKey);
    // a drag (caption, text, timeline) is one step however many edits it made
    const seal = () => history.seal();
    // a shortcut (split, duplicate, delete, nudge) is a step of its own; typing in a field still groups
    const sealKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      if (!el || !(el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName))) history.seal();
    };
    window.addEventListener("pointerup", seal);
    window.addEventListener("keyup", sealKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("pointerup", seal);
      window.removeEventListener("keyup", sealKey);
    };
  }, [step, history]);

  const loadVideos = useCallback(async () => {
    try {
      setVideos(await withRetry(api.videos));
    } catch {
      setVideos([]);
    }
  }, []);
  const loadDrafts = useCallback(async () => {
    try {
      const apiDrafts = await withRetry(api.drafts);
      setDrafts(apiDrafts);
    } catch {
      setDrafts([]);
    }
  }, []);

  // after keys change in Settings: the "connected" checks in the editors read these
  const reloadOptions = useCallback(() => {
    api
      .options()
      .then(setOptions)
      .catch(() => {});
  }, []);

  useEffect(() => {
    // The engine may still be starting (the desktop app launches it alongside the window), so wait for it first.
    withRetry(api.options, 12)
      .then((o) => {
        setOptions(o);
        void loadVideos();
        void loadDrafts();
      })
      .catch((e: Error) => {
        setEngineError(e.message);
        setVideos([]);
        setDrafts([]);
      });
    return () => {
      if (poll.current) clearTimeout(poll.current);
    };
  }, [loadVideos, loadDrafts]);

  // The storyboard page (an iframe from the engine) started its render: show its progress here too.
  // No deps: re-subscribed each render so it always calls the current watch().
  useEffect(() => {
    const onMessage = (e: MessageEvent) => {
      if (e.origin !== new URL(API_BASE).origin || e.data?.type !== "storyboard-render") return;
      const { id, job: name, kind } = e.data as { id: string; job: string; kind?: "short" };
      const title = videos?.find((v) => v.name === name)?.title ?? name;
      setJobTitle(title);
      setJob({ id, kind: kind ?? "long_video", status: "queued", step: 5, log: [], title });
      setPreviewOpen(true);
      watch(id);
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  });

  // Desktop app: the native "Save as" dialog reports how each download went.
  useEffect(() => {
    const onDownload = (e: Event) => {
      const { success, name } = (
        e as CustomEvent<{ success: boolean; name: string | null }>
      ).detail;
      if (success) toast(name ? `Saved ${name}` : "Download saved", "success");
      else toast("Download failed. Try again.", "error");
    };
    window.addEventListener("desktop-download", onDownload);
    return () => window.removeEventListener("desktop-download", onDownload);
  }, [toast]);

  /** Queue a save of `body`. Runs after earlier saves so ids are never created twice. */
  const enqueueSave = useCallback(
    (body: string) => {
      const forId = draftId.current;
      const long = longVideoRef.current;
      saveQueue.current = saveQueue.current.then(async () => {
        if (body === lastSaved.current || draftId.current !== forId) return; // unchanged, or user switched drafts
        setSaveState("saving");
        try {
          const data = JSON.parse(body);
          if (long) {
            if (longVideoRef.current?.building) {
              setSaveState("idle"); // still being made: edits are saved once it's done (the draft keeps them)
              return;
            }
            // a long video isn't a Shorts draft: its edits go back into its own job
            const { notes, split } = await api.saveLongDraft(long.name, data.script.scenes, data.script.clips ?? [], data.script.tracks ?? {},
              { voice: data.voice, rate: data.rate, music: data.music }, data.script.captions, data.script.facts,
              { caption: data.script.caption, hashtags: data.script.hashtags, sources: data.script.sources ?? "", pinned_comment: data.script.pinned_comment ?? "" });
            if (split && Object.keys(split).length) {
              // a split scene's later pieces are scenes of their own now: they take the numbers the job gave them, so
              // the next save edits those scenes instead of splitting the first one again (not an edit: no undo step)
              setDraftState((x) => {
                if (!x || longVideoRef.current?.name !== long.name) return x;
                const seen = new Map<number, number>();
                return {
                  ...x,
                  scenes: x.scenes.map((sc) => {
                    const fresh = sc.source_n != null ? split[sc.source_n] : undefined;
                    if (!fresh) return sc;
                    const k = seen.get(sc.source_n!) ?? 0;
                    seen.set(sc.source_n!, k + 1);
                    return k > 0 && fresh[k - 1] ? { ...sc, source_n: fresh[k - 1] } : sc;
                  }),
                };
              });
            }
            const said = notes.join("\n");
            if (said && said !== longNotes.current) toast(said, "info");
            longNotes.current = said;
            lastSaved.current = body;
            setSaveState("saved");
            saveError.current = "";
            return;
          }
          if (forId) {
            await api.saveDraft(forId, data);
          } else {
            const { id } = await api.createDraft(data);
            draftId.current = id;
            setDraftState((d) => (d && d.id === null ? { ...d, id } : d));
          }
          lastSaved.current = body;
          setSaveState("saved");
          saveError.current = "";
          void loadDrafts();
        } catch (e) {
          setSaveState("error");
          // the engine's reason (rendering, still getting footage, ...), said once: "not saved" alone reads as a crash
          const why = (e as Error).message;
          if (why && why !== saveError.current) toast(`Not saved: ${why}`, "error");
          saveError.current = why;
        }
      });
      return saveQueue.current;
    },
    [loadDrafts, toast],
  );

  /** Save pending edits right away (before leaving the current draft). */
  const flush = useCallback(() => {
    const d = currentDraft.current;
    if (!d) return Promise.resolve();
    const body = JSON.stringify(toDraftData(d));
    return body === lastSaved.current ? saveQueue.current : enqueueSave(body);
  }, [enqueueSave]);

  // Autosave: write the draft to drafts/<id>/draft.json shortly after each change.
  useEffect(() => {
    if (!draft) return;
    const body = JSON.stringify(toDraftData(draft));
    if (body === lastSaved.current) return;
    const timer = setTimeout(() => enqueueSave(body), AUTOSAVE_MS);
    return () => clearTimeout(timer);
  }, [draft, enqueueSave]);

  /** Put a draft in the editor (saving the previous one first). `persisted` = this content is already on disk. */
  const openDraft = useCallback(
    async (d: Draft, persisted: boolean) => {
      await flush();
      setLongVideo(null);
      longVideoRef.current = null;
      draftId.current = d.id;
      lastSaved.current = persisted ? JSON.stringify(toDraftData(d)) : "";
      setSaveState("idle");
      setActiveUid(d.scenes[0]?.uid ?? null);
      history.reset();
      setDraftState(separateWords(d, textKeysOf(catalog), roomOf(catalog))); // graphics made before both languages had their own words
      setLibraryOpen(false);
    },
    [flush, history, catalog],
  );

  const closeDraft = useCallback(async () => {
    await flush();
    setLongVideo(null);
    longVideoRef.current = null;
    draftId.current = null;
    history.reset();
    setDraftState(null);
    setActiveUid(null);
  }, [flush, history]);

  /** Open a song's lyric timing editor; `reload` remounts it with fresh timing (after a sync). */
  async function openTiming(name: string, reload = false) {
    const d = await api.video(name);
    await closeDraft();
    setSongState(null);
    setTiming((t) => ({
      name,
      version: t?.name === name ? t.version + (reload ? 1 : 0) : 0,
      title: d.title,
      lang: d.lang,
      aspect: d.aspect,
      sections: d.song?.sections.map((s) => s.name) ?? [],
      settings: settingsOf(d),
    }));
    return d;
  }

  async function selectVideo(name: string | null, openScript: boolean) {
    setSelectedVideo(name);
    if (!name) {
      setDetail(null);
      return;
    }
    try {
      const d = await api.video(name);
      setDetail(d);
      setPreviewView("video");
      // Editing a rendered video's script starts a new draft on the first change; the video stays as it is.
      if (openScript && d.script) {
        setSongState(null);
        await openDraft(toDraft(d.script, d.lang, ""), true);
      }
      // Your own song opens in the lyric timing editor; a composed song in the song editor (composing again
      // makes a new output folder). A music video keeps whatever is open: its song is one click away.
      const isSong = d.kind === "song" && !!d.song;
      if (openScript && isSong && d.source === "upload") {
        await openTiming(d.name);
      } else if (openScript && d.kind !== "music_video") {
        setTiming(null);
      }
      // a long video's storyboard opens in the middle, in place of whatever was being edited
      if (openScript && (d.kind === "long_video" || d.kind === "short")) {
        setSongState(null);
        await closeDraft();
      }
      if (openScript && d.song && d.kind === "song" && d.source !== "upload") {
        await closeDraft();
        setSongState({ song: d.song, lang: d.lang, topic: "" });
      }
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }

  async function selectDraft(id: string) {
    try {
      const d = await api.draft(id);
      setSongState(null);
      setTiming(null);
      await openDraft(
        toDraft(d.script, d.lang, d.topic, {
          id,
          voice: d.voice,
          rate: d.rate,
          music: d.music,
          alt: d.alt,
        }),
        true,
      );
      setSelectedVideo(null);
      setDetail(null);
      setPreviewView("scene");
    } catch (e) {
      toast((e as Error).message, "error");
      void loadDrafts();
    }
  }

  /** Open a long video job in the editor; one still being made fills in as its voiceover and footage arrive. */
  async function openLongVideo(name: string, jobId?: string) {
    try {
      const d = await api.longDraft(name);
      const opened = toDraft(d.script, d.lang, d.title, { id: name, voice: d.voice, rate: d.rate, music: d.music });
      setSongState(null);
      setTiming(null);
      await openDraft(opened, true); // persisted: nothing to autosave
      const long = longState(name, d, opened.scenes, jobId);
      longVideoRef.current = long;
      longNotes.current = "";
      setLongVideo(long);
      setPreviewView("scene");
      if (d.stopped) toast(d.stopped, "error");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }

  /** Carry on making a long video that stopped part way; the editor fills in as it goes. */
  async function finishLongVideo(name: string) {
    try {
      await flush();
      const { id } = await api.finishLong(name);
      await openLongVideo(name, id);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }

  // a long video still being made: its voiceover and footage arrive scene by scene; put them in without touching
  // what was edited meanwhile (text, order, cuts), then save once it's done
  const building = longVideo?.building ? longVideo.name : null;
  useEffect(() => {
    if (!building) return;
    let stop = false;
    let timer = 0;
    const tick = async () => {
      if (stop) return;
      try {
        const d = await api.longDraft(building);
        const cur = currentDraft.current;
        if (stop || !cur || longVideoRef.current?.name !== building) return;
        const fresh = new Map(d.script.scenes.map((s) => [s.source_n, s]));
        const scenes = cur.scenes.map((s) => {
          const f = fresh.get(s.source_n);
          if (!f) return s;
          return {
            ...s,
            ...(!s.media && f.media && { media: f.media, broll: f.broll, speed: f.speed, media_start: f.media_start }),
            ...(!s.narration.trim() && s.seconds !== undefined && f.seconds !== undefined && { seconds: f.seconds }),
            ...(f.chapter && { chapter: f.chapter }),
          };
        });
        // not an edit: no undo step. Once it's made, the graphics and sounds the engine put on its timeline come in too:
        // without them the next save would write an empty timeline over them
        const made = d.building || d.stopped ? null : d.script;
        setDraftState((x) => (x && x.id === building
          ? { ...x, scenes, ...(made && { clips: [...(made.clips ?? []), ...x.clips], captions: made.captions ? { ...x.captions, ...made.captions } : x.captions }) }
          : x));
        const job = longVideoRef.current?.jobId;
        const next = longState(building, d, scenes, job);
        longVideoRef.current = next;
        setLongVideo(next);
        if (!d.building) {
          if (d.stopped) toast(d.stopped, "error");
          else toast("Your video is ready to edit: every scene has its voiceover and footage.", "success");
          void loadVideos();
          return;
        }
        if (job) {
          const j = await api.job(job);
          if (j.status === "error") {
            toast(j.error ?? "Making the video failed.", "error");
            return;
          }
        }
      } catch {
        // the engine is busy for a moment: try again
      }
      if (!stop) timer = window.setTimeout(tick, 2500);
    };
    timer = window.setTimeout(tick, 1500);
    return () => {
      stop = true;
      window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one poll per video being made
  }, [building]);

  /** Create Video made a long video: open it in the editor as soon as its script is read (the progress shows until then). */
  function openWhenStarted(jobId: string) {
    const tick = async () => {
      try {
        const j = await api.job(jobId);
        if (j.source) {
          setJob(null);
          await loadVideos();
          await openLongVideo(j.source, jobId);
          return;
        }
        setJob(j);
        if (j.status === "error") {
          toast(j.error ?? "Making the video failed.", "error");
          return;
        }
      } catch {
        // try again
      }
      window.setTimeout(tick, 1000);
    };
    void tick();
  }

  /** Deletes a script draft: the open one by default, or any draft from the library. */
  async function deleteDraft(id = draftId.current) {
    if (!id || (longVideoRef.current && id === draftId.current)) return; // a long video is deleted from the library
    const open = id === draftId.current;
    if (open) await saveQueue.current; // let any in-flight save finish first
    try {
      await api.deleteDraft(id);
      toast("Draft deleted");
    } catch (e) {
      toast((e as Error).message, "error");
      if (!open) return;
    }
    if (open) {
      draftId.current = null;
      lastSaved.current = "";
      setDraftState(null);
    }
    void loadDrafts();
  }

  /** Copies a script draft (with its latest edits, if it's open) and opens the copy. */
  async function duplicateDraft(id: string) {
    try {
      if (id === draftId.current) await flush();
      const d = await api.draft(id);
      const { id: copy } = await api.createDraft({
        script: {
          ...d.script,
          title: `${d.script.title || "Untitled draft"} (copy)`,
        },
        lang: d.lang,
        topic: d.topic,
        voice: d.voice,
        rate: d.rate,
        music: d.music,
        alt: d.alt,
      });
      await loadDrafts();
      setView("studio");
      await selectDraft(copy);
      toast("Draft duplicated", "success");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }

  /** Deletes a rendered video or a song (a song's music videos stay in Videos). */
  async function deleteVideo(name: string, isSong = detail?.kind === "song") {
    try {
      await api.deleteVideo(name);
    } catch (e) {
      toast((e as Error).message, "error");
      return;
    }
    toast(
      isSong
        ? "Song deleted. Its music videos are still in Videos."
        : "Video deleted",
    );
    if (timing?.name === name) setTiming(null);
    if (isSong && detail?.name === name) setSongState(null);
    if (selectedVideo === name || detail?.name === name)
      await selectVideo(null, false);
    await Promise.all([loadVideos(), loadDrafts()]);
  }

  /** Follow a job; `then`: jobs queued behind it, followed one after another. */
  function watch(id: string, then: string[] = []) {
    const next = () => then.length > 0 && watch(then[0], then.slice(1));
    const tick = async () => {
      try {
        const j = await api.job(id);
        setJob(j);
        if (j.status === "done") {
          toast(
            j.kind === "song"
              ? "Song ready. Make a music video from it, or edit the lyrics and compose again."
              : j.kind === "song_video"
                ? "Music video ready."
                : j.kind === "excel"
                  ? `${j.summary ?? "Videos ready"}. They're in Videos; each episode is also a draft.`
                  : j.kind === "lyrics_sync"
                    ? "Lyrics synced. Play the song to check the timing, then make the music video."
                    : j.kind === "long_video" && j.step < 7 // steps 1-5 make the storyboard, 6-7 render it
                      ? "Storyboard ready. Check every scene, swap what's wrong, then approve it to render."
                      : j.kind === "long_video"
                        ? "Long video ready. The chapters, captions and credits are in its folder."
                      : j.kind === "short" && j.step < 7 // steps 1-5 make the pre-flight report, 6-7 render it
                        ? `${j.summary ?? "Pre-flight report ready"}. Check the hook score and the storyboard, then approve it to render.`
                      : j.kind === "short"
                        ? "Short ready. Its cover, metadata and pinned comment are in its folder."
                      : "Video ready. Your draft is still saved, so you can render another version.",
            "success",
          );
          await Promise.all([loadVideos(), loadDrafts()]);
          await selectVideo(j.video ?? null, false);
          if (j.kind === "lyrics_sync" && j.video) {
            await openTiming(j.video, true);
            setLibraryTab("drafts");
            setJob(null);
          }
          next();
          return;
        }
        if (j.status === "error" && j.cancelled) {
          toast(j.error ?? "Stopped.");
          next();
          return;
        }
        if (j.status === "error") {
          toast(
            `${j.kind === "song" ? "Composing" : j.kind === "lyrics_sync" ? "Lyric sync" : "Rendering"} failed: ${j.error ?? "unknown error"}`,
            "error",
          );
          if (j.kind === "lyrics_sync" && j.video) {
            // the song was saved; open it so the timing can be fixed by hand or synced again
            await Promise.all([loadVideos(), loadDrafts()]);
            await selectVideo(j.video, false);
            await openTiming(j.video, true);
          }
          // keep the song editor/preview usable after a failed music-video render
          if (j.kind === "song_video") setJob(null);
          next();
          return;
        }
      } catch (e) {
        setJob((j) =>
          j ? { ...j, status: "error", error: (e as Error).message } : j,
        );
        return;
      }
      poll.current = setTimeout(tick, 1000);
    };
    void tick();
  }

  async function startNew() {
    setView("studio");
    await closeDraft();
    setSongState(null);
    setTiming(null);
    void selectVideo(null, false);
    setLibraryOpen(false);
  }

  const rendering =
    job !== null && (job.status === "queued" || job.status === "running");
  const activeIndex = draft
    ? Math.max(
        0,
        draft.scenes.findIndex((s) => s.uid === activeUid),
      )
    : 0;
  const activeScene = draft ? (draft.scenes[activeIndex] ?? null) : null;
  // The lyric timing editor has its own player, monitor and music video options: the preview pane would only repeat
  // them (and play the song a second time), so it shows only while a job is running or has failed.
  const timingOpen = !draft && !song && !!timing;
  const hasPreview = timingOpen
    ? rendering || job?.status === "error"
    : !!draft ||
      !!song ||
      rendering ||
      job?.status === "error" ||
      !!detail?.video ||
      !!detail?.audio;
  // Script to Video: its storyboard (the engine's page, where footage is swapped and the render approved) fills the middle
  // Shorts Mode: its pre-flight report (the engine's page, where the render is approved) fills the middle the same way
  const storyboard =
    !draft && !song && !timing && (detail?.kind === "long_video" || detail?.kind === "short") ? detail : null;

  const library = (
    <Library
      tab={libraryTab}
      onTab={setLibraryTab}
      drafts={drafts}
      videos={videos}
      selectedDraft={
        draft?.id ??
        timing?.name ??
        (detail?.kind === "song" ? detail.name : null)
      }
      selectedVideo={selectedVideo}
      onSelectDraft={(id) => {
        setView("studio");
        void selectDraft(id);
      }}
      onOpenLong={(name) => {
        setView("studio");
        setLibraryOpen(false);
        setSelectedVideo(null);
        setDetail(null);
        void openLongVideo(name);
      }}
      onSelectSong={(name) => {
        setView("studio");
        setLibraryOpen(false);
        void selectVideo(name, true);
      }}
      onSelectVideo={(name) => {
        setView("studio");
        setLibraryOpen(false);
        void selectVideo(name, true);
      }}
      onDuplicateDraft={(id) => void duplicateDraft(id)}
      onDeleteDraft={(id) => deleteDraft(id)}
      onDeleteVideo={(name, isSong) => deleteVideo(name, isSong)}
      onNew={startNew}
    />
  );

  const editing = !!draft && !!options && view === "studio";
  const sidePreview = hasPreview && !editing; // the draft editor has its own player in the middle
  const showLibrary = editing ? libraryInEditor : !libraryHidden;
  const renderPreview = (variant: "full" | "stage") => (
    <PreviewPane
      variant={variant}
      live={
        draft
          ? {
              timeline,
              landscape,
              music: draft.music || (options?.music.length ? "" : "none"),
              options,
              edit: {
                captions: draft.captions,
                look: draft.look,
                motion: draft.motion,
                longPackage: longVideo?.pkg ?? null,
                landscape,
                building: !!longVideo?.building,
                setCaptions: (patch) =>
                  setDraft((d) => ({
                    ...d,
                    captions: { ...d.captions, ...patch },
                  })),
                patchScene: (uid, patch) =>
                  setDraft((d) => ({
                    ...d,
                    scenes: d.scenes.map((s) =>
                      s.uid === uid ? { ...s, ...patch(s) } : s,
                    ),
                  })),
                selected: activeItem,
                onSelect: (item) => selectItem(item, false),
                clips: draft.clips,
                tracks: draft.tracks,
                host: draft.host,
                patchHost: (patch) => setDraft((d) => (d.host ? { ...d, host: { ...d.host, ...patch } } : d)),
                selectedClip: activeClip,
                onSelectClip: (id) => selectClip(id, false),
                patchClip: (id, patch) =>
                  setDraft((d) => ({ ...d, clips: d.clips.map((c) => (c.id === id ? touched({ ...c, ...patch }) : c)) })),
              },
            }
          : null
      }
      scene={activeScene}
      sceneIndex={activeIndex}
      sceneCount={draft?.scenes.length ?? 0}
      lang={draft?.lang ?? "en"}
      rendering={rendering}
      job={job}
      jobTitle={jobTitle}
      detail={detail}
      view={previewView}
      onView={setPreviewView}
      onThumbnail={(summary) => {
        setDetail((d) =>
          d && d.name === summary.name ? { ...d, ...summary } : d,
        );
        setVideos(
          (vs) => vs?.map((v) => (v.name === summary.name ? summary : v)) ?? vs,
        );
      }}
      onOpenTiming={async (name) => {
        try {
          await openTiming(name);
          setPreviewOpen(false);
        } catch (e) {
          toast((e as Error).message, "error");
        }
      }}
      onSelectVideo={(name) => void selectVideo(name, false)}
      onVideosChanged={loadVideos}
      onOpenSettings={() => {
        setPreviewOpen(false);
        setView("settings");
      }}
      onMakeMusicVideo={async (name, settings) => {
        try {
          const { id } = await api.musicVideo(name, settings);
          setJobTitle(detail?.title ?? name);
          setJob({
            id,
            kind: "song_video",
            status: "queued",
            step: 0,
            log: [],
            title: detail?.title ?? name,
          });
          setPreviewOpen(true);
          watch(id);
        } catch (e) {
          toast((e as Error).message, "error");
        }
      }}
      onDeleteVideo={deleteVideo}
    />
  );
  const preview = renderPreview("full");
  // the rendered video's export cards, in the draft editor's inspector
  const exportDetail =
    detail?.video && detail.kind !== "song" && detail.kind !== "music_video"
      ? detail
      : null;

  return (
    <div className="flex h-dvh overflow-hidden">
      <UpdateNotice />
      <div className="hidden shrink-0 lg:block">
        <NavRail
          view={view}
          libraryOpen={showLibrary}
          options={options}
          onNew={startNew}
          onLibrary={() => {
            if (view !== "studio") {
              setView("studio");
              setLibraryHidden(false);
            } else if (editing) setLibraryInEditor((open) => !open);
            else setLibraryHidden((h) => !h);
          }}
          onSettings={() =>
            setView((v) => (v === "settings" ? "studio" : "settings"))
          }
          onLyricVideo={() =>
            setView((v) => (v === "lyricvideo" ? "studio" : "lyricvideo"))
          }
          onPreview={
            view === "studio" && sidePreview
              ? () => setPreviewOpen(true)
              : undefined
          }
        />
      </div>
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          onOpenLibrary={() => setLibraryOpen(true)}
          onOpenSettings={() =>
            setView((v) => (v === "settings" ? "studio" : "settings"))
          }
          onOpenLyricVideo={() =>
            setView((v) => (v === "lyricvideo" ? "studio" : "lyricvideo"))
          }
          onOpenPreview={() => setPreviewOpen(true)}
          showPreviewButton={view === "studio" && sidePreview}
          setupNeeded={
            !!options && (!options.keys.ai || !options.keys.stock)
          }
        />

        {engineError && (
          <div
            role="alert"
            className="flex items-center gap-2 border-b border-danger/30 bg-danger/[0.07] px-4 py-2.5 text-base text-danger"
          >
            <CircleAlert className="size-4 shrink-0" />
            {engineError}
          </div>
        )}
        {view === "lyricvideo" && (
          <div className="min-h-0 flex-1">
            <LyricVideo />
          </div>
        )}
        {view === "settings" && (
          <main className="min-h-0 flex-1 bg-paper">
            <Settings onKeysChanged={reloadOptions} />
          </main>
        )}
        <div
          hidden={view !== "studio"}
          style={
            {
              "--lib-w": `${libraryPane.width}px`,
              "--prev-w": `${previewPane.width}px`,
            } as CSSProperties
          }
          className={`grid min-h-0 flex-1 grid-cols-1 ${
            !showLibrary
              ? sidePreview
                ? "wide:grid-cols-[minmax(0,1fr)_var(--prev-w)]"
                : ""
              : `lg:grid-cols-[var(--lib-w)_minmax(0,1fr)] ${sidePreview ? "wide:grid-cols-[var(--lib-w)_minmax(0,1fr)_var(--prev-w)]" : ""}`
          }`}
        >
          {showLibrary && (
            <aside
              aria-label="Library"
              className="relative hidden min-h-0 border-r border-line bg-paper lg:block"
            >
              {library}
              <ResizeHandle
                edge="right"
                label="Resize library"
                width={libraryPane.width}
                min={240}
                max={440}
                onResize={libraryPane.setWidth}
                onReset={libraryPane.reset}
              />
            </aside>
          )}

          <main className="min-h-0 min-w-0">
            {!draft && !song && timing && (
              <LyricsTiming
                key={`${timing.name}-${timing.version}`}
                name={timing.name}
                title={timing.title}
                lang={timing.lang}
                aspect={timing.aspect}
                sections={timing.sections}
                settings={timing.settings}
                busy={rendering}
                onBack={() => setTiming(null)}
                onDelete={() => void deleteVideo(timing.name, true)}
                onResync={async () => {
                  try {
                    const { id } = await api.resyncLyrics(timing.name);
                    setJobTitle(timing.title);
                    setJob({
                      id,
                      kind: "lyrics_sync",
                      status: "queued",
                      step: 0,
                      log: [],
                      title: timing.title,
                    });
                    setPreviewOpen(true);
                    watch(id);
                    return null;
                  } catch (e) {
                    return (e as Error).message;
                  }
                }}
                onMakeVideo={async (settings) => {
                  try {
                    const { id } = await api.musicVideo(timing.name, settings);
                    setTiming((t) => (t ? { ...t, settings } : t));
                    setJobTitle(timing.title);
                    setJob({
                      id,
                      kind: "song_video",
                      status: "queued",
                      step: 0,
                      log: [],
                      title: timing.title,
                    });
                    setPreviewOpen(true);
                    watch(id);
                    return null;
                  } catch (e) {
                    return (e as Error).message;
                  }
                }}
              />
            )}
            {!draft && song && options && (
              <SongEditor
                song={song.song}
                setSong={setSong}
                lang={song.lang}
                options={options}
                composing={rendering && job?.kind === "song"}
                onBack={() => setSongState(null)}
                onDelete={
                  detail?.kind === "song"
                    ? () => void deleteVideo(detail.name, true)
                    : null
                }
                onCompose={async (stems) => {
                  try {
                    const { id } = await api.composeSong({
                      song: song.song,
                      topic: song.topic,
                      lang: song.lang,
                      stems,
                    });
                    setSelectedVideo(null);
                    setJobTitle(song.song.title);
                    setJob({
                      id,
                      kind: "song",
                      status: "queued",
                      step: 0,
                      log: [],
                      title: song.song.title,
                    });
                    setPreviewOpen(true);
                    watch(id);
                    return null;
                  } catch (e) {
                    return (e as Error).message;
                  }
                }}
              />
            )}
            {storyboard && (
              <div className="flex h-full min-h-0 flex-col">
                <div className="pane-header px-5">
                  <h2 className="pane-title m-0 truncate">{storyboard.title}</h2>
                  <div className="flex items-center gap-1">
                    {storyboard.kind === "long_video" && (
                      <Button variant="ghost" size="sm" onClick={() => void openLongVideo(storyboard.name)}>
                        Open in editor
                      </Button>
                    )}
                    <Button variant="ghost" size="sm" aria-pressed={showPlan} onClick={() => setShowPlan((v) => !v)}>
                      {showPlan ? (storyboard.kind === "short" ? "Pre-flight" : "Storyboard") : "Director plan"}
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => void selectVideo(null, false)}>
                      Close
                    </Button>
                  </div>
                </div>
                {showPlan ? (
                  <div className="min-h-0 flex-1 overflow-y-auto">
                    <DirectorPlanPanel
                      key={storyboard.name}
                      kind={storyboard.kind === "short" ? "short" : "long"}
                      refId={storyboard.name}
                    />
                  </div>
                ) : (
                  <iframe
                    key={`${storyboard.name}-${storyboard.video}`}
                    title={`${storyboard.kind === "short" ? "Pre-flight" : "Storyboard"}: ${storyboard.title}`}
                    src={outputUrl(storyboard.name, storyboard.kind === "short" ? "preflight.html" : "storyboard.html")}
                    className="min-h-0 w-full flex-1 border-0 bg-paper"
                  />
                )}
              </div>
            )}
            {!draft && !song && !timing && !storyboard && (
              <CreateForm
                options={options}
                onDraft={async (id, notice) => {
                  await loadDrafts();
                  setLibraryTab("drafts");
                  await selectDraft(id);
                  toast(notice, "success");
                }}
                onLongVideo={(id, title) => {
                  setSelectedVideo(null);
                  setDetail(null);
                  setJobTitle(title);
                  setJob({
                    id,
                    kind: "long_video",
                    status: "queued",
                    step: 0,
                    log: [],
                    title,
                  });
                  setLibraryTab("drafts");
                  setPreviewOpen(true);
                  openWhenStarted(id);
                }}
              />
            )}
            {draft && options && (
              <Storyboard
                draft={draft}
                setDraft={setDraft}
                options={options}
                rendering={rendering}
                saveState={saveState}
                activeUid={activeUid}
                activeItem={activeItem}
                onSelectItem={(item) => selectItem(item, true)}
                activeClip={activeClip}
                onSelectClip={selectClip}
                timeline={timeline}
                other={other}
                drafts={drafts ?? []}
                onMusicAdded={reloadOptions}
                stage={
                  longVideo ? (
                    <div className="flex h-full min-h-0 flex-col">
                      <p role="status" className="m-0 shrink-0 border-b border-line bg-caption/15 px-4 py-2 text-sm">
                        {longVideo.building && longVideo.waiting
                          ? `Making your video: ${longVideo.waiting.total - longVideo.waiting.voice} of ${longVideo.waiting.total} scenes voiced, ` +
                            `${longVideo.waiting.total - longVideo.waiting.footage} of ${longVideo.waiting.total} with footage. ` +
                            "Watch and edit now; edits save when it's done."
                          : longVideo.stopped
                          ? <>{longVideo.stopped} <Button size="sm" onClick={() => void finishLongVideo(longVideo.name)}>Finish making it</Button></>
                          : "Long video, 16:9: edits are saved into the video. Edited narration is voiced again when you render. New scenes aren't used. Render approves it and renders it 16:9."}
                      </p>
                      <div className="min-h-0 flex-1">{renderPreview("stage")}</div>
                    </div>
                  ) : (
                    renderPreview("stage")
                  )
                }
                exportKey={exportDetail?.name ?? null}
                exportPanel={
                  exportDetail && ((extra: React.ReactNode) => (
                    <ExportCards
                      flat
                      extra={extra}
                      detail={exportDetail}
                      onThumbnail={(summary) => {
                        setDetail((d) =>
                          d && d.name === summary.name
                            ? { ...d, ...summary }
                            : d,
                        );
                        setVideos(
                          (vs) =>
                            vs?.map((v) =>
                              v.name === summary.name ? summary : v,
                            ) ?? vs,
                        );
                      }}
                      onDeleteVideo={deleteVideo}
                      onOpenSettings={() => setView("settings")}
                    />
                  ))
                }
                history={{
                  canUndo: historyFlags[0] === "1",
                  canRedo: historyFlags[1] === "1",
                  undo: () => step("undo"),
                  redo: () => step("redo"),
                }}
                onActive={(uid, seek = true) => {
                  setActiveUid(uid);
                  setActiveItem(null);
                  setActiveClip(null);
                  setPreviewView("scene");
                  if (seek) timeline.seekScene(uid);
                }}
                onBack={
                  longVideo
                    ? async () => {
                        const name = longVideo.name;
                        await closeDraft();
                        await selectVideo(name, true);
                      }
                    : closeDraft
                }
                onDeleteDraft={() => void deleteDraft()}
                revoiceLong={
                  longVideo && !longVideo.building && !longVideo.stopped
                    ? async (n, narration) => {
                        await flush(); // the job voices what's saved
                        return api.revoiceLong(longVideo.name, n, narration);
                      }
                    : undefined
                }
                longPair={longVideo?.pair ?? null}
                longVideos={(videos ?? []).filter((v) => v.kind === "long_video")}
                onOpenPair={async () => {
                  if (!longVideo?.pair) return;
                  await flush(); // what's shared is carried over by the save
                  await openLongVideo(longVideo.pair.name);
                }}
                onLongLanguage={async (make) => {
                  if (!longVideo) return;
                  await flush();
                  const jobId = await make(longVideo.name);
                  await loadVideos();
                  if (jobId) {
                    setJobTitle(longVideo.title);
                    setPreviewOpen(true);
                    openWhenStarted(jobId);
                  } else await openLongVideo(longVideo.name);
                }}
                onRender={async (videos, both) => {
                  if (longVideo) {
                    if (longVideo.stopped) return "This video isn't finished yet. Press Finish making it above the preview first.";
                    if (longVideo.building) return "It's still getting the voiceover and footage. Render once it's ready.";
                    try {
                      await flush();
                      const ids: string[] = [];
                      if (both && longVideo.pair) {
                        try {
                          ids.push((await api.renderLong(longVideo.pair.name)).id); // first: the preview ends on the open one
                        } catch (e) {
                          toast(`Only this language is rendering: ${(e as Error).message}`, "error");
                        }
                      }
                      ids.push((await api.renderLong(longVideo.name)).id);
                      const [id, ...rest] = ids;
                      setJobTitle(longVideo.title);
                      setJob({ id, kind: "long_video", status: "queued", step: 5, log: [], title: longVideo.title });
                      setPreviewOpen(true);
                      watch(id, rest);
                      return null;
                    } catch (e) {
                      return (e as Error).message;
                    }
                  }
                  try {
                    const ids: string[] = [];
                    for (const v of videos) ids.push((await api.render({ ...v, draft_id: draftId.current ?? "" })).id);
                    const [id, ...rest] = ids;
                    const title = videos[0].script.title;
                    setSelectedVideo(null);
                    setJobTitle(title);
                    setJob({
                      id,
                      status: "queued",
                      step: 0,
                      log: [],
                      title,
                    });
                    setPreviewOpen(true);
                    watch(id, rest);
                    return null;
                  } catch (e) {
                    return (e as Error).message;
                  }
                }}
              />
            )}
          </main>

          {sidePreview && (
            <aside
              aria-label="Preview"
              className="relative hidden min-h-0 border-l border-line bg-paper wide:block"
            >
              <div className="relative h-full overflow-y-auto">{preview}</div>
              <ResizeHandle
                edge="left"
                label="Resize preview"
                width={previewPane.width}
                min={300}
                max={560}
                onResize={previewPane.setWidth}
                onReset={previewPane.reset}
              />
            </aside>
          )}
        </div>

        <div className="lg:hidden">
          <Drawer
            open={libraryOpen}
            side="left"
            onClose={() => setLibraryOpen(false)}
            label="Library"
          >
            {library}
          </Drawer>
        </div>
        <div className="wide:hidden">
          <Drawer
            open={previewOpen && sidePreview && view === "studio"}
            side="right"
            onClose={() => setPreviewOpen(false)}
            label="Preview"
          >
            {preview}
          </Drawer>
        </div>
      </div>
    </div>
  );
}
