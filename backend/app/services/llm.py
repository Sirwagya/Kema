"""LLM + embedding provider interface.

One provider behind an interface (TRD section 2); implement LocalProvider for
the offline demo laptop. Records enter prompts as tagged data, never instructions.
"""

import re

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


class OpenAiProvider(LlmProvider):
    """Default provider. Requires llm_api_key in settings."""

    def __init__(self) -> None:
        s = get_settings()
        if not s.llm_api_key:
            raise LlmError("LLM_API_KEY not set; configure a provider or use the local stub")
        from openai import OpenAI  # imported lazily; openai is an optional dependency

        self.client = OpenAI(api_key=s.llm_api_key)
        self.model = s.llm_model
        self.embedding_model = s.embedding_model

    def embed(self, text: str) -> list[float]:
        return self.client.embeddings.create(input=[text], model=self.embedding_model).data[0].embedding

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        resp = self.client.embeddings.create(input=texts, model=self.embedding_model)
        return [d.embedding for d in resp.data]

    def generate(self, system: str, user: str) -> str:
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        )
        return resp.choices[0].message.content or ""


def get_llm() -> LlmProvider:
    s = get_settings()
    if s.llm_provider == "openai":
        return OpenAiProvider()
    raise LlmError(f"unknown LLM_PROVIDER: {s.llm_provider}")


class LocalHashEmbedder(LlmProvider):
    """Deterministic offline embedder: hashing bag-of-words, L2-normalized.

    Not semantic, but stable and dependency-free - enough for hybrid retrieval
    ranking and reproducible evals when no API key is configured. Swap by
    setting LLM_API_KEY.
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
    """OpenAI embeddings when a key is set, else the local hash embedder."""
    s = get_settings()
    if s.llm_provider == "openai" and s.llm_api_key:
        return OpenAiProvider()
    return LocalHashEmbedder(dim=s.embedding_dim)
