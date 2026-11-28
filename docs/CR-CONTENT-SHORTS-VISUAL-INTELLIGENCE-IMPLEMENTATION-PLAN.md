# CR Content — Shorts Visual Intelligence Implementation Plan

**Repository:** https://github.com/sokphaladam/cr-content  
**Target branch:** `main`  
**Status:** Approved direction; implementation plan  
**Date:** 2026-11-23  
**Primary scope:** YouTube Shorts for Wildlife Facts and Hidden History Files

---

## 1. Product goal

Turn the existing Shorts production workflow into a reliable, channel-aware visual production system.

The creator should be able to provide a script and have CR Content:

1. Understand what each narration beat actually needs to show.
2. Search several suitable footage libraries using specific, varied queries.
3. Reject visually similar but incorrect subjects.
4. Verify that a candidate shows the required action, not merely the subject.
5. Measure real source quality and whether the clip can survive a 9:16 crop.
6. Rank alternatives with clear explanations and evidence.
7. Apply the selected channel's visual identity consistently.
8. Show unresolved footage and quality problems before rendering.
9. Inspect the actual rendered Short before it is approved for publishing.

**Product promise:** Find the best available footage for each shot, explain why it matches, and clearly flag when the available footage does not prove the narration.

Do not promise that every rare behavior or historical event will have a suitable stock clip. When footage does not exist, the system must say so and offer honest alternatives.

## 2. Approved channel and template direction

The two channels must have visibly different identities while sharing one production engine, one editor and one rendering pipeline.

The Canva selections are visual references. Recreate original, editable layouts in CR Content; do not make the app depend on Canva assets or copy proprietary template artwork.

### 2.1 Wildlife Facts

**Approved references**
- W1 — Green Blue Modern Nature Landscape Video Promo YouTube Shorts: primary reference for the vertical opening/layout structure.
- W2 — Tan Natural Modern Cheetah Documentary Video: primary reference for cinematic wildlife footage, natural colors and documentary treatment. Adapt the composition to 9:16 where needed.

**Creative direction:** cinematic wildlife documentary; energetic, vivid, clean and evidence-led. The animal and its behavior remain the hero.

**Visual system**
- Palette: deep forest/blue-green surfaces, natural greens and teals, warm yellow accent, white text.
- Existing profile palette in `profiles.py` remains the source of truth: background `#101722`, accent `#FFC857`, text `#F8FAFC`, keyword `#42C7D9`, secondary `#246B78`.
- Headline: Anton or Bebas Neue, with installed-font and Khmer-safe fallback.
- Captions: Montserrat or Inter; bold, readable, dark outline.
- Spoken-word highlight: warm yellow. Keyword highlight: turquoise.
- Color: natural/vibrant, restrained saturation; preserve the real animal's colors.
- Motion: purposeful cuts, restrained punch-ins, tracking where footage supports it, and brief action emphasis.
- Graphics: species label, behavior label, measurement/comparison callout, anatomy pointer, simple scientific fact panel.
- Sound: natural ambience first; subtle impacts on meaningful action; restrained whooshes.

**Avoid:** gaming overlays, excessive emoji, oversized decorative graphics, artificial neon, over-saturated footage and long branded intros.

### 2.2 Hidden History Files

**Approved references**
- H1 — White Brown Minimalist Nostalgic Documentary YouTube Short: primary reference for the vertical documentary layout.
- H2 — Black and Yellow Retro True Crime Channel Video: reference for restrained investigation/case-file elements, not a permanent horror look.
- H3 — Maroon White and Gold Newspaper Vintage History Project: reference for newspaper, records, clipping and archival-document graphics. It is a presentation reference, not a ready-made Short.

**Creative direction:** premium historical investigation; researched, mysterious and cinematic, but never sensationalized beyond the evidence.

**Visual system**
- Palette: charcoal, aged parchment, antique gold, muted teal and restrained dark red.
- Existing profile palette in `profiles.py` remains the source of truth: background `#101419`, accent `#B99A60`, text `#D6C9AC`, keyword `#76AFA7`, headline `#F0E8D8`, secondary `#315C60` and danger `#B45D52`.
- Headline: Cinzel for selected title treatments; Oswald or Bebas Neue for compact labels. Use a neutral caption font for small text.
- Captions: parchment text, antique-gold spoken word, muted-teal keyword; subtle shadow rather than a thick wildlife-style outline.
- Graphics: date stamps, place labels, archive/source cards, newspaper clippings, document excerpts, timeline cards, map pans and evidence boards.
- Texture: subtle film grain, paper texture and archival framing; avoid heavy effects that obscure evidence.
- Motion: deliberate document reveals, map moves, restrained parallax and measured transitions.
- Sound: low restrained ambience, paper/map/metal detail when relevant, impacts only on real story beats.

**Evidence and authenticity rules**
- Clearly distinguish authentic archival material, modern context footage, museum/object photography, licensed stock and AI reconstruction.
- Never present modern stock footage as an actual historical event.
- Every AI reconstruction must be visibly labelled as a reconstruction.
- Keep dates, places, names, quotations and source captions tied to the research record.
- Never invent a source label or imply that an illustrative clip is primary evidence.

### 2.3 Shared design-system rules

- Profile defaults must remain editable per project.
- Existing General projects and old drafts keep their current appearance.
- Applying or changing a profile to an existing project must be an explicit user action.
- Store the profile ID and version in the project so future profile edits do not silently change old projects.
- Keep all text, captions and graphics inside configurable Shorts safe areas.
- Provide a neutral fallback when a requested font is not installed or does not support the project's language.
- No long animated intro. The first shot must already support the hook.

## 3. Current repository baseline and key decisions

The repository already contains meaningful foundations. This plan extends them rather than creating parallel systems.

