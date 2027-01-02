"""Redis key names and the client set-up. No Redis server is needed."""

from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta, timezone
from enum import StrEnum
from uuid import UUID

import pytest
from fakeredis import FakeAsyncRedis
from redis.client import NEVER_DECODE

from app.core.config import get_settings
from app.redis import keys
from app.redis.client import close_redis, get_redis

ID = UUID("01890a5d-ac96-774b-bcce-b302099a8057")
HOUR = 60 * 60
DAY = 24 * HOUR


class _Kind(StrEnum):
    HASHTAG = "hashtag"


@pytest.fixture(autouse=True)
async def settings(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[None]:
    for name, value in {
        "DATABASE_URL": "postgresql+asyncpg://user:pw@localhost:5432/unused",
        "REDIS_URL": "redis://:secret-pw@redis.test:6390/3",
        "CELERY_BROKER_URL": "redis://localhost:6379/1",
        "BACKEND_JWT_SECRET": "a-test-secret-that-is-long-enough-1234",
        "CORS_ORIGINS": "http://localhost:3000",
        "SMTP_URL": "smtp://localhost:1025",
    }.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    await close_redis()
    yield
    await close_redis()
    get_settings.cache_clear()


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        (keys.CATALOG_ACTIVE, "catalog:active"),
        (keys.CATALOG_PREVIOUS, "catalog:previous"),
        (keys.CATALOG_ACTIVATED_CHANNEL, "catalog:activated"),
        (keys.catalog_meta(ID), f"catalog:{ID}:meta"),
        (keys.catalog_videos(ID), f"catalog:{ID}:videos"),
        (keys.catalog_global(ID), f"catalog:{ID}:global"),
        (keys.catalog_by_niche(ID, 4), f"catalog:{ID}:by_niche:4"),
        (keys.trends_page(ID, 4, _Kind.HASHTAG), f"trends:{ID}:4:hashtag"),
        (keys.trends_page(ID, None, None), f"trends:{ID}:all:all"),
        (keys.trends_page(ID, 0, None), f"trends:{ID}:0:all"),
        (keys.user_seen(ID), f"user:{ID}:seen"),
        (keys.user_impressions(ID), f"user:{ID}:impressions"),
        (keys.user_blocked_channels(ID), f"user:{ID}:blocked_channels"),
        (keys.user_profile(ID), f"user:{ID}:profile"),
        (keys.user_niches(ID), f"user:{ID}:niches"),
        (keys.feed_session(ID), f"feed:session:{ID}"),
        (keys.feed_session_served(ID), f"feed:session:{ID}:served"),
        (keys.events_dedupe(ID), f"events:dedupe:{ID}"),
        (keys.INGESTION_LOCK, "lock:ingestion"),
    ],
)
def test_key_names_follow_the_data_model(key: str, expected: str) -> None:
    assert key == expected


def test_lifetimes_follow_the_data_model() -> None:
    assert {name: value for name, value in vars(keys).items() if name.endswith("_TTL")} == {
        "TRENDS_PAGE_TTL": 26 * HOUR,
        "USER_SEEN_TTL": 8 * DAY,
        "USER_IMPRESSIONS_TTL": 30 * DAY,
        "USER_BLOCKED_CHANNELS_TTL": 30 * DAY,
        "USER_PROFILE_TTL": 24 * HOUR,
        "USER_NICHES_TTL": 24 * HOUR,
        "FEED_SESSION_TTL": 6 * HOUR,
        "EVENTS_DEDUPE_TTL": 24 * HOUR,
        "QUOTA_YOUTUBE_TTL": 48 * HOUR,
        "ACTIVE_USERS_TTL": 15 * 60,
        "INGESTION_LOCK_TTL": 70 * 60,
    }


def test_rate_limit_key_hides_the_email() -> None:
    key = keys.rate_limit("auth", "jane@example.com")

    assert key.startswith("ratelimit:auth:")
    assert "jane" not in key
    assert key == keys.rate_limit("auth", "jane@example.com")
    assert key != keys.rate_limit("auth", "john@example.com")
    assert key != keys.rate_limit("feed", "jane@example.com")


@pytest.mark.parametrize(
    ("at", "day"),
    [
        # Midnight Pacific Time is 08:00 UTC in winter and 07:00 UTC in summer.
        (datetime(2027, 1, 15, 7, 59, tzinfo=UTC), "2027-01-14"),
        (datetime(2027, 1, 15, 8, 0, tzinfo=UTC), "2027-01-15"),
        (datetime(2027, 7, 15, 6, 59, tzinfo=UTC), "2027-07-14"),
        (datetime(2027, 7, 15, 7, 0, tzinfo=UTC), "2027-07-15"),
    ],
)
def test_quota_day_changes_at_midnight_pacific_time(at: datetime, day: str) -> None:
    assert keys.quota_youtube(at) == f"quota:youtube:{day}"


@pytest.mark.parametrize(
    ("at", "window"),
    [
        (datetime(2027, 1, 2, 9, 5, 0, tzinfo=UTC), "202701020905"),
        (datetime(2027, 1, 2, 9, 9, 59, tzinfo=UTC), "202701020905"),
        (datetime(2027, 1, 2, 9, 10, 0, tzinfo=UTC), "202701020910"),
        (datetime(2027, 1, 2, 1, 7, tzinfo=timezone(timedelta(hours=11))), "202701011405"),
    ],
)
def test_active_users_key_names_the_start_of_the_window_in_utc(at: datetime, window: str) -> None:
    assert keys.active_users(at) == f"active:users:{window}"


@pytest.mark.parametrize("build", [keys.quota_youtube, keys.active_users])
def test_time_keys_reject_a_time_without_a_zone(build: Callable[[datetime], str]) -> None:
    with pytest.raises(ValueError, match="time zone"):
        build(datetime(2027, 1, 2))  # noqa: DTZ001


def test_client_uses_the_settings() -> None:
    options = get_redis().connection_pool.connection_kwargs

    assert (options["host"], options["port"], options["db"]) == ("redis.test", 6390, 3)
    assert options["decode_responses"] is True
    assert options["socket_timeout"] and options["socket_connect_timeout"]
    assert "secret-pw" not in repr(get_redis())


async def test_client_is_shared_until_closed() -> None:
    client = get_redis()
    assert get_redis() is client

    await close_redis()

    assert get_redis() is not client


async def test_binary_values_can_be_read_with_never_decode() -> None:
    """The catalog stores msgpack, which is not text (data-model.md section 7)."""
    packed = b"\x81\xa2id\xff"
    async with FakeAsyncRedis(decode_responses=True) as client:
        await client.hset("h", "video", packed)
        await client.set("text", "value")

        assert await client.execute_command("HGETALL", "h", **{NEVER_DECODE: True}) == {
            b"video": packed
        }
        assert await client.get("text") == "value"
