"""The clock is always UTC and can be overridden for tests and `dev freeze-time`."""

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from app.core.clock import frozen_clock, override_clock, reset_clock, utc_now, utc_today

NOON = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def real_clock() -> Iterator[None]:
    reset_clock()
    yield
    reset_clock()


def test_real_time_is_utc() -> None:
    before = datetime.now(UTC)
    now = utc_now()
    after = datetime.now(UTC)

    assert before <= now <= after
    assert now.tzinfo is UTC


def test_override_is_asked_on_every_call() -> None:
    times = iter([NOON, NOON + timedelta(hours=1)])
    override_clock(lambda: next(times))

    assert utc_now() == NOON
    assert utc_now() == NOON + timedelta(hours=1)


def test_reset_returns_to_real_time() -> None:
    override_clock(lambda: NOON)
    reset_clock()

    assert utc_now() != NOON


def test_other_time_zones_are_converted_to_utc() -> None:
    sydney = timezone(timedelta(hours=11))
    override_clock(lambda: datetime(2026, 12, 11, 8, 0, tzinfo=sydney))

    assert utc_now() == datetime(2026, 12, 10, 21, 0, tzinfo=UTC)
    assert utc_now().tzinfo is UTC
    assert utc_today() == date(2026, 12, 10)


def test_time_without_a_zone_is_rejected() -> None:
    override_clock(lambda: datetime(2026, 12, 10, 12, 0))  # noqa: DTZ001

    with pytest.raises(ValueError, match="time zone"):
        utc_now()


def test_day_changes_at_midnight_utc() -> None:
    midnight = datetime(2026, 12, 11, tzinfo=UTC)

    with frozen_clock(midnight - timedelta(microseconds=1)):
        assert utc_today() == date(2026, 12, 10)
    with frozen_clock(midnight):
        assert utc_today() == date(2026, 12, 11)


def test_frozen_clock_restores_the_previous_clock() -> None:
    later = NOON + timedelta(days=1)

    with frozen_clock(NOON):
        with pytest.raises(RuntimeError), frozen_clock(later):
            assert utc_now() == later
            raise RuntimeError
        assert utc_now() == NOON

    assert utc_now() != NOON