| Existing area | Current foundation | Planned improvement |
|---|---|---|
| `profiles.py` | Wildlife Facts and Hidden History Files profiles, palettes, caption defaults, story and footage priorities | Complete reusable visual, motion, graphics and footage policies |
| `director_plan.py` | Shot subject, action, visual description, evidence type, visual origin, candidates, locks and warnings | Tighten the shot brief and evidence contract |
| `shot_footage.py` | Multi-source search, candidate inspection, subject/action/quality scores, period checks for history, alternatives | Stronger temporal action verification, technical filtering and explainable ranking |
| `longform/footage.py` | General footage/species/archival/graphic/montage source routing | Provider capabilities, normalized results and better cache/rate handling |
| `shorts/footage.py` | Animal-oriented search, provider rotation, candidate inspection and fallbacks | Improve wildlife matching without weakening animal-specific rules |
| `shorts/queries.py` | Animal-specific query generation and key objects | Better synonym, scientific-name, behavior and negative-lookalike expansion |
| `shorts/match.py` | Three-frame Gemini inspection, animal/action object checks and match score | Temporal action evidence, crop awareness and calibrated confidence |
| `shorts/settings.py` | Shorts source order and footage-check settings | Provider health, optional sources and quality thresholds |
| `quality_preview.py` | Pre-render checks, media resolution/sharpness/exposure and retention heuristics | Per-shot evidence/quality/crop review and profile-aware checks |
| `quality.py` | Final-render technical, visual and audio inspection | Connect final output issues to shot/source evidence and channel-specific checks |
| `render.py` / `plan_render.py` | Shared rendering and shot assembly | Profile-aware visual grammar, graphics and motion treatment |
| Frontend components | Director, storyboard, preview, timeline and Inspector components | Smart Footage Finder, profile preview and issue-to-shot navigation |

### 3.1 Critical workflow separation

The dedicated Shorts Mode under `crcontent/shorts` is animal-oriented. Its search and validation logic expects an animal, animal tags and animal movement. Preserve those protections for Wildlife Facts.

Hidden History Files must use the general AI Director / Director Plan and the shared short-form rendering path with the history profile's own footage, research and preflight rules. Do not force history projects through animal-specific query generation, hook checks or validation.

Do not build a second editor, second Director Plan model or second quality inspector.

## 4. Target production flow

```text
Script / episode
      |
      v
Select channel profile
      |
      v
AI Director creates scene and shot briefs
      |
      v
Generate focused search queries per shot
      |
      v
Search enabled providers and local library
      |
      v
Technical pre-filter (resolution, crop, sharpness, duration)
      |
      v
Visual verification (subject, action, period, objects)
      |
      v
Rank candidates and retain alternatives
      |
      v
Creator reviews footage and locks selections
      |
      v
Build channel-specific graphics, captions, motion and sound
      |
      v
Preview Inspector / preflight approval
      |
      v
Render 1080 x 1920
      |
      v
Inspect the actual rendered file
      |
      v
Creator approval and publishing
```

No unresolved exact-action mismatch should be silently presented as a successful match.

## 5. Shot brief and evidence contract

The search engine is only as good as the shot description it receives. Each shot must describe what the viewer should see, not just repeat the narration.

Extend the existing Director Plan models carefully. Use typed, validated fields and backward-compatible defaults.

### 5.1 Required shot-brief concepts

| Field | Meaning |
|---|---|
| `subject` | Exact subject; use a common and scientific species name where useful |
| `subject_identity` | Distinguishing traits that separate it from look-alikes |
| `action` | Observable verb phrase describing what happens on screen |
| `action_required` | Whether the action must actually be visible |
| `required_objects` | Objects or environmental details needed to show the action |
| `location_or_habitat` | Relevant habitat, geography or environment |
| `period` | Historical period/date where relevant |
| `evidence` | `exact_action`, `subject`, `supporting` or `illustrative` |
| `visual_origin` | `archive`, `context`, `evidence`, `graphic` or `reconstruction` for history |
| `narration_reference` | Exact narration words supported by this shot |
| `crop_priority` | Main subject/region that must remain visible in a vertical crop |
| `source_priority` | Profile-specific order of preferred providers |
| `requested_duration` | Useful portion of the source clip required for the edit |

Preserve existing shot IDs, narration references, user edits, lock behavior and old project compatibility.

### 5.2 Evidence levels

- **exact_action:** the visible clip must show the stated behavior or event. A subject-only clip cannot pass.
- **subject:** the correct subject must be visible, but a particular action is not claimed.
- **supporting:** the clip provides real context or an object/place relevant to the narration, without claiming to show the narrated event.
- **illustrative:** the visual is explanatory or atmospheric and must not be treated as evidence.

The UI must display the evidence level. It must not describe a subject-only or illustrative clip as footage proving an action.

### 5.3 Shot examples

Wildlife:
- Narration: “The hagfish releases slime when attacked.”
- Exact action: hagfish visibly releasing a slime cloud underwater.
- Subject-only alternative: hagfish swimming underwater.
- The swimming clip may be shown as a fallback, but it must be labelled “Subject only — does not show slime release.”

History:
- Narration: “The government announced the order in 1918.”
- Exact evidence: a directly relevant contemporary record or authenticated image of the order, if available.
- Context alternative: a period-appropriate street or government-building image.
- A modern reenactment must be labelled as reconstruction or illustrative context.

## 6. Intelligent footage discovery

### 6.1 Query generation

Generate approximately 5–10 varied queries per shot, subject to provider limits and result quality. The exact count should be configurable.

Queries should cover:
1. Exact subject + exact action.
2. Common stock-library wording for the subject/action.
3. Scientific name and accepted synonyms where relevant.
4. Action + required object or environment.
5. Alternative phrasing for the same behavior.
6. A fallback subject/context search, clearly separated from exact-action searches.

For wildlife, include common name, scientific name, behavior, habitat and distinguishing features. For confusing species, generate explicit exclusions or comparison notes (for example, mantis shrimp is not a praying mantis).

For history, include event, date/period, place, person/object, archive/newsreel wording and alternate spellings. Keep authentic archival searches separate from modern contextual stock searches.

Do not pad searches with words such as “4K,” “vertical,” “HD,” “beautiful” or “cinematic” if the provider uses tags that do not understand those production terms. Apply format and quality filters after retrieval.

### 6.2 Provider adapter architecture

Use a common provider interface so a source can be added or disabled without changing the shot planner, matcher or UI.

