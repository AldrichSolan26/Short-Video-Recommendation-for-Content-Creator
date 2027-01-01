"""The PostgreSQL connection pool and the sessions that use it.

In a FastAPI route:

    async def route(session: Annotated[AsyncSession, Depends(get_session)]) -> ...:

Elsewhere:

    async with get_session_factory()() as session:

Nothing is saved until you call `await session.commit()`. Leaving the block without it, for
example because of an error, undoes the changes.
"""

from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings


@lru_cache
def get_engine() -> AsyncEngine:
    """Return this process's connection pool. It connects on first use, not here.

    A pool belongs to the event loop it was first used in. Code that runs several loops, such
    as Celery tasks using `asyncio.run`, must await `dispose_engine()` before each loop ends.
    """
    return create_async_engine(
        get_settings().database_url,
        # The pilot runs 8 API processes (2 containers x 4 workers). At most 10 connections
        # each keeps the total below PostgreSQL's default limit of 100.
        pool_size=5,
        max_overflow=5,
        # Replace connections that broke while idle, for example after a database restart.
        pool_pre_ping=True,
        # Database errors end up in logs; leave out the values, which can be personal data.
        hide_parameters=True,
        connect_args={"server_settings": {"timezone": "UTC"}},
    )


@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    # By default a commit expires loaded objects, and reading one would then need a hidden
    # query, which async sessions do not allow.
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request, always closed afterwards."""
    async with get_session_factory()() as session:
        yield session


async def dispose_engine() -> None:
    """Close all connections. The next use creates a new pool."""
    if get_engine.cache_info().currsize:
        await get_engine().dispose()
    get_session_factory.cache_clear()
    get_engine.cache_clear()
