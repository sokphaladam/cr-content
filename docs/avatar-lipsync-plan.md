# Free Lip-Sync Avatar for Shorts: Implementation Plan

**Goal:** voiceover + character pictures → a talking avatar clip, made on your own PC with no credits and no watermark.

**PC:** i5-10400, 32 GB RAM, RTX 3060 12 GB, Windows
**Suggested folder:** `D:\Workplace\cr-content\avatar-lipsync`
**Status (2026-12-23):** built into the app: editor Host tab, `crcontent/host` (render), `frontend/components/HostPanel.tsx`; off by default, Shorts only. Faces follow the script (`host.expressions`). Rhubarb is downloaded into the data folder's `tools` on the first render with the host; the installed app gets NumPy from the Host tab (`crcontent/host/runtime.py`), without the AI add-on. Packaged engine tested; the installer itself has not been installed yet, and the Mac build is untested. `avatar-lipsync\avatar.py` still makes single clips.

## 1. Which tool

|                  | Route A: cartoon avatar (build first)   | Route B: realistic face (optional)                                                 |
| ---------------- | --------------------------------------- | ---------------------------------------------------------------------------------- |
| Tool             | Rhubarb Lip Sync + `avatar.py` + FFmpeg | MuseTalk 1.5                                                                       |
| Good for         | Jackdaw host, any drawn character       | Human presenter                                                                    |
| Khmer            | Has a language-independent mode         | Khmer not listed; must be tested                                                   |
| GPU              | Not needed                              | Uses the RTX 3060                                                                  |
| Face expressions | You choose them by time                 | Come from the source video                                                         |
| Licence          | MIT                                     | Code MIT; trained models allow commercial use; other parts have their own licences |
| Setup            | Small                                   | Large                                                                              |

**Why A first:** face-AI tools are made mainly for human faces, so a beak is risky. Drawn mouth pictures always look like your character.

## 2. How Route A works

```
voiceover.wav ──> Rhubarb ──> mouth shape for each moment ─┐
              └─> loudness ─> small head movement ─────────┤
expressions.json ───────────> face at each time ───────────┼─> avatar.py ─> clip
automatic blinks ──────────────────────────────────────────┤
character pictures ────────────────────────────────────────┘
```

## 3. Folder layout

```
avatar-lipsync\
  avatar.py
  tools\rhubarb\            rhubarb.exe and its res folder, kept together
  characters\jackdaw\
    body.png
    head.png
    mouth\  A.png B.png C.png D.png E.png F.png X.png
    face\   neutral.png blink.png curious.png surprised.png serious.png
  in\       voice files and expression files
  out\      finished avatar clips
```

## 4. Phase 1: Install

- [x] Install Python 3.10 or newer, then: `pip install pillow numpy`
- [x] Install FFmpeg: `winget install Gyan.FFmpeg`, then open a new terminal
- [x] Download the Rhubarb 1.14.0 Windows zip and extract it into `tools\rhubarb`:
      https://github.com/DanielSWolf/rhubarb-lip-sync/releases/tag/v1.14.0
- [x] Put `avatar.py` in the project folder

**Done when** both commands print a version:

```bat
ffmpeg -version
tools\rhubarb\rhubarb.exe --version
```

## 5. Phase 2: Test with rough pictures

Do this before making good art. Simple shapes drawn in Krita are enough.

- [x] Draw the 14 layers in section 6 roughly
- [ ] Record this line as `in\test.wav`, voice only:
      **តើអ្នកដឹងទេ? ក្អែកអាចចាំមុខមនុស្សបាន!**
- [ ] Run:

```bat
python avatar.py --character characters\jackdaw --audio in\test.wav --out out\test.mp4 --rhubarb tools\rhubarb\rhubarb.exe
```

**Done when:**

- [ ] The clip is as long as the voice
- [ ] The mouth closes in pauses and on ម, ប, ព sounds
- [ ] The mouth opens wide on "ah" sounds
- [ ] The avatar blinks and the head moves a little

## 6. Phase 3: Make the real character

**Rules for every picture**

- Same canvas: **1080 × 1080 PNG with a transparent background**
- Draw everything in one Krita file, then export each layer at full canvas size. Do not crop.
- **No green on the character.** Green will be removed.
- `head.png` has no eyes, eyebrows or beak. Those are in `face` and `mouth`.
- `body.png` should continue up behind the head, so no gap shows when the head moves.

**Mouth pictures**

| File    | Mouth                  | Typical sound |
| ------- | ---------------------- | ------------- |
| `A.png` | Closed, light pressure | M, B, P       |
| `B.png` | Slightly open          | K, S, T, "ee" |
| `C.png` | Open                   | "eh"          |
| `D.png` | Wide open              | "ah"          |
| `E.png` | Slightly rounded       | "aw", "er"    |
| `F.png` | Small and round        | "oo", "oh", W |
| `X.png` | Closed, relaxed        | Silence       |

**Face pictures (eyes and eyebrows only)**

| File            | Use                           |
| --------------- | ----------------------------- |
| `neutral.png`   | Normal speaking               |
| `blink.png`     | Automatic blinking            |
| `curious.png`   | A question or hook            |
| `surprised.png` | The twist or big number       |
| `serious.png`   | A danger or conservation fact |

**Prompt for the base picture**

> Original cartoon jackdaw bird character, black and silver-grey feathers, pale bright eyes, friendly curious expression, small orange scarf, facing the camera, head and upper body, beak closed and clearly visible, clean 2D illustration, flat colours, plain white background, square, no text