Each provider adapter should expose:
- Provider ID and display name.
- Supported media types: video, still image, archive item or mixed.
- Search method and normalized result fields.
- Preview and download method.
- Attribution, source page and license metadata.
- Rate limits, retry behavior and quota state.
- Cache key and cache expiry.
- Clear unavailable/unauthorized/rate-limited responses.

Normalize candidates into one internal model before ranking.

**Initial provider priorities**
- Wildlife: creator's own media; enabled stock video sources such as Pixabay; other properly configured stock providers; specialist wildlife sources when available; research/reference images from iNaturalist or Wikimedia where appropriate.
- History: creator's own media; relevant historical archives/newsreels; NASA or museum open-access collections where relevant; Wikimedia Commons; licensed stock for context; clearly labelled reconstruction assets.

Pexels must remain optional. The creator currently cannot obtain a new Pexels API key, so no milestone may depend on Pexels being available. Pixabay should be usable as the initial stock provider. An adapter for another provider such as Coverr can be added only after its API access, usage terms and licensing metadata are verified.

Do not scrape provider websites, bypass API restrictions or use unauthorized download methods. Do not treat Unsplash as a video provider; use it only for image results if its current integration remains enabled.

A missing API key must disable only that provider, show the reason in Settings and continue with the remaining sources.

### 6.3 Search caching and resiliency

- Cache queries separately from downloaded media.
- Preserve provider result IDs and original source URLs.
- Respect each provider's current terms, request limits and caching rules.
- Use bounded retries with exponential backoff for temporary errors.
- Do not retry invalid credentials indefinitely.
- Deduplicate identical assets across providers using source IDs and file hashes where possible.
- Keep the last successful cached result usable when a provider is temporarily unavailable, while showing its age.
- Do not silently substitute a stale result for a different action or historical period.
- Keep search logs per shot so a creator can see what was searched and why candidates were rejected.

## 7. Technical quality pre-filter

Run inexpensive technical checks before expensive AI visual inspection. A visually correct but unusably blurry clip should not consume the same analysis budget as a promising candidate.

Use FFprobe/FFmpeg and existing media-quality utilities.

### 7.1 Inspect each source

Record:
- Native width and height.
- Duration and frame rate.
- Codec and pixel format when available.
- File size and bitrate as supporting signals, not as proof of quality.
- Orientation and aspect ratio.
- Decode errors.
- Frame sharpness across multiple samples.
- Exposure and severe color issues.
- Black/frozen stretches.
- Visible watermarks, logos or baked-in text where detectable.

### 7.2 Evaluate vertical-crop feasibility

Do not judge quality from source resolution alone.

Calculate the actual crop that the selected subject and framing require for 1080 x 1920. Estimate the effective source pixels remaining after that crop. Use the subject location/bounding region where available.

- Prefer a source whose crop can fill the output without upscaling.
- Flag a crop that requires significant enlargement.
- Reject a clip if the crop cuts off the animal, action, important object or historical artifact.
- When a landscape clip cannot fill the vertical frame without destructive cropping, offer an intentional whole-frame/blurred-fill composition as a reviewable alternative.
- Do not automatically stretch footage or crop faces/animals out of frame.

### 7.3 Quality labels

Use explainable labels:
- **Excellent:** sharp and crop-safe at the intended output size.
- **Good:** suitable, with minor crop or lighting limitations.
- **Review:** possible softness, exposure problem, crop loss or other compromise.
- **Reject:** corrupted, severely blurry, wrong orientation/crop for the shot, or technically unusable.

Thresholds must be configurable and calibrated with real samples. A deliberate soft-focus, dark or archival look must not automatically be called defective.

## 8. Visual subject and action verification

This is the core feature and should receive more attention than cosmetic search ranking.

### 8.1 Temporal inspection

The current matching system samples a small number of frames. Extend exact-action checks to inspect a temporal sequence from the portion that would actually be used.

Recommended process:
1. Select a candidate segment long enough for the planned shot.
2. Extract approximately 5–7 frames spread across the selected segment for an initial sequence review.
3. For an action that occurs briefly, scan a wider portion at a lower sampling rate to locate the likely action window.
4. Re-inspect the selected action window at a higher sampling density.
5. Save the chosen segment start/end and evidence frames with the match result.

Use a bounded analysis budget and cancellation. Avoid inspecting every frame with a vision model.

### 8.2 Separate match scores

Store separate values rather than one vague overall relevance score:
- subject score: is it the exact animal/person/object/place?
- action score: does it show the required action?
- period score: is it visually consistent with the requested historical period?
- specificity score: are the required objects and details present?
- quality score: is the footage visually usable?
- crop score: can the important subject/action survive the vertical edit?
- confidence and explanation: what did the inspector actually observe?

For exact-action shots, subject and action are hard gates. A high quality score must never compensate for a missing action.

Suggested starting rules:
- Exact-action candidate: subject score at least 8/10 and action score at least 7/10 to be recommended as a passing match.
- Subject-only fallback: show only with an explicit subject-only label and a warning.
- Period mismatch or uncertain historical authenticity: review or reject according to profile policy.
- Low-confidence AI result: send to human review; do not silently auto-approve.

Calibrate these thresholds against a hand-reviewed test set before enabling automatic passing.

### 8.3 Avoid misleading fallbacks

When no exact match is available, rank alternatives in this order:
1. Another clip showing the exact action.
2. A different angle or time segment that still shows the action.
3. A supporting visual that adds real context, correctly labelled.
4. A designed evidence/explanation graphic.
5. A subject-only or illustrative clip with a visible review warning.
6. A placeholder indicating that footage is still needed.

Never make the weaker fallback look like an exact-action success. Never generate or select a synthetic video and present it as documentary evidence.

### 8.4 Human override

Creators must be able to:
- Preview candidate clips in the app.
- View the exact segment and AI evidence frames.
- See the subject/action/quality/crop scores and explanation.
- Choose another candidate.
- Adjust search wording.
- Upload their own clip.
- Mark a clip as intentionally illustrative.
- Lock a choice so re-searching or re-directing does not replace it.

Manual selection is a creator decision, not proof that a factual action is visible. Keep the evidence label and warnings available.

## 9. Smart Footage Finder UI

