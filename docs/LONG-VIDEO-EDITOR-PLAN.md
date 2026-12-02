# Long video in the editor: plan

Status (2026-12-01, uncommitted): phases 1-4 done.
- Phase 1: `crcontent/longform/editor.py` `draft()`, `GET /api/longform/{name}/draft`, "Open in editor" on the
  storyboard, 16:9 live preview with the job's own voiceovers.
- Phase 2: `editor.apply()` + `PUT /api/longform/{name}/draft` write order, on-screen text, footage, start, speed and
  cutaways back (autosave); Render in the editor = approve + render; `video.scene_clip` reads `chosen.start` and
  `speeds[0]`, and `clip_key` includes `start`.
- Phase 3: sound clips and lanes saved to `edits.json`, mixed by `video.render` through `timeline.sound_events` /
  `timeline.mix`; the graphics lane is hidden and locked for long videos. Long videos made before Director Plans
  pass the history gate (they couldn't be approved before).
- Phase 4: edited narration is voiced again at render time (`editor.revoice`, the job's own voice engine; voice.json
  keeps each scene's `text`); the editor's "Cut in" maps to the long render's transitions (Dissolve, Dip to black,
  Cut); graphics render as a centred 9:16 panel (`motion.overlay(panel=)`), drawn the same way in the preview.
  Channel looks (`longform/package.py`) and a Settings end-card picker were added along the way.
- Known limit: the render cuts cutaways back to back (a cutaway lasts until the next one or the scene's end).

## Goal

Open a long (16:9) video job in the same editor the Shorts use (`Storyboard` + `Timeline` + `LivePreview`), edit it the
CapCut way (swap and trim footage, speed, reorder, cutaways, transitions, sound clips), then export. Before this a long
video could only be checked and approved on the static `storyboard.html` page (`crcontent/longform/storyboard.py`).

## The one decision: an adapter, not a merge

The editor stays as it is, and the long video's render engine (`crcontent/longform/`) stays the one that renders it.
A small adapter converts a long video job into an editor draft and back.

Why not render long videos with the Shorts pipeline: `pipeline.make_video` is 9:16 only (`frame_size(None)`).
Captions, Remotion graphics and fx are all laid out for 1080x1920, so a merge means rewriting the renderer. The
long engine already has what a long video needs: 16:9, crossfades between scenes, chapters, title cards, scene clips
kept between renders (`job/clips`, `video.clip_key`), credits and captions.srt.

```
long job folder                         editor draft (Draft, aspect "16:9")
  scenes.json    (text, voiceover)  <->   scenes[].narration / on_screen_text
  footage.json   (chosen file,      <->   scenes[].media, broll (parts + weights),
                  parts, weights,          speed, media_start
                  speeds, start)
  timeline.json  (slots, chapters)  ->    scene lengths (read only; rebuilt on save)
  voice/ + voice.json               ->    each scene's voiceover and words
  edits.json                        <->   clips (sfx) + tracks
```

## How each piece maps

| Editor | Long video job | Notes |
|---|---|---|
| scene `source_n` | `Scene.n` | voice files are keyed by `n`, so reordering keeps them |
| `narration` | `Scene.voiceover` | read-only for now (phase 4 re-voices) |
| `on_screen_text` | `Scene.text`, `rank`/`name` title card | a "#1 HAGFISH" text is a title card; text kept too |
| `media` | `chosen.file` | another file -> source "editor" (credits ask you to check its licence) |
| `broll` | `chosen.parts[1:]` and `weights` | cutaway starts become shot weights and back |
| `speed` | `chosen.speeds[0]` | left out when every shot is 1x, so kept scene clips stay kept |
| `media_start` | `chosen.start` | without it `scene_clip` skips min(0.5 s, spare) as before |
| scene length | `slot.length` = voice + `pad_seconds` | |
| sfx clips | `edits.json` -> render effects | `timeline.sound_events` |
| voice / music lanes | `edits.json` tracks | `timeline.mix`: voice gain, music mute / volume / duck |

## Phases

### Phase 1: open a long video in the editor (view and play): done
### Phase 2: edit and export: done
### Phase 3: sound clips and lane mix: done

### Phase 4: graphics, narration, transitions: done
- Graphics: the 9:16 templates as a centred panel (decided 2026-12-01); a native 16:9 layout per template is later work.
- storyboard.html stays as the quick check page (decided 2026-12-01).

## Not in this plan
- Rendering long videos with the Shorts pipeline (see the decision above).
- Adding scenes in the editor: a long script's scenes come from its table. Edit the script and remake.

## Open questions
- None. (storyboard.html stays; graphics as a 9:16 panel; the preview draws the channel package.)
