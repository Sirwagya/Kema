"""LLM + embedding provider interface.

Supports Gemini (GEMINI_API_KEY / GOOGLE_API_KEY / LLM_PROVIDER=gemini),
OpenAI-compatible providers (LLM_API_KEY / LLM_BASE_URL), and deterministic
offline mode (LocalHashEmbedder + extractive composition).
"""

import re
import time

import httpx

from app.core.config import get_settings


class LlmError(RuntimeError):
    pass


class LlmProvider:
    def embed(self, text: str) -> list[float]:
        raise NotImplementedError

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError

    def generate(self, system: str, user: str) -> str:
        raise NotImplementedError


class GeminiProvider(LlmProvider):
    """Google Gemini API provider over httpx (no extra SDK dependency)."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        s = get_settings()
        api_key = s.resolved_api_key
        if not api_key:
            raise LlmError("GEMINI_API_KEY not set; configure it or use local mode")
        self.api_key = api_key
        self.model = self._normalize_model(s.resolved_llm_model)
        self.embedding_model = self._normalize_model(s.resolved_embedding_model)
        self.embedding_dim = s.embedding_dim
        self.client = httpx.Client(timeout=25.0, transport=transport)

    @staticmethod
    def _normalize_model(name: str) -> str:
        cleaned = name.strip()
        return cleaned if cleaned.startswith("models/") else f"models/{cleaned}"

    def _post(self, path: str, payload: dict) -> dict:
        last_err: Exception | None = None
        for attempt in range(2):
            try:
                resp = self.client.post(
                    f"{self.BASE_URL}/{path}",
                    params={"key": self.api_key},
                    json=payload,
                )
            except httpx.HTTPError as exc:
                last_err = exc
                if attempt == 0:
                    time.sleep(0.3)
                    continue
                raise LlmError(f"Gemini transport error calling {path}: {exc}") from exc
            if resp.status_code in (429, 503) and attempt == 0:
                time.sleep(0.3)
                continue
            if resp.status_code >= 400:
                raise LlmError(f"Gemini API error {resp.status_code}: {resp.text[:300]}")
            try:
                return resp.json()
            except ValueError as exc:
                raise LlmError("Gemini returned invalid JSON") from exc
        raise LlmError(f"Gemini API failed: {last_err}")

    def embed(self, text: str) -> list[float]:
        data = self._post(
            f"{self.embedding_model}:embedContent",
            {
                "model": self.embedding_model,
                "content": {"parts": [{"text": text}]},
                "outputDimensionality": self.embedding_dim,
            },
        )
        values = data.get("embedding", {}).get("values")
        if not values:
            raise LlmError("Gemini embedContent returned no embedding values")
        return values

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        batch_size = 100  # Gemini batchEmbedContents limit is 100 requests per call
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            data = self._post(
                f"{self.embedding_model}:batchEmbedContents",
                {
                    "requests": [
                        {
                            "model": self.embedding_model,
                            "content": {"parts": [{"text": t}]},
                            "outputDimensionality": self.embedding_dim,
                        }
                        for t in batch
                    ]
                },
            )
            embeddings = data.get("embeddings", [])
            if len(embeddings) != len(batch):
                raise LlmError("Gemini batchEmbedContents count mismatch")
            vectors.extend(item["values"] for item in embeddings)
        return vectors

    def generate(self, system: str, user: str) -> str:
        data = self._post(
            f"{self.model}:generateContent",
            {
                "system_instruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"temperature": 0.0},
            },
        )
        candidates = data.get("candidates") or []
        if not candidates:
            raise LlmError(f"Gemini generateContent returned no candidates: {data}")
        parts = candidates[0].get("content", {}).get("parts", [])
        text_out = "".join(p.get("text", "") for p in parts).strip()
        if not text_out:
            raise LlmError("Gemini generateContent returned empty text")
        return text_out


class OpenAiProvider(LlmProvider):
    """OpenAI / OpenAI-compatible provider (Groq, OpenAI, vLLM, etc.) over httpx."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        s = get_settings()
        api_key = s.resolved_api_key
        if not api_key and not s.llm_base_url:
            raise LlmError("LLM_API_KEY not set; configure a provider or use local mode")
        self.api_key = api_key
        self.base_url = s.resolved_base_url
        self.model = s.resolved_llm_model
        self.embedding_model = s.resolved_embedding_model
        self.client = httpx.Client(timeout=25.0, transport=transport)

    def _post(self, path: str, payload: dict) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        url = f"{self.base_url}/{path.lstrip('/')}"
        last_err: Exception | None = None
        for attempt in range(2):
            try:
                resp = self.client.post(url, headers=headers, json=payload)
            except httpx.HTTPError as exc:
                last_err = exc
                if attempt == 0:
                    time.sleep(0.3)
                    continue
                raise LlmError(f"OpenAI-compatible transport error calling {path}: {exc}") from exc
            if resp.status_code in (429, 503) and attempt == 0:
                time.sleep(0.3)
                continue
            if resp.status_code >= 400:
                raise LlmError(f"OpenAI-compatible API error {resp.status_code}: {resp.text[:300]}")
            try:
                return resp.json()
            except ValueError as exc:
                raise LlmError("OpenAI-compatible API returned invalid JSON") from exc
        raise LlmError(f"OpenAI-compatible API failed: {last_err}")

    def embed(self, text: str) -> list[float]:
        data = self._post("embeddings", {"input": [text], "model": self.embedding_model})
        items = data.get("data") or []
        if not items or not items[0].get("embedding"):
            raise LlmError("OpenAI-compatible embeddings returned no values")
        return items[0]["embedding"]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        batch_size = 128
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            data = self._post("embeddings", {"input": batch, "model": self.embedding_model})
            items = data.get("data") or []
            if len(items) != len(batch):
                raise LlmError("OpenAI-compatible embed_batch count mismatch")
            vectors.extend(d["embedding"] for d in items)
        return vectors

    def generate(self, system: str, user: str) -> str:
        data = self._post(
            "chat/completions",
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0.0,
            },
        )
        choices = data.get("choices") or []
        if not choices:
            raise LlmError(f"OpenAI-compatible chat/completions returned no choices: {data}")
        text_out = (choices[0].get("message", {}).get("content") or "").strip()
        if not text_out:
            raise LlmError("OpenAI-compatible chat/completions returned empty content")
        return text_out


