"""Application configuration, loaded from environment / .env.

Nothing about the AI provider is hardcoded: base URL, model and key all come
from the environment so the graders can point the app at their own model
server (Ollama, LM Studio, vLLM, OpenAI, ...).
"""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Auth
    secret_key: str = "dev-only-insecure-secret-change-me-in-production"
    access_token_expire_minutes: int = 480
    algorithm: str = "HS256"

    # Database
    database_url: str = "sqlite:///./erisa.db"

    # AI (OpenAI-compatible)
    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = "llama3.1"
    llm_api_key: str = "not-needed-for-local"
    llm_timeout_seconds: float = 30.0

    # Appeal deadline: an appeal must be filed within this many days of the
    # day the denial letter was received.
    appeal_window_days: int = 180


@lru_cache
def get_settings() -> Settings:
    return Settings()
