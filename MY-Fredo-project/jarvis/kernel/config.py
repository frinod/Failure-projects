from __future__ import annotations

from functools import lru_cache
from typing import Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="JARVIS_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Server
    host: str = "127.0.0.1"
    port: int = 8787
    log_level: str = "info"

    # CORS / WebSocket origins
    allowed_origins: str = "http://localhost:5173,http://localhost:4173"

    # AI providers (all optional)
    nvidia_api_key: Optional[str] = None
    groq_api_key: Optional[str] = None
    google_api_key: Optional[str] = None
    openrouter_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"

    # Security
    allow_writes: bool = False
    allow_critical: bool = False
    confirmation_timeout: int = 30

    # Persona
    persona_name: str = "JARVIS"

    # Memory
    db_path: str = "./data/jarvis.db"

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, v: str) -> str:
        valid = {"debug", "info", "warning", "error", "critical"}
        if v.lower() not in valid:
            raise ValueError(f"log_level must be one of {valid}")
        return v.lower()

    def allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    def has_any_provider(self) -> bool:
        return any([
            self.nvidia_api_key,
            self.groq_api_key,
            self.google_api_key,
            self.openrouter_api_key,
            self.anthropic_api_key,
            self.openai_api_key,
        ])


@lru_cache(maxsize=1)
def get_config() -> Config:
    return Config()
