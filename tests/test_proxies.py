import subprocess
import time

import pytest

from crcontent import proxies


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(proxies, "DIR", tmp_path / "proxies")
    monkeypatch.setattr(proxies, "_jobs", {})
    return tmp_path


def _clip(path, size="1920x1080", seconds=2):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={size}:d={seconds}:r=30",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


def _wait(src):
    for _ in range(200):
        st = proxies.status(src)
        if st["state"] not in ("queued", "generating"):
            return st
        time.sleep(0.1)
    raise AssertionError("still making the proxy")


def test_which_sources_get_a_proxy():
    uhd, hd, small = {"width": 3840, "height": 2160}, {"width": 1080, "height": 1920}, {"width": 720, "height": 1280}
    assert proxies.needed(uhd, "auto") and not proxies.needed(hd, "auto")
    assert proxies.needed(hd, "prefer") and not proxies.needed(small, "prefer")
    assert not proxies.needed(uhd, "off")
    assert not proxies.needed(hd, "prefer", 1080) and proxies.needed(uhd, "auto", 1080)


def test_a_proxy_is_made_checked_and_named_by_its_source(cache):
    src = _clip(cache / "big.mp4")
    original = src.read_bytes()
    assert proxies.request(src, "auto") == {"state": "original"}  # 1080p: Auto leaves it
    first = proxies.request(src, "prefer")
    assert first["state"] == "queued"
    st = _wait(src)
    assert st["state"] == "ready" and (st["width"], st["height"]) == (1280, 720)
    assert proxies.request(src, "prefer")["state"] == "ready"  # made once
    assert src.read_bytes() == original and not list(proxies.DIR.glob("*.part.mp4"))
    old = st["key"]
    _clip(src, seconds=3)  # the source changed: a new proxy, the old one is just unused
    assert proxies.key(src) != old and proxies.status(src)["state"] == "none"


def test_a_failed_proxy_says_why_and_the_preview_keeps_the_original(cache, monkeypatch):
    src = _clip(cache / "big.mp4")
    monkeypatch.setattr(proxies, "_encoder", lambda: ["-c:v", "no_such_encoder"])
    proxies.request(src, "prefer")
    st = _wait(src)
    assert st["state"] == "failed" and st["error"]
    assert not list(proxies.DIR.glob("*.mp4"))


def test_each_size_is_its_own_proxy_and_delete_takes_them_all(cache):
    src = _clip(cache / "big.mp4")
    for size in (540, 720):
        proxies.request(src, "prefer", size)
        assert _wait_size(src, size)["height"] == size
    assert proxies.request(src, "prefer", 999) == {"state": "original"}  # not a size the app offers
    assert proxies.delete(src) == 4 and src.exists()  # two proxies and their notes; the clip stays
    assert proxies.status(src)["state"] == "none"


def test_a_variable_frame_rate_clip_keeps_its_timing(cache):
    src = cache / "vfr.mp4"
    # 30 fps for 1 s, then frames twice as far apart: a phone clip's variable rate
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:d=3:r=30",
                    "-vf", "setpts='if(lt(N,30),N,30+(N-30)*2)/30/TB'", "-fps_mode", "vfr", "-c:v", "libx264",
                    "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(src)], check=True)
    proxies.request(src, "prefer")
    st = _wait(src)
    assert st["state"] == "ready", st

    def stamps(path):
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pts_time",
                              "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout.split()
        return [round(float(t.strip(",")), 3) for t in out]
    a, b = stamps(src), stamps(proxies.DIR / st["file"])
    assert len(a) == len(b) and all(abs(x - y) < 0.002 for x, y in zip(a, b))


def test_a_sideways_phone_photo_gets_an_upright_preview(cache):
    from PIL import Image
    src = cache / "photo.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6  # stored on its side: shown turned a quarter
    Image.new("RGB", (4000, 3000), "red").save(src, exif=exif)
    assert proxies._probe(src)["width"] == 3000
    proxies.request(src, "auto")
    st = _wait(src)
    assert (st["width"], st["height"]) == (720, 960) and st["file"].endswith(".jpg")


def _wait_size(src, size):
    for _ in range(200):
        st = proxies.status(src, size)
        if st["state"] not in ("queued", "generating"):
            return st
        time.sleep(0.1)
    raise AssertionError("still making the proxy")


def test_trim_deletes_least_recently_used_proxies_only(cache):
    proxies.DIR.mkdir()
    for k, age in (("old", 100), ("new", 0)):
        (proxies.DIR / f"{k}.mp4").write_bytes(b"x" * 1000)
        meta = proxies.DIR / f"{k}.json"
        meta.write_text("{}")
        t = time.time() - age
        import os
        os.utime(meta, (t, t))
    (proxies.DIR / "crash.part.mp4").write_bytes(b"x")
    keep = cache / "source.mp4"
    keep.write_bytes(b"x")
    assert proxies.trim(1500) == 1
    assert sorted(p.name for p in proxies.DIR.iterdir()) == ["new.json", "new.mp4"]
    assert keep.exists()
