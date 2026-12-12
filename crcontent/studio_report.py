"""Why a video isn't growing, from a YouTube Studio "Content" export (Analytics > Advanced mode > Export > CSV).

The export is a zip (or its folder) with "Table data.csv" (one row per video, or a Total row) and "Totals.csv"
(views per day or month). Read with the video's length, it splits the problem in two:
- reach / packaging: impressions and thumbnail click-through rate (CTR): the title and thumbnail
- retention: average view duration as a share of the video's length: the opening and the order of the video
and says which one to fix first. Nothing here needs a key or the network.

    python make.py --studio-report Content_2026-11-13_2026-12-11_My_Video.zip --length 8:07
"""
import csv
import io
import re
import subprocess
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

CTR_WEAK, CTR_GOOD = 4.0, 6.0             # %: under 4 YouTube soon stops showing the video; 6+ is healthy
RETENTION_WEAK, RETENTION_GOOD = 0.30, 0.45  # share of a long video watched on average
TESTED_IMPRESSIONS = 1000                 # fewer: YouTube has barely tried the video yet
FEW_VIEWS = 100                           # fewer: retention numbers are noise


@dataclass
class Stats:
    title: str = ""
    period: str = ""
    views: float = 0.0
    watch_hours: float = 0.0
    subscribers: float = 0.0
    impressions: float | None = None
    ctr: float | None = None              # %
    avd: float | None = None              # seconds, when the export has the column
    by_period: list[tuple[str, float]] = field(default_factory=list)


def _num(value) -> float | None:
    text = str(value or "").replace(",", "").replace("%", "").strip()
    try:
        return float(text)
    except ValueError:
        return None


def _seconds(text: str) -> float | None:
    """'8:07', '1:02:03', '487' or '487.2' as seconds."""
    text = str(text or "").strip()
    if re.fullmatch(r"\d+(\.\d+)?", text):
        return float(text)
    if re.fullmatch(r"\d{1,2}(:\d{2}){1,2}", text):
        secs = 0.0
        for part in text.split(":"):
            secs = secs * 60 + int(part)
        return secs
    return None


def _col(row: dict, *names: str):
    keys = {re.sub(r"[^a-z%]", "", k.lower()): k for k in row}
    for name in names:
        k = keys.get(re.sub(r"[^a-z%]", "", name.lower()))
        if k is not None:
            return row[k]
    return None


def _files(path: Path) -> dict[str, str]:
    path = Path(path)
    if path.is_dir():
        return {p.name: p.read_text(encoding="utf-8-sig") for p in path.glob("*.csv")}
    with zipfile.ZipFile(path) as z:
        return {Path(n).name: z.read(n).decode("utf-8-sig") for n in z.namelist() if n.lower().endswith(".csv")}


def _from_name(name: str) -> tuple[str, str]:
    """'Content_2026-11-13_2026-12-11_How_Sea_Creatures' -> (title, period)."""
    m = re.match(r"^Content_(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})_?(.*)$", Path(name).stem)
    if not m:
        return "", ""
    return m.group(3).replace("_", " ").strip(), f"{m.group(1)} to {m.group(2)}"


def read_export(path: Path) -> Stats:
    files = _files(path)
    table = next((t for n, t in files.items() if n.lower().startswith("table data")), None)
    if table is None:
        raise ValueError(f"No 'Table data.csv' in {Path(path).name}: export it from Studio Analytics (Advanced mode).")
    rows = list(csv.DictReader(io.StringIO(table)))
    total = next((r for r in rows if str(_col(r, "Content") or "").strip().lower() == "total"), None)
    if total is None:
        if len(rows) != 1:
            raise ValueError("The export has several videos and no Total row: export one video at a time.")
        total = rows[0]
    title, period = _from_name(Path(path).name)
    st = Stats(title=str(_col(total, "Video title") or "").strip() or title, period=period,
               views=_num(_col(total, "Views")) or 0.0,
               watch_hours=_num(_col(total, "Watch time (hours)")) or 0.0,
               subscribers=_num(_col(total, "Subscribers", "Subscribers gained")) or 0.0,
               impressions=_num(_col(total, "Thumbnail impressions", "Impressions")),
               ctr=_num(_col(total, "Thumbnail click-through rate (%)", "Impressions click-through rate (%)")),
               avd=_seconds(_col(total, "Average view duration") or ""))
    totals = next((t for n, t in files.items() if n.lower().startswith("totals")), None)
    if totals:
        for r in csv.DictReader(io.StringIO(totals)):
            if (v := _num(_col(r, "Views"))) is not None:
                st.by_period.append((str(_col(r, "Date") or ""), v))
    return st


def video_length(value: str) -> float | None:
    """'8:07' / '487' as seconds, or the length of a video file."""
    secs = _seconds(value)
    if secs is not None:
        return secs
    p = Path(value)
    if p.exists():
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                             capture_output=True, text=True, check=True).stdout
        return float(out.strip())
    raise ValueError(f"--length: give m:ss (8:07), seconds, or the video file, not {value!r}")


