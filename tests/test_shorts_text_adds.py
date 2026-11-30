from crcontent.longform.parse import Scene, Script
from crcontent.shorts.plan import ShortPlan
from crcontent.shorts.preflight import echoed_beats, similar_scripts


def scene(n, text, vo):
    return Scene(n=n, planned=3, visual="", text=text, voiceover=vo)


def test_flags_text_that_only_repeats_the_voiceover():
    scenes = [
        scene(1, "Shark bites fish", "When a shark bites this fish, something strange happens."),
        scene(2, "0.2 seconds", "It escapes almost instantly."),
        scene(3, "Why does it work?", "Why does it work so well?"),
        scene(4, "", "No text on this beat."),
        scene(5, "Slime armor", "Its skin turns to slime."),
    ]
    assert echoed_beats(scenes) == [1]


def short(ep, slug, title, lines):
    scenes = [scene(i, "", vo) for i, vo in enumerate(lines, 1)]
    return ShortPlan(ep=ep, title=title, script=Script(title=title, slug=slug, lang="en", scenes=scenes))


def test_flags_a_reworded_copy_of_another_short(tmp_path):
    crow = ["Crows remember human faces for years.", "They teach their young which humans are dangerous."]
    for name, sp in {"a": short(1, "crow", "Crow memory", crow),
                     "b": short(2, "crow-v2", "Crow grudge", crow[::-1]),
                     "c": short(3, "snail", "Cone snail", ["A cone snail paralyzes fish with venom."])}.items():
        (tmp_path / name).mkdir()
        sp.save(tmp_path / name / "episode.json")
    me = short(9, "crow", "Crow memory", crow)  # same slug as "a": another version, not a copy
    assert similar_scripts(me, tmp_path) == [("Crow grudge", 1.0)]