Then cut it into layers in Krita and paint the other mouths and faces. The scarf is orange because teal is too close to green-screen green.

## 7. Phase 4: Add expressions

Make one JSON file per clip. Times are in seconds. Each `value` must match a file name in `face`.

`in\test.json`

```json
[
  { "start": 0.0, "end": 1.2, "value": "curious" },
  { "start": 1.2, "end": 3.0, "value": "surprised" }
]
```

```bat
python avatar.py --character characters\jackdaw --audio in\test.wav --expressions in\test.json --out out\test.mp4 --rhubarb tools\rhubarb\rhubarb.exe
```

Any time you don't list uses `neutral`.

| Option                      | Effect                                               |
| --------------------------- | ---------------------------------------------------- |
| `--out out\test.mov`        | Transparent background (large file)                  |
| `--bob 0`                   | No head movement; try 8 to 20 for more               |
| `--recognizer pocketSphinx` | English voiceovers only; compare it with the default |

## 8. Phase 5: Put it in a Short

**In your editor:** place the clip above the animal footage and remove the green with chroma key.

**Or with FFmpeg** (the background must be 1080 × 1920):

```bat
ffmpeg -i background.mp4 -i out\test.mp4 -filter_complex "[1:v]scale=700:-2,chromakey=0x00FF00:0.18:0.05,despill=green[a];[0:v][a]overlay=(W-w)/2:H-h-300:shortest=1[v]" -map "[v]" -map 1:a -c:v libx264 -crf 18 -pix_fmt yuv420p -c:a aac out\final.mp4
```

**Workflow for each Short**

1. Finish the English or Khmer voiceover.
2. Export only the avatar's lines as separate WAV files: no music, no effects.
3. Write the expression file.
4. Run `avatar.py` once per line.
5. Use the avatar in the **hook (2–3 seconds)** and the **ending**. Keep real animal footage in the middle.
6. Add music and captions last.

English and Khmer use the same pictures. Only the voice and expression times change.

## 9. Phase 6: Connect to short-studio (optional)

Start only when three Shorts have been made well by hand.

- [ ] Run every WAV in `in\` with one command
- [ ] Use `name.json` automatically when it matches `name.wav`
- [ ] Call `avatar.py` from short-studio and place the clip on the timeline
- [ ] Add a second character for Hidden History Files

## 10. Route B: realistic face with MuseTalk (optional)

Only do this if you want a human presenter.

1. Use a face you have the right to use: your own, or an invented person.
2. Install Miniconda and Git, then:

```bat
git clone https://github.com/TMElyralab/MuseTalk
cd MuseTalk
conda create -n MuseTalk python==3.10
conda activate MuseTalk
pip install torch==2.0.1 torchvision==0.15.2 torchaudio==2.0.2 --index-url https://download.pytorch.org/whl/cu118
pip install -r requirements.txt
pip install -U openmim
mim install mmengine
mim install "mmcv==2.0.1"
mim install "mmdet==3.1.0"
mim install "mmpose==1.1.0"
download_weights.bat
python app.py --use_float16 --ffmpeg_path C:\path\to\ffmpeg\bin
```

3. In the page that opens, add a short face video and the voiceover.

**Know before you start**

- The project's demo was tested on a 4 GB GPU, so 12 GB should be enough.
- It creates the face area at only 256 × 256, so close-ups can look soft.
- The project reports some jitter and changed lip details.
- It changes the mouth only. Blinks and expressions must already be in the source video.

**SadTalker** can animate a single photo, including head movement. Its licence is Apache 2.0, but it needs an older Python (3.8). Try it only if you have no source video.

## 11. YouTube checks

- [ ] Cartoon avatar: normally no AI label needed for the avatar itself
- [ ] Realistic avatar: choose **Yes** for altered or AI content when uploading
- [ ] Do not present the avatar as a real expert, scientist or doctor
- [ ] Change the hook, expressions and layout so Shorts do not look like one copied template

## 12. If something goes wrong

| Problem                                      | Fix                                                              |
| -------------------------------------------- | ---------------------------------------------------------------- |
| `Missing picture`                            | Check the file name and folder in section 3                      |
| `Every layer must have the same canvas size` | Export again without cropping                                    |
| Rhubarb cannot find its files                | Keep `rhubarb.exe` and `res` in the same folder                  |
| Mouth moves during silence                   | Remove noise and music from the voice file                       |
| Mouth changes too fast                       | Speak slightly slower, or make shapes B, C and E look more alike |
| Green edge around the avatar                 | Raise `0.18` a little, or export `.mov`                          |
| Gap at the neck                              | Extend `body.png` higher behind the head                         |

## 13. Order of work

1. Phase 1: install
2. Phase 2: rough test in Khmer. **Decide here:** continue only if the mouth timing looks right.
3. Phase 3: real jackdaw art
4. Phase 4: expressions
5. Phase 5: one finished Short, published
6. Compare its retention with your recent Shorts before making the avatar permanent
7. Phase 6: automate

## Sources

- Rhubarb Lip Sync: https://github.com/DanielSWolf/rhubarb-lip-sync
- MuseTalk: https://github.com/TMElyralab/MuseTalk
- SadTalker: https://github.com/OpenTalker/SadTalker
- YouTube AI disclosure: https://support.google.com/youtube/answer/14328491
