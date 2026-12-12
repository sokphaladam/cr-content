"use client";

import { CalendarClock, Copy, Download, ExternalLink, FolderOpen, KeyRound, LogOut, Monitor, Moon, Plus, Sun, Trash2, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { useAppearance, useProxyMode, useProxySize, type ProxyMode, type ProxySize } from "@/lib/appearance";
import { previewMetrics } from "@/lib/mediaSync";
import { loadCaptionFonts } from "@/lib/captionFonts";
import { checkNow, install, setAutoCheck, startUpdates, useAutoCheck, useUpdates } from "@/lib/updates";
import { AddonProgress, DownloadProgress, useArtStatus } from "./ArtControls";
import { api, API_BASE, ART_STYLES, type Account, type Audio8Voice, type ChannelProfile, getAutostart, isMac, pickFolder, setAutostart, type CleanupGroup, type GeminiUsage, type Locations, type Platform, type PublishAccount, type PublishAccounts, type ScheduledUpload, type EndCardLayout, type ServiceKey, type ServiceKeys, type CaptionFont, type CapabilityState, type GpuMetrics, type GpuStatus, type ProxyCache } from "@/lib/api";
import { Button, IconButton, Segmented, useToast } from "./ui";

export const PLATFORM_NAMES: Record<Platform, string> = { youtube: "YouTube", tiktok: "TikTok", facebook: "Facebook", instagram: "Instagram" };
export const PLATFORMS: Platform[] = ["youtube", "tiktok", "facebook", "instagram"];
/** Facebook and Instagram share one Meta developer app and one sign-in. */
const META: Platform[] = ["facebook", "instagram"];

const SERVICES: { key: ServiceKey; name: string; does: string; url: string; optional?: boolean }[] = [
  { key: "GEMINI_API_KEY", name: "Gemini", does: "Writes scripts, lyrics, titles, descriptions and cover ideas. Has a free tier.", url: "https://aistudio.google.com/apikey" },
  { key: "PIXABAY_API_KEY", name: "Pixabay", does: "Free stock footage and photos for your scenes.", url: "https://pixabay.com/api/docs/" },
  { key: "PEXELS_API_KEY", name: "Pexels", does: "A second stock footage library, searched alongside Pixabay.", url: "https://www.pexels.com/api/", optional: true },
  { key: "UNSPLASH_ACCESS_KEY", name: "Unsplash", does: "High-quality stock photos, searched alongside the video libraries (Mixkit videos need no key).", url: "https://unsplash.com/developers", optional: true },
  { key: "ELEVENLABS_API_KEY", name: "ElevenLabs", does: "Composes AI songs. Needs Music API access.", url: "https://elevenlabs.io/app/settings/api-keys" },
  {
    key: "JAMENDO_CLIENT_ID",
    name: "Jamendo",
    does: "Free background music: search it from the Music picker; plan episodes fetch a track for their Music / Mood.",
    url: "https://devportal.jamendo.com/",
    optional: true,
  },
  {
    key: "YOUTUBE_API_KEY",
    name: "YouTube Data API",
    does: "Searches YouTube for outlier videos to remake. Not needed when a YouTube channel is connected below.",
    url: "https://console.cloud.google.com/apis/credentials",
    optional: true,
  },
];

const ID_LABEL: Record<Platform, string> = { youtube: "Client ID", tiktok: "Client key", facebook: "App ID", instagram: "App ID" };
const HOW_TO: Record<Platform, { url: string; steps: string }> = {
  youtube: {
    url: "https://console.cloud.google.com/apis/credentials",
    steps: "In Google Cloud, enable YouTube Data API v3, set up the OAuth consent screen with yourself as a test user, then create an OAuth client ID of type Desktop app.",
  },
  tiktok: {
    url: "https://developers.tiktok.com/apps",
    steps: "In TikTok for Developers, create a Desktop app, add Login Kit and the Content Posting API, and register the redirect URI below.",
  },
  facebook: {
    url: "https://developers.facebook.com/apps",
    steps:
      "In Meta for Developers, create an app with the use cases for managing a Page and the Instagram API (with Facebook Login), and keep it in Development mode: as its admin you can grant every permission without App Review. Instagram must be a professional (Business or Creator) account linked to your Page. Copy the App ID and secret from App settings → Basic. If Facebook asks for the redirect URI, add the one below.",
  },
  instagram: { url: "https://developers.facebook.com/apps", steps: "" }, // keys are set on the Facebook row
};
const YT_PRIVACY = [
  { value: "public", label: "Public" },
  { value: "unlisted", label: "Unlisted" },
  { value: "private", label: "Private" },
];
const TT_PRIVACY = [
  { value: "PUBLIC_TO_EVERYONE", label: "Everyone" },
  { value: "MUTUAL_FOLLOW_FRIENDS", label: "Friends" },
  { value: "FOLLOWER_OF_CREATOR", label: "Followers" },
  { value: "SELF_ONLY", label: "Only me" },
];

function StatusDot({ on, children }: { on: boolean; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-1.5 text-sm font-semibold ${on ? "text-ok" : "text-ink-soft"}`}>
      <span className={`size-1.5 rounded-full ${on ? "bg-ok" : "bg-ink-soft/40"}`} />
      {children}
    </span>
  );
}

function Section({ id, title, intro, children }: { id: string; title: string; intro: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="scroll-mt-6">
      <h2 id={`${id}-title`} className="section-title m-0">
        {title}
      </h2>
      <p className="page-intro mt-1 mb-4">{intro}</p>
      <div className="divide-y divide-line overflow-hidden card">{children}</div>
    </section>
  );
}

/* ---------- Running in the background (desktop app) ---------- */

/** Start at sign-in in the tray (menu bar on macOS), so scheduled uploads go out on time even when you never open the app. */
function BackgroundRow() {
  const toast = useToast();
  const [on, setOn] = useState<boolean | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    getAutostart().then(setOn).catch(() => setOn(undefined));
  }, []);
  if (on === undefined) return null; // the browser version: nothing to start
  return (
    <div className="grid gap-1.5 px-4 py-3">
      <label className="flex cursor-pointer items-center gap-2 text-base font-semibold">
        <input
          type="checkbox"
          checked={on}
          disabled={busy}
          className="size-4 accent-cobalt"
          onChange={async (e) => {
            setBusy(true);
            try {
              setOn((await setAutostart(e.target.checked)) ?? e.target.checked);
            } catch (err) {
              toast(String(err), "error");
            } finally {
              setBusy(false);
            }
          }}
        />
        {isMac() ? "Open at login and run in the background" : "Start with Windows and run in the background"}
      </label>
      <p className="m-0 text-sm leading-snug text-ink-soft">
        {isMac()
          ? "Shorts Studio starts in the menu bar when you log in, so scheduled uploads (TikTok included) go out on time without opening it. Closing the window keeps it running in the menu bar; to stop it completely, click the menu bar icon → Quit (or press ⌘Q)."
          : "Shorts Studio starts in the system tray when you sign in, so scheduled uploads (TikTok included) go out on time without opening it. Closing the window keeps it running in the tray; to stop it completely, right-click the tray icon → Quit."}
      </p>
    </div>
  );
}

/* ---------- Services (API keys) ---------- */

const hm = (sec: number) => `${Math.floor(sec / 3600)}h ${Math.floor((sec % 3600) / 60)}m`;

/** How much Gemini the app has used today, counted here (Google doesn't say what's left), refreshed every 30 s. */
function GeminiUsageRow() {
  const [u, setU] = useState<GeminiUsage | null>(null);
  useEffect(() => {
    let live = true;
    const load = () => api.geminiUsage().then((x) => live && setU(x)).catch(() => {});
    load();
    const id = setInterval(load, 30_000);
    return () => {
      live = false;
      clearInterval(id);
    };
  }, []);
  if (!u || !u.key_set) return null;
  const rows = u.models.some((m) => m.model === u.current) ? u.models : [{ model: u.current, requests: 0, limit: null, blocked_for: 0, message: "" }, ...u.models];
  return (
    <div className="grid gap-2 px-4 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="text-base font-semibold">Gemini usage today</span>
        <span className="text-sm text-ink-soft">Free limits reset in about {hm(u.resets_in)} (midnight Pacific time)</span>
      </div>
      <ul className="m-0 grid list-none gap-2 p-0">
        {rows.map((m) => {
          const pct = m.limit ? Math.min(100, (m.requests / m.limit) * 100) : 0;
          return (
            <li key={m.model} className="grid gap-1">
              <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span className="font-semibold">{m.model}{m.model === u.current ? <span className="font-normal text-ink-soft"> (in use)</span> : null}</span>
                <span className={`tabular-nums ${m.blocked_for ? "font-semibold text-danger" : "text-ink-soft"}`}>
                  {m.blocked_for ? `Limit reached · works again in ${hm(m.blocked_for)}` : `${m.requests}${m.limit ? ` / ${m.limit}` : ""} requests`}
                </span>
              </div>
              {m.limit ? (
                <div role="progressbar" aria-label={`${m.model} requests used today`} aria-valuemin={0} aria-valuemax={m.limit} aria-valuenow={m.requests} className="h-2 overflow-hidden rounded-full bg-line">
                  <div className={`h-full rounded-full ${m.blocked_for || pct >= 90 ? "bg-danger" : "bg-cobalt"}`} style={{ width: `${m.blocked_for ? 100 : pct}%` }} />
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
      <p className="m-0 text-sm leading-snug text-ink-soft">
        Counted by this app, so calls from other apps on the same key don&apos;t show. The limit appears once Google has named it in an error. Each model has its own daily limit.
      </p>
    </div>
  );
}

function ServiceRow({ service, state, onSaved }: { service: (typeof SERVICES)[number]; state?: ServiceKeys[ServiceKey]; onSaved: (keys: ServiceKeys) => void }) {
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState("");
  const [saving, setSaving] = useState(false);
  const isSet = !!state?.set;

  async function save(v: string) {
    setSaving(true);
    try {
      onSaved(await api.saveServiceKeys({ [service.key]: v }));
      toast(v ? `${service.name} saved` : `${service.name} removed`, "success");
      setEditing(false);
      setValue("");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="grid gap-3 p-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-start">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="text-md font-semibold">{service.name}</span>
          {state && <StatusDot on={isSet}>{isSet ? `Saved ${state.hint}` : service.optional ? "Optional" : "Not set"}</StatusDot>}
        </div>
        <p className="m-0 mt-0.5 text-base text-ink-soft">
          {service.does}{" "}
          <a href={service.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-cobalt">
            Get a key <ExternalLink className="size-3" />
          </a>
        </p>
      </div>
      {!editing && (
        <div className="flex gap-1">
          <Button size="sm" variant={isSet ? "ghost" : "secondary"} onClick={() => setEditing(true)}>
            {isSet ? "Replace" : "Add key"}
          </Button>
          {isSet && (
            <Button size="sm" variant="danger" loading={saving} onClick={() => save("")}>
              Remove
            </Button>
          )}
        </div>
      )}
      {editing && (
        <form
          className="flex gap-2 sm:col-span-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (value.trim()) void save(value);
          }}
        >
          <input
            aria-label={`${service.name} key`}
            type="password"
            autoFocus
            autoComplete="off"
            spellCheck={false}
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder={`Paste your ${service.name} key`}
            className="field-input h-9 min-w-0 flex-1 py-0 text-base"
          />
          <Button type="submit" size="sm" variant="primary" className="h-9" loading={saving} disabled={!value.trim()}>
            Save
          </Button>
          <Button size="sm" variant="ghost" className="h-9" onClick={() => setEditing(false)}>
            Cancel
          </Button>
        </form>
      )}
    </div>
  );
}

/* ---------- Section menu (follows the scroll) ---------- */

const SECTIONS = [
  { id: "account", label: "Account" },
  { id: "services", label: "Services" },
  { id: "channels", label: "Channels" },
  { id: "journey", label: "Your journey" },
  { id: "queue", label: "Upload queue" },
  { id: "scene-art", label: "AI features" },
  { id: "long-videos", label: "Long videos" },
  { id: "appearance", label: "Appearance" },
  { id: "fonts", label: "Caption fonts" },
  { id: "voices", label: "Voices" },
  { id: "storage", label: "Storage" },
  { id: "performance", label: "Performance" },
  { id: "cleanup", label: "Clean up" },
  { id: "about", label: "About & updates" },
];

function SectionNav() {
  const [current, setCurrent] = useState(SECTIONS[0].id);
  useEffect(() => {
    const els = SECTIONS.map((s) => document.getElementById(s.id)).filter((el): el is HTMLElement => !!el);
    const scroller = els[0]?.closest(".overflow-y-auto");
    if (!scroller) return;
    // the section whose top passed a line a third of the way down is the one being read
    const onScroll = () => {
      const line = scroller.getBoundingClientRect().top + scroller.clientHeight / 3;
      const atEnd = scroller.scrollTop + scroller.clientHeight >= scroller.scrollHeight - 4;
      const passed = els.filter((el) => el.getBoundingClientRect().top <= line);
      setCurrent((atEnd ? els[els.length - 1] : (passed[passed.length - 1] ?? els[0])).id);
    };
    onScroll();
    scroller.addEventListener("scroll", onScroll, { passive: true });
    return () => scroller.removeEventListener("scroll", onScroll);
  }, []);
  return (
    <nav aria-label="Settings sections" className="sticky top-8 grid gap-0.5 text-base">
      {SECTIONS.map((s) => {
        const on = s.id === current;
        return (
          <a
            key={s.id}
            href={`#${s.id}`}
            aria-current={on ? "true" : undefined}
            className={`rounded-md px-3 py-1.5 font-semibold no-underline transition-colors ${
              on ? "bg-mark-soft text-ink" : "text-ink-soft hover:bg-ink/[0.05] hover:text-ink"
            }`}
          >
            {s.label}
          </a>
        );
      })}
    </nav>
  );
}

