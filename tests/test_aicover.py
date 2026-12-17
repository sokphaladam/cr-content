"""Nano Banana cover picture (aicover.py), with the HTTP call faked."""
import base64

import pytest

from crcontent import aicover, llm


class _R:
    def __init__(self, status, body):
        self.status_code, self._body, self.text = status, body, str(body)

    def json(self):
        return self._body


def test_paint_returns_the_image_and_sends_the_reference(monkeypatch):
    sent = {}

    def post(url, json, timeout, headers):
        sent.update(url=url, body=json)
        return _R(200, {"candidates": [{"content": {"parts": [{"text": "ok"},
                   {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(b"PNG").decode()}}]}}]})

    monkeypatch.setattr(aicover.requests, "post", post)
    assert aicover.paint("a crow", b"jpg", "16:9", api_key="k") == b"PNG"
    assert "gemini-nano-banana-3" in sent["url"]
    assert sent["body"]["generationConfig"]["imageConfig"]["aspectRatio"] == "16:9"
    assert len(sent["body"]["contents"][0]["parts"]) == 2


def test_paint_errors_become_api_errors(monkeypatch):
    monkeypatch.setattr(aicover.requests, "post", lambda *a, **k: _R(200, {"candidates": []}))
    with pytest.raises(llm.APIError):
        aicover.paint("x", None, "9:16", api_key="k")
    monkeypatch.setattr(aicover.requests, "post", lambda *a, **k: _R(429, {}))
    with pytest.raises(llm.RateLimitError):
        aicover.paint("x", None, "9:16", api_key="k")


def test_prompt_asks_for_the_subject_and_no_text():
    p = aicover.prompt({"title": "Sea Cucumbers Throw Up Their Guts"}, "dark studio light", "show the guts")
    assert "Sea Cucumbers" in p and "no text" in p and "show the guts" in p and "dark studio light" in p


def test_prompt_names_the_shape():
    assert "vertical 9:16" in aicover.prompt({"title": "X"}, "x", aspect="9:16")
    assert "16:9 landscape" in aicover.prompt({"title": "X"}, "x")


def test_watch_sends_the_video_and_clamps_the_moment(tmp_path, monkeypatch):
    import json
    import subprocess
    from types import SimpleNamespace as NS

    video = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:d=3", "-f", "lavfi",
                    "-i", "sine=d=3", "-shortest", str(video)], check=True)
    seen = {}

    def create(**kw):
        seen.update(kw)
        plan = {"text": "IT EJECTS ITS GUTS", "emphasis": "GUTS", "style": "bold", "moment": 99, "picture": "x"}
        return NS(stop_reason="end_turn", content=[NS(type="text", text=json.dumps(plan))])

    client = NS(beta=NS(messages=NS(create=create)))
    plan = aicover.watch(tmp_path, video, {"title": "Sea Cucumbers"}, "en", client=client)
    assert plan["moment"] < 3 and plan["text"] == "IT EJECTS ITS GUTS"
    block = seen["messages"][0]["content"][0]
    assert block["type"] == "video" and block["source"]["media_type"] == "video/mp4"
    assert llm._parts([block])[0]["inlineData"]["mimeType"] == "video/mp4"


def test_history_videos_get_the_history_look(tmp_path):
    assert aicover.look(tmp_path) == "cinematic_wildlife"  # no meta.json
    (tmp_path / "meta.json").write_text('{"channel_profile_id": "hidden_history_files"}', encoding="utf-8")
    assert aicover.look(tmp_path) == "cinematic_history"
    t = {"headline": "NOT A RECENT MURDER", "emphasis": "MURDER", "tag": "", "badge": ""}
    hist = aicover.prompt({"title": "Tollund Man"}, "bog body", typeset=t, style="cinematic_history")
    wild = aicover.prompt({"title": "Ravens"}, "ravens", typeset=t)
    assert "history documentary" in hist and "serif" in hist and "anachronisms" in hist
    assert "wildlife" in wild and "species" in wild and "wildlife" not in hist


def test_upload_title_prefers_the_post_editor(tmp_path):
    assert aicover.upload_title(tmp_path, {"title": "Script title"}) == "Script title"
    (tmp_path / "post.txt").write_text("Edited Title\n\nDescription", encoding="utf-8")
    assert aicover.upload_title(tmp_path, {"title": "Script title"}) == "Edited Title"


def test_prompt_typesets_the_words_unless_khmer_overlay():
    t = {"headline": "THE BIRDS THAT ROB WOLVES", "emphasis": "ROB WOLVES", "tag": "THIEVES AT EVERY KILL",
         "badge": "STOLE 37% OF THE KILL!"}
    p = aicover.prompt({"title": "Ravens"}, "ravens on a carcass", typeset=t)
    assert all(v in p for v in t.values()) and "no text" not in p.lower().replace("no other text", "")
    plain = aicover.prompt({"title": "Ravens"}, "ravens on a carcass", headline="X")
    assert "no text" in plain and "ribbon" not in plain
