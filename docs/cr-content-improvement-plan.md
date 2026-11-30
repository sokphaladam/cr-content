# cr-content — Improvement & Implementation Plan

> Built from two ChatGPT sessions (30 Nov 2026):
> 1. **"YouTube monetization tips"** — audit + 90-day roadmap for Jackdaw1715 (@jackdawanimalfacts)
> 2. **"YouTube Audio Usage Rules"** — using YouTube music/SFX inside cr-content → "Smart Audio Library"
>
> Goal: turn cr-content (incl. short-studio + AI Director) into a **production system** that ships
> 1 cinematic Short per day + 1 documentary (8–12 min) per week, safely monetizable.

---

## 0. Where the channel is now (baseline, from Studio screenshots, 31 Aug – 28 Nov 2026)

| Metric | Now | Target |
|---|---|---|
| Subscribers | 40 | 1,000 |
| Public watch hours (12 mo, long-form) | 0 | 4,000 |
| Qualified Shorts views (90 d) | 16K | 10M (alt. route — not realistic) |
| Shorts "stayed to watch" | 44.9% | 60%+ |
| Shorts swiped away | 55.1% | < 40% |
| Traffic from Shorts feed | 94.5% | lower share, more Search/Browse |
| New / casual / regular viewers | 99.7% / 0.3% / 0% | grow returning viewers |
| Public videos | 54 (all Shorts) | + 13 documentaries in 90 days |

**Diagnosis:** discovery works, but hooks lose >50% of viewers, nobody returns, and there are
zero qualifying watch hours. **Chosen route:** 1,000 subs + 4,000 long-form hours.

**Watch-hour math:** 4,000 h ÷ 52 weeks ≈ **77 h/week** ≈ **~924 long-form views/week at 5 min avg view**.

**Chosen strategy:** cinematic wildlife / animal-mystery documentaries · Shorts daily · long-form weekly.

**Top performers to build on** (last 28 days): *What This Fish Does When A Shark Bites* (3.0K),
*18 Minutes Without Air Should Be Impossible* (1.6K), *Why You Should Never Make An Enemy Of A Crow* (1.5K),
*Why This Fish Crawls Inside Other Animals* (1.5K), *How a Snail Paralyzes Fish in Seconds* (1.4K).
Common pattern: **strange behavior · unexpected survival · dangerous animal interactions.**

---

## 1. What to build in cr-content (overview)

| # | Module | Why (from the chats) | Priority |
|---|---|---|---|
| M1 | **Documentary pipeline** (long-form, 8–12 min) | 0 watch hours is the main blocker | P0 |
| M2 | **Doc → Shorts splitter** (5–7 Shorts per doc) | "1 mystery → 1 doc → 7 Shorts" system | P0 |
| M3 | **Hook-first Shorts template** (30 s beat structure) | 55% swipe-away | P0 |
| M4 | **Smart Audio Library** (music, SFX, licenses) | cinematic sound + copyright safety | P1 |
| M5 | **AI Director audio arrangement** + mixer/ducking | auto sound design per scene | P1 |
| M6 | **Series & calendar manager** (90-day plan) | 0% regular viewers → recurring series | P1 |
| M7 | **Originality & license checklist** (pre-export gate) | protect YPP eligibility | P0 |
| M8 | **Weekly analytics tracker** (manual import first) | Sunday review loop | P2 |

### 1b. Reality check: what cr-content already has (checked against the code, 30 Nov 2026)

Most of the chats' ideas are already built. Build only the **Gap** column.

