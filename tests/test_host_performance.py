"""What the host reacts to and how it moves: gestures on the words that matter, inside each character's limits."""
import json
from typing import get_args

import pytest

from crcontent import host
from crcontent.host import motion, performance, runtime
from crcontent.script import Host, HostPerformance, VideoScript
from crcontent.tts import Word

FPS = host.FPS


def said(text, **kw):
    """One scene said at one word a second."""
    return performance.events([(0.0, [Word(w, float(i), i + 0.9) for i, w in enumerate(text.split())], kw.get("marked", []),
                                kw.get("keywords", []))])


def kinds(found):
    return [(e["type"], e["at"]) for e in found]


def test_events_say_when_and_why():
    found = said("How deep can it go? It reached 1,928 metres. Then it swam slowly home.", keywords=["home"])
    assert kinds(found) == [("question", 0), ("reveal", 7), ("emphasis", 7), ("emphasis", 13)]  # the number answers it
    assert [e["reason"] for e in found] == ["How deep can it go?", "1,928", "1,928", "home."]
    assert {e["source"] for e in found} == {"script"}
    assert kinds(said("It reached 1,928 metres.")) == [("surprise", 2), ("emphasis", 2)]        # nothing was asked
    assert kinds(said("Hunters killed them.", keywords=["hunters"])) == [("serious", 0), ("emphasis", 0)]


def voice(seconds=20):
    """Phrases of 4 s with a second of silence between them, louder at 1.5 s into each."""
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    t = np.arange(seconds * FPS) / FPS
    return np.where(t % 5 < 4, 0.4 + 0.5 * np.exp(-((t % 5 - 1.5) / 0.15) ** 2), 0.0)


def move(events=(), moods=None, seed="s", arm="right", limits=None, volume=None, **how):
    volume = voice() if volume is None else volume
    return motion.curves(volume, moods or ["neutral"] * len(volume), list(events), seed, {**motion.NORMAL, **how}, arm, limits)


def emphasis(at, kind="emphasis"):
    return {"type": kind, "start": at, "end": at + 1, "at": at, "source": "script", "reason": "x"}


def test_the_voice_alone_gives_phrases_and_silences():
    found = performance.heard(voice(10))
    assert [e["type"] for e in found if e["type"] != "emphasis"] == ["phrase_start", "phrase_end", "idle"] * 2
    assert {e["source"] for e in found} == {"voice"}
    loud = [e["at"] for e in found if e["type"] == "emphasis"]
    assert loud[0] == pytest.approx(1.5, abs=0.1) and loud[2] == pytest.approx(6.5, abs=0.1)


def test_a_gesture_lands_on_its_word_and_comes_back():
    curves, _ = move([emphasis(8.0, "reveal")], gesture_frequency=0.4, idle_motion=0)
    wing = curves["right"]
    assert wing[8 * FPS] > 80 and wing[8 * FPS - 15] < 15          # up when the word is said, not long before
    assert wing[int(10.5 * FPS)] < 15                              # and down again
    assert abs(wing[1:] - wing[:-1]).max() < 20                    # no jumps
    assert abs(curves["left"][8 * FPS]) < 20                       # it points with the wing at the picture


def test_gestures_keep_their_distance_and_marked_words_win():
    import random

    np = pytest.importorskip("numpy")
    moods = ["neutral"] * 600
    events = [{**emphasis(4.0), "source": "voice"}, emphasis(4.5), emphasis(9.0), emphasis(9.5, "surprise")]

    def at(frequency, calm=1.0, moods=moods):
        return [e["at"] for *_, e in motion.gestures(events, moods, np.full(600, calm), frequency, "both", random.Random(1))]

    assert at(1) == [4.5, 9.5] and at(0) == []
    assert at(2) == [4.5, 9.5]                                     # still a second apart
    assert motion.gestures(events[:1], moods, np.full(600, 0.6), 1, "both", random.Random(1)) == []  # said quietly
    names = [name for _, _, name, _ in motion.gestures(events, ["serious"] * 600, np.full(600, 0.5), 1, "both", random.Random(1))]
    assert names == ["small", "small"]


