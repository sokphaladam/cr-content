# CTR and retention checks

Built from what went wrong on **"How Sea Creatures Cheat Death in Disgusting Ways"** (Dec 2026): 305 impressions,
2.62% CTR, 19 views, viewers left at 1:40 of 8:07 (20%).

| What lost viewers | Caught by |
| --- | --- |
| Too few impressions, CTR under 4% | `--studio-report` |
| 30 s intro before the first animal | retention check: **intro** |
| Title said "disgusting", opening showed clownfish | retention check: **promise** |
| Title card "…Impossible Ways" vs upload "…Disgusting Ways" | retention check: **title** |
| Thumbnail text repeating the title | retention check: **thumbnail**, `--thumb-check` |
| Gross part (sea cucumber) buried at 5:05, never teased | retention check: **payoff** |
| Octopus chapter about 2x the others | retention check: **pacing** |
| "Next: …" lines that break when chapters move | retention check: **teaser** |
| Blue-on-blue cover, no warm accent, busy at phone size | `--thumb-check` |

## 1. Why isn't a video growing? (`crcontent/studio_report.py`)

Export one video from YouTube Studio: Analytics → Advanced mode → Export → CSV.

```
python make.py --studio-report Content_2026-11-13_2026-12-11_My_Video.zip --length 8:07
```

`--length` takes `m:ss`, seconds or the video file. The report works out average view duration, the share of the
video watched, how many views came from impressions, and says what to fix first:
**packaging** (title and thumbnail) or **retention** (opening and order).

Thresholds: CTR under 4% is bad, 6%+ is good. Under 1,000 impressions means YouTube has barely tested the video.
A long video watched under 30% is weak, 45%+ is good. Under 100 views, retention is only a rough sign.

## 2. Before filming: retention check (`crcontent/longform/retention.py`)

Runs by itself in every Script to Video make (step 3, after timing), prints what needs fixing and writes
`retention-check.txt` in the job folder. You can also run it on a script by hand:

```
python make.py --retention-check scripts/my-documentary.md
```

- **intro**: first chapter after 0:15 (warn) or 0:25 (bad), unless the first 15 s are a cold open showing a
  chapter's moment
- **promise**: each word the upload title promises (the first **Title options** entry) must show up in the
  first 30 s. Close words count too: "disgusting" is delivered by slime, guts or mucus, and "death" by immortal
  or never dies.
- **title**: the title card and the upload title promise different things
- **thumbnail**: the **Thumbnail:** note's quoted words repeat the title, or use more than 3 words
- **payoff**: the strongest chapter (the most title words and high-stakes words) is late and never named in
  the opening
- **pacing**: a chapter over 1.6x the median chapter length
- **teaser**: a "Next: …" line naming a chapter that isn't the next one
- **length**: over 8:00 while the channel is small

## 3. Thumbnail at feed size (`crcontent/thumb_check.py`)

Runs by itself when a long video's cover is drawn (`thumbnail-check.txt`), or by hand:

```
python make.py --thumb-check thumbnail.jpg --title "This Jellyfish Never Dies" --thumb-text "BACK TO BABY"
```

Checks: word count, repeats the title, over 60% ocean blue-green, no warm accent, low contrast, busy at 160 px.
Saves `thumbnail-160.png` so you can judge the cover at the size the feed shows it.
Then A/B test 2–3 covers in Studio: Thumbnail → Test & compare.