| # | Already in cr-content | Gap (what to build) |
|---|---|---|
| M1 | `crcontent/longform/` (Script to Video): 1920×1080, 8–15 min target (`timing.py`), chapters recomputed from real audio, `description.txt` with chapter timestamps, `credits.txt`, ducked music, −14 LUFS | **None.** Just make doc #1 with it. Optional: an end-card line that teases the next doc. |
| M2 | `highlights/` picks 15–30 s clips, but it is tuned for music videos (bars, lyrics) | **Doc → Shorts drafts**: turn each long-form chapter into a Shorts Mode episode row (own hook line + loop) in the existing `Ep \| Time \| Visual \| On-screen Text \| Voiceover` sheet, so it goes through the normal Shorts pipeline and preflight. Add "Full documentary → {link}" to the post text. |
| M3 | Shorts Mode (`shorts/`): beat sheet format, hook beat 0–2 s must show the animal moving (`shorts/hook.py`), loop line + loop shot checks, Gemini hook judge with 3 alt lines + 3 on-screen hooks ranked by your real stayed-to-watch (`shorts/judge.py`), fresh-clip check | **One preflight check**: on-screen text must not repeat the voiceover (word overlap per beat → flag). The 30 s 5-beat template is just a sheet convention, not code. |
| M4 | `sfx.py`: synthesized SFX + ambience beds, plus **imported user sounds with category, licence and credit** (`catalog()`); `music.py`: Jamendo CC music with per-track credit JSON → description credit | **Local music import**: let `music.py` accept a dropped file (e.g. from YouTube Audio Library, downloaded by hand) with licence + credit + mood tags in the same `<track>.json`, so `for_mood()` finds it. No YouTube downloading. |
| M5 | `sound_director.py` (beat-tied sound suggestions, ambience under place scenes, restraint rules), Timeline/SoundPanel tracks, `render.py` sidechaincompress ducking + loudnorm | **None.** |
| M6 | Publish scheduling (PublishCard), Campaigns | **Skip as code.** The series names, weekly calendar and 13-topic queue are a content plan: keep them in the Excel plan / this doc. Add a playlist field later only if uploads need it. |
| M7 | `rights.py`: per-video asset rights checklist (`rights.json`, source, licence, confirmed), RightsChecklist UI; `footage_library.py` keeps source/author/licence for every clip | **(a)** Warn in publish when `rights.summary()` shows unconfirmed assets. **(b)** Add 2 manual items to the checklist: "own narration" and "no AI visuals presented as real behavior". **(c)** Script-similarity warning against your last N scripts (simple word-set overlap). |
| M8 | `shorts/analytics.py`: imports Studio "Table data.csv", matches videos to episodes, tags hook style, stayed-to-watch per style, feeds the hook judge and Director brief | **Theme tag** (survival / weird behavior / deadly interaction) next to hook style in the same import, so the report shows which theme performs best. Subs / watch-hour progress → read it in Studio, don't rebuild. |
| Visual identity | `profiles.py`, caption fonts (Anton available), `docs/CR-CONTENT-CHANNEL-BRANDED-VISUAL-SYSTEM.md` | Save one "Jackdaw Cinematic" profile in the app. Settings only, no code. |

---

## 2. Phase plan

### Phase 1 — Foundation (Days 1–14)

**M3 · Shorts story template (in short-studio / script generator)**
- Add a fixed 30 s beat template that the script + timeline generator must fill:

  | Time | Beat | Rule |
  |---|---|---|
  | 0–2 s | Hook | Most shocking visual **immediately** + a question |
  | 2–7 s | Animal intro | Name + where it lives |
  | 7–17 s | Reveal | Show the actual behavior |
  | 17–25 s | Science | Why it works |
  | 25–30 s | Payoff + loop | Memorable fact that links back to the opening |
- Keep your existing Scripts format: `Ep | Time | Visual | On-screen Text | Voiceover`.
- Validation rule: on-screen text must **add** something the voiceover doesn't say (a number, twist or question). Flag lines that repeat the VO.
- Validation rule: hook visual must start at frame 0 (no logo intro, no slow fade-in).
- Option to make 2–3 hook variants per Short for A/B testing (see Phase 2).

**M7 · Originality & license gate (runs before export)**
- Checklist stored per project; export is blocked (or warns) until each is ticked:
  - [ ] Original script (not copied/spun) + research sources saved
  - [ ] Own narration (own voice or own-directed AI voice)
  - [ ] Every footage clip has a source + license record
  - [ ] Every audio asset has a license record (from M4)
  - [ ] Meaningful edit (not just captions over downloaded footage)
  - [ ] No AI visuals **presented as real animal behavior**
  - [ ] Structure not near-identical to the last N videos (simple similarity check on script text)
- Why: YouTube's mass-produced / repetitive-content rules are the biggest risk for an animal-facts channel.

**Library audit helper**
- Import the 54 existing Shorts (title, views, stayed-to-watch, subs gained — CSV from Studio).
- Tag each by theme: *survival / weird behavior / deadly interaction / other*.
- Output: top 10 → follow-up candidates, bottom 10 → what to avoid.

**M1 · Documentary pipeline v1**
- Project type `documentary` beside `short`.
- Structure template (8–12 min): cold-open hook (0–30 s) → 5–7 "chapters" (one animal/mystery each) → ending that teases the next doc.
- Research doc per chapter: claims + source links (feeds M7).
- Export 16:9, chapters → YouTube timestamps text.
- **First doc:** *The Ocean's Most Unbelievable Survival Mechanisms* (built on the fish winners).