/* ---------- Account (Google sign-in, cloud sync) ---------- */

function AccountRows() {
  const toast = useToast();
  const [acc, setAcc] = useState<Account | null>(null);
  const [error, setError] = useState("");
  const [waiting, setWaiting] = useState(false); // the browser is on Google's sign-in page

  useEffect(() => {
    api.account().then(setAcc).catch((e) => setError((e as Error).message));
  }, []);
  // check back while signing in or syncing
  const busy = waiting || !!acc?.sync.running;
  useEffect(() => {
    if (!busy) return;
    const t = setInterval(() => {
      api
        .account()
        .then((a) => {
          setAcc(a);
          if (a.user) setWaiting(false);
        })
        .catch(() => {});
    }, 2000);
    return () => clearInterval(t);
  }, [busy]);

  if (!acc) return <p className={`m-0 p-4 text-base ${error ? "text-danger" : "text-ink-soft"}`}>{error || "Checking account…"}</p>;
  if (!acc.configured) {
    return <p className="m-0 p-4 text-base text-ink-soft">Cloud sync isn&apos;t set up on this computer: add CLOUD_URL and GOOGLE_CLIENT_ID to .env in the data folder.</p>;
  }

  async function act(fn: () => Promise<Account>) {
    try {
      setAcc(await fn());
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }

  if (!acc.user) {
    return (
      <SettingRow title="Not signed in" hint={waiting ? "Finish signing in in your browser…" : "Sign in to keep your drafts on every computer you use. Rendered videos stay on this computer."}>
        <Button
          size="sm"
          variant="primary"
          loading={waiting}
          onClick={async () => {
            try {
              await api.signInWithGoogle();
              setWaiting(true);
            } catch (e) {
              toast((e as Error).message, "error");
            }
          }}
        >
          Sign in with Google
        </Button>
      </SettingRow>
    );
  }

  const s = acc.sync;
  const last = s.last ? new Date(s.last).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "";
  return (
    <>
      <SettingRow title={acc.user.name || acc.user.email} hint={acc.user.name ? acc.user.email : undefined}>
        <Button size="sm" icon={<LogOut className="size-3.5" />} onClick={() => void act(api.signOut)}>
          Sign out
        </Button>
      </SettingRow>
      <SettingRow
        title="Sync"
        hint={s.running ? (s.stage === "stopping" ? "Stopping after this file…" : s.total ? `${s.stage === "checking" ? "Checking" : "Syncing"} ${s.done.toLocaleString()} of ${s.total.toLocaleString()} files · ${Math.floor((s.done / s.total) * 100)}%` : "Comparing files…") : s.error ? s.error : last ? `${s.summary}. Last synced ${last}.` : "Not synced yet."}
        extra={
          s.running && (
            <div role="progressbar" aria-label="Syncing" aria-valuemin={0} aria-valuemax={s.total || undefined} aria-valuenow={s.total ? s.done : undefined} className="mt-1.5 h-1.5 max-w-[420px] overflow-hidden rounded-full bg-ink/[0.08]">
              <div className={`h-full rounded-full bg-mark transition-[width] duration-300 ease-linear ${s.total ? "" : "w-1/3 animate-pulse"}`} style={s.total ? { width: `${(s.done / s.total) * 100}%` } : undefined} />
            </div>
          )
        }
      >
        {s.running ? (
          <Button size="sm" loading={s.stage === "stopping"} onClick={() => void act(api.stopSync)}>
            Stop
          </Button>
        ) : (
          <Button size="sm" onClick={() => void act(api.syncNow)}>
            Sync now
          </Button>
        )}
      </SettingRow>
    </>
  );
}

/* ---------- Long videos (end card layout per channel) ---------- */

/** What each channel's long-video end card leaves room for in YouTube's end screen (crcontent/longform/package.py). */
function EndCardRows() {
  const toast = useToast();
  const [rows, setRows] = useState<{ id: string; name: string; layout: EndCardLayout }[] | null>(null);
  useEffect(() => {
    api.endCards().then(setRows).catch(() => setRows([]));
  }, []);
  if (!rows) return <p className="m-0 p-4 text-base text-ink-soft">Loading…</p>;
  if (!rows.length) return <p className="m-0 p-4 text-base text-ink-soft">No channel has a long-video look yet.</p>;
  return (
    <>
      {rows.map((r) => (
        <SettingRow key={r.id} title={`${r.name} end card`} hint="Pick what you'll add in YouTube Studio's end screen. Nothing is drawn in those spaces, so no empty boxes show if you skip one.">
          <Segmented
            name={`end-card-${r.id}`}
            size="sm"
            value={r.layout}
            onChange={async (layout) => {
              const before = rows;
              setRows(rows.map((x) => (x.id === r.id ? { ...x, layout } : x)));
              try {
                setRows(await api.saveEndCard(r.id, layout));
              } catch (e) {
                setRows(before);
                toast((e as Error).message, "error");
              }
            }}
            options={[
              { value: "two", label: "2 videos" },
              { value: "one", label: "1 video" },
              { value: "subscribe", label: "Subscribe only" },
            ]}
          />
        </SettingRow>
      ))}
    </>
  );
}

/* ---------- Appearance (theme, interface size) ---------- */

function AppearanceRows() {
  const { theme, setTheme, size, setSize, effects, setEffects } = useAppearance();
  return (
    <>
      <SettingRow title="Theme" hint="System follows your computer's light or dark mode.">
        <Segmented
          name="theme"
          size="sm"
          value={theme}
          onChange={setTheme}
          options={[
            { value: "system", label: <IconLabel icon={<Monitor className="size-3.5" />}>System</IconLabel> },
            { value: "light", label: <IconLabel icon={<Sun className="size-3.5" />}>Light</IconLabel> },
            { value: "dark", label: <IconLabel icon={<Moon className="size-3.5" />}>Dark</IconLabel> },
          ]}
        />
      </SettingRow>
      <SettingRow title="Interface size" hint="Scales text and spacing everywhere. Compact fits more on a laptop screen.">
        <Segmented
          name="ui-size"
          size="sm"
          value={size}
          onChange={setSize}
          options={[
            { value: "compact", label: "Compact" },
            { value: "default", label: "Default" },
            { value: "large", label: "Large" },
          ]}
        />
      </SettingRow>
      <SettingRow title="Click sparks" hint="A burst of sparks when you click a button, tab, checkbox or menu. Shorter and calmer when your computer is set to reduce motion.">
        <Segmented
          name="anime-fx"
          size="sm"
          value={effects}
          onChange={setEffects}
          options={[
            { value: "on", label: "On" },
            { value: "off", label: "Off" },
          ]}
        />
      </SettingRow>
    </>
  );
}

function FontRows() {
  const toast = useToast();
  const [rows, setRows] = useState<CaptionFont[] | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    api.fonts().then(setRows).catch((e) => setError((e as Error).message));
  }, []);
  if (!rows) return <p className={`m-0 p-4 text-base ${error ? "text-danger" : "text-ink-soft"}`}>{error || "Checking fonts…"}</p>;

  async function download(family: string) {
    setBusy(family);
    try {
      await api.downloadFont(family);
      setRows(await api.fonts());
      void loadCaptionFonts(); // the live preview picks it up without a reload
      toast(`Downloaded ${family}. New captions use it right away.`, "success");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy("");
    }
  }

  return (
    <>
      {rows.map((f) => (
        <SettingRow key={f.family} title={`${f.family} ${f.weight}`} hint={f.used_by.length ? `Used for ${f.used_by.join(", ")}` : "Available for any caption style"}>
          {f.installed ? (
            <span className="text-sm font-semibold text-ok">Installed</span>
          ) : (
            <Button size="sm" variant={f.used_by.length ? "primary" : "secondary"} loading={busy === f.family} disabled={!!busy && busy !== f.family} icon={<Download className="size-3.5" />} onClick={() => void download(f.family)}>
              Download
            </Button>
          )}
        </SettingRow>
      ))}
    </>
  );
}