Add the Smart Footage Finder to the existing Director Plan / shot footage workflow.

### 9.1 Per-shot view

Each shot panel should show:
- The narration line this shot supports.
- The intended subject and action.
- Evidence level: exact action / subject / supporting / illustrative.
- Search queries and providers used.
- Ranked candidates with playable previews.
- Technical metadata: dimensions, duration, orientation, crop estimate and sharpness label.
- Visual match scores and evidence frames.
- Source, author, license and license URL.
- Why the candidate passed, was flagged or was rejected.

### 9.2 Actions

Provide clear controls:
- Find footage.
- Search again with edited queries.
- Show more alternatives.
- Preview selected segment.
- Use this clip.
- Upload my own clip.
- Use as supporting/illustrative footage.
- Lock selection.
- Open source page.
- Mark rights details for review.

Keep rendering gated by the existing preflight approval process. Do not auto-replace a locked/manual selection.

### 9.3 Provider status

Settings should show each provider's status:
- Connected and ready.
- Missing API key.
- Rate limited.
- Temporarily unavailable.
- Unsupported media type.
- Disabled by the creator.

Do not show a missing Pexels key as a failure of the whole footage search.

## 10. Reusable local footage library

Create a searchable asset index from previously downloaded, inspected and approved media.

Store:
- Asset ID and content hash.
- Local path and media metadata.
- Provider, source page and provider result ID.
- Search queries and subject/action tags.
- Match results and inspected segment.
- Quality and crop measurements.
- Rights/license metadata and whether the creator confirmed it.
- Projects and shots in which it has been used.
- Last-used date.

Search the local library before downloading duplicates. Still re-check whether the clip fits the current shot; a tag match alone is not sufficient.

Respect the current recent-use registry so the same clip is not overused across Shorts. Permit intentional reuse but show a reuse warning.

Keep the existing output metadata and rights records compatible. A source's name or a provider's general license summary is not proof that every asset's individual rights have been confirmed.

## 11. Channel-aware visual production

The visual renderer should read a profile-driven design configuration rather than scatter channel-name conditions throughout the code.

### 11.1 Reusable visual primitives

Create or extend reusable components for:
- Opening hook headline.
- Word-highlight captions.
- Scene headline and lower third.
- Subject/species or place/date label.
- Fact/evidence card.
- Comparison/measurement graphic.
- Timeline card.
- Map movement and location marker.
- Document/newspaper crop and reveal.
- Source/asset label.
- AI reconstruction label.
- Transition and sound cue presets.

Each component should have editable timing, position, size, color and motion where meaningful.

### 11.2 Wildlife visual grammar

- Open with the animal or behavior immediately; no channel intro.
- Full-screen footage is the default.
- Use bold, concise headlines and readable word-level captions.
- Use a small number of highlighted keywords.
- Add labels or pointers only when they help explain anatomy, scale or behavior.
- Favor natural hard cuts and action-matched transitions.
- Add subtle punch-ins or motion only when the source supports them.
- Do not use a generic graphic to pretend that an action was shown.

### 11.3 History visual grammar

- Open with the strongest real evidence, artifact or specific question.
- Use date/place labels and concise documentary headlines.
- Introduce archive, document, map and newspaper visuals with restrained motion.
- Preserve original archive appearance when color or condition is historically meaningful.
- Differentiate archive, modern context, stock and reconstruction in the UI and, where needed, on screen.
- Use source labels where they help viewers understand evidence.
- Avoid a constant horror aesthetic, excessive scratches, fake classified stamps or fake newspaper headlines.

### 11.4 Preview/render consistency

The live preview and FFmpeg/Remotion output must use the same profile settings, fonts, positions, safe areas and graphic timing. Avoid a preview that looks correct but renders with different colors or typography.

All new presets must preserve current General project defaults.

## 12. Preflight and final quality inspection

Extend the current Preview Inspector and Final Render Inspector. Do not create a separate inspector.

### 12.1 Pre-render checks

For every shot:
- Correct subject.
- Exact action verified when required.
- Supporting/illustrative footage correctly labelled.
- Historical period/origin reviewed where relevant.
- Crop safety and effective source resolution.
- Sharpness and exposure.
- Source/license metadata present.
- Creator has resolved or explicitly accepted warnings.

For the whole Short:
- Hook visual and narration alignment.
- Story clarity and payoff.
- Shot repetition and static sections.
- Caption/graphic safe areas and readability.
- Profile consistency.
- Audio and transition continuity.
- No unexplained placeholder or missing media.

A warning may be accepted by the creator when appropriate. A blocked issue, such as an unsupported central historical claim or an unlabelled reconstruction, must be resolved before approval according to the selected profile.

### 12.2 Final-render checks

Inspect the actual output file, not only its project settings:
- 1080 x 1920 (or the explicitly selected valid delivery profile).
- Duration, frame rate, decode health and audio/video stream integrity.
- Black/frozen frames, sharpness and exposure.
- Caption clipping and safe zones.
- Crop/subject framing at representative timestamps.
- Audio peaks/loudness and abrupt ending.
- The rendered footage still matches the approved shot selections.

Show timestamped issues and allow the creator to jump to the affected scene/shot and re-render.

Do not claim to have inspected every frame when the inspector sampled frames.

## 13. Implementation phases

Build in phases so the system remains usable after each milestone.

### Phase 0 — Audit, schemas and test fixtures

**Goal:** establish the contract before changing selection behavior.

Tasks:
- Reconcile this plan with the existing channel visual system, Hidden History Files specification, AI Director roadmap and Quality Inspector specification.
- Review current Director Plan consumers and old draft loading.
- Define typed shot evidence, source metadata and quality result fields.
- Create a small hand-reviewed footage test set covering wildlife exact actions, look-alike species, historical periods, contextual footage and poor-quality candidates.
- Record baseline output screenshots and tests for existing Wildlife Facts and General Shorts.

Acceptance:
- Existing drafts load unchanged.
- Current wildlife footage behavior has regression tests.
- History still uses general profile-aware Script-to-Video path.
- The new schemas have safe defaults for old projects.

### Phase 1 — Profile-driven visual system

