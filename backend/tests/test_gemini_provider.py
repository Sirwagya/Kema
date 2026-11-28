"""Unit tests for GeminiProvider and provider resolution without external network calls."""

import json

import httpx

from app.core.config import Settings, get_settings
from app.services.llm import GeminiProvider, LocalHashEmbedder, get_embedder, get_llm


def test_settings_auto_selects_gemini_from_api_key():
    s = Settings(_env_file=None, gemini_api_key="test-gemini-key")
    assert s.resolved_provider == "gemini"
    assert s.resolved_api_key == "test-gemini-key"
    assert s.resolved_llm_model == "gemini-3.5-flash-lite"
    assert s.resolved_embedding_model == "gemini-embedding-001"


def test_settings_falls_back_to_local_when_no_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    s = Settings(_env_file=None)
    assert s.resolved_provider == "local"
    assert s.resolved_api_key == ""


def test_gemini_provider_generate_and_embed_mocked(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "gemini")
    get_settings.cache_clear()

    seen_requests: list[tuple[str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        seen_requests.append((request.url.path, body))
        if request.url.path.endswith(":generateContent"):
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": "Tuesday 10:00 (D003, N001)."}]}}]},
            )
        if request.url.path.endswith(":embedContent"):
            return httpx.Response(200, json={"embedding": {"values": [0.1] * 1536}})
        if request.url.path.endswith(":batchEmbedContents"):
            n = len(body["requests"])
            return httpx.Response(200, json={"embeddings": [{"values": [0.2] * 1536} for _ in range(n)]})
        return httpx.Response(404)

    try:
        provider = GeminiProvider(transport=httpx.MockTransport(handler))
        out = provider.generate("system rules", "user question")
        assert out == "Tuesday 10:00 (D003, N001)."

        vec = provider.embed("release window")
        assert len(vec) == 1536

        vecs = provider.embed_batch(["one", "two"])
        assert len(vecs) == 2
        assert all(len(v) == 1536 for v in vecs)

        assert isinstance(get_llm(), GeminiProvider)
        assert isinstance(get_embedder(), GeminiProvider)
    finally:
        get_settings.cache_clear()


def test_local_embedder_when_no_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "local")
    get_settings.cache_clear()
    try:
        assert isinstance(get_embedder(), LocalHashEmbedder)
    finally:
        get_settings.cache_clear()
