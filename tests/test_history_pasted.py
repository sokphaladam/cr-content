"""A script's own research section (the daily scripts routine's Hidden History scripts) becomes the project's brief."""
from crcontent import drafts
from crcontent.history import pasted, research
from tests.test_director_plan import client  # noqa: F401  (fixture)

SCRIPT = """Title: The Sweet Flood That Killed 21

[0–3s]
Visual: Old harbour street, centred, dark sky
On-screen Text: 1919 · Boston | A wave of molasses
Voiceover: In 1919, a wave of molasses swept through Boston.

[3–8s]
Visual: Archive photo of the wreckage
On-screen Text: 2.3 million gallons
Voiceover: The tank held over two million gallons.

Hashtags: #history #boston #mystery

Research:
Summary: A molasses tank burst in Boston's North End in January 1919.
Period: 1919
Places: Boston; North End
People: Arthur Jell
Source S1 [archive]: The Great Molasses Flood | Massachusetts Historical Society | https://www.masshist.org/object-of-the-month/molasses
Quote S1: "On January 15, 1919, a giant tank of molasses burst."
Source S2: Boston Molasses Disaster | Wikipedia | https://en.wikipedia.org/wiki/Boston_Molasses_Disaster
Quote S2: The tank held about 2.3 million US gallons.
Source S3: A page with no quote | Some Blog | https://example.org/blog
Claim [central]: A molasses tank burst in Boston in January 1919. (S1)
Claim [supporting]: The tank held about 2.3 million gallons. (S2; disputed by S3)
Claim [optional]: Nobody has ever explained it.
Timeline: 15 January 1919 | The tank bursts
Open question: Why exactly did the steel fail?
"""


def test_the_research_section_is_cut_off_and_read_into_a_brief():
    text, block = pasted.split(SCRIPT)
    assert text.rstrip().endswith("#mystery") and "Research" not in text and block.startswith("Summary:")
    brief = pasted.parse(block, "Molasses")
    assert brief.period == "1919" and brief.places == ["Boston", "North End"] and brief.people == ["Arthur Jell"]
    assert [s.source_role for s in brief.sources] == ["museum_or_archive", "reference", "reference"]
    assert brief.sources[0].excerpts == ["On January 15, 1919, a giant tank of molasses burst."]
    c1, c2, c3 = brief.claims
    assert (c1.importance, c1.status) == ("central", "supported")  # quoted by the archive
    assert c2.status == "supported" and len(c2.evidence) == 1  # S3 has no quote: it can't dispute anything
    assert c3.status == "unsupported"  # no source: never taken on the script's word
    assert brief.research_status == "needs_review" and brief.timeline_events[0].event == "The tank bursts"
    assert brief.open_questions == ["Why exactly did the steel fail?"] and pasted.NOTE in brief.provider_notes
    assert pasted.split("Title: x\n[0-3s]\nVoiceover: research shows it") == ("Title: x\n[0-3s]\nVoiceover: research shows it", "")
    assert pasted.parse("Summary: nothing else") is None


def test_a_pasted_script_starts_researched(client, monkeypatch):  # noqa: F811
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)  # the basic reader: the research must not become a scene
    r = client.post("/api/script-video", json={"text": SCRIPT, "format": "short", "channel_profile_id": "hidden_history_files"})
    assert r.status_code == 200, r.text
    draft_id = r.json()["id"]
    narration = " ".join(s.narration for s in drafts.load(draft_id).script.scenes)
    assert "Summary" not in narration and "masshist" not in narration and len(drafts.load(draft_id).script.scenes) == 2
    brief = research.load(drafts.DRAFTS_DIR / draft_id / "research.json")
    assert brief.project_ref == draft_id and brief.research_status == "needs_review" and len(brief.claims) == 3
