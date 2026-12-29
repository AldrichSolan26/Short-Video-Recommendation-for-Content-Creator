"""Application settings, read from environment variables or backend/.env.

backend/.env.example lists and explains every variable. Infrastructure addresses and secrets
have no default, so a missing one stops the program at start-up with a clear error.
"""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]

Weight = Annotated[float, Field(ge=0, allow_inf_nan=False)]
# Written as "a,b" in the environment; NoDecode stops pydantic-settings expecting JSON.
CommaSeparated = Annotated[list[str], NoDecode, Field(min_length=1)]


class RankingWeights(BaseModel):
    """Weights of the four parts of the feed ranking formula (research R-08)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    trend: Weight
    affinity: Weight
    niche: Weight
    recency: Weight


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        # "NAME=" means "not set", so optional values stay None and required ones are reported.
        env_ignore_empty=True,
        extra="ignore",
        frozen=True,
        # Error messages end up in logs; never include the rejected value (it may be a secret).
        hide_input_in_errors=True,
    )

    # Storage. The addresses can contain passwords, so they are left out of repr().
    database_url: str = Field(pattern=r"^postgresql\+asyncpg://", repr=False)
    redis_url: str = Field(pattern=r"^rediss?://", repr=False)
    celery_broker_url: str = Field(pattern=r"^rediss?://", repr=False)

    # Security
    backend_jwt_secret: SecretStr = Field(min_length=32)
    cors_origins: CommaSeparated
    google_client_id: str | None = None

    # E-mail
    smtp_url: str = Field(pattern=r"^smtps?://", repr=False)

    # Video collection (research R-02, R-04)
    collector_adapters: CommaSeparated = ["youtube_shorts"]
    youtube_api_key: SecretStr | None = None
    region_code: str = Field(default="US", pattern=r"^[A-Z]{2}$")
    relevance_language: str = Field(default="en", min_length=2)
    quota_soft_limit: int = Field(default=8000, ge=1, le=10_000)

    # Daily update tuning (research R-05, R-07, R-13)
    half_life_days: float = Field(default=2, gt=0, allow_inf_nan=False)
    catalog_max: int = Field(default=1500, ge=1)
    niche_floor: int = Field(default=40, ge=0)
    min_first_batch: int = Field(default=250, ge=1)
    trend_min_videos: int = Field(default=3, ge=1)

    # Feed ranking (research R-08)
    ranking_weights: RankingWeights = RankingWeights(
        trend=0.45, affinity=0.30, niche=0.20, recency=0.05
    )

    @field_validator("cors_origins", "collector_adapters", mode="before")
    @classmethod
    def _split_commas(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    """Return the settings, reading the environment only on the first call."""
    return Settings()
