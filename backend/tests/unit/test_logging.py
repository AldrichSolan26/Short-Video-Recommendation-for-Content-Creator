"""Logs are JSON lines, carry the request ID and never contain personal data or secrets."""

import io
import json
import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest
import structlog

from app.core.logging import (
    REDACTED,
    bind_request_id,
    bind_user_id,
    configure_logging,
    get_logger,
)

ReadLogs = Callable[[], list[dict[str, Any]]]


@pytest.fixture
def output(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """What the logging module writes. pytest swaps sys.stdout between setup and test."""
    streams = SimpleNamespace(stdout=io.StringIO(), stderr=io.StringIO())
    monkeypatch.setattr("app.core.logging.sys", streams)
    return streams


@pytest.fixture
def read_logs(output: SimpleNamespace) -> Iterator[ReadLogs]:
    """Configure logging for one test and return its output as parsed JSON lines."""
    names = ("", "uvicorn", "uvicorn.error", "uvicorn.access", "httpx", "httpcore")
    loggers = [logging.getLogger(name) for name in names]
    saved = [(log, log.handlers[:], log.level, log.propagate) for log in loggers]
    structlog.contextvars.clear_contextvars()
    configure_logging()

    yield lambda: [json.loads(line) for line in output.stdout.getvalue().splitlines()]

    structlog.contextvars.clear_contextvars()
    structlog.reset_defaults()
    for log, handlers, level, propagate in saved:
        log.handlers, log.propagate = handlers, propagate
        log.setLevel(level)


def test_log_line_is_json_with_standard_fields(read_logs: ReadLogs) -> None:
    get_logger("app.test").info("batch_activated", video_count=600)

    [line] = read_logs()
    timestamp = datetime.fromisoformat(line.pop("timestamp"))
    assert timestamp.utcoffset() == datetime.now(UTC).utcoffset()
    assert line == {
        "event": "batch_activated",
        "level": "info",
        "logger": "app.test",
        "video_count": 600,
    }


def test_library_logs_use_the_same_format(read_logs: ReadLogs) -> None:
    bind_request_id("request-1234")
    logging.getLogger("some.library").warning("slow query: %d ms", 250)

    [line] = read_logs()
    assert line["event"] == "slow query: 250 ms"
    assert line["level"] == "warning"
    assert line["request_id"] == "request-1234"


def test_debug_is_off_by_default(read_logs: ReadLogs) -> None:
    get_logger("app.test").debug("hidden")

    assert read_logs() == []


def test_configuring_twice_does_not_repeat_lines(read_logs: ReadLogs) -> None:
    configure_logging()
    get_logger("app.test").info("once")

    assert len(read_logs()) == 1


def test_request_and_user_ids_are_on_every_line(read_logs: ReadLogs) -> None:
    user_id = uuid4()
    request_id = bind_request_id()
    bind_user_id(user_id)
    get_logger("app.test").info("feed_served")

    [line] = read_logs()
    assert line["request_id"] == request_id
    assert line["user_id"] == str(user_id)


def test_a_new_request_forgets_the_previous_user(read_logs: ReadLogs) -> None:
    first = bind_request_id()
    bind_user_id(uuid4())
    second = bind_request_id()
    get_logger("app.test").info("next_request")

    [line] = read_logs()
    assert first != second
    assert line["request_id"] == second
    assert "user_id" not in line


@pytest.mark.parametrize("incoming", [None, "", "short", "x" * 65, "me@example.com", "abc\n12345"])
def test_unusable_incoming_request_ids_are_replaced(incoming: str | None) -> None:
    request_id = bind_request_id(incoming)
    structlog.contextvars.clear_contextvars()

    assert request_id != incoming
    assert UUID(request_id)


def test_users_can_only_be_bound_by_uuid() -> None:
    with pytest.raises(TypeError):
        bind_user_id("me@example.com")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "field",
    [
        "password",
        "new_password",
        "password_hash",
        "access_token",
        "refreshToken",
        "email",
        "e-mail",
        "display_name",
        "Authorization",
        "Set-Cookie",
        "X-Api-Key",
        "backend_jwt_secret",
    ],
)
def test_sensitive_fields_are_redacted_at_any_depth(read_logs: ReadLogs, field: str) -> None:
    fields = {field: "private", "items": [{"inner": {field: "private"}}]}
    get_logger("app.test").info("event", **fields)

    [line] = read_logs()
    assert line[field] == REDACTED
    assert line["items"] == [{"inner": {field: REDACTED}}]


