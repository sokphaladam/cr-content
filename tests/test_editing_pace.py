"""Editing habits built into the Shorts render: dead air trimmed automatically, a varied rhythm between scenes,
re-framing cuts on the music's beat, and the pre-render checks that flag a slow open, a flat rhythm and effect
overload."""
import subprocess
from types import SimpleNamespace

import pytest

from crcontent import beats, pacing, voiceover
from crcontent.quality_preview import SHORT_RULES, editing_checks
from crcontent.script import Scene
from crcontent.styles import CaptionStyle
from crcontent.tts import Word


def _tone(path, parts):
    """A WAV of tone (seconds > 0) and silence (seconds < 0) pieces."""
    inputs, labels = [], []
    for k, sec in enumerate(parts):
        src = f"sine=f=440:d={sec}" if sec > 0 else f"anullsrc=r=24000:cl=mono:d={-sec}"
        inputs += ["-f", "lavfi", "-i", src]
        labels.append(f"[{k}:a]aformat=sample_rates=24000:channel_layouts=mono[a{k}]")
    chain = ";".join(labels) + ";" + "".join(f"[a{k}]" for k in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", chain, str(path)], check=True)
    return path


# ---------- cut aggressively: dead air ----------

def test_tighten_trims_the_ends_and_shortens_long_pauses_only():
    spans = [(0.0, 0.3), (1.0, 1.2), (2.0, 2.9), (4.0, 4.5)]  # lead, a breath, a long pause, the tail
    cuts = voiceover.tighten_cuts(spans, 4.5)
    assert cuts[0] == [0.0, round(0.3 - voiceover.LEAD_KEEP, 3)]
    assert [2.14, 2.76] in cuts                      # 0.9 s pause -> 0.28 s
    assert cuts[-1] == [round(4.0 + voiceover.TAIL_KEEP, 3), 4.5]
    assert not any(a >= 1.0 and b <= 1.2 for a, b in cuts)  # a 0.2 s breath stays


def test_tighten_never_cuts_a_word_and_leaves_a_quiet_recording_alone():
    word = Word("um", 2.3, 2.6)  # silencedetect called the soft word silence: its middle is inside the cut
    assert voiceover.tighten_cuts([(2.0, 2.9)], 4.0, [word]) == []
    assert voiceover.tighten_cuts([(0.0, 3.0)], 4.0) == []  # 75 % "silence": not dead air


def test_auto_cuts_read_the_audio_and_are_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(voiceover, "AUTO_TIGHTEN", True)
    audio = _tone(tmp_path / "v.wav", [-0.4, 1.0, -0.8, 1.0, -0.5])
    cuts = voiceover.auto_cuts(audio)
    assert len(cuts) == 3
    assert cuts[0][0] == 0 and 0.3 < cuts[0][1] < 0.4
    kept = 2.2 + 0.4 + 0.8 + 0.5 - sum(b - a for a, b in cuts)
    assert 2.4 < kept < 2.7                           # the speech plus ~0.4 s of breath in all
    assert (tmp_path / "v.auto.json").is_file()
    monkeypatch.setattr(voiceover, "silences", lambda *a, **k: pytest.fail("not read again"))
    assert voiceover.auto_cuts(audio) == cuts


def test_a_scene_uses_its_own_pause_edits_once_made(tmp_path, monkeypatch):
    monkeypatch.setattr(voiceover, "auto_cuts", lambda mp3, words=(): [[0.0, 0.2]])
    scene = Scene(narration="Hello there.", visual_query="x")
    assert voiceover.scene_cuts(scene, tmp_path / "a.mp3", [], "k1") == [[0.0, 0.2]]       # nobody edited: automatic
    scene.cuts, scene.cuts_key = [], "k1"                                                 # "Restore pauses"
    assert voiceover.scene_cuts(scene, tmp_path / "a.mp3", [], "k1") == []
    assert voiceover.scene_cuts(scene, tmp_path / "a.mp3", [], "k2") == [[0.0, 0.2]]      # a new voiceover: automatic again


def test_auto_cuts_can_be_switched_off(tmp_path, monkeypatch):
    monkeypatch.setattr(voiceover, "AUTO_TIGHTEN", False)
    assert voiceover.auto_cuts(_tone(tmp_path / "v.wav", [-0.4, 1.0, -0.5])) == []


# ---------- vary the rhythm ----------

def test_the_breath_after_a_line_follows_what_it_says():
    pad = lambda text, i=2: pacing.scene_pad(text, i, 6)  # noqa: E731
    assert pad("Your cat is lying to you.", 0) == pacing.PAD_HOOK
    assert pad("It hunts at night.") == pacing.PAD_FLOW
    assert pad("Why would it do that?") == pacing.PAD_LAND
    assert pad("It sleeps 16 hours a day.") == pacing.PAD_LAND
    assert pad("It actually sees in ultraviolet.") == pacing.PAD_LAND
    assert pad("វាដេក ១៦ ម៉ោង។") == pacing.PAD_LAND        # Khmer digits
    assert pad("And that's the loop.", 5) == pacing.PAD_END
    assert pad("") == 0.0
    assert pacing.PAD_HOOK < pacing.PAD_FLOW < pacing.PAD_LAND


# ---------- sync to the beat ----------

def test_the_beat_of_a_track_is_found_without_librosa(tmp_path):
    click = tmp_path / "click.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=100:d=0.05", "-af",
                    "apad=pad_dur=0.55", str(click)], check=True)  # one click every 0.6 s = 100 bpm
    track = tmp_path / "track.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-stream_loop", "40", "-i", str(click), "-af", "adelay=150|150",
                    "-t", "20", str(track)], check=True)
    found = beats.estimate_beats(beats._decode(track))
    assert len(found) > 25
    bpm = 60 * (len(found) - 1) / (found[-1] - found[0])
    assert abs(bpm - 100) < 1.5
    assert all(min(abs(b - (0.15 + 0.6 * n)) for n in range(40)) < 0.04 for b in found)