/* ---------- Your voices (Audio8: your recordings, cloned) ---------- */

// what to read for a voice recording, in each channel's delivery (profiles.py voice_defaults): ~15 s spoken, with
// short and long sentences, a question, numbers and a pause, so the clone hears the voice's whole range
// `en` is what you read and record (Audio8 speaks English only); `km` is its meaning in Khmer, to read it with feeling
const SAMPLE_SCRIPTS: Record<string, { en: string; km: string }> = {
  "": {
    en: "Here's something most people never notice. Every year, about 3,000 new species are discovered. Some are tiny. Some are hiding in plain sight. So why did it take us this long to find them?",
    km: "នេះជារឿងដែលមនុស្សភាគច្រើនមិនដែលកត់សម្គាល់។ ជារៀងរាល់ឆ្នាំ ប្រភេទសត្វថ្មីប្រមាណ ៣០០០ ត្រូវបានរកឃើញ។ ខ្លះតូចណាស់។ ខ្លះលាក់ខ្លួននៅចំពីមុខភ្នែកយើង។ ដូច្នេះ ហេតុអ្វីបានជាយើងចំណាយពេលយូរម្ល៉េះ ទម្រាំរកពួកវាឃើញ?",
  },
  wildlife_facts: {
    en: "This frog breaks its own bones. On purpose! It grows up to 13 centimetres and looks totally harmless. But grab it, and claws snap out through its skin. Wait, how does that even work?",
    km: "កង្កែបនេះបំបាក់ឆ្អឹងខ្លួនឯង។ ដោយចេតនា! វាធំបានដល់ ១៣ សង់ទីម៉ែត្រ ហើយមើលទៅគ្មានគ្រោះថ្នាក់អ្វីសោះ។ ប៉ុន្តែបើចាប់វា ក្រចកនឹងផុសចេញទម្លុះស្បែករបស់វា។ ចាំបន្តិច តើវាធ្វើបែបនោះបានយ៉ាងដូចម្តេច?",
  },
  hidden_history_files: {
    en: "In 1932, a small team set out across the desert with one map and a handful of records. What they found didn't match the official story. The dates were wrong. And the question nobody wanted to ask was simple: who changed them?",
    km: "នៅឆ្នាំ ១៩៣២ ក្រុមតូចមួយបានធ្វើដំណើរឆ្លងកាត់វាលខ្សាច់ ដោយមានផែនទីតែមួយ និងឯកសារកំណត់ត្រាបន្តិចបន្តួច។ អ្វីដែលពួកគេរកឃើញ មិនត្រូវគ្នានឹងរឿងរ៉ាវផ្លូវការទេ។ កាលបរិច្ឆេទខុស។ ហើយសំណួរដែលគ្មាននរណាចង់សួរ គឺសាមញ្ញ៖ តើនរណាជាអ្នកកែប្រែវា?",
  },
};
const sampleOf = (channel: string) => SAMPLE_SCRIPTS[channel] ?? SAMPLE_SCRIPTS[""];
const sampleScript = (channel: string) => sampleOf(channel).en;

function VoiceRows() {
  const toast = useToast();
  const [state, setState] = useState<{ installed: boolean; voices: Audio8Voice[] } | null>(null);
  const [channels, setChannels] = useState<ChannelProfile[]>([]);
  const [error, setError] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [transcript, setTranscript] = useState("");
  const [channel, setChannel] = useState("");
  const [busy, setBusy] = useState(false);
  const load = () => api.audio8Voices().then(setState).catch((e) => setError((e as Error).message));
  useEffect(() => {
    void load();
    api.profiles().then(setChannels, () => setChannels([]));
  }, []);
  if (!state) return <p className={`m-0 p-4 text-base ${error ? "text-danger" : "text-ink-soft"}`}>{error || "Checking voices…"}</p>;
  if (!state.installed)
    return <p className="m-0 p-4 text-base text-ink-soft">Audio8 isn&apos;t installed on this computer. Run <code>scripts/install_audio8.ps1</code>, then reopen Settings.</p>;
  const channelName = (id: string) => channels.find((c) => c.id === id)?.display_name ?? id;

  async function add(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    try {
      const v = await api.addAudio8Voice(file, name, transcript, channel);
      toast(`Added ${v.name}. Pick it as the voice in any English project.`, "success");
      setFile(null);
      setName("");
      setTranscript("");
      setChannel("");
      await load();
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {state.voices.map((v) => (
        <SettingRow key={v.id} title={v.name} hint={`${v.seconds} s recording${v.channel ? ` · ★ recommended for ${channelName(v.channel)}` : ""}`}
          extra={<span className="text-sm text-ink-soft italic">“{v.transcript}”</span>}>
          <div className="flex items-center gap-1">
            <audio controls preload="none" src={`${API_BASE}/api/voices/audio8/${encodeURIComponent(v.id)}.wav`} className="h-8 w-48" />
            <IconButton label={`Delete ${v.name}`} tone="danger" onClick={async () => {
              await api.deleteAudio8Voice(v.id).catch((err) => toast((err as Error).message, "error"));
              await load();
            }}>
              <Trash2 className="size-4" />
            </IconButton>
          </div>
        </SettingRow>
      ))}
      <form onSubmit={add} className="grid gap-3 px-4 py-3.5">
        <span className="text-md font-semibold">Add a voice</span>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="grid gap-1 text-sm">
            Name
            <input className="field-input" required maxLength={40} value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. History narrator" />
          </label>
          <label className="grid gap-1 text-sm">
            Recommended for
            <select className="field-input" value={channel} onChange={(e) => setChannel(e.target.value)}>
              <option value="">No channel</option>
              {channels.map((c) => <option key={c.id} value={c.id}>{c.display_name}</option>)}
            </select>
          </label>
        </div>
        <div className="grid gap-1.5 rounded-md border border-line bg-ink/[0.03] p-3 text-sm">
          <span className="font-semibold">Read this aloud and record it ({channel ? `in ${channelName(channel)}'s style` : "your normal narrating voice"}, about 15 s)</span>
          <p className="m-0 text-md leading-relaxed">{sampleScript(channel)}</p>
          <p lang="km" className="m-0 border-l-2 border-line pl-2 text-sm leading-relaxed text-ink-soft">
            <span className="font-semibold">ន័យជាភាសាខ្មែរ (កុំអានឮៗ៖ ថតតែភាសាអង់គ្លេសខាងលើ)</span>
            <br />
            {sampleOf(channel).km}
          </p>
          <span className="text-xs text-ink-soft">
            Mixed sentence lengths, a question, numbers and a pause give Audio8 your whole range. Speak at the pace you want
            your videos read, a hand&apos;s width from the mic, no music or echo.
          </span>
          <div>
            <Button type="button" size="sm" onClick={() => setTranscript(sampleScript(channel))}>Use this as the transcript</Button>
          </div>
        </div>
        <label className="grid gap-1 text-sm">
          Recording (3-30 s: one person, a quiet room, the way you want every script read)
          <input type="file" required accept="audio/*,.wav,.mp3,.m4a,.ogg,.flac" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        </label>
        <label className="grid gap-1 text-sm">
          Exactly what you say in it
          <textarea className="field-input" required minLength={10} rows={2} value={transcript} onChange={(e) => setTranscript(e.target.value)} />
        </label>
        <div>
          <Button type="submit" variant="primary" size="sm" loading={busy} disabled={!file} icon={<Plus className="size-3.5" />}>Add voice</Button>
        </div>
      </form>
    </>
  );
}

function IconLabel({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      {icon}
      {children}
    </span>
  );
}

/** One setting: title and hint on the left, its control on the right (stacked on narrow screens). */
function SettingRow({ title, hint, extra, children }: { title: string; hint?: string; extra?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-3.5">
      <div className="grid min-w-[200px] flex-1 gap-0.5">
        <span className="text-md font-semibold">{title}</span>
        {hint && <span className="text-sm text-ink-soft tabular-nums">{hint}</span>}
        {extra}
      </div>
      {children}
    </div>
  );
}

/* ---------- Your journey (a progress line in descriptions) ---------- */

function JourneyRow() {
  const toast = useToast();
  const [saved, setSaved] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.journey().then((r) => {
      setSaved(r.journey);
      setText(r.journey);
    }).catch(() => setSaved(""));
  }, []);

  async function save() {
    setBusy(true);
    try {
      const r = await api.saveJourney(text);
      setSaved(r.journey);
      setText(r.journey);
      toast(r.journey ? "Journey saved" : "Journey line turned off", "success");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-2 px-4 py-3.5">
      <label htmlFor="journey" className="text-md font-semibold">
        Where you are now <span className="text-sm font-normal text-ink-soft">optional</span>
      </label>
      <textarea
        id="journey"
        rows={2}
        maxLength={400}
        value={text}
        disabled={saved === null}
        onChange={(e) => setText(e.target.value)}
        placeholder="Week 6 of posting a Short every day. 312 subscribers, aiming for 1,000 by March."
        className="field-input resize-y py-1.5 text-base leading-snug"
      />
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm text-ink-soft">Update it as you grow. Leave it empty to turn the line off.</span>
        <Button size="sm" variant="primary" loading={busy} disabled={saved === null || text.trim() === saved} onClick={save}>
          Save
        </Button>
      </div>
    </div>
  );
}

