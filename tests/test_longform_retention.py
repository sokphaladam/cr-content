"""Retention and promise checks for long videos (longform/retention.py), on the structure of the sea creatures
video that viewers left at 1:40."""
from crcontent.longform import retention
from crcontent.longform.parse import Chapter, Scene, Script


def _sea_creatures(**over):
    rows = [  # (start, on-screen text, voiceover)
        (0, "", "The sea floor looks calm."), (10, "No claws. No speed.", "But nothing here is safe."),
        (20, "7 animals. 1 answer.", "Hide. Poison. Self-destruct."),
        (30, "#1 CLOWNFISH", ""), (40, "Hidden only on the outside", "A coat of mucus protects it from stings."),
        (80, "#2 PARROTFISH", ""), (90, "Built in under an hour", "It wraps itself in mucus to sleep."),
        (120, "#3 PUFFERFISH", ""), (130, "Up to 3.3x its volume", "It gulps water fast. Spines and poison."),
        (190, "Next: the octopus", "But the next one vanishes."),
        (200, "#4 OCTOPUS", ""), (210, "Plan B", "It changes colour."), (250, "", "It squeezes through gaps."),
        (290, "", "It drops an arm and regrows it."),
        (305, "#5 SEA CUCUMBER", ""), (315, "Organs burst out", "Attacked, it spews its guts out and regrows them."),
        (360, "#6 SEA STAR", ""), (370, "Arms regrow slowly", "It regrows lost arms."),
        (390, "#7 IMMORTAL JELLYFISH", ""), (400, "Back to baby", "It never dies of old age: it turns young again."),
        (470, "Thanks for watching", ""),
    ]
    scenes = []
    for n, (t, text, vo) in enumerate(rows, 1):
        s = Scene(n, t, "", text, vo)
        if text.startswith("#"):
            s.rank, s.name = int(text[1]), text[3:]
        scenes.append(s)
    data = dict(title="Ocean Animals That Cheat Death in Impossible Ways", slug="sea", lang="en", scenes=scenes,
                title_options=["How Sea Creatures Cheat Death in Disgusting Ways"],
                thumbnail='jellyfish, text "CHEAT DEATH"')
    data.update(over)
    return Script(**data)


def _by(found):
    return {(f.check, f.level) for f in found}


def test_catches_what_lost_the_sea_creatures_viewers():
    found = retention.check(_sea_creatures())
    got = _by(found)
    assert ("intro", "bad") in got                    # first animal at 0:30
    assert ("promise", "warn") in got                 # "disgusting" first delivered by mucus at 0:40
    assert ("title", "warn") in got                   # "Impossible" card vs "Disgusting" upload
    assert ("thumbnail", "warn") in got               # "CHEAT DEATH" repeats the title
    assert any(f.check == "payoff" and f.level == "bad" and "Sea Cucumber" in f.message for f in found)  # 5:05
    assert any(f.check == "pacing" and "Octopus" in f.message for f in found)
    assert ("length", "warn") not in got              # 8:00 is right at the limit, not over


def test_a_promise_nothing_delivers_is_bad():
    s = _sea_creatures(title_options=["Sea Creatures With Laser Eyes"])
    assert any(f.check == "promise" and f.level == "bad" and "laser" in f.message for f in retention.check(s))


def test_a_fixed_script_passes():
    s = _sea_creatures()
    for sc in s.scenes:
        sc.planned = sc.planned / 3 if sc.planned < 30 else sc.planned - 20   # intro cut from 30 s to 10 s
    s.scenes[0].voiceover = "This jellyfish never dies. And it's not even the grossest animal here."
    s.scenes[1].voiceover = "And a sea cucumber spews its guts out."
    s.title, s.thumbnail = "Sea Creatures That Cheat Death", 'jellyfish, text "NEVER DIES"'
    got = _by(retention.check(s))
    assert not any(level == "bad" for _, level in got)
    assert ("payoff", "ok") in got and ("intro", "ok") in got
    assert ("title", "warn") not in got and ("thumbnail", "warn") not in got


def test_a_teaser_left_pointing_at_a_moved_chapter():
    s = _sea_creatures()
    s.scenes[9].text = "Next: the sea cucumber"     # in the pufferfish chapter, but the octopus is next
    assert ("teaser", "bad") in _by(retention.check(s))


def test_chapters_from_a_chapters_line_when_there_are_no_title_cards():
    scenes = [Scene(1, 0, "", "", "Hook."), Scene(2, 10, "", "", "Hagfish slime."), Scene(3, 60, "", "", "Snail.")]
    s = Script("T", "t", "en", scenes, chapters=[Chapter(0, "Intro"), Chapter(10, "Hagfish"), Chapter(60, "Snail")])
    assert [c["name"] for c in retention.chapters(s)] == ["Hagfish", "Snail"]


def test_promise_words_drop_filler_and_stem():
    assert retention.promise_words("How Sea Creatures Cheat Death in Disgusting Ways") == ["cheat", "death", "disgust"]
