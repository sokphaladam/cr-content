"""YouTube Studio export diagnosis (studio_report.py), on the real numbers of the sea creatures video."""
import zipfile

from crcontent import studio_report as sr

TABLE = ("Content,Views,Watch time (hours),Subscribers,Thumbnail impressions,Thumbnail click-through rate (%)\n"
         "Total,19,0.5259,0,305,2.62\n")
TOTALS = "Date,Views\n2026-11,0\n2026-12,19\n"


def _zip(tmp_path):
    p = tmp_path / "Content_2026-11-13_2026-12-11_How_Sea_Creatures_Cheat_Death_in_Disgusting_Ways.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("Table data.csv", TABLE)
        z.writestr("Totals.csv", TOTALS)
    return p


def test_reads_the_export_and_its_name(tmp_path):
    st = sr.read_export(_zip(tmp_path))
    assert st.title == "How Sea Creatures Cheat Death in Disgusting Ways"
    assert st.period == "2026-11-13 to 2026-12-11"
    assert (st.views, st.impressions, st.ctr) == (19, 305, 2.62)
    assert st.by_period == [("2026-11", 0), ("2026-12", 19)]


def test_low_ctr_and_few_impressions_put_packaging_first(tmp_path):
    d = sr.diagnose(sr.read_export(_zip(tmp_path)), sr.video_length("8:07"))
    assert round(d["avd"]) == 100                     # 1:40 per view
    assert 0.2 < d["retention"] < 0.21                # of 8:07
    assert round(d["views_from_impressions"]) == 8
    areas = {(f["area"], f["level"]) for f in d["findings"]}
    assert ("packaging", "bad") in areas and ("reach", "bad") in areas
    assert ("retention", "warn") in areas             # weak, but 19 views is only a rough sign
    assert d["fix_first"].startswith("packaging")
    assert "Fix first" in sr.report(d)


def test_good_ctr_and_weak_retention_points_at_the_opening(tmp_path):
    st = sr.Stats(views=5000, watch_hours=5000 * 100 / 3600, impressions=60000, ctr=7.1, subscribers=40)
    d = sr.diagnose(st, 487)
    assert d["fix_first"].startswith("retention")


def test_a_folder_export_and_seconds_work(tmp_path):
    (tmp_path / "Table data.csv").write_text(TABLE, encoding="utf-8")
    assert sr.read_export(tmp_path).views == 19
    assert sr.video_length("487") == 487 and sr.video_length("1:02:03") == 3723
