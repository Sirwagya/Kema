"""LLM + embedding provider interface.

One provider behind an interface (TRD section 2); implement LocalProvider for
the offline demo laptop. Records enter prompts as tagged data, never instructions.
"""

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
