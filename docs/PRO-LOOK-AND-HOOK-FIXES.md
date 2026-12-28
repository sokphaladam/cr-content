# Professional look and swipe-away fixes (28 Dec 2026)

## What changed

| Problem | Now | Where |
|---|---|---|
| Clips from a pasted script always played from 0 s | They start as the action begins. Found locally with OpenCV, no AI cost | `shorts/hook.py` `best_start`, `shot_footage.py` `open_on_action` |
| Cutaways could not start later than 0 s | They have a start time, found the same way. Edit it under B-roll, "clip from" | `script.BRoll.start`, `render.render_scene` |
| A Short over 30 s passed the check | Warning with how many words to cut (`target_max_sec`) | `quality_preview.py` |
| A motionless first shot passed the check | Warning in the Full check, with a one-click better start | `quality_preview.opening_motion` |
| White flash, shake and boom on punchy words | A soft push. Words the script marks still get their sound | `pacing.scene_edit` |
| A whoosh on every cut | Plain cuts are silent. Styled cuts and Sound: lines still play | `pipeline.py` |
| First shot over-saturated, then a jump to normal colour | One look for the whole video | `render.render_scene` (`clean`) |
| Stock clips with different brightness and colour | Pulled toward each other before the look | `shot_match.py` |
| Hard digital zooms (up to 25%) on moving footage | At most 10%, and less often | `render.CLEAN_ZOOMS` |
| Enlarged 16:9 clips looked soft | Better scaling plus light sharpening | `render._cover`, `render.CRISP` |

## Where it applies

- The start times, length warning and opening check work for every channel and for long videos where they fit.
- The look changes belong to a new motion style, **Clean**. New Wildlife Facts projects use it. For an old project,
  choose Motion > Clean in the editor. Hidden History Files keeps **Measured**.
- Shot matching is in the final render, not in the live preview. It is not used for long videos yet.

## Limits

- `best_start` finds movement, not meaning. Check the opening clip by eye; drag it on the timeline to change it.
- Without OpenCV (`requirements-highlights.txt`), clips start at 0 as before and the opening check says "not checked".
- The answer is kept beside the clip as `<name>.action.json`. Delete that file to scan again.

Tests: `pytest tests/test_pro_look.py`
