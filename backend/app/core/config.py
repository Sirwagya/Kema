from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ENV = Path(__file__).resolve().parents[2] / ".env"
_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_ENV), str(_BACKEND_ENV), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://kema@localhost:5432/kema"
    allowed_origins: str = "http://localhost:5173"

    # Provider interface: 'groq', 'gemini', 'openai', or 'local'.
    llm_provider: str = ""
    embedding_provider: str = ""
    llm_api_key: str = ""
    groq_api_key: str = ""
    gemini_api_key: str = ""
    google_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = ""
    embedding_model: str = ""
    embedding_dim: int = 1536
    # Seeded demo accounts (manager/staff/external) + header/query role fallback
    # in dev/test mode. Defaults to False (fail-closed); set KEMA_DEMO_AUTH=1
    # explicitly for local demo/dev runs.
    demo_auth: bool = Field(default=False, alias="KEMA_DEMO_AUTH")

    @field_validator("demo_auth", mode="before")
    @classmethod
    def _empty_bool_false(cls, v: object) -> object:
        if v is None or (isinstance(v, str) and not v.strip()):
            return False
        return v

    # Optional first-boot Manager account (the only way to sign in once the
    # seeded demo accounts are disabled). Created if missing; never overwritten.
    admin_username: str = Field(default="", alias="KEMA_ADMIN_USERNAME")
    admin_password: str = Field(default="", alias="KEMA_ADMIN_PASSWORD")
    admin_display_name: str = Field(default="Administrator", alias="KEMA_ADMIN_DISPLAY_NAME")

    @field_validator("database_url")
    @classmethod
    def _driver_url(cls, v: str) -> str:
        """Neon, Railway and Heroku hand out postgres:// or postgresql:// URLs;
        SQLAlchemy needs the psycopg 3 driver spelled out."""
        v = v.strip()
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def resolved_provider(self) -> str:
        if self.llm_provider:
            return self.llm_provider.strip().lower()
        if self.groq_api_key:
            return "groq"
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
        if self.resolved_provider == "groq":
            return self.groq_api_key or self.llm_api_key
        return self.llm_api_key or self.groq_api_key

    @property
    def resolved_base_url(self) -> str:
        if self.llm_base_url:
            return self.llm_base_url.strip().rstrip("/")
        if self.resolved_provider == "groq":
            return "https://api.groq.com/openai/v1"
        return "https://api.openai.com/v1"

    @property
    def resolved_llm_model(self) -> str:
        if self.llm_model:
            return self.llm_model
        if self.resolved_provider == "gemini":
            return "gemini-3.5-flash-lite"
        if self.resolved_provider == "groq":
            return "openai/gpt-oss-120b"
        return "gpt-4o-mini"

    @property
    def resolved_embedding_model(self) -> str:
        if self.embedding_model:
            return self.embedding_model
        return "gemini-embedding-001" if self.resolved_provider == "gemini" else "text-embedding-3-small"


@lru_cache
def get_settings() -> Settings:
    return Settings()