def test_a_track_without_a_pulse_has_no_beats(tmp_path):
    noise = tmp_path / "noise.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anoisesrc=d=12:a=0.3", str(noise)], check=True)
    assert beats.estimate_beats(beats._decode(noise)) == []


def test_beats_of_a_looping_track_by_scene():
    grid = [0.5, 1.5, 2.5, 3.5]  # a 4 s track that loops
    assert beats.beats_between(grid, 4.0, 3.0, 6.0) == [0.5, 1.5, 2.5]   # 3.5, then 4.5 and 5.5 of the second loop
    assert beats.beats_between(grid, 0.0, 3.0, 9.0) == [0.5]             # not looping: just the track's own
    assert beats.beats_between([], 4.0, 0, 9) == []


def test_reframing_cuts_land_on_nearby_beats_but_never_on_a_hit():
    assert pacing.snap_to_beats([1.8, 3.6], [], [1.95, 3.0], 5.0) == [1.95, 3.6]  # 3.0 is too far from 3.6
    assert pacing.snap_to_beats([1.8], [2.0], [2.0], 5.0) == [1.8]                # the beat is on a hit
    assert pacing.snap_to_beats([0.5], [], [0.3], 5.0) == [0.5]                   # too close to the scene's start
    assert pacing.snap_to_beats([1.8, 3.6], [], [], 5.0) == [1.8, 3.6]


def test_the_pacing_preview_snaps_to_the_chosen_track(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from crcontent import web

    music = tmp_path / "music"
    music.mkdir()
    (music / "song.mp3").write_bytes(b"x")
    monkeypatch.setattr(web, "ASSETS_DIR", tmp_path)
    monkeypatch.setattr(beats, "track_beats", lambda path, log=print: ([1.15, 3.45], 0.0))
    body = {"scenes": [{"words": [], "length": 2.0, "still": True}, {"words": [], "length": 4.0, "still": True}]}
    plain = TestClient(web.app).post("/api/pacing", json=body).json()["scenes"]
    synced = TestClient(web.app).post("/api/pacing", json={**body, "music": "song.mp3"}).json()["scenes"]
    assert [s["cuts"] for s in plain] == [[], [1.33, 2.67]]
    assert [s["cuts"] for s in synced] == [[], [1.45, 2.67]]  # scene 2 starts at 2 s: the beat at 3.45


# ---------- checks before rendering ----------

def _scenes(*texts, **kw):
    return [Scene(narration=t, visual_query="x", **kw) for t in texts]


def _run(scenes, lengths, cs=CaptionStyle()):
    checks = []
    starts = [sum(lengths[:k]) for k in range(len(lengths))]
    editing_checks(checks, scenes, lengths, starts, cs, SHORT_RULES)
    return {c["detector"]: c for c in checks}


def test_a_greeting_instead_of_a_hook_is_flagged():
    found = _run(_scenes("Hey guys, welcome back to the channel!", "Cats see in the dark."), [3, 3])
    assert found["pacing.slow_open"]["status"] == "warning" and found["pacing.slow_open"]["scene"] == 0
    assert _run(_scenes("Hippos sweat red.", "Here's why."), [3, 3])["pacing.slow_open"]["status"] == "pass"


def test_a_metronome_rhythm_and_effect_overload_are_flagged():
    flat = _run(_scenes("a.", "b.", "c.", "d.", "e."), [3.0, 3.1, 2.9, 3.0, 3.05])
    assert flat["pacing.rhythm"]["status"] == "warning"
    varied = _run(_scenes("a.", "b.", "c.", "d.", "e."), [1.5, 4.0, 2.2, 5.5, 2.0])
    assert varied["pacing.rhythm"]["status"] == "pass"
    loud = _run(_scenes("a.", "b.", "c.", hit_style="glitch"), [2, 2, 2])
    assert loud["visual.effects"]["status"] == "warning"
    mixed = _scenes("a.", "b.", "c.", "d.")
    for sc, style in zip(mixed, ["punch", "soft", "shake", "flash"]):
        sc.hit_style = style
    assert "different hit looks" in _run(mixed, [2, 3, 2, 4])["visual.effects"]["title"]
    assert _run(_scenes("a.", "b.", "c."), [2, 3, 2])["visual.effects"]["status"] == "pass"


def test_small_captions_are_flagged():
    assert _run(_scenes("a."), [2], CaptionStyle(size="s"))["captions.size"]["status"] == "warning"
    assert "captions.size" not in _run(_scenes("a."), [2])
