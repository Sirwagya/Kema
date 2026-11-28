"""Unit tests for GeminiProvider and provider resolution without external network calls."""

import json

import httpx

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import app
from app.services.llm import GeminiProvider, LlmError, LocalHashEmbedder, OpenAiProvider, get_embedder, get_llm


def test_settings_auto_selects_gemini_from_api_key():
    s = Settings(_env_file=None, gemini_api_key="test-gemini-key")
    assert s.resolved_provider == "gemini"
    assert s.resolved_api_key == "test-gemini-key"
    assert s.resolved_llm_model == "gemini-3.5-flash-lite"
    assert s.resolved_embedding_model == "gemini-embedding-001"


def test_settings_auto_selects_groq_from_api_key():
    s = Settings(_env_file=None, groq_api_key="gsk-test-key")
    assert s.resolved_provider == "groq"
    assert s.resolved_api_key == "gsk-test-key"
    assert s.resolved_base_url == "https://api.groq.com/openai/v1"
    assert s.resolved_llm_model == "openai/gpt-oss-120b"


def test_settings_falls_back_to_local_when_no_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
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
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "local")
    get_settings.cache_clear()
    try:
        assert isinstance(get_embedder(), LocalHashEmbedder)
    finally:
        get_settings.cache_clear()


def test_openai_compatible_groq_provider_generate_mocked(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "gsk-fake-key")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "local")
    get_settings.cache_clear()

    seen_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        body = json.loads(request.content.decode())
        assert body["model"] == "openai/gpt-oss-120b"
        assert request.headers.get("Authorization") == "Bearer gsk-fake-key"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"role": "assistant", "content": "Hello from Groq!"}}]},
        )

    try:
        provider = OpenAiProvider(transport=httpx.MockTransport(handler))
        out = provider.generate("system rules", "hello")
        assert out == "Hello from Groq!"
        assert seen_urls == ["https://api.groq.com/openai/v1/chat/completions"]
        assert isinstance(get_llm(), OpenAiProvider)
    finally:
        get_settings.cache_clear()


def test_gemini_provider_wraps_remote_protocol_error_in_llm_error(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "local")
    get_settings.cache_clear()

    def failing_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.RemoteProtocolError("Server disconnected without sending a response.")

    try:
        provider = GeminiProvider(transport=httpx.MockTransport(failing_handler))
        try:
            provider.generate("sys", "user")
            raise AssertionError("expected LlmError")
        except LlmError as exc:
            assert "transport error" in str(exc).lower()

        monkeypatch.setattr("app.routers.query.get_llm", lambda: provider)
        client = TestClient(app)
        resp = client.post(
            "/api/query",
            json={
                "question": "What is the current approved release window for Atlas checkout?",
                "viewer_role": "Staff",
                "as_of": "2026-08-12T09:00:00+05:30",
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["refused"] is False
        assert "/documents/D003" in body["answer"]
        d003 = next(c for c in body["citations"] if c["id"] == "D003")
        assert d003["url"] == "/documents/D003"
    finally:
        get_settings.cache_clear()