/* ---------- About & updates (desktop app) ---------- */

function AboutRows() {
  const u = useUpdates();
  const auto = useAutoCheck();
  useEffect(startUpdates, []);
  if (!u.desktop) {
    return <p className="m-0 p-4 text-base text-ink-soft">This is the browser version: update it with git pull in the project folder. The desktop app updates itself.</p>;
  }
  const busy = u.status === "downloading" || u.status === "installing";
  const checked = u.checkedAt ? new Date(u.checkedAt).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "";
  const pct = u.progress?.total ? Math.round((u.progress.downloaded / u.progress.total) * 100) : null;
  return (
    <>
      <SettingRow
        title={`Shorts Studio ${u.version}`}
        hint={
          u.status === "checking"
            ? "Checking for updates…"
            : u.status === "latest"
              ? `You have the latest version. Checked ${checked}.`
              : u.status === "available" && u.update
                ? `Version ${u.update.version} is available.`
                : u.status === "downloading"
                  ? `Downloading the update${pct !== null ? ` (${pct}%)` : ""}…`
                  : u.status === "installing"
                    ? "Installing… the app restarts in a moment."
                    : u.status === "error"
                      ? u.error
                      : "Not checked yet."
        }
      >
        {u.status === "available" || (u.installFailed && u.update) ? (
          <Button size="sm" variant="primary" icon={<Download className="size-3.5" />} onClick={() => void install()}>
            {u.installFailed ? "Try again" : "Install and restart"}
          </Button>
        ) : (
          <Button size="sm" loading={u.status === "checking"} disabled={busy} onClick={() => void checkNow()}>
            Check now
          </Button>
        )}
      </SettingRow>
      {u.update && (u.status === "available" || busy) && u.update.notes && (
        <div className="grid gap-1.5 px-4 py-3.5">
          <span className="text-sm font-semibold text-ink-soft">What&apos;s new in {u.update.version}</span>
          <p className="well m-0 max-h-56 overflow-y-auto p-3 text-sm whitespace-pre-line">{u.update.notes}</p>
        </div>
      )}
      <SettingRow title="Check automatically" hint="When the app starts and every few hours. You choose when to install.">
        <input type="checkbox" aria-label="Check for updates automatically" checked={auto} onChange={(e) => setAutoCheck(e.target.checked)} className="size-4 accent-cobalt" />
      </SettingRow>
    </>
  );
}

/* ---------- AI features (local models) ---------- */

function SceneArt() {
  const { status, reload } = useArtStatus();
  const [error, setError] = useState("");
  if (!status) return <p className="m-0 p-4 text-base text-ink-soft">Checking the graphics card…</p>;
  const addon = status.addon;
  const music = addon?.scope === "music";
  const install =
    addon && (addon.needed || addon.installing) ? (
      <div className="grid gap-2 px-4 py-4">
        <span className="text-md font-semibold">{music ? "Music extras" : "AI add-on"}</span>
        <span className="max-w-[62ch] text-base text-ink-soft">
          {music
            ? "Accurate lyric timing (Whisper), beat-cut music videos and vocal separation, with a one-time install"
            : "Scene art, accurate lyric timing (Whisper) and beat-cut music videos run on your graphics card with a one-time add-on"}
          : {addon.size} to download, into {addon.folder}. No restart needed.
        </span>
        {addon.installing ? (
          <AddonProgress addon={addon} />
        ) : (
          <Button
            size="sm"
            variant="primary"
            className="justify-self-start"
            icon={<Download className="size-3.5" />}
            onClick={async () => {
              setError("");
              try {
                await api.installAddon();
                reload();
              } catch (e) {
                setError((e as Error).message);
              }
            }}
          >
            {addon.error ? "Try again" : `${music ? "Install music extras" : "Install AI add-on"} (${addon.size.replace("about ", "~")})`}
          </Button>
        )}
        {(error || addon.error) && <p className="m-0 max-w-[62ch] text-sm break-words whitespace-pre-wrap text-danger">{error || addon.error}</p>}
      </div>
    ) : null;
  if (music) {
    return (
      <>
        {install ?? (
          <div className="px-4 py-3 text-base">
            <StatusDot on>Music extras installed: Whisper lyric timing, beat detection, vocal separation</StatusDot>
          </div>
        )}
        <p className="m-0 px-4 py-3 text-base text-ink-soft">AI scene art needs an Apple Silicon Mac (M1 or newer), so videos use stock footage.</p>
      </>
    );
  }
  if (!status.installed && install) return install;
  if (!status.installed || !status.gpu) {
    return (
      <p className="m-0 p-4 text-base text-ink-soft">
        {!status.installed ? "AI scene art isn't installed on this computer." : "No NVIDIA graphics card or Apple Silicon GPU was found, so videos use stock footage."}
      </p>
    );
  }
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-base">
        <StatusDot on>{status.gpu}</StatusDot>
        <span className="text-sm text-ink-soft">Models are kept in {status.folder}</span>
      </div>
      {ART_STYLES.map((a) => {
        const st = status.styles[a.value];
        return (
          <div key={a.value} className="flex flex-wrap items-center gap-3 px-4 py-3">
            <div className="grid min-w-0 flex-1 gap-0.5">
              <span className="text-md font-semibold">{st.label}</span>
              <span className="text-sm text-ink-soft">{a.hint}</span>
              {st.error && <span className="text-sm text-danger">{st.error}</span>}
              {!st.downloaded && <DownloadProgress progress={st.progress} label={st.label} />}
            </div>
            {st.downloaded ? (
              <StatusDot on>Ready</StatusDot>
            ) : (
              <Button
                size="sm"
                icon={<Download className="size-3.5" />}
                loading={st.downloading}
                onClick={async () => {
                  setError("");
                  try {
                    await api.artDownload(a.value);
                    reload();
                  } catch (e) {
                    setError((e as Error).message);
                  }
                }}
              >
                {st.downloading ? "Downloading…" : st.progress ? "Resume download" : "Download (~7 GB)"}
              </Button>
            )}
          </div>
        );
      })}
      {error && <p className="m-0 px-4 py-3 text-base text-danger">{error}</p>}
    </>
  );
}

/* ---------- Performance (GPU and FFmpeg checks: crcontent/media_engine.py) ---------- */

const STATE_LABEL: Record<CapabilityState, string> = {
  available: "Test passed",
  unavailable: "Unavailable",
  unsupported: "Not in this FFmpeg",
  error: "Test failed",
  unknown: "Unknown",
};

/** What the preview's browser engine (WebView2) offers: checked here, as the engine can't see it. */
function browserCaps() {
  let webgl2: CapabilityState = "unavailable";
  let renderer = "";
  try {
    const gl = document.createElement("canvas").getContext("webgl2");
    if (gl) {
      gl.clearColor(0, 0.5, 0, 1); // a real draw, not just a context
      gl.clear(gl.COLOR_BUFFER_BIT);
      const px = new Uint8Array(4);
      gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
      webgl2 = px[1] > 100 ? "available" : "error";
      const info = gl.getExtension("WEBGL_debug_renderer_info");
      renderer = info ? String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)) : "";
      gl.getExtension("WEBGL_lose_context")?.loseContext();
    }
  } catch {
    webgl2 = "error";
  }
  const webcodecs: CapabilityState = "VideoDecoder" in window && "VideoEncoder" in window ? "available" : "unsupported";
  // a software renderer means WebView2 isn't drawing on the graphics card at all
  const software = /swiftshader|basic render|llvmpipe|software/i.test(renderer);
  return { webgl2, webcodecs, renderer, software, hardware_decode: "browser_managed" as const };
}

/** The editor preview's seek and frame numbers so far (lib/mediaSync.ts counts them). */
function previewLine() {
  const m = previewMetrics;
  if (!m.seeks && !m.frames) return "Play or scrub a video in the editor, then come back here.";
  const avg = m.seeks ? Math.round(m.seekMs / m.seeks) : 0;
  const dropped = m.frames ? ` · ${m.dropped} of ${m.frames} frames dropped (${((100 * m.dropped) / m.frames).toFixed(1)}%)` : "";
  return `${m.seeks} seeks, ${avg} ms on average, ${m.slowSeeks} slow · ${m.skipped} skipped while one was running · ${m.eased} drifts eased without a seek${dropped}`;
}

const gb = (b: number | null) => (b == null ? "?" : `${(b / 1024 ** 3).toFixed(1)} GB`);

const PROXY_HINT: Record<ProxyMode, string> = {
  off: "The preview always plays the original clips.",
  auto: "Clips and photos bigger than 1080p (4K and the like) get a smaller copy for the preview.",
  prefer: "Every clip and photo bigger than the copy size gets a copy for the preview: smoothest, but it makes more copies.",
};

/** Preview proxies (crcontent/proxies.py): the mode, and the copies made so far. */
function ProxyRows() {
  const toast = useToast();
  const [mode, setMode] = useProxyMode();
  const [size, setSize] = useProxySize();
  const [cache, setCache] = useState<ProxyCache | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.proxyCache().then(setCache, () => {});
  }, []);
  async function clear() {
    setBusy(true);
    try {
      const r = await api.clearProxies();
      setCache(r);
      toast(r.deleted === 1 ? "Deleted 1 preview copy." : `Deleted ${r.deleted} preview copies.`, "success");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <SettingRow title="Preview copies of big clips (proxies)" hint={`${PROXY_HINT[mode]} Renders always use the original.`}>
        <Segmented name="proxy-mode" size="sm" value={mode} onChange={setMode}
          options={[{ value: "off", label: "Off" }, { value: "auto", label: "Auto" }, { value: "prefer", label: "Prefer" }]} />
      </SettingRow>
      {mode !== "off" && (
        <SettingRow title="Preview copy size" hint="Smaller plays and scrubs more lightly; bigger looks sharper in the preview. Clicking Proxy on the preview makes one clip's copy again or plays its original.">
          <Segmented name="proxy-size" size="sm" value={String(size)} onChange={(v) => setSize(Number(v) as ProxySize)}
            options={[{ value: "540", label: "540p" }, { value: "720", label: "720p" }, { value: "1080", label: "1080p" }]} />
        </SettingRow>
      )}
      <SettingRow
        title="Preview copies made"
        hint={cache ? `${cache.count} ${cache.count === 1 ? "copy" : "copies"}, ${gb(cache.bytes)} (the oldest go past ${gb(cache.limit)})${cache.busy ? ` · ${cache.busy} being made` : ""}. Deleting them never touches your clips; they're made again when needed.` : "Checking…"}
      >
        <Button size="sm" icon={<Trash2 className="size-3.5" />} loading={busy} disabled={!cache?.count} onClick={() => void clear()}>
          Delete copies
        </Button>
      </SettingRow>
    </>
  );
}

