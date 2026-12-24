"""Talking-host benchmark and reference render: one voice take over a plain 9:16 picture.

    .venv\\Scripts\\python scripts/bench_host.py out/name voice1.mp3 [voice2.mp3 ...] [--character raven] [--seconds 20]
                                           [--words voice.json]

Leaves <out>.mp4 to look at, <out>.mouth.json (Rhubarb's cues) and <out>.json (times, frames, memory), so a change to
the host can be compared with the render before it. psutil comes with requirements-art.txt. Baseline: docs/CR-CONTENT-HOST-ANIMATION-ENGINE-V2-BASELINE.md.
"""
import argparse
import json
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psutil  # noqa: E402

from crcontent import host  # noqa: E402
from crcontent.pacing import auto_keywords  # noqa: E402
from crcontent.render import duration  # noqa: E402
from crcontent.script import Host  # noqa: E402
from crcontent.tts import Word  # noqa: E402

SIZE = (1080, 1920)


def ffmpeg(*args) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)], check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("voice", type=Path, nargs="+")
    ap.add_argument("--character", default="jackdaw")
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--words", type=Path, help="a long video's voice.json: the host then reacts to what these takes say")
    args = ap.parse_args()
    faces, at = [], 0.0
    if args.words:
        said = {s["audio"]: s for s in json.loads(args.words.read_text("utf-8"))}
        scenes = []
        for v in args.voice:
            words = [Word(**w) for w in said[v.name]["words"]]
            text = "".join(w.text + ("" if w.glue else " ") for w in words)
            scenes.append((at, words, [], auto_keywords(text)))
            at += duration(v)
        faces = host.events(scenes)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    program, took, peak, done = host.rhubarb() or host.install_rhubarb(), {}, [0], threading.Event()

    def watch() -> None:
        me = psutil.Process()
        while not done.wait(0.1):
            peak[0] = max(peak[0], me.memory_info().rss)

    def timed(name: str, fn):
        t = time.perf_counter()
        value = fn()
        took[name] = round(time.perf_counter() - t, 2)
        return value

    threading.Thread(target=watch, daemon=True).start()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        inputs = [a for v in args.voice for a in ("-i", v)]
        joined = "".join(f"[{i + 1}:a]" for i in range(len(args.voice))) + f"concat=n={len(args.voice)}:v=0:a=1[a]"
        ffmpeg("-f", "lavfi", "-i", f"color=0x35506b:s={SIZE[0]}x{SIZE[1]}:r=30", *inputs, "-filter_complex", joined,
               "-map", "0:v", "-map", "[a]", "-t", args.seconds, "-shortest", "-pix_fmt", "yuv420p", work / "joined.mp4")
        wav, cues, total = timed("rhubarb", lambda: host.listen(work / "joined.mp4", work, program))
        character = timed("load layers", lambda: host.Character(host.HERE / args.character))
        timed("draw frames", lambda: sum(1 for _ in character.frames(wav, cues, total, ["neutral"] * total, "bench")))
        picture = timed("whole overlay", lambda: host.overlay(work, "joined.mp4", Host(character=args.character),
                                                              3, [], "bench", SIZE, log=print, faces=faces))
        ffmpeg("-i", work / picture, "-c:v", "libx264", "-crf", 20, "-c:a", "aac", args.out.with_suffix(".mp4"))
        report = {"character": args.character, "voice_seconds": round(duration(work / "joined.mp4"), 3),
                  "video_seconds": round(duration(work / picture), 3), "frames": total, "seconds": took,
                  "peak_python_mb": peak[0] // 1_000_000}
    done.set()
    args.out.with_suffix(".mouth.json").write_text(json.dumps(cues, indent=1), "utf-8")
    args.out.with_suffix(".json").write_text(json.dumps(report, indent=1), "utf-8")
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
