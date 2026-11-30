import json
from types import SimpleNamespace

from crcontent.longform import to_shorts
from crcontent.longform.parse import parse
from crcontent.shorts import plan

SCRIPT = """# Ocean Survivors

| Time | Visual | On-screen Text | Voiceover |
| --- | --- | --- | --- |
| 0:00 | Ocean waves | "SURVIVORS" | Some animals survive the impossible. |
| 0:30 | Hagfish in slime | "#1 HAGFISH" | The hagfish fills a shark's mouth with slime. |
| 1:00 | Shark spitting | "" | The shark lets go. |
| 2:00 | Silent reef | "" | |
| 3:00 | Pearlfish entering a sea cucumber | "#2 PEARLFISH" | The pearlfish hides inside a sea cucumber. |

Chapters: 0:00 Intro · 0:30 Hagfish · 2:00 Reef · 3:00 Pearlfish
"""


class FakeClient:
    def __init__(self, answer):
        self.calls = []
        outer = self

        class messages:
            @staticmethod
            def create(**kw):
                outer.calls.append(kw)
                return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(answer))], stop_reason="end_turn")

        self.beta = SimpleNamespace(messages=messages)


def short(chapter, title):
    return {"chapter": chapter, "title": title, "hook_idea": "shark lets go", "description": "Slime wins. #shorts #ocean",
            "beats": [{"start": 0, "end": 2, "visual": "Shark biting hagfish", "text": "0.4 SECONDS",
                       "voiceover": "This shark just made a huge mistake."},
                      {"start": 2, "end": 25, "visual": "Slime cloud", "text": "WHY?",
                       "voiceover": "Because the moment it bites, the hagfish—"}]}


def test_chapters_skip_silent_parts(tmp_path):
    (tmp_path / "ocean.md").write_text(SCRIPT, encoding="utf-8")
    s = parse(tmp_path / "ocean.md")
    assert [t for t, _ in to_shorts.chapter_parts(s)] == ["Intro", "Hagfish", "Pearlfish"]


def test_writes_a_plan_shorts_mode_reads(tmp_path):
    md = tmp_path / "ocean.md"
    md.write_text(SCRIPT, encoding="utf-8")
    client = FakeClient({"shorts": [short(1, "The Fish Sharks Can't Swallow #shorts")]})
    out = to_shorts.write_shorts(md, link="https://youtu.be/x", client=client, log=lambda *_: None)
    assert out == tmp_path / "ocean-shorts.xlsx"
    prompt = client.calls[0]["messages"][0]["content"]
    assert "Chapter 1: Hagfish" in prompt and "Reef" not in prompt and "Intro" not in prompt
    [ep] = plan.read(out)
    assert ep.title == "The Fish Sharks Can't Swallow" and "shorts" in ep.hashtags
    assert ep.loop_marked and ep.hook_idea == "shark lets go"
    assert ep.pinned_comment == "Full documentary: Ocean Survivors → https://youtu.be/x"
    assert [s.text for s in ep.script.scenes] == ["0.4 SECONDS", "WHY?"]
    assert ep.planned_ends == [2, 25]
