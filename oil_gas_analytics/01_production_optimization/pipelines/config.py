"""Centralised configuration loaded from environment / .env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All runtime configuration. Loaded from .env at the repo root."""

    # Postgres
    database_url: str = Field(
        default="postgresql+psycopg2://ogx:ogx_pw@localhost:5544/ogx",
        alias="DATABASE_URL",
    )

    # Synthetic generator
    n_wells: int = Field(default=250, alias="N_WELLS")
    history_days: int = Field(default=1825, alias="HISTORY_DAYS")
    random_seed: int = Field(default=42, alias="RANDOM_SEED")

    # Misc
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    dashboard_port: int = Field(default=8501, alias="DASHBOARD_PORT")

    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[2] / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
