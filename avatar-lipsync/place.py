"""Put the bird on a video by hand: drag it, resize it, press Save.

python place.py --video short.mp4 --bird out/bird.mov --out out/final.mp4

--save skips the window and uses --x, --y and --size (video pixels; the window shows them).
"""
import argparse
import io
import subprocess
import sys
from pathlib import Path

from PIL import Image

W, H = 1080, 1920
ZOOM = 0.375  # the window shows the video at this size
SAFE_Y = 1540  # about where the YouTube app starts to cover a Short with its title and channel name


def frame(path, t):
    out = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "1", "-f", "image2pipe",
                          "-c:v", "png", "-pix_fmt", "rgba", "-"], capture_output=True)
    if not out.stdout:
        sys.exit(f"Can't read a picture from {path}\n{out.stderr.decode(errors='replace')[-800:]}")
    return Image.open(io.BytesIO(out.stdout)).convert("RGBA")


def length(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True)
    if out.returncode:
        sys.exit(f"Can't read {path}\n{out.stderr[-800:]}")
    return float(out.stdout)


def render(a, x, y, size):
    """Returns ffmpeg's error text, or "" when the video was saved."""
    a.out.parent.mkdir(parents=True, exist_ok=True)
    graph = f"[0:v]scale={W}:{H}[v];[1:v]scale={size}:-2[b];[v][b]overlay={x}:{y}:eof_action=repeat[o]"
    out = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(a.video), "-i", str(a.bird), "-filter_complex", graph,
                          "-map", "[o]", "-map", "0:a?", "-c:v", "libx264", "-crf", "17", "-preset", "fast",
                          "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(a.out)],
                         capture_output=True, text=True, errors="replace")
    return (out.stderr[-800:] or "ffmpeg failed") if out.returncode else ""


def window(a):
    import tkinter as tk

    from PIL import ImageTk

    root = tk.Tk()
    root.title("Drag the bird, then press Save")
    canvas = tk.Canvas(root, width=W * ZOOM, height=H * ZOOM, highlightthickness=0, cursor="fleur")
    canvas.pack(side="left")
    side = tk.Frame(root, padx=12, pady=12)
    side.pack(side="left", fill="y")
    # `at`: the bird's place and size in video pixels
    at, keep, grab = {"x": a.x, "y": a.y, "size": a.size}, {}, [0, 0]
    bird_end = length(a.bird) - 0.1
    status = tk.StringVar()

    def draw():
        n = max(2, round(at["size"] * ZOOM))
        full = keep["bird_full"]
        keep["bird"] = ImageTk.PhotoImage(full.resize((n, n * full.height // full.width)))
        canvas.delete("all")
        canvas.create_image(0, 0, image=keep["back"], anchor="nw")
        canvas.create_image(at["x"] * ZOOM, at["y"] * ZOOM, image=keep["bird"], anchor="nw")
        canvas.create_line(0, SAFE_Y * ZOOM, W * ZOOM, SAFE_Y * ZOOM, fill="yellow", dash=(6, 4))
        status.set(f"--x {at['x']} --y {at['y']} --size {at['size']}")

    def load(*_):
        keep["back"] = ImageTk.PhotoImage(frame(a.video, clock.get()).resize((round(W * ZOOM), round(H * ZOOM))))
        keep["bird_full"] = frame(a.bird, min(clock.get(), bird_end))
        draw()

    def drag(e):
        at["x"] += round((e.x - grab[0]) / ZOOM)
        at["y"] += round((e.y - grab[1]) / ZOOM)
        grab[:] = e.x, e.y
        draw()

    def resize(new):  # around the bird's middle, so it doesn't slide away
        new = max(200, min(2400, int(new)))
        shift = (at["size"] - new) // 2
        if new != at["size"]:
            at.update(x=at["x"] + shift, y=at["y"] + shift, size=new)
            draw()

    def save():
        place = status.get()
        status.set("Saving, please wait...")
        root.update()
        error = render(a, at["x"], at["y"], at["size"])
        status.set(f"Not saved:\n{error}" if error else f"Saved: {a.out}\n{place}")

    canvas.bind("<Button-1>", lambda e: grab.__setitem__(slice(None), (e.x, e.y)))
    canvas.bind("<B1-Motion>", drag)
    tk.Label(side, text="Size (or mouse wheel)").pack(anchor="w")
    slider = tk.Scale(side, from_=200, to=2400, orient="horizontal", length=230)
    slider.set(a.size)
    slider.config(command=resize)
    slider.pack()
    canvas.bind("<MouseWheel>", lambda e: slider.set(at["size"] + (40 if e.delta > 0 else -40)))
    tk.Label(side, text="Look at second").pack(anchor="w", pady=(16, 0))
    clock = tk.Scale(side, from_=0, to=max(0.1, length(a.video) - 0.2), resolution=0.1, orient="horizontal", length=230)
    clock.set(min(1, length(a.video) / 2))
    clock.bind("<ButtonRelease-1>", load)
    clock.pack()
    tk.Label(side, text="Below the yellow line, YouTube's\ntitle and buttons cover the video.", justify="left").pack(anchor="w", pady=16)
    tk.Button(side, text="Save video", command=save, padx=20, pady=8).pack(anchor="w")
    tk.Label(side, textvariable=status, wraplength=230, justify="left").pack(anchor="w", pady=16)
    load()
    return root, canvas, slider, status


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", type=Path, required=True)
    ap.add_argument("--bird", type=Path, required=True, help="the .mov avatar.py made")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--x", type=int, default=-225)
    ap.add_argument("--y", type=int, default=1388)
    ap.add_argument("--size", type=int, default=1000, help="width of the bird's picture")
    ap.add_argument("--save", action="store_true", help="save straight away, no window")
    a = ap.parse_args()
    if a.out.resolve() in (a.video.resolve(), a.bird.resolve()):
        sys.exit("--out must be a new file, not the video or the bird")
    if a.save:
        error = render(a, a.x, a.y, a.size)
        if error:
            sys.exit(f"Not saved:\n{error}")
        print(f"Saved: {a.out}")
    else:
        window(a)[0].mainloop()


if __name__ == "__main__":
    main()