def test_serious_is_still_and_looks_at_you():
    np = pytest.importorskip("numpy")
    grave = {**emphasis(0, "serious"), "end": 20}
    (lively, looks), (still, stare) = move(), move([grave], ["serious"] * 600)
    for part in ("tilt", "turn", "left", "right"):
        assert np.abs(still[part]).mean() < 0.7 * np.abs(lively[part]).mean(), part
    assert any(looks) and not any(stare)
    assert not any(move([{**emphasis(0, "question"), "end": 20}])[1])


def test_the_same_input_moves_the_same():
    np = pytest.importorskip("numpy")
    (a, look_a), (b, look_b), (c, _) = move([emphasis(3)]), move([emphasis(3)]), move([emphasis(3)], seed="other")
    assert all(np.array_equal(a[k], b[k]) for k in a) and look_a == look_b
    assert not np.array_equal(a["tilt"], c["tilt"])


def test_every_character_stays_inside_its_limits():
    for character in get_args(Host.model_fields["character"].annotation):
        rig = json.loads((host.HERE / character / "rig.json").read_text("utf-8"))
        limits = {**motion.LIMITS, **rig["limits"]}
        most = {k: 2.0 for k in motion.NORMAL}
        curves, _ = move([emphasis(3, "surprise")], limits=rig["limits"], arm="both", **most)
        assert all(abs(v).max() <= limits[k] + 1e-3 for k, v in curves.items()), character


def test_silence_and_very_short_voices():
    np = pytest.importorskip("numpy")
    for n in (1, 2, 30):
        curves, gaze = move([emphasis(0), emphasis(50)], volume=np.zeros(n))
        assert len(curves["tilt"]) == len(gaze) == n and not any(gaze)
        assert np.isfinite(np.concatenate(list(curves.values()))).all()


def test_old_energy_still_sets_the_movement():
    assert motion.settings(1) == motion.NORMAL == motion.settings(performance=HostPerformance())
    calm = motion.settings(0.6)
    assert calm["head_motion"] == calm["gesture_intensity"] == 0.6 and calm["blink_rate"] == calm["gaze_motion"] == 1
    assert motion.settings(0)["gaze_motion"] == 0
    how = motion.settings(1.4, HostPerformance(preset="calm", head_motion=0))   # the new settings win over energy
    assert how == {**motion.PRESETS["calm"], "head_motion": 0}


def test_settings_are_kept_in_range_and_in_the_script():
    raw = {"title": "t", "scenes": [], "caption": "", "hashtags": [], "host": {
        "performance": {"preset": "expressive", "head_motion": 9, "blink_rate": -3}, "lip_sync": {"transition_ms": 5000}}}
    kept = VideoScript.model_validate_json(VideoScript.model_validate(raw).model_dump_json()).host
    assert (kept.performance.head_motion, kept.performance.blink_rate, kept.performance.idle_motion) == (2, 0, None)
    assert kept.lip_sync.transition_ms == 120
    old = Host.model_validate({"character": "raven", "energy": 1.4})
    assert old.performance is None and old.lip_sync.transition_ms == 45
    nan = HostPerformance(head_motion=float("nan"))
    assert nan.head_motion == 0


def test_blinks():
    assert motion.blink_frames(600, "s", 0) == {}
    assert len(motion.blink_frames(3000, "s", 2)) > 1.5 * len(motion.blink_frames(3000, "s"))


def test_a_bad_limit_is_a_bad_rig():
    rig = json.loads((host.HERE / "raven" / "rig.json").read_text("utf-8"))
    runtime.check_rig(rig, (1080, 1080))
    for limits in ({"wing": 3}, {"tilt": 0}, {"tilt": "9"}, [1]):
        with pytest.raises(ValueError, match="limits"):
            runtime.check_rig({**rig, "limits": limits}, (1080, 1080))


def test_the_editor_has_the_same_presets():
    import re

    text = (host.HERE.parents[1] / "frontend" / "lib" / "hostMotion.ts").read_text("utf-8")
    shown = {name: {k: float(v) for k, v in re.findall(r"(\w+): ([\d.]+)", body)}
             for name, body in re.findall(r"^  (\w+): \{ (head_motion.*?) \},$", text, re.M)}
    assert shown == motion.PRESETS