**Goal:** make the two approved channel identities usable in the editor and render.

Tasks:
- Extend `profiles.py` with versioned visual presets, motion/transition presets and graphic-theme configuration where missing.
- Keep the existing palettes, fonts and caption defaults as the starting values.
- Define original W1/W2 wildlife and H1/H2/H3 history-inspired layouts for 9:16.
- Implement reusable visual primitives, not hard-coded channel-specific branches.
- Apply the profile to preview and final render.
- Add an explicit “Apply channel style” action for existing projects.

Acceptance:
- The same script rendered with the two profiles looks clearly different.
- Wildlife uses natural greens/teals, yellow spoken-word highlights and bold captions.
- History uses charcoal/parchment/gold, controlled archive graphics and source/reconstruction labels.
- Profile selection does not change old drafts without explicit action.
- Preview and rendered output match visually.

### Phase 2 — Provider adapters and intelligent search

**Goal:** search more effectively without depending on Pexels.

Tasks:
- Normalize stock/archive provider results behind a common adapter interface.
- Keep Pixabay usable as the initial general stock source.
- Make Pexels optional and visibly unavailable when no key exists.
- Keep Mixkit and other existing configured sources working where their access method and terms permit.
- Preserve archival, museum and Commons source routing for history.
- Add query expansion for exact action, synonyms, scientific names, period and location.
- Add deduplication, request throttling, cache expiry and provider failure handling.
- Show query/provider history per shot.

Acceptance:
- A missing Pexels key does not stop search.
- Search proceeds through available providers.
- The system distinguishes video from still-image results.
- Provider errors do not crash a complete episode.
- Every candidate retains its original source and rights metadata.

### Phase 3 — Subject/action and quality inspection

**Goal:** make the system reject the wrong subject, missing action and unusable footage.

Tasks:
- Extend the existing shot matcher with temporal frame sampling and action-window search.
- Make exact-action and subject-only results distinct states.
- Add history period/origin checks to the same explainable result model.
- Pre-filter candidates with FFprobe/FFmpeg.
- Estimate crop feasibility for 9:16 using subject location.
- Add sharpness, exposure, freeze and decode-quality signals.
- Calibrate pass/review/reject thresholds against the hand-reviewed test set.
- Cache inspection results by asset hash, shot brief and inspected time window.

Acceptance:
- A correct animal that does not perform the required action cannot pass an exact-action requirement.
- A look-alike species is rejected or clearly flagged.
- Blurry or crop-damaged clips are downgraded before recommendation.
- A history clip with an incompatible period is flagged.
- An uncertain AI result becomes review-required rather than silently passing.
- The UI can show the frames and reasons behind the decision.

### Phase 4 — Smart Footage Finder and local asset library

**Goal:** give the creator control over search results and reuse.

Tasks:
- Add a per-shot candidate panel to the existing Director Plan UI.
- Add candidate previews, score explanations, crop and quality labels, source/license metadata and query history.
- Add search-again, edit-query, upload-own, use-as-context and lock-selection actions.
- Extend the local asset registry with tags, match/quality data, rights details and usage history.
- Search local approved assets before retrieving duplicate downloads.
- Preserve current recent-use protections.

Acceptance:
- The creator can choose between several alternatives without leaving the editor.
- Locked footage is not replaced by re-direct or search.
- Local assets are found by subject and action but are still checked against the new shot.
- Reused assets retain their original source/license record.

### Phase 5 — Cinematic visual editor and motion system

**Goal:** make the finished Short feel like a designed documentary, not a stock-footage slideshow.

Tasks:
- Extend the current timeline/editor with reusable overlay and graphic clips where needed.
- Add profile-aware headline, caption, lower-third, evidence, map, timeline and source-label treatments.
- Add purposeful camera moves and restrained transitions.
- Add wildlife-specific anatomy/comparison/fact graphics.
- Add history-specific document, archive, map and newspaper treatments.
- Add editable sound cues linked to meaningful visual events.
- Keep text and graphics editable and reversible.

Acceptance:
- Wildlife and history are distinguishable even with the same placeholder footage.
- Graphics explain or clarify rather than decorate every second.
- No graphics imply that an unverified action or historical event was filmed.
- Motion remains smooth and does not crop the subject or hide captions.
- A creator can disable or edit every non-essential effect.

### Phase 6 — Integrated quality gate and rollout

**Goal:** validate the whole pipeline and protect existing workflows.

Tasks:
- Integrate per-shot evidence and quality results into Preview Inspector.
- Integrate final output crop/framing checks into Final Render Inspector.
- Add links from each issue to its shot and timeline position.
- Add end-to-end tests for both profiles.
- Compare output against the baseline screenshots.
- Roll out behind a feature setting and enable by default only after the test corpus passes.
- Update README and related docs to describe the real implemented behavior.

Acceptance:
- No automatic render or publishing happens without the existing creator approval.
- No unresolved exact-action mismatch is labelled as a successful match.
- No unlabelled AI reconstruction is approved for history.
- Technical and visual quality warnings can be traced to the affected shot.
- Existing Lyric Studio, General projects and other retained workflows are not regressed.

## 14. Test matrix

At minimum, test these cases:

| Test case | Expected behavior |
|---|---|
| Hagfish releases slime | Exact-action candidate must show the slime release; swimming hagfish is subject-only |
| Cuckoo chick pushes egg | Candidate must show the pushing/tumbling action; chick in nest alone is not enough |
| Mantis shrimp | Must not accept praying mantis footage |
| Animal close-up with no exact action required | Correct species may pass as a subject shot |
| 4K landscape clip cropped vertically | Pass only if the effective crop retains enough pixels and the subject/action remains visible |
| Low-resolution or blurry source | Flag/reject based on measured quality and configured thresholds |
| Historical 1918 scene with modern stock | Context/illustration only, not authentic archive |
| Historical document with unknown rights | Rights review required; do not label public domain by assumption |
| AI reconstruction of an event | Must be labelled as a reconstruction |
| Pexels key missing | Continue with other configured sources and show provider status |
| Provider rate limit/network failure | Retry within limits, use valid cache, continue with other sources |
| User uploads and locks a clip | Re-search and re-direct do not replace it |
| Old project without new evidence fields | Loads using backward-compatible defaults |
| Same script with both channel profiles | Different visual identity, shared editor/render pipeline |