/** Whether renders may use the graphics card: one setting for encoding and decoding (render.gpu_ok in the engine). */
function EncoderRow() {
  const toast = useToast();
  const [choice, setChoice] = useState<"auto" | "cpu" | null>(null);
  useEffect(() => {
    api.renderEncoder().then((r) => setChoice(r.encoder), () => {});
  }, []);
  async function pick(next: "auto" | "cpu") {
    const was = choice;
    setChoice(next);
    try {
      await api.saveRenderEncoder(next);
    } catch (e) {
      setChoice(was);
      toast((e as Error).message, "error");
    }
  }
  if (!choice) return null;
  return (
    <SettingRow
      title="Render on"
      hint={choice === "auto"
        ? "The graphics card encodes and decodes when its test passed and it has 1 GB of video memory free; otherwise, or if it fails mid-render, that step runs on the CPU."
        : "Everything renders on the CPU: slower, but nothing runs on the graphics card (for a driver problem, or to keep it free)."}
    >
      <Segmented name="render-encoder" size="sm" value={choice} onChange={(v) => void pick(v as "auto" | "cpu")}
        options={[{ value: "auto", label: "Auto" }, { value: "cpu", label: "CPU only" }]} />
    </SettingRow>
  );
}

function PerformanceRows() {
  const toast = useToast();
  const [status, setStatus] = useState<GpuStatus | null>(null);
  const [metrics, setMetrics] = useState<GpuMetrics | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [browser] = useState(browserCaps);

  useEffect(() => {
    api.gpuStatus().then(setStatus, (e) => setError((e as Error).message));
  }, []);
  useEffect(() => {
    // live use only while this section is on screen: no polling in the background
    let timer: ReturnType<typeof setInterval> | undefined;
    const el = document.getElementById("performance");
    const poll = () => api.gpuMetrics().then(setMetrics, () => {});
    const seen = new IntersectionObserver(([e]) => {
      clearInterval(timer);
      if (e.isIntersecting) {
        poll();
        timer = setInterval(poll, 2000);
      }
    });
    if (el) seen.observe(el);
    return () => {
      seen.disconnect();
      clearInterval(timer);
    };
  }, []);

  async function refresh() {
    setBusy(true);
    try {
      setStatus(await api.gpuRefresh());
      setError("");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusy(false);
    }
  }

  async function copyReport() {
    try {
      const report = { ...(await api.mediaDiagnostics()), preview: browser, previewPlayback: previewMetrics, userAgent: navigator.userAgent };
      await navigator.clipboard.writeText(JSON.stringify(report, null, 2));
      toast("Report copied.", "success");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }

  if (!status) return <p className={`m-0 p-4 text-base ${error ? "text-danger" : "text-ink-soft"}`}>{error || "Testing the graphics card and FFmpeg…"}</p>;
  const { gpu, ffmpeg: ff } = status;
  const row = (title: string, state: CapabilityState, hint: string, err?: string) => (
    <SettingRow key={title} title={title} hint={err ? `${hint} ${err}` : hint}>
      <span className={`text-sm font-semibold ${state === "available" ? "text-ok" : state === "unknown" || state === "unsupported" ? "text-ink-soft" : "text-danger"}`}>
        {STATE_LABEL[state]}
      </span>
    </SettingRow>
  );
  const fallback = (state: CapabilityState) => (state === "available" ? "" : " The CPU does this instead.");
  return (
    <>
      <SettingRow
        title={gpu.name ?? "Graphics card"}
        hint={gpu.state === "available" ? `${gb(gpu.dedicated_memory_bytes)} of video memory, driver ${gpu.driver_version}.` : gpu.error ?? "No NVIDIA card found. Everything runs on the CPU."}
      >
        <span className={`text-sm font-semibold ${gpu.state === "available" ? "text-ok" : "text-ink-soft"}`}>{gpu.state === "available" ? "Detected" : STATE_LABEL[gpu.state]}</span>
      </SettingRow>
      {metrics?.gpu_utilization != null && (
        <SettingRow title="In use now" hint={`GPU ${metrics.gpu_utilization}% · video memory ${gb(metrics.memory_used_bytes)} of ${gb(metrics.memory_total_bytes)} · encoder ${metrics.encoder_utilization ?? "?"}% · decoder ${metrics.decoder_utilization ?? "?"}%`}>
          <span />
        </SettingRow>
      )}
      <SettingRow title="FFmpeg" hint={`${ff.version ?? "Not found."}${ff.path_kind ? ` (${ff.path_kind === "bundled" ? "comes with the app" : "installed on this computer"})` : ""}`}>
        <span />
      </SettingRow>
      {row("NVENC H.264 (video encoding)", ff.nvenc_h264, `Renders and exports on the graphics card.${fallback(ff.nvenc_h264)}`, ff.errors.nvenc_h264)}
      {row("NVENC HEVC", ff.nvenc_hevc, "Not used yet.", ff.errors.nvenc_hevc)}
      {row("NVDEC (video decoding)", ff.nvdec, "The graphics card's video decoder answers.", ff.errors.nvdec)}
      {row("CUDA decoding in FFmpeg", ff.cuda_hwaccel, `Renders and preview copies decode clips bigger than 1080p (4K, 1440p) on the graphics card; 1080p is as fast on the CPU.${fallback(ff.cuda_hwaccel)}`, ff.errors.cuda_hwaccel)}
      <EncoderRow />
      {row("Caption drawing (libass)", ff.libass, ff.libass === "available" ? "Captions burn in." : "This FFmpeg can't draw captions.")}
      {row("WebGL2 in the preview", browser.software ? "unavailable" : browser.webgl2,
        browser.software ? `The editor is drawing in software (${browser.renderer}), not on the graphics card: check the graphics driver.` : `Drawing on the graphics card in the editor${browser.renderer ? ` (${browser.renderer})` : ""}.`)}
      <SettingRow title="Preview playback this session" hint={previewLine()}>
        <span />
      </SettingRow>
      <ProxyRows />
      {row("WebCodecs in the preview", browser.webcodecs, "Not used yet.")}
      <SettingRow title="Hardware video decoding in the preview" hint="The editor's browser engine (WebView2) decides this itself; the app can't see or change it.">
        <span className="text-sm font-semibold text-ink-soft">Browser-managed</span>
      </SettingRow>
      <SettingRow title="Checks" hint={`Last checked ${new Date(status.checked_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}.`}>
        <div className="flex gap-2">
          <Button size="sm" icon={<Copy className="size-3.5" />} onClick={() => void copyReport()}>
            Copy report
          </Button>
          <Button size="sm" loading={busy} onClick={() => void refresh()}>
            Check again
          </Button>
        </div>
      </SettingRow>
    </>
  );
}

/* ---------- Storage (where the library is kept) ---------- */

/** After the folders change the engine restarts on them: wait until it answers again. */
async function waitForEngine() {
  await new Promise((r) => window.setTimeout(r, 1500));
  for (let i = 0; i < 60; i++) {
    try {
      await api.locations();
      return;
    } catch {
      await new Promise((r) => window.setTimeout(r, 1000));
    }
  }
}

type FolderKey = "data" | "videos";
const FOLDERS: Record<FolderKey, { name: string; does: string; pick: string }> = {
  data: {
    name: "Data folder",
    does: "Drafts, uploads, downloaded footage and music, fonts, campaigns and your keys.",
    pick: "Choose the data folder",
  },
  videos: { name: "Finished videos", does: "Every rendered video, with its thumbnail and post text.", pick: "Choose the folder for finished videos" },
};

const size = (b: number) => (b >= 1e9 ? `${(b / 1e9).toFixed(1)} GB` : `${Math.max(Math.round(b / 1e6), b ? 1 : 0)} MB`);
/** Groups that can't be undone start unticked; the rest only cost a download or a redraw. */
const KEEP_BY_DEFAULT = new Set(["old", "removed"]);

function CleanUp() {
  const toast = useToast();
  const [groups, setGroups] = useState<CleanupGroup[] | null>(null);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [error, setError] = useState("");
  const [sure, setSure] = useState(false);
  const [busy, setBusy] = useState(false);

  const scan = () => {
    setGroups(null);
    setError("");
    api
      .cleanupScan()
      .then((r) => {
        setGroups(r.groups);
        setPicked(new Set(r.groups.filter((g) => !KEEP_BY_DEFAULT.has(g.id)).map((g) => g.id)));
      })
      .catch((e) => setError((e as Error).message));
  };
  useEffect(() => {
    const t = setTimeout(scan, 0); // a timer callback, so the first scan isn't a setState in the effect body
    return () => clearTimeout(t);
  }, []);

  if (!groups) return <p className={`m-0 p-4 text-base ${error ? "text-danger" : "text-ink-soft"}`}>{error || "Looking for files nothing uses…"}</p>;
  if (groups.length === 0) return <p className="m-0 p-4 text-base text-ink-soft">Nothing to clean up: every file is in use.</p>;
  const total = groups.filter((g) => picked.has(g.id)).reduce((n, g) => n + g.bytes, 0);

  async function run() {
    setBusy(true);
    try {
      const r = await api.cleanupRun([...picked]);
      toast(`Freed ${size(r.freed)} (${r.files} files)${r.failed ? `. ${r.failed} are open in another program and stayed.` : ""}`, "success");
      scan();
    } catch (e) {
      toast((e as Error).message, "error");
    }
    setSure(false);
    setBusy(false);
  }

  return (
    <>
      {groups.map((g) => (
        <label key={g.id} className="grid cursor-pointer gap-1 p-4 sm:grid-cols-[auto_minmax(0,1fr)_auto] sm:gap-x-3">
          <input
            type="checkbox"
            className="mt-1 size-4 accent-cobalt"
            checked={picked.has(g.id)}
            disabled={busy}
            onChange={(e) => {
              setSure(false);
              setPicked((p) => {
                const next = new Set(p);
                if (e.target.checked) next.add(g.id);
                else next.delete(g.id);
                return next;
              });
            }}
          />
          <span className="min-w-0">
            <span className="block text-md font-semibold">{g.label}</span>
            <span className="block text-base text-ink-soft">{g.hint}</span>
            <span className="block text-sm text-ink-soft">If deleted: {g.cost}</span>
            <span className="block truncate text-sm text-ink-soft">
              {g.files} files, e.g. {g.examples.join(", ")}
            </span>
          </span>
          <span className="text-md font-semibold tabular-nums sm:text-right">{size(g.bytes)}</span>
        </label>
      ))}
      <div className="flex flex-wrap items-center gap-2 p-4">
        <Button
          size="sm"
          variant={sure ? "primary" : "secondary"}
          icon={<Trash2 className="size-3.5" />}
          loading={busy}
          disabled={busy || total === 0}
          onClick={() => (sure ? void run() : setSure(true))}
        >
          {sure ? `Click again to delete ${size(total)}` : total ? `Free ${size(total)}` : "Pick something to free"}
        </Button>
        <Button size="sm" variant="ghost" disabled={busy} onClick={scan}>
          Check again
        </Button>
        <span className="text-sm text-ink-soft">Deleted files don&apos;t go to the recycle bin. Videos you have finished are never touched.</span>
      </div>
    </>
  );
}

function Storage() {
  const toast = useToast();
  const [loc, setLoc] = useState<Locations | null>(null);
  const [error, setError] = useState("");
  const [typing, setTyping] = useState<{ which: FolderKey; value: string } | null>(null); // browser: no folder picker
  const [pending, setPending] = useState<{ data: string; videos: string } | null>(null); // a move waiting for "Move"
  const [moving, setMoving] = useState(false);

  useEffect(() => {
    api.locations().then(setLoc).catch((e) => setError((e as Error).message));
  }, []);

  if (!loc) return <p className={`m-0 p-4 text-base ${error ? "text-danger" : "text-ink-soft"}`}>{error || "Checking folders…"}</p>;

  const current = { data: loc.data, videos: loc.videos_default ? "" : loc.videos };
  const propose = (which: FolderKey, path: string) => {
    setTyping(null);
    const next = { ...current, [which]: path.trim() };
    if (next.data !== current.data || next.videos !== current.videos) setPending(next);
  };

  async function choose(which: FolderKey) {
    const start = which === "data" ? loc!.data : loc!.videos;
    try {
      const picked = await pickFolder(FOLDERS[which].pick, start);
      if (picked === undefined) setTyping({ which, value: start });
      else if (picked) propose(which, picked);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }

  async function open(which: FolderKey) {
    try {
      await api.openLocation(which);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }

  async function move() {
    if (!pending) return;
    setMoving(true);
    try {
      const r = await api.moveLocations(pending.data, pending.videos);
      await waitForEngine();
      toast(r.left_behind ? `Moved. ${r.left_behind} older duplicate files stayed in the old folder.` : "Moved. Your library is in its new folder.", "success");
      window.location.reload(); // every list on the page came from the old folders
    } catch (e) {
      toast((e as Error).message, "error");
      setMoving(false);
    }
  }

  const videosNote = pending && !pending.videos ? `${pending.data}\\output` : pending?.videos;
  return (
    <>
      {(Object.keys(FOLDERS) as FolderKey[]).map((which) => {
        const path = which === "data" ? loc.data : loc.videos;
        return (
          <div key={which} className="grid gap-3 p-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-start">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="text-md font-semibold">{FOLDERS[which].name}</span>
                {which === "videos" && loc.videos_default && <StatusDot on={false}>Inside the data folder</StatusDot>}
              </div>
              <p className="m-0 mt-0.5 text-base text-ink-soft">{FOLDERS[which].does}</p>
              <code className="mt-1.5 block truncate text-sm text-ink" title={path}>
                {path}
              </code>
            </div>
            <div className="flex flex-wrap gap-1">
              <Button size="sm" variant="ghost" icon={<FolderOpen className="size-3.5" />} onClick={() => open(which)}>
                Open
              </Button>
              {!loc.locked && (
                <Button size="sm" variant="secondary" disabled={moving} onClick={() => choose(which)}>
                  Change…
                </Button>
              )}
              {which === "videos" && !loc.videos_default && !loc.locked && (
                <Button size="sm" variant="ghost" disabled={moving} onClick={() => propose("videos", "")}>
                  Use default
                </Button>
              )}
            </div>
            {typing?.which === which && (
              <form
                className="flex gap-2 sm:col-span-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (typing.value.trim()) propose(which, typing.value);
                }}
              >
                <input
                  aria-label={`${FOLDERS[which].name} path`}
                  autoFocus
                  spellCheck={false}
                  value={typing.value}
                  onChange={(e) => setTyping({ which, value: e.target.value })}
                  placeholder="Full folder path, e.g. D:\Shorts Studio"
                  className="field-input h-9 min-w-0 flex-1 py-0 text-base"
                />
                <Button type="submit" size="sm" variant="primary" className="h-9" disabled={!typing.value.trim()}>
                  Next
                </Button>
                <Button size="sm" variant="ghost" className="h-9" onClick={() => setTyping(null)}>
                  Cancel
                </Button>
              </form>
            )}
          </div>
        );
      })}
      {loc.locked && <p className="m-0 p-4 text-base text-ink-soft">The data folder is set by CRCONTENT_DATA_DIR, so it can&apos;t be changed here.</p>}
      {pending && (
        <div className="grid gap-3 bg-caption/15 p-4">
          <div className="text-base">
            <p className="m-0 font-semibold">Move your files?</p>
            <ul className="m-0 mt-1 grid gap-0.5 pl-4 text-ink-soft">
              {pending.data !== current.data && (
                <li>
                  Data → <code className="text-ink">{pending.data}</code>
                </li>
              )}
              {(pending.videos !== current.videos || (!pending.videos && pending.data !== current.data)) && (
                <li>
                  Finished videos → <code className="text-ink">{videosNote}</code>
                </li>
              )}
            </ul>
            <p className="m-0 mt-1.5 text-ink-soft">
              Files are moved, not copied. Anything already in the new folder is kept. Moving to another drive can take a few minutes; the engine restarts when
              it&apos;s done.
            </p>
          </div>
          <div className="flex gap-2">
            <Button size="sm" variant="primary" loading={moving} onClick={move}>
              {moving ? "Moving…" : "Move files"}
            </Button>
            <Button size="sm" variant="ghost" disabled={moving} onClick={() => setPending(null)}>
              Cancel
            </Button>
          </div>
        </div>
      )}
    </>
  );
}

/* ---------- Channels (YouTube / TikTok) ---------- */

/** The developer app keys a platform needs before "Connect" (the secret never comes back from the engine). */
function AppKeysForm({
  platform,
  account,
  redirectUri,
  onSaved,
  onCancel,
}: {
  platform: Platform;
  account: PublishAccount;
  redirectUri: string;
  onSaved: (accounts: PublishAccounts) => void;
  onCancel?: () => void;
}) {
  const toast = useToast();
  const [clientId, setClientId] = useState(account.client_id);
  const [secret, setSecret] = useState("");
  const [saving, setSaving] = useState(false);
  const changesApp = account.configured && clientId.trim() !== account.client_id;

  async function save(keys: { client_id: string; client_secret: string }) {
    setSaving(true);
    try {
      onSaved(await api.savePublishApp(platform, keys));
      toast(keys.client_id ? `${PLATFORM_NAMES[platform]} app keys saved` : `${PLATFORM_NAMES[platform]} app keys removed`, "success");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form
      className="grid gap-3 rounded-lg bg-sunken p-3.5"
      onSubmit={(e) => {
        e.preventDefault();
        void save({ client_id: clientId, client_secret: secret });
      }}
    >
      <p className="m-0 max-w-[62ch] text-base text-ink-soft">
        {HOW_TO[platform].steps}{" "}
        <a href={HOW_TO[platform].url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-cobalt">
          Open developer console <ExternalLink className="size-3" />
        </a>
      </p>
      <div className="grid gap-1.5">
        <span className="field-label">Redirect URI</span>
        <div className="flex items-center gap-1 rounded-md border border-line bg-panel py-0.5 pr-0.5 pl-3">
          <code className="min-w-0 flex-1 truncate text-sm">{redirectUri}</code>
          <IconButton
            label="Copy redirect URI"
            onClick={async () => {
              await navigator.clipboard.writeText(redirectUri);
              toast("Redirect URI copied", "success");
            }}
          >
            <Copy className="size-4" />
          </IconButton>
        </div>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1.5">
          <span className="field-label">{ID_LABEL[platform]}</span>
          <input className="field-input h-9 py-0 text-base" autoComplete="off" spellCheck={false} value={clientId} onChange={(e) => setClientId(e.target.value)} />
        </label>
        <label className="grid gap-1.5">
          <span className="field-label">Client secret</span>
          <input
            type="password"
            className="field-input h-9 py-0 text-base"
            placeholder={account.configured && !changesApp ? "Saved. Leave empty to keep it." : ""}
            autoComplete="off"
            value={secret}
            onChange={(e) => setSecret(e.target.value)}
          />
        </label>
      </div>
      {changesApp && account.connected && (
        <p className="m-0 text-sm text-warn">Saving a different app disconnects {account.account}. Connect again afterwards.</p>
      )}
      <div className="flex items-center gap-1">
        <Button type="submit" size="sm" variant="primary" loading={saving} disabled={!clientId.trim() || (!secret.trim() && (!account.configured || changesApp))}>
          Save app keys
        </Button>
        {onCancel && (
          <Button size="sm" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
        {account.configured && (
          <Button size="sm" variant="danger" className="ml-auto" disabled={saving} onClick={() => save({ client_id: "", client_secret: "" })}>
            Remove app keys
          </Button>
        )}
      </div>
    </form>
  );
}

/** When auto-upload posts: right after each render, or at the next free time of day from a list. */
function PostingTimes({
  platform,
  account,
  onChange,
}: {
  platform: Platform;
  account: PublishAccount;
  onChange: (s: { when?: "now" | "slots"; times?: string[] }) => void;
}) {
  const [adding, setAdding] = useState("12:00");
  const add = () => adding && !account.times.includes(adding) && onChange({ times: [...account.times, adding] });
  return (
    <div className="grid gap-2.5 rounded-lg bg-sunken p-3">
      <div className="flex flex-wrap items-center gap-3">
        <span className="field-label">New renders upload</span>
        <Segmented
          name={`when-${platform}`}
          size="sm"
          value={account.when}
          onChange={(when) => onChange({ when })}
          options={[
            { value: "now", label: "Right away" },
            { value: "slots", label: "At set times" },
          ]}
        />
      </div>
      {account.when === "slots" && (
        <>
          <div className="flex flex-wrap items-center gap-1.5">
            {account.times.map((t) => (
              <span key={t} className="inline-flex h-7 items-center gap-1 rounded-full border border-line bg-panel pr-1 pl-2.5 text-sm font-semibold tabular-nums">
                {t}
                <button
                  type="button"
                  aria-label={`Remove ${t}`}
                  disabled={account.times.length === 1}
                  onClick={() => onChange({ times: account.times.filter((x) => x !== t) })}
                  className="grid size-5 cursor-pointer place-items-center rounded-full border-0 bg-transparent text-ink-soft hover:bg-ink/[0.06] hover:text-danger disabled:cursor-not-allowed disabled:opacity-30"
                >
                  <X className="size-3" />
                </button>
              </span>
            ))}
            <span className="flex items-center gap-1">
              <input
                aria-label="Posting time to add"
                type="time"
                className="field-input h-7 w-[110px] py-0 text-sm"
                value={adding}
                onChange={(e) => setAdding(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && add()}
              />
              <IconButton label="Add posting time" onClick={add}>
                <Plus className="size-4" />
              </IconButton>
            </span>
          </div>
          <p className="m-0 text-sm text-ink-soft">Each new video takes the next free time, one per slot, so a batch of clips spreads over the days.</p>
        </>
      )}
    </div>
  );
}

/** The connected YouTube channels: which one is the default, and disconnecting one. */
function YouTubeChannels({ accounts, setAccounts }: { accounts: PublishAccounts; setAccounts: (a: PublishAccounts) => void }) {
  const toast = useToast();
  const a = accounts.youtube;
  const channels = a.channels ?? [];
  if (channels.length === 0) return null;

  async function run(call: Promise<PublishAccounts>) {
    try {
      setAccounts(await call);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }

  return (
    <div className="grid gap-1.5">
      <ul className="m-0 grid list-none gap-1 p-0">
        {channels.map((c) => {
          const isDefault = c.id === a.channel;
          return (
            <li key={c.id} className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg bg-sunken py-1.5 pr-1.5 pl-3">
              <span className="min-w-0 truncate text-base font-semibold">{c.name || c.id}</span>
              {isDefault && channels.length > 1 && (
                <span className="rounded-full bg-cobalt/10 px-2 py-0.5 text-xs font-semibold text-cobalt">Default</span>
              )}
              {!c.can_comment && (a.comment ?? true) && <span className="text-sm text-warn">Connect again to allow comments</span>}
              <span className="ml-auto flex items-center gap-1">
                {!isDefault && (
                  <Button size="sm" variant="ghost" onClick={() => run(api.publishSettings("youtube", { channel: c.id }))}>
                    Make default
                  </Button>
                )}
                <Button
                  size="sm"
                  variant="ghost"
                  icon={<LogOut className="size-3.5" />}
                  aria-label={`Disconnect ${c.name || c.id}`}
                  onClick={() => run(api.disconnectPlatform("youtube", c.id))}
                >
                  Disconnect
                </Button>
              </span>
            </li>
          );
        })}
      </ul>
      {channels.length > 1 && (
        <p className="m-0 text-sm text-ink-soft">
          Uploads go to the default channel unless you pick another on the video&apos;s Upload card. Auto-uploads and set-time uploads always use the default.
        </p>
      )}
    </div>
  );
}

function ChannelRow({ platform, accounts, setAccounts }: { platform: Platform; accounts: PublishAccounts; setAccounts: (a: PublishAccounts) => void }) {
  const toast = useToast();
  const a = accounts[platform];
  const youtube = platform === "youtube" && !!a.channels; // an older engine has no channel list: one account only
  const multi = youtube && (a.channels?.length ?? 0) > 1;
  const meta = META.includes(platform);
  const sharesKeys = platform === "instagram"; // its app keys are the Meta app's, edited on the Facebook row
  const [editingKeys, setEditingKeys] = useState(false);
  const [signInUrl, setSignInUrl] = useState("");

  async function connect() {
    try {
      const { url } = await api.connectPlatform(platform);
      setSignInUrl(url);
      setAccounts(await api.publishAccounts());
      toast(`Finish signing in to ${PLATFORM_NAMES[platform]} in your browser`, "success");
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }

  async function change(settings: Parameters<typeof api.publishSettings>[1]) {
    try {
      setAccounts(await api.publishSettings(platform, settings));
    } catch (e) {
      toast((e as Error).message, "error");
    }
  }

  return (
    <div className="grid gap-4 p-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="text-md font-semibold">{PLATFORM_NAMES[platform]}</span>
        <StatusDot on={a.connected}>
          {!a.connected
            ? a.no_linked_account
              ? "No Instagram account linked"
              : a.configured
                ? "Not connected"
                : sharesKeys
                  ? "Needs the Meta app keys"
                  : "Needs app keys"
            : multi
              ? `${a.channels?.length} channels`
              : a.account}
        </StatusDot>
        <span className="ml-auto flex items-center gap-1">
          {a.configured && !a.connected && (
            <Button size="sm" variant="primary" loading={a.connecting} onClick={connect}>
              {a.no_linked_account ? "Connect again" : "Connect"}
            </Button>
          )}
          {a.configured && a.connected && youtube && (
            <Button size="sm" variant="ghost" icon={<Plus className="size-3.5" />} loading={a.connecting} onClick={connect}>
              Add channel
            </Button>
          )}
          {(a.connected || (meta && accounts.facebook.connected)) && !youtube && (
            <Button
              size="sm"
              variant="ghost"
              icon={<LogOut className="size-3.5" />}
              title={meta ? "Facebook and Instagram share one sign-in: this disconnects both" : undefined}
              onClick={async () => setAccounts(await api.disconnectPlatform(platform))}
            >
              Disconnect
            </Button>
          )}
          {a.configured && !sharesKeys && (
            <Button size="sm" variant="ghost" icon={<KeyRound className="size-3.5" />} aria-expanded={editingKeys} onClick={() => setEditingKeys((v) => !v)}>
              App keys
            </Button>
          )}
        </span>
      </div>
      {a.connecting && signInUrl && (
        <p className="m-0 text-sm break-all text-ink-soft">
          Waiting for the sign-in in your browser. If no browser opened,{" "}
          <a href={signInUrl} target="_blank" rel="noreferrer" className="text-cobalt">
            open the sign-in page
          </a>
          .
        </p>
      )}
      {youtube && a.connecting && a.connected && (
        <p className="m-0 text-sm text-ink-soft">
          On Google&apos;s sign-in, pick the account (or brand account) that owns the channel to add. Signing in to a channel that&apos;s already here renews it.
        </p>
      )}
      {youtube && a.connected && <YouTubeChannels accounts={accounts} setAccounts={setAccounts} />}
      {sharesKeys && !a.configured && (
        <p className="m-0 text-sm text-ink-soft">Instagram uses the same Meta app as Facebook: add its App ID and secret on the Facebook row above.</p>
      )}
      {meta && a.no_linked_account && (
        <p className="m-0 text-sm text-warn">
          None of your Pages has an Instagram account linked. Switch Instagram to a professional (Business or Creator) account, link it to your Page in the
          Instagram app (Settings → Account Center or Edit profile → Page), then press Connect again and allow Instagram.
        </p>
      )}
      {meta && !a.connected && a.configured && !a.no_linked_account && (
        <p className="m-0 text-sm text-ink-soft">
          One sign-in connects both Facebook and Instagram. When Facebook asks, choose your Page and its Instagram account and allow every permission.
        </p>
      )}
      {(!a.configured || editingKeys) && !sharesKeys && (
        <AppKeysForm
          key={`${platform}-${a.client_id}`}
          platform={platform}
          account={a}
          redirectUri={accounts.redirect_uri[platform]}
          onSaved={(next) => {
            setAccounts(next);
            setEditingKeys(false);
          }}
          onCancel={a.configured ? () => setEditingKeys(false) : undefined}
        />
      )}
      {a.connected && (
        <div className="grid gap-3 sm:grid-cols-[repeat(3,minmax(0,1fr))]">
          {platform === "tiktok" && (
            <label className="grid gap-1.5">
              <span className="field-label">Upload as</span>
              <select className="field-input h-9 py-0 text-base" value={a.mode} onChange={(e) => change({ mode: e.target.value as "direct" | "draft" })}>
                <option value="direct">Post directly</option>
                <option value="draft">TikTok draft</option>
              </select>
            </label>
          )}
          {platform === "facebook" && (a.pages?.length ?? 0) > 1 && (
            <label className="grid gap-1.5">
              <span className="field-label">Post to Page</span>
              <select className="field-input h-9 py-0 text-base" value={a.page} onChange={(e) => change({ page: e.target.value })}>
                {a.pages?.map((pg) => (
                  <option key={pg.id} value={pg.id}>
                    {pg.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          {platform === "instagram" && (a.accounts?.length ?? 0) > 1 && (
            <label className="grid gap-1.5">
              <span className="field-label">Post to account</span>
              <select className="field-input h-9 py-0 text-base" value={a.account_id} onChange={(e) => change({ account_id: e.target.value })}>
                {a.accounts?.map((ac) => (
                  <option key={ac.id} value={ac.id}>
                    {ac.name} ({ac.page})
                  </option>
                ))}
              </select>
            </label>
          )}
          {(platform === "youtube" || (platform === "tiktok" && a.mode !== "draft")) && (
            <label className="grid gap-1.5">
              <span className="field-label">Who can watch</span>
              <select className="field-input h-9 py-0 text-base" value={a.privacy} onChange={(e) => change({ privacy: e.target.value })}>
                {(platform === "youtube" ? YT_PRIVACY : TT_PRIVACY).map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="flex items-center gap-2 self-end pb-2 text-base font-semibold">
            <input type="checkbox" checked={a.auto} onChange={(e) => change({ auto: e.target.checked })} className="size-4 accent-cobalt" />
            Upload new renders automatically
          </label>
          {platform === "youtube" && accounts.youtube_categories && (
            <label className="grid gap-1.5">
              <span className="field-label">Category</span>
              <select className="field-input h-9 py-0 text-base" value={a.category ?? "auto"} onChange={(e) => change({ category: e.target.value })}>
                <option value="auto">Auto (Music for music videos, else People &amp; Blogs)</option>
                {Object.entries(accounts.youtube_categories).map(([id, name]) => (
                  <option key={id} value={id}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          )}
          {platform === "instagram" && (
            <label className="flex items-center gap-2 text-base font-semibold sm:col-span-3">
              <input type="checkbox" checked={a.share_to_feed ?? true} onChange={(e) => change({ share_to_feed: e.target.checked })} className="size-4 accent-cobalt" />
              Also show Reels in the profile grid
            </label>
          )}
          {meta && (
            <p className="m-0 text-sm text-ink-soft sm:col-span-3">
              {platform === "facebook"
                ? "Vertical videos up to 90 seconds post as public Reels; longer or landscape videos as regular Page videos."
                : "Videos post as public Reels, with your thumbnail's frame as the cover."}
            </p>
          )}
          {platform === "youtube" && (
            <label className="flex items-center gap-2 text-base font-semibold sm:col-span-3">
              <input type="checkbox" checked={a.comment ?? true} onChange={(e) => change({ comment: e.target.checked })} className="size-4 accent-cobalt" />
              Post Gemini&apos;s fact-check comment after upload (a comment you write is always posted)
            </label>
          )}
        </div>
      )}
      {platform === "youtube" && !youtube && a.connected && (a.comment ?? true) && a.can_comment === false && (
        <p className="m-0 text-sm text-warn">
          To post comments, YouTube needs one more permission: press Disconnect, then Connect, and allow it. Until then the comment is only shown for you to copy.
        </p>
      )}
      {a.connected && a.auto && <PostingTimes platform={platform} account={a} onChange={change} />}
      {platform === "tiktok" && a.connected && a.mode === "direct" && a.privacy !== "SELF_ONLY" && (
        <p className="m-0 text-sm text-ink-soft">
          Until TikTok audits your developer app, direct posts can only be &ldquo;Only me&rdquo;. Choose TikTok draft to post publicly from the app.
        </p>
      )}
    </div>
  );
}

const STATUS_TEXT: Record<ScheduledUpload["status"], string> = { scheduled: "Scheduled", uploading: "Uploading", done: "Uploaded", error: "Failed" };

/** Every scheduled upload (and the latest finished ones), with a way to cancel what hasn't started. */
function UploadQueue() {
  const toast = useToast();
  const [items, setItems] = useState<ScheduledUpload[] | null>(null);
  useEffect(() => {
    const load = () => api.schedule().then(setItems).catch(() => setItems([]));
    void load();
    const t = window.setInterval(load, 15000);
    return () => window.clearInterval(t);
  }, []);
  if (items === null) return <p className="m-0 p-4 text-base text-ink-soft">Loading…</p>;
  if (items.length === 0) {
    return <p className="m-0 p-4 text-base text-ink-soft">Nothing scheduled. Schedule a video from its Upload card, or turn on auto-upload at set times.</p>;
  }
  return (
    <ul className="m-0 list-none divide-y divide-line p-0">
      {items.slice(0, 30).map((i) => (
        <li key={i.id} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 px-4 py-2.5">
          <span className="min-w-0">
            <span className="block truncate text-base font-semibold">{i.title}</span>
            <span className="flex flex-wrap items-center gap-x-2 text-sm text-ink-soft">
              <CalendarClock className="size-3.5" />
              {PLATFORM_NAMES[i.platform]}
              {i.channel_name ? ` (${i.channel_name})` : ""},{" "}
              {new Date(i.at).toLocaleString(undefined, { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}
              <span className={`font-semibold ${i.status === "done" ? "text-ok" : i.status === "error" ? "text-danger" : "text-ink"}`}>{STATUS_TEXT[i.status]}</span>
              {i.source === "auto" && <span>auto</span>}
              {i.url && (
                <a href={i.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-cobalt">
                  view <ExternalLink className="size-3" />
                </a>
              )}
            </span>
            {i.error && <span className="block text-sm text-danger">{i.error}</span>}
          </span>
          {i.status === "scheduled" && (
            <Button
              size="sm"
              variant="ghost"
              onClick={async () => {
                try {
                  await api.cancelScheduled(i.id);
                  setItems((all) => all?.filter((x) => x.id !== i.id) ?? all);
                } catch (e) {
                  toast((e as Error).message, "error");
                }
              }}
            >
              Cancel
            </Button>
          )}
        </li>
      ))}
    </ul>
  );
}

/** Settings: the keys for Gemini and the media services, the channels videos upload to, and where files are kept. */
export function Settings({ onKeysChanged }: { onKeysChanged: () => void }) {
  const [keys, setKeys] = useState<ServiceKeys | null>(null);
  const [accounts, setAccounts] = useState<PublishAccounts | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.serviceKeys().then(setKeys).catch((e) => setError((e as Error).message));
    api.publishAccounts().then(setAccounts).catch((e) => setError((e as Error).message));
  }, []);

  // while a sign-in is open in the browser, check every few seconds whether it finished
  const connecting = !!accounts && PLATFORMS.some((p) => accounts[p]?.connecting);
  useEffect(() => {
    if (!connecting) return;
    const t = window.setInterval(() => api.publishAccounts().then(setAccounts).catch(() => {}), 2500);
    return () => window.clearInterval(t);
  }, [connecting]);

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto grid max-w-[880px] gap-10 px-4 py-8 sm:px-8 lg:grid-cols-[160px_minmax(0,1fr)]">
        <aside className="hidden lg:block">
          <SectionNav />
        </aside>
        <div className="grid min-w-0 gap-10">
          <header>
            <h1 className="page-title m-0">Settings</h1>
            <p className="page-intro m-0 mt-1">Keys and accounts are saved on this computer only.</p>
            {error && <p className="m-0 mt-3 text-base text-danger">{error}</p>}
          </header>
          <Section id="account" title="Account" intro="Sign in with Google to use your library on any computer. API keys and connected channels stay on each computer.">
            <AccountRows />
          </Section>
          <Section id="services" title="Services" intro="The AI and media services the studio uses. Changes apply right away, no restart needed.">
            {SERVICES.map((s) => (
              <ServiceRow
                key={s.key}
                service={s}
                state={keys?.[s.key]}
                onSaved={(k) => {
                  setKeys(k);
                  onKeysChanged();
                }}
              />
            ))}
            <GeminiUsageRow />
          </Section>
          <Section
            id="channels"
            title="Channels"
            intro="Connect the accounts your videos upload to. Each one uses your own developer app, then you sign in once."
          >
            {accounts ? (
              PLATFORMS.filter((p) => accounts[p]).map((p) => <ChannelRow key={p} platform={p} accounts={accounts} setAccounts={setAccounts} />)
            ) : (
              <p className="m-0 p-4 text-base text-ink-soft">Checking accounts…</p>
            )}
          </Section>
          <Section
            id="journey"
            title="Your journey"
            intro="Viewers stick with a channel they feel they're growing with. Say where you are, and Gemini works one honest line about it into each description it writes, never into the video itself."
          >
            <JourneyRow />
          </Section>
          <Section
            id="queue"
            title="Upload queue"
            intro="Scheduled uploads go out while the app runs (also in the background, from the tray or menu bar). Anything that came due while it wasn't running goes out when it starts."
          >
            <BackgroundRow />
            <UploadQueue />
          </Section>
          <Section
            id="scene-art"
            title="AI features"
            intro="Accurate lyric timing, beat-cut music videos and AI scene art (anime, cinematic or flat 2D pictures), running on this computer for free after a one-time download."
          >
            <SceneArt />
          </Section>
          <Section
            id="long-videos"
            title="Long videos"
            intro="The last 15 seconds of a long video are its end card. Its layout leaves room for the video and subscribe buttons you add in YouTube Studio. A new channel with no other videos: Subscribe only."
          >
            <EndCardRows />
          </Section>
          <Section id="appearance" title="Appearance" intro="How the studio looks on this computer.">
            <AppearanceRows />
          </Section>
          <Section id="fonts" title="Caption fonts" intro="The fonts your channels' captions and headlines use. A font this computer doesn't have is replaced by a plain one in your videos until you download it.">
            <FontRows />
          </Section>
          <Section id="voices" title="Your voices (Audio8)" intro="Record yourself for 5-15 seconds and Audio8 reads every script in your voice, on this computer's GPU. Mark a voice for a channel and it becomes that channel's ★ recommended voice. English only.">
            <VoiceRows />
          </Section>
          <Section id="storage" title="Storage" intro="Where your library is kept. Changing a folder moves the files there.">
            <Storage />
          </Section>
          <Section id="performance" title="Performance" intro="What this computer's graphics card and FFmpeg can really do. Each feature is tested, not guessed from the card's model; anything that fails falls back to the CPU.">
            <PerformanceRows />
          </Section>
          <Section id="cleanup" title="Clean up" intro="Remove files nothing uses any more to save space. Each group says what deleting it costs; nothing is deleted until you press the button.">
            <CleanUp />
          </Section>
          <Section id="about" title="About & updates" intro="New versions come from the project's releases on GitHub and install with one click.">
            <AboutRows />
          </Section>
        </div>
      </div>
    </div>
  );
}