**Deliverable at Day 14:** 1 documentary exported, a repeatable workflow, Shorts using the new template.

### Phase 2 — Test the format (Days 15–30)

**M2 · Doc → Shorts splitter**
- From a documentary's chapters, generate 5–7 Short drafts. Each must get its **own** hook and angle (not a straight cut).
- Auto-add: a pinned-comment text ("Full documentary → …") and playlist assignment.

**M6 · Series & calendar**
- Series entity: name, intro sting, thumbnail style, playlist ID. Starting series:
  *Nature's Deadliest Secrets · Animals That Shouldn't Exist · The Strangest Survival Mechanisms · Ocean Creatures From Nightmares*.
- Weekly calendar generator:

  | Day | Content |
  |---|---|
  | Mon | Animal-mystery Short |
  | Tue | Survival-mechanism Short |
  | Wed | Strange-behavior Short |
  | Thu | Documentary teaser Short |
  | Fri | **Documentary release** |
  | Sat | Documentary-related Short |
  | Sun | Animal-mystery Short + analytics review |
- 13-week topic queue (pre-loaded):
  1. Ocean's Most Unbelievable Survival Mechanisms
  2. How Intelligent Are Crows Really?
  3. Small Animals With Surprisingly Deadly Weapons
  4. Creatures That Survive in the Deepest Ocean
  5. Animals That Can Survive Almost Anything
  6. Nature's Most Unusual Defense Mechanisms
  7. The World's Most Dangerous Small Creatures
  8. Animals That Hunt in Completely Unexpected Ways
  9. The Strangest Reproductive Strategies in Nature
  10. Creatures That Can Regenerate Their Bodies
  11. The Most Intelligent Animals on Earth
  12. The Ocean's Most Mysterious Predators
  13. Survival Tricks That Look Impossible

**Hook A/B tracking**
- Tag each Short with its hook style (question / shock visual / "this shouldn't be possible" claim) to compare stayed-to-watch later.

### Phase 3 — Smart Audio Library (Days 15–45, in parallel)

**M4 · Smart Audio Library**

Rules (from the audio chat):
- ✅ Use **YouTube Audio Library** music & SFX (downloaded **manually** from YouTube Studio → Audio Library).
- ✅ Your own AI-generated music/audio, your own recordings, separately licensed packs.
- ❌ Don't rip audio from other YouTube videos, songs or movies.
- ❌ Don't build a YouTube downloader / use the YouTube API to download or store audio (against YouTube developer policies without written approval).

Features:
- **Import**: drag-and-drop folder import → auto-read duration, loudness (LUFS), waveform preview.
- **License manager** — fields per asset:
  ```
  id, file_path, title, artist, source (yt_audio_library | ai_generated | own_recording | licensed_pack),
  license_type (yt_no_attribution | cc_by | ai_own | purchased), attribution_text, url,
  category, moods[], environment[], animal[], duration_s, bpm, loudness_lufs, added_at
  ```
- **Categories**: cinematic music (suspense, dramatic, emotional) · nature ambience (forest, jungle, rain, ocean) · animal sounds · documentary FX (impact, tension, transitions/risers/whooshes) · environment (wind, thunder, fire, water) · human (footsteps, breathing).
- **Smart search**: filter by mood, genre, environment, duration, category; text search on tags.
- **Attribution generator**: collects `attribution_text` of every CC-BY asset in a project → appends a "Music/SFX credits" block to the YouTube description.

**M5 · AI Director — audio arrangement**
- For each scene/beat, AI Director picks: 1 music bed + ambience + 0–3 SFX accents, from the library only.
- Example output for *"The Bird That Can Copy Almost Any Sound"* (30 s):

  | Beat | Time | Audio |
  |---|---|---|
  | Hook | 0–3 s | Dramatic hit + mysterious bird call |
  | Discovery | 3–10 s | Quiet jungle ambience + subtle music |
  | Explanation | 10–20 s | Bird calls + soft cinematic music |
  | Payoff | 20–27 s | Distinct mimic sound + dramatic accent |
  | Loop end | 27–30 s | Music transitions back into the opening sound |
- **Multi-track mixer**: separate tracks VO / music / ambience / SFX, per-track gain.
- **Auto-ducking**: music −10 to −14 dB under narration (sidechain on VO track; attack ~50 ms, release ~300 ms).
- **Loudness target** at export: about −14 LUFS integrated, true peak ≤ −1 dBTP.
- Suggested impl.: FFmpeg filter graph (`sidechaincompress` for ducking, `loudnorm` for final).

