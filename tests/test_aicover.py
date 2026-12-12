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
