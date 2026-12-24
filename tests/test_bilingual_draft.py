"""One draft in two languages: the other language's words are saved beside the script, and translate fills them."""
import json
from types import SimpleNamespace as NS

from crcontent import drafts
from crcontent.script import Clip, Scene, TextOverlay, VideoScript, translate_script


def script():
    return VideoScript(
        title="Sharks", caption="c", hashtags=["shark"], pinned_comment="Would you dive?",
        scenes=[Scene(narration="One.", visual_query="shark", on_screen_text="ONE", keywords=["one"], cuts=[(0, 1)], cuts_key="k",
                      texts=[TextOverlay(text="deep")], alt={"narration": "មួយ"})],
        clips=[Clip(id="a", track="graphics", template="Fact", props={"shown": "35", "unit": "sharks", "accent": "#FACC15"},
                    alt={"at": [1, 2], "props": {"unit": "ក្បាល"}})])


def client(lines):
    asked = []

    def create(**kw):
        asked.append(kw["messages"][0]["content"])
        out = {"title": "ត្រី", "scenes": [{"narration": "មួយ", "on_screen_text": "១"}], "caption": "c", "hashtags": [], "lines": lines}
        return NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(out))])
    return NS(beta=NS(messages=NS(create=create))), asked


def test_a_draft_keeps_both_languages(tmp_path, monkeypatch):
    monkeypatch.setattr(drafts, "DRAFTS_DIR", tmp_path)
    draft_id, _ = drafts.create(drafts.Draft(script=script(), alt={"lang": "km", "title": "ត្រី"}))
    d = drafts.load(draft_id)
    assert d.alt["title"] == "ត្រី"
    assert d.script.scenes[0].alt == {"narration": "មួយ"}
    assert d.script.clips[0].alt["props"] == {"unit": "ក្បាល"}
    assert drafts.list_drafts()[0]["alt_lang"] == "km"


def test_translate_covers_the_graphics_words_and_drops_the_old_voice_edits():
    src = script()
    c, asked = client(["ជ្រៅ", "35", "ក្បាល", "ហ៊ានទេ?"])
    out = translate_script(src, "km", c)
    assert '"deep"' in asked[0] and '"sharks"' in asked[0] and "#FACC15" not in asked[0]
    assert out.scenes[0].texts[0].text == "ជ្រៅ"
    assert out.clips[0].props == {"shown": "35", "unit": "ក្បាល", "accent": "#FACC15"}
    assert out.pinned_comment == "ហ៊ានទេ?"
    assert not out.scenes[0].keywords and not out.scenes[0].cuts
    assert src.clips[0].props["unit"] == "sharks"  # the original is untouched


def test_a_short_answer_keeps_the_graphics_words():
    out = translate_script(script(), "km", client(["ជ្រៅ"])[0])
    assert out.clips[0].props["unit"] == "sharks" and out.scenes[0].narration == "មួយ"
