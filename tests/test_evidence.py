"""Evidence-aware storytelling: claims, fact-note coverage, line vs footage subject, unlabelled illustrations."""
from crcontent import evidence
from crcontent import quality_preview as qp
from crcontent.script import Clip, Scene, TextOverlay, VideoScript


def test_claims_are_findings_and_quantities_not_questions():
    text = ("Our third survivor is slow. A study published in 2025 suggests an answer. Octopuses have three hearts. "
            "And one creature may cheat death. How many hearts does it have? Subscribe for more.")
    assert evidence.claims(text) == ["A study published in 2025 suggests an answer.", "Octopuses have three hearts."]


def test_a_note_covers_a_claim_by_its_numbers_and_words():
    notes = ["Octopus: three hearts, two branchial and one systemic (Smithsonian).",
             "Turritopsis reversal reported by Bavestrello et al. 1992."]
    assert evidence.covered("Octopuses have three hearts.", notes)
    assert not evidence.covered("In 2015 researchers saw moon jellyfish do it.", notes)  # 2015 is in no note
    # a shared number word alone isn't backing: "two-thirds of neurons" has nothing to do with the hearts note
    assert not evidence.covered("And two-thirds of an octopus's neurons sit in its arms.", notes)
    assert evidence.covered("In 2015, Chinese researchers saw moon jellyfish do it in the lab.",
                            ["Moon jellyfish reversal: 2015 lab study, Chinese researchers."])
    # a short claim with one content word is backed by a note that has it and its number
    assert evidence.covered("Denmark, 1950.", ["Denmark, 1950.", "Then carbon dating showed..."])
    assert not evidence.covered("Denmark, 1950.", ["Sweden, 1950."])
    assert evidence.named("Two octopuses and a jellyfish.", {"octopus", "jellyfish", "pufferfish"}) == {"octopus", "jellyfish"}


def script(*scenes, **kw):
    return VideoScript(title="T", caption="c", hashtags=["#a"], scenes=list(scenes), **kw)


def by(checks, prefix):
    return [c for c in checks if c["detector"].startswith(prefix)]


def test_claims_without_notes_are_one_list_and_with_notes_each_uncovered_one():
    s = script(Scene(narration="Octopuses have three hearts.", visual_query="octopus swimming"),
               Scene(narration="In 2015, researchers saw it in the lab.", visual_query="octopus resting"))
    checks = []
    qp.evidence_checks(checks, s, None, [0, 4], [4, 4])
    [item] = by(checks, "evidence.claim")
    assert item["title"] == "2 factual claims with no fact-check notes" and item["scene"] == 0

    s.facts = ["Octopus: three hearts (Smithsonian)."]
    checks = []
    qp.evidence_checks(checks, s, None, [0, 4], [4, 4])
    [item] = by(checks, "evidence.claim")
    assert item["scene"] == 1 and "2015" in item["description"]


def test_line_about_another_animal():
    s = script(Scene(narration="The pufferfish inflates.", visual_query="octopus walking rocks"),
               Scene(narration="Octopuses walk on rocks.", visual_query="octopus hiding reef"),
               Scene(narration="Pufferfish puff up.", visual_query="pufferfish swimming reef"))
    checks = []
    qp.evidence_checks(checks, s, None, [0, 4, 8], [4, 4, 4])
    [item] = by(checks, "evidence.subject")
    assert item["scene"] == 0 and "pufferfish" in item["title"] and "octopus" in item["title"]


def test_ai_picture_under_a_claim_needs_a_label():
    s = script(Scene(narration="It has three hearts.", visual_query="octopus"),
               Scene(narration="It swims away.", visual_query="octopus"), art_style="cinematic")
    checks = []
    qp.evidence_checks(checks, s, None, [0, 4], [4, 4])
    [item] = by(checks, "evidence.label")
    assert item["scene"] == 0  # scene 2 states no fact: an illustration is fine there

    s.scenes[0].texts = [TextOverlay(text="Illustration")]
    checks = []
    qp.evidence_checks(checks, s, None, [0, 4], [4, 4])
    assert not by(checks, "evidence.label.") and by(checks, "evidence.labels")[0]["status"] == "pass"

    s.scenes[0].texts = []
    s.clips = [Clip(id="g", track="graphics", start=0.5, template="SourceLabel", props={"kind": "ILLUSTRATIVE"})]
    checks = []
    qp.evidence_checks(checks, s, None, [0, 4], [4, 4])
    assert not by(checks, "evidence.label.")


def test_auto_check_notes_back_confirmed_claims_and_leaves_the_rest_flagged():
    from crcontent import evidence, facts

    class Fake:
        def post(self, model, body):
            text = ("1 | true | WHO's 2024 report puts malaria deaths near 610,000. | WHO\n"
                    "2 | **false** | Lionfish have 18 spines but only 13 are venomous dorsal ones. | NOAA\n")
            return {"candidates": [{"content": {"parts": [{"text": text}]}}]}

    claims = ["In 2024, malaria killed about 610,000 people.", "It carries 18 venomous spines.", "Twelve species in 13 countries."]
    out = facts.auto_check(claims, client=Fake())
    assert len(out["notes"]) == 1 and evidence.covered(claims[0], out["notes"])
    assert [p["verdict"] for p in out["problems"]] == ["false", "unclear"]
