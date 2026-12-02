"""Wikimedia Commons videos come down as Commons' own 720p / 480p copy, not the full-size original."""
import requests

from crcontent import references

ORIGINAL = "https://upload.wikimedia.org/wikipedia/commons/b/b3/Im_Roten_Meer%2C_%C3%84gypten_DSCF6991.webm"


def test_commons_videos_have_smaller_copies():
    small = references.commons_transcodes(ORIGINAL)
    assert small == [
        "https://upload.wikimedia.org/wikipedia/commons/transcoded/b/b3/Im_Roten_Meer%2C_%C3%84gypten_DSCF6991.webm/"
        "Im_Roten_Meer%2C_%C3%84gypten_DSCF6991.webm.720p.vp9.webm",
        "https://upload.wikimedia.org/wikipedia/commons/transcoded/b/b3/Im_Roten_Meer%2C_%C3%84gypten_DSCF6991.webm/"
        "Im_Roten_Meer%2C_%C3%84gypten_DSCF6991.webm.480p.vp9.webm",
    ]
    assert references.commons_transcodes("https://videos.pexels.com/video-files/1/1-hd.mp4") == []


def _saver(missing, tried):
    """A fake download: the urls containing any of `missing` aren't there (404)."""
    def save(url, dest):
        tried.append(url)
        if any(m in url for m in missing):
            raise requests.HTTPError("404")
        dest.write_bytes(b"x")
        return dest
    return save


def test_fetch_takes_the_first_smaller_copy_that_exists(tmp_path, monkeypatch):
    monkeypatch.setattr(references, "CACHE", tmp_path)
    tried = []
    monkeypatch.setattr(references, "_save", _saver([".720p."], tried))
    got = references._fetch(ORIGINAL, "k1", log=lambda *_: None)
    assert got.name == "k1.webm" and len(tried) == 2 and ".480p." in tried[1]  # no 720p copy: the 480p one


def test_fetch_falls_back_to_the_original(tmp_path, monkeypatch):
    monkeypatch.setattr(references, "CACHE", tmp_path)
    tried = []
    monkeypatch.setattr(references, "_save", _saver([".720p.", ".480p."], tried))
    got = references._fetch(ORIGINAL, "k2", log=lambda *_: None)
    assert got.name == "k2.webm" and tried[-1] == ORIGINAL and len(tried) == 3