## 15. Success metrics and release gates

Track real system quality rather than vanity metrics.

**Footage discovery**
- Exact-action precision on a hand-reviewed benchmark.
- False-accept rate: candidates incorrectly labelled as showing an exact action.
- Subject/species mismatch rate.
- Percentage of shots with at least one usable candidate.
- Percentage of shots needing creator replacement.
- Median search time and number of candidates inspected.

**Visual quality**
- Percentage of selected clips passing technical quality checks.
- Percentage of vertical crops requiring enlargement.
- Number of blurry, clipped or poorly framed clips discovered after render.
- Repeated-asset rate across recent Shorts.

**Production**
- Time from script to approved storyboard.
- Number of manual searches/replacements per episode.
- Preflight issues discovered before versus after rendering.
- Regression rate for existing workflows.

Initial release gate: aim for at least 90% precision among candidates automatically labelled as exact-action matches on the hand-reviewed benchmark. Borderline or low-confidence cases must require human review; do not lower the gate just to increase automation.

## 16. Data, compatibility and safety requirements

- Do not remove or rename existing Director Plan fields without a migration path.
- Old drafts and output folders must continue to load.
- Preserve source pages, creator/author details, license text and license URLs.
- Keep API credentials in the existing settings/secret mechanism; never save keys in project JSON, footage metadata or committed docs.
- Treat an API source's general license description as guidance, not proof of rights for every result.
- Do not scrape or bypass access controls on stock libraries.
- Do not generate synthetic footage and present it as a real animal behavior or historical recording.
- Never automatically rewrite factual narration to match an available clip.
- Make expensive AI inspection cancellable and cacheable.
- Keep local rendering and editing independent of paid footage search APIs wherever possible.

## 17. Files likely to change

The implementation should confirm exact call sites before editing, but the primary areas are:

**Python / production engine**
- `crcontent/profiles.py`
- `crcontent/director_plan.py`
- `crcontent/shot_footage.py`
- `crcontent/longform/footage.py`
- `crcontent/shorts/footage.py`
- `crcontent/shorts/match.py`
- `crcontent/shorts/queries.py`
- `crcontent/shorts/settings.py`
- `crcontent/shorts/registry.py`
- `crcontent/quality_preview.py`
- `crcontent/quality.py`
- `crcontent/plan_render.py`
- `crcontent/render.py`
- `crcontent/captions.py`
- `crcontent/styles.py`
- `crcontent/rights.py`

**Frontend**
- Existing Director Plan / shot footage panel.
- Existing Storyboard and SceneCard.
- Existing LivePreview and caption controls.
- Existing Timeline.
- Existing PreviewInspector and QualityInspector.
- Existing API types and profile settings.

**Tests**
- Profile migration and theme tests.
- Provider adapter/cache/rate-limit tests.
- Search query generation tests.
- Exact subject/action and look-alike tests.
- Crop/sharpness/quality tests.
- History provenance and reconstruction-label tests.
- Editor lock/alternative selection tests.
- End-to-end rendering and regression tests.

## 18. Existing documents to reconcile

Before implementation, read and keep these specifications aligned:

- `docs/CR-CONTENT-CHANNEL-BRANDED-VISUAL-SYSTEM.md`
- `docs/HIDDEN-HISTORY-FILES-SHORTS-IMPLEMENTATION-SPEC.md`
- `docs/CR-CONTENT-SHORTS-RETENTION-CINEMATIC-QUALITY-DIRECTOR-IMPLEMENTATION-PROMPT.md`
- `docs/CR-CONTENT-VIDEO-QUALITY-INSPECTOR-IMPLEMENTATION-PROMPT.md`
- `docs/CR-CONTENT-ATTENTION-ENGINE-AND-PRO-EDITOR-ROADMAP.md`
- `docs/AI-DIRECTOR.md`

This document coordinates visual identity, footage intelligence and implementation order. It does not replace the existing specifications for history research, storytelling, AI Director behavior or final quality inspection.

## 19. Recommended implementation order

Do not begin by adding more transitions or decorative effects. The greatest improvement to your current output will come from finding the correct visual evidence and filtering low-quality footage before editing.

Recommended order:

1. Phase 0 — schemas, audit and test set.
2. Phase 1 — make both channel identities render consistently.
3. Phase 2 — improve provider search and query generation without Pexels dependency.
4. Phase 3 — exact-action, correct-subject and technical-quality inspection.
5. Phase 4 — candidate review UI and reusable local footage library.
6. Phase 5 — motion graphics and cinematic editor improvements.
7. Phase 6 — integrated preflight, final QC and rollout.

**Definition of done:** a creator can paste a wildlife or history script, see what each shot is supposed to prove, receive ranked footage with honest match and quality explanations, replace or lock any selection, preview the appropriate channel identity, and inspect the final rendered Short before publishing.

## 20. Progress

### Phase 0 — done 2026-11-23 (except baseline screenshots)

