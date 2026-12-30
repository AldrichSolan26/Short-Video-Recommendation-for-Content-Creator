"""The one place the backend gets the current time from. It is always UTC.

Call `utc_now()` instead of `datetime.now()`, so tests and the `dev freeze-time` command can
change the time (research R-20). In a FastAPI route, use `Depends(utc_now)`.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime

TimeSource = Callable[[], datetime]


def _system_time() -> datetime:
    return datetime.now(UTC)


# Shared by the whole process, so background tasks and threads see an override too.
_source: TimeSource = _system_time


def utc_now() -> datetime:
    """Return the current time in UTC."""
    now = _source()
    if now.utcoffset() is None:
        raise ValueError("The clock needs a datetime with a time zone")
    return now.astimezone(UTC)


def utc_today() -> date:
    """Return the current UTC day. One day in the app is one UTC day (constitution IV)."""
    return utc_now().date()


def override_clock(source: TimeSource) -> None:
    """Take the time from `source`, which is called on every read, until `reset_clock()`."""
    global _source
    _source = source


def reset_clock() -> None:
    """Go back to the real time."""
    override_clock(_system_time)


@contextmanager
def frozen_clock(at: datetime) -> Iterator[None]:
    """Stop the clock at `at` inside a `with` block, then restore the previous clock."""
    previous = _source
    override_clock(lambda: at)
    try:
        yield
    finally:
        override_clock(previous)
