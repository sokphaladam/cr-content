"""Free lip-synced cartoon avatar as its own clip: character layers + voiceover -> video. The app draws its host with
the same code (crcontent/host); this makes a clip to place by hand (place.py).

python avatar.py --character characters/jackdaw3d --audio in/ep01_hook.wav --out out/ep01_hook.mp4
Add --expressions in/ep01_hook.json to change the face at set times.
Add --out something.mov for a transparent background instead of green.
A character with a rig.json also tilts its head, glances and gestures (--energy 0..2 sets how much).
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from crcontent import host  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--character", type=Path, required=True)
    ap.add_argument("--audio", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True, help=".mp4 = green, .mov = transparent")
    ap.add_argument("--expressions", type=Path)
    ap.add_argument("--rhubarb", type=Path, help="default: tools/rhubarb")
    ap.add_argument("--recognizer", default="phonetic", choices=["phonetic", "pocketSphinx"])
    ap.add_argument("--bob", type=float, default=14, help="head bob in pixels, 0 = off")
    ap.add_argument("--energy", type=float, default=1, help="how much head, eyes and wings move, 0 = off")
    ap.add_argument("--arm", default="both", choices=["both", "left", "right"],
                    help="which wing points: right (as you see it) when the bird sits in the left corner")
    a = ap.parse_args()
    program = a.rhubarb.resolve() if a.rhubarb else host.rhubarb()
    if not program or not program.is_file():
        sys.exit("Rhubarb not found: put it in tools/rhubarb, or say where with --rhubarb")
    character = host.Character(a.character)
    expressions = json.loads(a.expressions.read_text("utf-8")) if a.expressions else []
    for e in expressions:
        if e["value"] not in character.faces:
            sys.exit(f"No face/{e['value']}.png for the expression file")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    clear = a.out.suffix.lower() == ".mov"
    codec = (["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-c:a", "pcm_s16le"] if clear else
             ["-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"])
    with tempfile.TemporaryDirectory() as tmp:
        wav, cues, total = host.listen(a.audio, Path(tmp), program, a.recognizer)
        moods = [host.value_at(expressions, f / host.FPS, "neutral") for f in range(total)]
        host.stream(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{character.width}x{character.height}",
                     "-r", str(host.FPS), "-i", "-", "-i", str(wav), *codec, str(a.out)],
                    character.frames(wav, cues, total, moods, a.audio.stem, energy=a.energy, arm=a.arm, bob=a.bob,
                                     background=None if clear else (0, 255, 0)))
    print(f"Done: {a.out} ({total / host.FPS:.1f}s, {len(cues)} mouth changes)")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        sys.exit(str(e))
