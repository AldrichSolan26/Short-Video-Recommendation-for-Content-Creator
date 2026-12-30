"""Settings are read from the environment and rejected early when they are wrong."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import RankingWeights, Settings, get_settings

ENV_EXAMPLE = Path(__file__).resolve().parents[2] / ".env.example"

REQUIRED = {
    "DATABASE_URL": "postgresql+asyncpg://user:db-password@localhost:5432/shorts",
    "REDIS_URL": "redis://localhost:6379/0",
    "CELERY_BROKER_URL": "redis://localhost:6379/1",
    "BACKEND_JWT_SECRET": "a-test-secret-that-is-long-enough-1234",
    "CORS_ORIGINS": "http://localhost:3000",
    "SMTP_URL": "smtp://localhost:1025",
}


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start every test with only the required variables, whatever this computer has set."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    for name, value in REQUIRED.items():
        monkeypatch.setenv(name, value)


def load() -> Settings:
    """Read the environment only, never the developer's own .env file."""
    return Settings(_env_file=None)


def test_defaults_match_research() -> None:
    settings = load()

    assert settings.ranking_weights == RankingWeights(
        trend=0.45, affinity=0.30, niche=0.20, recency=0.05
    )
    assert settings.half_life_days == 2
    assert settings.catalog_max == 1500
    assert settings.niche_floor == 40
    assert settings.min_first_batch == 250
    assert settings.trend_min_videos == 3
    assert settings.quota_soft_limit == 8000
    assert settings.collector_adapters == ["youtube_shorts"]


def test_env_example_loads_and_lists_every_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in REQUIRED:
        monkeypatch.delenv(name)

    settings = Settings(_env_file=ENV_EXAMPLE)

    assert settings.collector_adapters == ["fixture"]
    assert settings.youtube_api_key is None
    assert settings.google_client_id is None

    lines = ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()
    names = {line.split("=", 1)[0] for line in lines if "=" in line and not line.startswith("#")}
    assert names == {name.upper() for name in Settings.model_fields}


def test_ranking_weights_are_parsed_from_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "RANKING_WEIGHTS", '{"trend": 0.4, "affinity": 0.4, "niche": 0.1, "recency": 0.1}'
    )

    assert load().ranking_weights == RankingWeights(trend=0.4, affinity=0.4, niche=0.1, recency=0.1)


def test_lists_are_comma_separated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000, https://app.example.com")
    monkeypatch.setenv("COLLECTOR_ADAPTERS", "youtube_shorts,fixture")

    settings = load()

    assert settings.cors_origins == ["http://localhost:3000", "https://app.example.com"]
    assert settings.collector_adapters == ["youtube_shorts", "fixture"]


@pytest.mark.parametrize("name", sorted(REQUIRED))
@pytest.mark.parametrize("value", [None, ""])
def test_required_settings_must_be_set(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str | None
) -> None:
    if value is None:
        monkeypatch.delenv(name)
    else:
        monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError, match=name.lower()):
        load()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DATABASE_URL", "postgresql://user:pw@localhost/shorts"),  # not the async driver
        ("REDIS_URL", "http://localhost:6379"),
        ("SMTP_URL", "localhost:1025"),
        ("BACKEND_JWT_SECRET", "too-short"),
        ("CORS_ORIGINS", " , "),
        ("COLLECTOR_ADAPTERS", ","),
        ("RANKING_WEIGHTS", '{"trend": 1.0}'),  # three weights missing
        ("RANKING_WEIGHTS", '{"trend": -1, "affinity": 0, "niche": 0, "recency": 0}'),
        ("RANKING_WEIGHTS", '{"trend": 1, "affinity": 0, "niche": 0, "recency": 0, "x": 1}'),
        ("HALF_LIFE_DAYS", "0"),
        ("CATALOG_MAX", "0"),
        ("QUOTA_SOFT_LIMIT", "10001"),  # above YouTube's daily quota
        ("REGION_CODE", "usa"),
    ],
)
def test_invalid_values_are_rejected(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError, match=name.lower()):
        load()


def test_secrets_are_not_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("YOUTUBE_API_KEY", "youtube-key")

    text = repr(load())

    for secret in ("db-password", REQUIRED["BACKEND_JWT_SECRET"], "youtube-key"):
        assert secret not in text


def test_secrets_are_not_in_error_messages(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "mysql://user:db-password@localhost/shorts")

    with pytest.raises(ValidationError) as error:
        load()

    assert "db-password" not in str(error.value)


def test_get_settings_reads_the_environment_once() -> None:
    get_settings.cache_clear()
    try:
        assert get_settings() is get_settings()
    finally:
        get_settings.cache_clear()