### Phase 4 — Scale & measure (Days 31–90)

**M8 · Weekly tracker**
- v1: import CSV exports from YouTube Studio each Sunday (no API needed).
- Dashboard: subs (x / 1,000), watch hours (x / 4,000), weekly hours vs 77 h target, stayed-to-watch vs 60%, subs per video.
- "Sunday review" questions auto-answered from the data:
  - Which Short gained the most subs?
  - Which hook style had the best stayed-to-watch?
  - Which documentary made the most watch hours, and where did viewers leave?
  - Which topic deserves a follow-up? → push it to the topic queue.
- v2 (optional): YouTube Analytics API (read-only stats are fine; no media download).

**Publishing targets**
| Period | Shorts | Docs | Goal |
|---|---|---|---|
| Days 1–14 | daily | 1 | Repeatable system |
| Days 15–30 | daily | 2 | Find the best format |
| Days 31–60 | 30 | 4 | Consistent watch time, test titles/thumbnails |
| Days 61–90 | 30 | 4 | Double down on proven topics, originality review |

Performance targets (optimization targets, not guarantees): stayed-to-watch 60%+, avg % viewed 85%+ on Shorts,
Shorts length 20–30 s, long-form avg view duration 40–50%.

---

## 3. Visual identity (presets to add to cr-content)

| Element | Preset |
|---|---|
| Footage | Real wildlife, sharp close-ups (licensed) |
| Color | Natural cinematic grade (one LUT for the channel) |
| Typography | **Anton** for hooks, **Inter** for supporting text |
| Narration | Calm, authoritative documentary voice |
| Music | Subtle cinematic tension (from M4) |
| Editing | Fast opening, controlled pacing |
| Sound | Natural animal sounds + cinematic FX |

Save as a "Jackdaw Cinematic" brand preset so every Short/doc starts consistent — but scenes and story stay unique per video.

---

## 4. Build order: gaps only (see 1b)

**Use what exists first (no code):**
- [ ] Import the 54 Shorts' Studio CSV into Shorts analytics (already supported) → read the hook-style report
- [ ] Write doc #1 as a Script to Video `.md` and render it with `longform/`. Note every friction point
- [ ] Save the "Jackdaw Cinematic" profile; put the weekly calendar + 13 topics in the content plan sheet

**Small code changes (each ~1 file + a test):**
- [x] T1 `shorts/preflight.py`: "on-screen text adds something" check (on-screen vs voiceover word overlap per beat)
- [x] T2 `rights.py` + publish: warn on unconfirmed assets; add "own narration" and "no AI shown as real behavior" items
- [x] T3 script-similarity warning vs the last N Shorts scripts (word-set Jaccard, threshold in settings)
- [x] T4 `shorts/analytics.py`: theme tag beside hook style + per-theme stats in the report
- [x] T5 `music.py`: import a local music file with licence/credit/moods → found by `for_mood()`; credit flows into the description as today

**One medium feature:**
- [x] T6 Doc → Shorts drafts: long-form chapters → Shorts Mode sheet rows (Gemini writes a new hook + loop line per chapter), + "Full documentary →" post line

**Skipped on purpose:** new documentary project type (longform is it), new mixer/ducking (render.py has it),
series/calendar UI (a plan sheet is enough), watch-hour dashboard (Studio shows it), YouTube audio downloader
(against YouTube policy).

---

## 5. Open questions (decide before Phase 2)

1. **Language:** English-first for an international audience (viewers: US, Philippines, India, Cambodia)? Or add Khmer versions? This affects narration, captions and the VO pipeline.
2. **Footage source:** which licensed stock libraries (or own footage) feed the documentaries? M7 needs this.
3. **Voice:** your own voice, or AI voice that you direct? Keep it consistent across the channel.
4. **Hidden History Files** also benefits from M4/M5 — share the same audio library across channels?

---

## 6. Notes / caveats

- Cambodia: plan around the standard 1,000 subs + 4,000 h thresholds. The chat said Cambodia isn't on the expanded (lower-threshold) YPP list. Re-check YouTube Help before relying on it.
- Shorts-feed watch time does **not** count toward the 4,000 hours.
- vidIQ deep audit was not run (needs 10 credits, only 2 left).
- AI tools for script, voice and editing are fine. The finished video must still show clear original creative input.