- Reconciled with the six related specs (section 18): no contradictions. `confidence` follows the Quality Inspector's numeric `confidence` (0-1).
- Director Plan v3 (`director_plan.py`, `frontend/lib/api.ts`): shot brief fields `subject_identity`, `required_objects`, `location_or_habitat`, `period`, `crop_priority`, `requested_duration`; footage fields `specificity_score`, `crop_score`, `confidence`, `explanation`, `quality_label`, `tech` (`Technical`: fps, codec, pix_fmt, bitrate, file_size, decode_error, sharpness, exposure, frozen/black seconds, watermark, crop_scale). All default empty; v1/v2 plans load unchanged. `action_required` is not a field: it is `evidence == "exact_action"`. `source_priority` stays in the profile.
- `shot_footage._scored` now keeps the history check's `specific` score as `specificity_score` (it was computed and dropped).
- Footage test set: `tests/fixtures/footage_cases.json`, pinned by `test_footage_cases_keep_todays_match_rules`. Each case has `now` (today's `match_of`) and `target` (this plan). Known gaps for Phase 3: exact action passes today at subject 7 (plan: 8), and low quality never changes the match (plan: review).
- Wildlife regression coverage already existed (`test_shorts_footage.py`, `test_shot_footage.py`); history stays on the general path (`test_history_director.py`).
- Open: baseline output screenshots of Wildlife Facts and General Shorts were not recorded (needs a real render run).

### Phase 1 — done 2026-11-23 (except the side-by-side render check)

Done:
- Profiles v2 (`profiles.py`): `look` (footage colour grade from `styles.LOOKS`): Wildlife `natural`, History `film`. `card_theme()` gives the app-drawn cards the channel's background, accent and headline colours (`longform/cards.draw(theme=)`, used by `shot_footage.graphic`). General cards keep their old cache key.
- Project state: `VideoScript.look` ("" = the clean grade every Short had). New profile projects start with it (`/api/script-video`). The Shorts render passes it to `render_scene` and `fx.render_shot`. The live preview draws it with `LOOK_CSS` (the CSS version of the music video grades).
- Editor (`CaptionPanel`): **Footage look** picker. **Apply channel style** now works on any project, General included: pick a channel, one click sets captions, fonts and grade, and `POST /api/plans/{kind}/{ref}/channel` records the profile id and version. A normal plan save can no longer change the profile, so a stale editor save can't undo it.
- Tests: `test_new_projects_start_in_their_channel_look`, `test_apply_channel_style_only_on_a_deliberate_click`, `test_cards_take_the_channel_colours`.

Motion and layouts (profiles v3):
- `ChannelProfile.motion` / `VideoScript.motion`: "" = the punchy edit Shorts always had (Wildlife). "measured" (History):
  - every scene is calm unless the editor switched it off (only hits the script marks, slower reframing, no flash);
  - photos use slow 2D moves (`pipeline.MEASURED_CYCLE`), not 3D dolly/orbit;
  - Director Plan cross dissolves last 0.8 s (`plan_render.SLOW_DISSOLVE`) instead of 0.4 s;
  - new graphics fade in.
- `VideoScript.channel` records the applied profile on the draft itself, so editor drafts without a Director Plan keep it too.
- House graphics (`profiles.house_props`, `frontend/lib/templates.ts houseProps`): a channel project's new timeline graphics (Edit Director suggestions, "add graphic", the timeline's + button) start in the caption accent colour, with the channel's entrance. General projects keep the template defaults.
- Layout: History captions sit lower (y 0.70, documentary subtitles, inside the 0.80 safe line). Wildlife keeps the W1 bold layout (headline card at the top, captions at 0.62).
- Editor: a **Motion** picker next to **Footage look**. Apply channel style sets captions, grade, motion and channel.
- Tests: `test_house_graphics_only_for_channel_projects`, `test_a_channel_projects_graphics_take_its_accent_and_entrance`, the slow-dissolve case in `test_cutaway_transitions_and_sounds`, `templates.test.ts`.

Known limits:
- The live preview shows the grade but not the motion style (photo moves and hits are render-only, as before).
- Changing a graphic's template in the clip inspector resets its props to the template defaults, not the house ones.
- No new History graphic layouts (case file, newspaper clipping). Phase 5 builds on the existing Timeline, DocumentExcerpt and HistoryMap templates.
- No side-by-side render of one script in both profiles yet.

### Phase 2 — done 2026-11-23

- The adapter layer stays `longform/footage.search` (every library already returns one normalized dict: source, kind video/photo, page, author, licence, licence URL, size, duration). Added:
  - `status(sources)`: each library is available, has no API key, or is cooling down. Shown above the footage list ("Searches pixabay, mixkit · pexels skipped: no API key").
  - A rate limit (429) or unreachable library is skipped for `COOLDOWN` (10 min), not retried on every query. Other errors fail only that one query; the search goes on with the other libraries.
  - Results are de-duplicated by source, kind and id.
  - An optional `report` list records what each library answered.
- Shorts Mode (`shorts/footage.py`) calls the same `search` per library, so it gets the same skipping and cooldown.
- Query expansion (`shot_footage.queries`, max 6, each tried only when the ones before found nothing right): the Director's searches, then subject + exact action (exact-action shots only), subject + period or habitat, the plain name, then the scientific name from "Name (Genus species)". History entity anchoring is unchanged.
- Per-shot search log: `Shot.searches` (`director_plan.Search`: query, source, found, note), kept by the job's save and by plan saves, shown under each shot ("Searched 3 queries in 2 libraries").
- Pexels stays optional: without a key it is listed as skipped, never an error. The default source order was not changed (Shorts already starts with Pixabay).
- Not added: request throttling below the rate limit (the week-long search cache already keeps repeat searches off the APIs), negative look-alike terms in queries (stock APIs have no NOT operator; look-alikes are rejected by the Phase 3 inspection instead).
- Tests: `test_a_missing_key_or_a_dead_library_never_stops_the_search`, `test_the_shot_brief_widens_the_searches`, `test_a_shot_records_what_was_searched_where`.

### Phase 3 — done 2026-11-23 (calibration against real clips still open)

In `shot_footage.py` (the Script-to-Video shot matcher, history included):
- **Technical pre-check** (`technical`, `quality_label`): FFprobe and the preview inspector's FFmpeg sharpness/exposure measurements, plus the enlargement the output crop needs. A file that doesn't decode (or, for stock, is very blurry) is rejected before any Gemini call. Labels are excellent / good / review / reject, with reasons in `Technical.notes`. Archive material is never rejected for softness or darkness, only marked for review. Thresholds come from `quality_rules.json` (`rules_for("short")`).
- **Six moments** of a clip in a numbered 3 x 2 grid (was three in a row), saved as `<clip>.check.jpg`. The editor links it as "frames checked".
- **The check also answers:** look-alike traits (`subject_identity`), required objects (`specific`), the moment the action or subject shows best, a 9:16 crop score, confidence (0-1) and what it saw. The verdict is cached next to the file, keyed by the brief and `CHECK_VERSION` (2), so older verdicts are re-checked once.
- **Action window:** the moment becomes `Footage.action_start` (a second before it), and `plan_render` starts the scene's clip there.
- **Rules:** an exact action needs subject ≥ 8 and action ≥ 7 (`EXACT_SUBJECT`, `PASS`); quality never makes up for either. Confidence under 0.6, missing required objects and review-quality clips get plain warnings. A review-quality clip ranks below an equally matched clean one.
- **Test set:** `footage_cases.json` now pins these rules (borderline subject 7 → subject only; a blurry clip stays "good" with quality "review").

