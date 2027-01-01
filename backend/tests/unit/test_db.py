"""Shared model columns and the session set-up. No database is needed."""

import time
import uuid
from collections.abc import AsyncIterator
from datetime import datetime

import pytest
from sqlalchemy import DateTime, MetaData
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import DeclarativeBase, Mapped
from sqlalchemy.schema import CreateTable

from app.core.config import get_settings
from app.db.base import (
    NAMING_CONVENTION,
    Base,
    CreatedAtMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    uuid7,
)
from app.db.session import dispose_engine, get_engine, get_session, get_session_factory


class _TestBase(DeclarativeBase):
    """Same settings as Base, but its own table list, so no test table reaches a migration."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = Base.type_annotation_map


class _Example(UUIDPrimaryKeyMixin, TimestampMixin, _TestBase):
    __tablename__ = "example"

    name: Mapped[str]
    seen_at: Mapped[datetime | None]


class _CreatedOnly(UUIDPrimaryKeyMixin, CreatedAtMixin, _TestBase):
    __tablename__ = "created_only"


@pytest.fixture(autouse=True)
async def settings(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[None]:
    for name, value in {
        "DATABASE_URL": "postgresql+asyncpg://user:pw@localhost:5432/unused",
        "REDIS_URL": "redis://localhost:6379/0",
        "CELERY_BROKER_URL": "redis://localhost:6379/1",
        "BACKEND_JWT_SECRET": "a-test-secret-that-is-long-enough-1234",
        "CORS_ORIGINS": "http://localhost:3000",
        "SMTP_URL": "smtp://localhost:1025",
    }.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    await dispose_engine()
    yield
    await dispose_engine()
    get_settings.cache_clear()


def test_uuid7_has_the_right_version_and_time() -> None:
    before = time.time_ns() // 1_000_000
    value = uuid7()
    after = time.time_ns() // 1_000_000

    assert value.version == 7
    assert value.variant == uuid.RFC_4122
    assert before <= value.int >> 80 <= after


def test_uuid7_is_unique_and_sorts_by_time(monkeypatch: pytest.MonkeyPatch) -> None:
    assert len({uuid7() for _ in range(10_000)}) == 10_000

    now = time.time_ns()
    monkeypatch.setattr("app.db.base.time.time_ns", lambda: now)
    earlier = uuid7()
    monkeypatch.setattr("app.db.base.time.time_ns", lambda: now + 1_000_000)
    assert earlier < uuid7()


def test_shared_columns_follow_the_data_model() -> None:
    sql = str(CreateTable(_Example.__table__).compile(dialect=postgresql.dialect()))

    assert "id UUID NOT NULL" in sql
    assert "name TEXT NOT NULL" in sql
    assert "seen_at TIMESTAMP WITH TIME ZONE," in sql
    assert "created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL" in sql
    assert "updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL" in sql
    assert "CONSTRAINT pk_example PRIMARY KEY (id)" in sql
    assert _Example.__table__.c.updated_at.onupdate is not None


def test_created_at_can_be_used_alone() -> None:
    assert set(_CreatedOnly.__table__.c.keys()) == {"id", "created_at"}


def test_every_model_timestamp_has_a_time_zone() -> None:
    for table in Base.metadata.tables.values():
        for column in table.c:
            if isinstance(column.type, DateTime):
                assert column.type.timezone, f"{table.name}.{column.name}"


async def test_engine_and_factory_are_shared_until_disposed() -> None:
    engine = get_engine()
    assert get_engine() is engine
    assert get_session_factory() is get_session_factory()

    await dispose_engine()

    assert get_engine() is not engine


def test_engine_stays_within_the_connection_limit() -> None:
    pool = get_engine().pool

    assert (pool.size() + pool._max_overflow) * 8 < 100  # type: ignore[attr-defined]


def test_database_errors_do_not_show_values() -> None:
    error = DBAPIError(
        "INSERT INTO users",
        {"display_name": "Jane"},
        Exception("failed"),
        hide_parameters=get_engine().sync_engine.hide_parameters,
    )

    assert "Jane" not in str(error)


async def test_get_session_gives_each_request_its_own_session() -> None:
    first, second = get_session(), get_session()
    one, two = await anext(first), await anext(second)

    assert isinstance(one, AsyncSession)
    assert one is not two
    assert one.sync_session.expire_on_commit is False

    for request in (first, second):
        with pytest.raises(StopAsyncIteration):
            await anext(request)
