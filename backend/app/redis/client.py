"""The shared Redis client.

In a FastAPI route:

    async def route(redis: Annotated[Redis, Depends(get_redis)]) -> ...:

Elsewhere, call `get_redis()`. Take key names and lifetimes from `app.redis.keys`.

Replies are text (`str`). The msgpack values in `keys.catalog_videos()` are not text, so read
them as bytes:

    from redis.client import NEVER_DECODE

    await get_redis().execute_command("HGETALL", key, **{NEVER_DECODE: True})

To wait for pub/sub messages, use `pubsub.get_message(timeout=...)` in a loop. `pubsub.listen()`
fails with a timeout error when no message arrives for a few seconds.
"""

from functools import lru_cache

from redis.asyncio import Redis

from app.core.config import get_settings


@lru_cache
def get_redis() -> Redis:
    """Return this process's client. It connects on first use, not here.

    Its connections belong to the event loop they were opened in. Code that runs several loops,
    such as Celery tasks using `asyncio.run`, must await `close_redis()` before each loop ends.
    """
    client: Redis = Redis.from_url(
        get_settings().redis_url,
        decode_responses=True,
        # Without limits, a request would wait forever when Redis does not answer. Connecting
        # needs more than 2 seconds on Windows if the URL says `localhost`: it tries IPv6 first.
        socket_connect_timeout=5,
        socket_timeout=5,
    )
    return client


async def close_redis() -> None:
    """Close all connections. The next use creates a new client."""
    if get_redis.cache_info().currsize:
        await get_redis().aclose()
    get_redis.cache_clear()
