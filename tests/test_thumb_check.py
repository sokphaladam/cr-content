"""Thumbnail check at feed size (thumb_check.py)."""
import subprocess

from crcontent import thumb_check


def _image(tmp_path, name, vf):
    out = tmp_path / name
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=1280x720", "-vf", vf,
                    "-frames:v", "1", str(out)], check=True)
    return out


def test_a_blue_green_cover_with_a_long_repeated_title_is_flagged(tmp_path):
    img = _image(tmp_path, "sea.jpg", "drawbox=c=0x1C8FA0:t=fill")
    found, m = thumb_check.check(img, "How Sea Creatures Cheat Death in Disgusting Ways",
                                 "SEA CREATURES CHEAT DEATH IN DISGUSTING WAYS")
    checks = {(f.check, f.level) for f in found}
    assert ("words", "bad") in checks and ("colour", "warn") in checks and ("contrast", "warn") in checks
    assert m["sea"] > 0.9
    assert (tmp_path / "sea-160.png").exists()


def test_a_warm_subject_on_black_with_three_new_words_passes(tmp_path):
    img = _image(tmp_path, "jelly.jpg", "drawbox=x=380:y=150:w=520:h=420:c=0xFF7A1A:t=fill")
    found, m = thumb_check.check(img, "This Jellyfish Never Dies", "BACK TO BABY")
    assert [f.level for f in found] == ["ok"], [f.message for f in found]
    assert m["warm"] > 0.1 and m["sea"] == 0


def test_penalty_ranks_covers_by_their_findings():
    F = thumb_check.Finding
    assert thumb_check.penalty([F("ok", "cover", "fine")]) == 0
    assert thumb_check.penalty([F("bad", "words", "x"), F("warn", "colour", "y")]) == 3
