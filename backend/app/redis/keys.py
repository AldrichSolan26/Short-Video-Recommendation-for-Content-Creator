"""Every Redis key the app uses, and how long each one lives (data-model.md section 7).

Build keys only here, never by hand elsewhere. Each `*_TTL` is in seconds and belongs to the
key above it. Redis does not apply it by itself: pass it when you write the key. Catalog keys
have no TTL; the cleanup task deletes them.
"""

from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID
from zoneinfo import ZoneInfo

_MINUTE = 60
_HOUR = 60 * _MINUTE
_DAY = 24 * _HOUR

# Google resets the YouTube quota at midnight in this zone (research R-01).
_PACIFIC = ZoneInfo("America/Los_Angeles")


# --- Catalog ---

CATALOG_ACTIVE = "catalog:active"
CATALOG_PREVIOUS = "catalog:previous"
# A pub/sub channel, not a key: announces the ID of a newly activated batch (research R-05).
CATALOG_ACTIVATED_CHANNEL = "catalog:activated"


def catalog_meta(batch_id: UUID) -> str:
    return f"catalog:{batch_id}:meta"


def catalog_videos(batch_id: UUID) -> str:
    """Values are msgpack, not text. See `app.redis.client` for how to read them."""
    return f"catalog:{batch_id}:videos"


def catalog_global(batch_id: UUID) -> str:
    return f"catalog:{batch_id}:global"


def catalog_by_niche(batch_id: UUID, niche_id: int) -> str:
    return f"catalog:{batch_id}:by_niche:{niche_id}"


def trends_page(batch_id: UUID, niche_id: int | None, kind: str | None) -> str:
    """`None` means all niches or all kinds."""
    niche = "all" if niche_id is None else niche_id
    return f"trends:{batch_id}:{niche}:{'all' if kind is None else kind}"


TRENDS_PAGE_TTL = 26 * _HOUR


# --- One user ---


def user_seen(user_id: UUID) -> str:
    return f"user:{user_id}:seen"


USER_SEEN_TTL = 8 * _DAY


def user_impressions(user_id: UUID) -> str:
    return f"user:{user_id}:impressions"


USER_IMPRESSIONS_TTL = 30 * _DAY


def user_blocked_channels(user_id: UUID) -> str:
    return f"user:{user_id}:blocked_channels"


USER_BLOCKED_CHANNELS_TTL = 30 * _DAY


def user_profile(user_id: UUID) -> str:
    return f"user:{user_id}:profile"


USER_PROFILE_TTL = 24 * _HOUR


def user_niches(user_id: UUID) -> str:
    return f"user:{user_id}:niches"


USER_NICHES_TTL = 24 * _HOUR


def events_dedupe(user_id: UUID) -> str:
    return f"events:dedupe:{user_id}"


EVENTS_DEDUPE_TTL = 24 * _HOUR


# --- Feed session ---


def feed_session(session_id: UUID) -> str:
    return f"feed:session:{session_id}"


def feed_session_served(session_id: UUID) -> str:
    return f"feed:session:{session_id}:served"


# For both feed session keys.
FEED_SESSION_TTL = 6 * _HOUR


# --- Operations ---


def rate_limit(scope: str, subject: str) -> str:
    """`subject` is an IP or e-mail address, so the key holds only its hash.

    Its TTL is the length of the limit's window, which the rate limiter decides.
    """
    return f"ratelimit:{scope}:{sha256(subject.encode()).hexdigest()}"


def quota_youtube(at: datetime) -> str:
    """The quota counter for the Pacific Time day that contains `at`."""
    _require_time_zone(at)
    return f"quota:youtube:{at.astimezone(_PACIFIC).date().isoformat()}"


QUOTA_YOUTUBE_TTL = 48 * _HOUR


def active_users(at: datetime) -> str:
    """The 5-minute window that contains `at`, named after its first minute in UTC."""
    _require_time_zone(at)
    at = at.astimezone(UTC)
    return f"active:users:{at.replace(minute=at.minute - at.minute % 5):%Y%m%d%H%M}"


ACTIVE_USERS_TTL = 15 * _MINUTE


INGESTION_LOCK = "lock:ingestion"
INGESTION_LOCK_TTL = 70 * _MINUTE


def _require_time_zone(at: datetime) -> None:
    if at.utcoffset() is None:
        raise ValueError("A Redis key needs a datetime with a time zone")