def get_llm() -> LlmProvider:
    s = get_settings()
    provider = s.resolved_provider
    if provider == "gemini":
        return GeminiProvider()
    if provider in ("openai", "groq"):
        return OpenAiProvider()
    if provider == "local":
        raise LlmError("local provider uses extractive composition")
    raise LlmError(f"unknown LLM_PROVIDER: {provider}")


class LocalHashEmbedder(LlmProvider):
    """Deterministic offline embedder: hashing bag-of-words, L2-normalized.

    Not semantic, but stable and dependency-free - enough for hybrid retrieval
    ranking and reproducible evals when no API key is configured.
    """

    def __init__(self, dim: int = 1536) -> None:
        self.dim = dim

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [self._hash_vec(t) for t in texts]

    def embed(self, text: str) -> list[float]:
        return self._hash_vec(text)

    def _hash_vec(self, text: str) -> list[float]:
        import hashlib
        import math

        vec = [0.0] * self.dim
        for token in re.findall(r"[a-z0-9]+", text.lower()):
            h = int.from_bytes(hashlib.sha256(token.encode()).digest()[:8], "big")
            idx = h % self.dim
            sign = 1.0 if (h >> 63) & 1 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm for x in vec]

    def generate(self, system: str, user: str) -> str:
        raise LlmError("local embedder cannot generate; pipeline composes extractively")


def get_embedder() -> LlmProvider:
    """Use configured embedding provider (Gemini / OpenAI) when set, else LocalHashEmbedder."""
    s = get_settings()
    provider = s.resolved_embedding_provider
    if provider == "gemini" and s.resolved_api_key:
        return GeminiProvider()
    if provider in ("openai", "groq") and (s.resolved_api_key or s.llm_base_url):
        return OpenAiProvider()
    return LocalHashEmbedder(dim=s.embedding_dim)