Not done:
- Shorts Mode (`shorts/match.py`, animal-specific) still uses its own three-frame check, on purpose: it judges the exact window shown and answers the hook rules (motion, logo, intro, head position). Since 2026-11-28 the chosen stock clip, once downloaded at full quality, gets the FFmpeg technical check (`shorts/footage.quality_flags`): soft, very dark/bright, enlarged over 1.5x or broken adds a "footage quality to review" flag. It never changes which clip is picked.
- Freeze/black-frame and watermark detection (`Technical.frozen_seconds`, `black_seconds`, `watermark` stay empty).
- Calibrating thresholds against real hand-reviewed clips (needs the creator's reviewed footage).
- The whole-frame/blurred-fill alternative for crop-damaged clips is only suggested in the warning; the "fit" layout already exists in the editor.

### Phase 4 — done 2026-11-23

- **Footage library** (`footage_library.py`, `<cache>/footage-library.json`). Every clip you approve is recorded: picked as an alternative (`/shots/{id}/pick`), or put into the video from the plan (`/assemble`, Shorts and long videos). Each entry keeps:
  - the whole Footage record (source page, author, licence, rights, rights note, scores, quality, action start);
  - a content hash and tags (subject, action and query words);
  - every project and shot that used it, and when.
  
  Your own files and drawn cards are not kept. `shot_footage.find` searches the library first (the shot's subject words must all be tags; action overlap ranks), and a library clip goes through the full check against the new shot. A clip another project used in the last 14 days gets a reuse warning, never a block. Shorts Mode keeps its own recent-use registry.
- **Shot controls** in the Director Plan panel:
  - must-show line (subject, action, narration);
  - evidence-level picker ("use as supporting/illustrative");
  - editable searches (`;`-separated, then Search);
  - **Keep** (lock an auto-picked clip);
  - **Use my file**: `POST /shots/{id}/own` saves `<shot id>.<ext>` in the project's media folder, uses it, locks the shot; the footage it replaces becomes the first alternative;
  - **Preview the segment used** (the clip from its action start).
- Tests: `tests/conftest.py` gives every test an empty library. `test_footage_library_records_finds_and_warns_on_reuse`, `test_a_library_clip_comes_first_and_is_still_checked`, `test_your_own_clip_for_a_shot`.

Not done:
- "Show more alternatives" (still 4 per shot).
- A provider-status list in Settings (the panel shows it before each search).
- Inline playback of alternatives before picking (thumbnail and source link only).
- Previews of your own files outside the cache folder.

### Phase 5 — done 2026-11-23 (on top of what existed)

Already in place before this phase:
- the timeline's Remotion graphics (KineticTitle, Fact, Callout, LowerThird, Spotlight, SplitCompare, Process, MapZoom, HistoryMap, Timeline, DocumentExcerpt, SizeCompare) with placement, entry/exit and editable props;
- story-aware graphics and sounds from the Edit Director (`edit_director.py`, `sound_director.py`), each one a reversible, removable timeline clip;
- the channel look, motion style and house graphics from Phase 1.

Added:
- **SourceLabel** template: "ARCHIVE / National Archives", "ILLUSTRATIVE / Not the actual …", "CONTEXT". Placed at y 0.58, just above History's captions.
- **Newspaper** template: masthead, date, headline, deck and a required source line. Its defaults are obvious placeholders, never an invented source.
- **History source labels** from the Edit Director (`source_label`): every history scene long enough gets a label for its first shot's footage, as an essential suggestion outside the graphics budget:
  - real archive, museum or photograph material is credited (author, or the page's site);
  - footage standing in for an archive/evidence shot is ILLUSTRATIVE;
  - stock or context footage is CONTEXT.
  
  AI reconstructions (label burnt in), your own files, drawn graphics and wildlife projects get none. A label you placed in the scene is kept, not doubled.
- Tests: `test_history_scenes_say_what_their_picture_is`; both templates validate and rendered as stills (checked by eye).

Not done:
- Labels for cutaway shots inside a scene (only the scene's first shot is labelled).
- A check that a Newspaper clip's source was replaced, or that it matches the research record.
- New wildlife graphics: anatomy pointer, comparison and fact are covered by Callout, SplitCompare/SizeCompare and Fact.

### Phase 6 — done 2026-11-23 (except baseline screenshots)

- **Preview Inspector** (`quality_preview.plan_footage_checks`), for each planned shot whose footage is in the video (footage you replaced in the editor isn't judged):
  - an exact action the clip doesn't show: high warning, never a pass;
  - a subject it may not show;
  - an unsure check (confidence < 0.6);
  - quality to review, with its reasons.
  
  Each finding carries the scene, its time span and the shot. The editor's fix button opens that shot in the Director Plan.
- **Final Render Inspector**: the same findings are recorded at render (`meta.json` "footage_checks") and listed by `quality.footage_checks`, marked "recorded when it was rendered".
- **Rollout**: `longform.json` footage settings `technical_check` and `library` (default on, since the test set and the full suite pass) switch the new steps off. Render and publishing still need the existing approval; the history gate is unchanged.
- **End to end**: `test_both_channels_end_to_end_through_the_preview_inspector` makes a Wildlife and a History project through `/api/script-video` and checks their look and the shot-linked finding.
- **README**: the AI Director section describes the real behaviour (library, provider skipping, query widening, measurement, six-moment check, labels, findings, channel styles, switches).

Not done:
- Baseline screenshots and a render comparison (needs real renders; still open from Phase 0).
- Final-render crop/framing checks against each shot's subject position (the final inspector's existing border and framing checks stand; findings are tied to shots through the render record).
- Findings have no timestamp in the final report (the render record has scene and shot, not the final timing).
