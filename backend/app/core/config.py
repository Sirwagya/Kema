from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ENV = Path(__file__).resolve().parents[2] / ".env"
_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_ENV), str(_BACKEND_ENV), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://kema:kema@localhost:5432/kema"
    allowed_origins: str = "http://localhost:5173"

    # Provider interface: 'gemini', 'openai', or 'local' (auto-selects gemini if GEMINI_API_KEY is set).
    llm_provider: str = ""
    embedding_provider: str = ""
    llm_api_key: str = ""
    gemini_api_key: str = ""
    google_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = ""
    embedding_model: str = ""
    embedding_dim: int = 1536

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def resolved_provider(self) -> str:
        if self.llm_provider:
            return self.llm_provider.strip().lower()
        if self.gemini_api_key or self.google_api_key:
            return "gemini"
        if self.llm_api_key or self.llm_base_url:
            return "openai"
        return "local"

    @property
    def resolved_embedding_provider(self) -> str:
        if self.embedding_provider:
            return self.embedding_provider.strip().lower()
        return self.resolved_provider

    @property
    def resolved_api_key(self) -> str:
        if self.resolved_provider == "gemini":
            return self.gemini_api_key or self.google_api_key or self.llm_api_key
        return self.llm_api_key

    @property
    def resolved_llm_model(self) -> str:
        if self.llm_model:
            return self.llm_model
        return "gemini-3.5-flash-lite" if self.resolved_provider == "gemini" else "gpt-4o-mini"

    @property
    def resolved_embedding_model(self) -> str:
        if self.embedding_model:
            return self.embedding_model
        return "gemini-embedding-001" if self.resolved_provider == "gemini" else "text-embedding-3-small"


@lru_cache
def get_settings() -> Settings:
    return Settings()