def _clock(s: float) -> str:
    s = int(round(s))
    return f"{s // 60}:{s % 60:02d}"


def diagnose(st: Stats, length: float | None = None) -> dict:
    """The numbers worked out, the findings, and which problem to fix first."""
    out: dict = {"title": st.title, "period": st.period, "views": st.views, "impressions": st.impressions,
                 "ctr": st.ctr, "subscribers": st.subscribers, "length": length, "findings": []}
    add = lambda level, area, msg, fix: out["findings"].append(
        {"level": level, "area": area, "message": msg, "fix": fix})
    avd = st.avd if st.avd is not None else (st.watch_hours * 3600 / st.views if st.views else None)
    out["avd"] = avd
    out["retention"] = avd / length if avd is not None and length else None
    if st.impressions is not None and st.ctr is not None:
        from_feed = st.impressions * st.ctr / 100
        out["views_from_impressions"] = from_feed
        out["feed_share"] = min(from_feed / st.views, 1.0) if st.views else None
    else:
        out["views_from_impressions"] = out["feed_share"] = None

    if st.impressions is not None and st.impressions < TESTED_IMPRESSIONS:
        add("bad", "reach", f"Only {st.impressions:.0f} impressions: YouTube has barely tested the video.",
            "Improve the click-through rate first; YouTube shows a video to more people once enough of them click.")
    if st.ctr is not None:
        if st.ctr < CTR_WEAK:
            add("bad", "packaging", f"Click-through rate {st.ctr:.1f}% (aim for {CTR_GOOD:.0f}%+).",
                "New thumbnail: one subject, big, 2-3 words that add to the title, warm accent on a dark or plain "
                "background. Title: one concrete animal or action. Test 2-3 versions with Studio's Test & compare.")
        elif st.ctr < CTR_GOOD:
            add("warn", "packaging", f"Click-through rate {st.ctr:.1f}%: fine, with room to grow.",
                "A/B test one more thumbnail with Studio's Test & compare.")
        else:
            add("ok", "packaging", f"Click-through rate {st.ctr:.1f}%: the packaging works.", "")
    share = out["feed_share"]
    if share is not None and st.views >= 10 and share < 0.5:
        add("warn", "reach", f"About {share:.0%} of views came from YouTube showing the thumbnail; the rest came "
            "from links, search or your Shorts.",
            "Link the video from every related Short (Related video) and the pinned comment while the feed warms up.")
    if out["retention"] is not None:
        r = out["retention"]
        level = "bad" if r < RETENTION_WEAK else "warn" if r < RETENTION_GOOD else "ok"
        msg = f"Viewers watch {_clock(avd)} of {_clock(length)} on average ({r:.0%})."
        fix = ("Start on the payoff within 10 s, cut the intro, put the chapter the title promises first or tease "
               "it in the opening, trim the longest chapter (python make.py --retention-check script.md)."
               if level != "ok" else "")
        if st.views < FEW_VIEWS:
            msg += f" ({st.views:.0f} views: a rough sign only.)"
            level = "warn" if level == "bad" else level
        add(level, "retention", msg, fix)
    elif avd is not None:
        add("warn", "retention", f"Average view duration {_clock(avd)}; give --length to see the share watched.", "")
    if st.views and st.subscribers == 0 and st.views >= 200:
        add("warn", "retention", "No subscribers from this video.", "Ask once, after the best moment, not at the start.")

    bad = {f["area"] for f in out["findings"] if f["level"] == "bad"}
    out["fix_first"] = ("packaging (title and thumbnail)" if bad & {"packaging", "reach"}
                        else "retention (opening and order)" if "retention" in bad
                        else "nothing urgent")
    return out


def report(d: dict) -> str:
    mark = {"bad": "✗", "warn": "!", "ok": "✓"}
    lines = [f"{d['title'] or 'Video'}" + (f"  ({d['period']})" if d["period"] else ""), ""]
    lines.append(f"  Views {d['views']:.0f}   Subscribers {d['subscribers']:+.0f}"
                 + (f"   Impressions {d['impressions']:.0f}" if d["impressions"] is not None else "")
                 + (f"   CTR {d['ctr']:.2f}%" if d["ctr"] is not None else ""))
    if d["avd"] is not None:
        lines.append(f"  Average view duration {_clock(d['avd'])}"
                     + (f" of {_clock(d['length'])} ({d['retention']:.0%})" if d["retention"] is not None else ""))
    if d.get("views_from_impressions") is not None:
        lines.append(f"  Views from impressions ≈ {d['views_from_impressions']:.0f}")
    lines += ["", "Findings:"]
    for f in d["findings"]:
        lines.append(f"  {mark[f['level']]} [{f['area']}] {f['message']}")
        if f["fix"]:
            lines.append(f"      → {f['fix']}")
    lines += ["", f"Fix first: {d['fix_first']}"]
    return "\n".join(lines)
