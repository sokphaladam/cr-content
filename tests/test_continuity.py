"""Visual continuity: subjects from footage queries, and findings as Preview Inspector items (no model loaded)."""
from crcontent import continuity
from crcontent import quality_preview as qp


def test_subjects_from_queries():
    qs = ["clownfish swimming coral", "clownfish nestled sea anemone", "sea cucumber releasing",
          "sea cucumber giant resting ocean", "octopus camouflaged vibrant reef", "octopus hidden coral reef",
          "immortal jellyfish floating", "immortal jellyfish aquarium", "jellyfish pulsing through", "lone whale"]
    got = continuity.subjects(qs, [""] * 9 + ["humpback whale"])
    assert got == ["clownfish", "clownfish", "sea cucumber", "sea cucumber", "octopus", "octopus",
                   "immortal jellyfish", "immortal jellyfish", "jellyfish", "humpback whale"]
    # one animal under two names; two animals sharing a first word stay apart
    assert continuity.head("immortal jellyfish") == continuity.head("jellyfish")
    assert continuity.head("sea cucumber") != continuity.head("sea star")
    assert continuity.head("sea cucumbers") == continuity.head("sea cucumber") and continuity.head("octopus") == "octopus"


def test_subjects_from_long_visual_lines():
    lines = ["Pufferfish resting hidden in coral, then an octopus blending into its reef",
             "Two anemonefish among anemone tentacles, then a clownfish in pink anemones",
             "Close up of a clownfish in an anemone", "Spiky sea cucumber on the sea floor",
             "Giant sea cucumber resting", "Sea star starfish moving across sand", "Pufferfish inflating"]
    assert continuity.subjects(lines) == ["pufferfish", "anemonefish", "clownfish", "spiky sea cucumber",
                                          "giant sea cucumber", "sea star starfish", "pufferfish"]


def test_findings_become_scene_warnings(monkeypatch):
    monkeypatch.setattr(continuity, "find", lambda shots: [
        {"kind": "species", "scene": 1, "expected": "sea star", "seen": "sea cucumber", "sure": 0.86},
        {"kind": "setting", "scene": 2, "other": 1, "before": "a coral reef", "after": "an aquarium tank",
         "subject": "jellyfish"},
        {"kind": "look", "scene": 0, "subject": "octopus", "sim": 0.6}])
    checks = []
    qp.continuity_checks(checks, [{"scene": 0}], [0.0, 4.0, 9.0])
    checks = [c for c in checks if c["status"] == "warning"]
    assert len(checks) == 3
    assert checks[0]["scene"] == 1 and "sea cucumber" in checks[0]["title"]
    assert "aquarium" in checks[1]["title"] and checks[2]["scene"] == 0


def test_no_findings_pass_and_model_failure_not_checked(monkeypatch):
    monkeypatch.setattr(continuity, "find", lambda shots: [])
    checks = []
    qp.continuity_checks(checks, [{"scene": 0}], [0.0])
    assert checks[0]["status"] == "pass"

    def broken(shots):
        raise RuntimeError("CUDA out of memory")
    monkeypatch.setattr(continuity, "find", broken)
    checks = []
    qp.continuity_checks(checks, [{"scene": 0}], [0.0])
    assert checks[0]["status"] == "not_checked" and "memory" in checks[0]["description"]


def _fake_model(monkeypatch, pictures):
    """embed() returns pictures[k] for shot k; every text prompt lands on axis 0 except medium shot (axis 1)."""
    import torch
    monkeypatch.setattr(continuity, "embed", lambda f, start, length, still: pictures[int(f.name)])

    def texts(labels):
        out = torch.zeros(len(labels), 4)
        for k, t in enumerate(labels):
            out[k, 1 if "medium shot" in t else 2] = 1.0
        return out
    monkeypatch.setattr(continuity, "_texts", texts)


def test_near_identical_shots_and_one_size_run(monkeypatch):
    import torch
    unit = lambda *x: torch.nn.functional.normalize(torch.tensor(x, dtype=torch.float), dim=-1)  # noqa: E731
    pics = [unit(0, 1, 0.1, 0), unit(0, 1, 0, 0.6), unit(0, 1, 0.6, 0), unit(0, 1, 0, -0.6), unit(0, 1, 0.1, 0.01),
            unit(0, 0, 1, 0)]
    _fake_model(monkeypatch, pics)
    shots = [{"scene": k, "file": str(k), "start": 0, "length": 3, "still": False, "query": "pufferfish swimming"}
             for k in range(6)]
    found = continuity.find(shots)
    reps = [f for f in found if f["kind"] == "repeat"]
    assert [(f["scene"], f["other"]) for f in reps] == [(4, 0)]  # scene 5 is scene 1 again
    runs = [f for f in found if f["kind"] == "variety"]
    assert [(f["scene"], f["last"], f["size"]) for f in runs] == [(0, 4, "medium shot")]
    assert "close-up" in runs[0]["suggest"]

    shots[4]["file"] = "0"  # the same file twice is media.repeat's finding, not this one
    monkeypatch.setattr(continuity, "embed", lambda f, s, ln, st: pics[int(f.name)])
    assert not [f for f in continuity.find(shots) if f["kind"] == "repeat"]


def test_repeat_and_variety_messages(monkeypatch):
    monkeypatch.setattr(continuity, "find", lambda shots: [
        {"kind": "repeat", "scene": 3, "other": 1, "sim": 0.99, "subject": "pufferfish"},
        {"kind": "variety", "scene": 0, "last": 4, "size": "medium shot", "suggest": "close-up or wide shot",
         "subject": "pufferfish"}])
    checks = []
    qp.continuity_checks(checks, [{"scene": 0}], [0.0, 3.0, 6.0, 9.0, 12.0])
    titles = {c["detector"]: c["title"] for c in checks}
    assert titles["variety.repeat.3"] == "Scene 4 looks almost the same as scene 2"
    assert titles["variety.size.0"] == "Scenes 1–5: 5 medium shots in a row"
    assert titles["continuity"] == "Story stays visually consistent"  # no species/setting/look finding
    assert "variety" not in titles  # but the variety pass is withheld