@pytest.mark.parametrize(
    ("text", "private"),
    [
        ("Key (email)=(jane.doe+x@example.com) already exists", "jane.doe"),
        ("GET /verify?address=jane%40example.com", "jane"),
        ("Authorization: Bearer abc.DEF-123", "abc.DEF-123"),
        ("bad token eyJhbGciOi.eyJzdWIiOi.c2lnbmF0", "eyJzdWIiOi"),
        ("GET https://api.example.com/videos?part=id&key=AIzaSecret", "AIzaSecret"),
        ("GET /reset?token=s3cret-value", "s3cret-value"),
        ("body: {'password': 'hunter2'}", "hunter2"),
        ("cannot reach postgresql+asyncpg://shorts:p@ss@localhost:5432/shorts", "p@ss"),
    ],
)
def test_private_text_is_redacted_everywhere(read_logs: ReadLogs, text: str, private: str) -> None:
    log = get_logger("app.test")
    log.info(text)
    log.info("event", detail=text)
    logging.getLogger("some.library").warning("failed: %s", text)
    try:
        raise ValueError(text)
    except ValueError as error:
        log.exception("failed", error=error)
        logging.getLogger("some.library").exception("failed")

    lines = read_logs()
    assert len(lines) == 5
    assert private not in json.dumps(lines)
    assert all(REDACTED in json.dumps(line) for line in lines)
    assert "ValueError" in lines[3]["exception"]
    assert "ValueError" in lines[4]["exception"]


def test_public_video_data_is_kept(read_logs: ReadLogs) -> None:
    public = {
        "channel_name": "Tasty",
        "channel_url": "https://www.youtube.com/@tasty",
        "redis_key": "catalog:active",
        "video_id": "dQw4w9WgXcQ",
    }
    get_logger("app.test").info("video_collected", **public)

    [line] = read_logs()
    assert public.items() <= line.items()


def test_unknown_objects_are_logged_by_type_only(read_logs: ReadLogs) -> None:
    @dataclass
    class Account:
        nickname: str

    get_logger("app.test").info("event", account=Account("Jane"))

    [line] = read_logs()
    assert line["account"] == "<Account>"


def test_circular_data_does_not_break_logging(read_logs: ReadLogs) -> None:
    data: dict[str, Any] = {}
    data["self"] = data
    get_logger("app.test").info("event", data=data)

    assert len(read_logs()) == 1


def test_failed_logging_does_not_print_the_arguments(
    read_logs: ReadLogs, output: SimpleNamespace
) -> None:
    configure_logging()  # drops the handler pytest added, which raises on a bad log call
    logging.getLogger("some.library").warning("%d", "me@example.com")

    assert read_logs() == []
    assert "some.library" in output.stderr.getvalue()
    assert "me@example.com" not in output.stderr.getvalue()


def test_logs_with_addresses_and_urls_are_silenced(read_logs: ReadLogs) -> None:
    # Uvicorn installs its own handlers before the app is imported.
    access = logging.getLogger("uvicorn.access")
    access.addHandler(logging.StreamHandler())
    access.propagate = False
    configure_logging()

    access.info('203.0.113.7:51000 - "GET /api/v1/feed HTTP/1.1" 200')
    logging.getLogger("httpx").info("HTTP Request: GET https://api.example.com?key=abc")
    logging.getLogger("uvicorn.error").info("Application startup complete.")

    assert [line["event"] for line in read_logs()] == ["Application startup complete."]
