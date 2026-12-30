"""Structured logging: one JSON object per line on standard output.

    log = get_logger(__name__)
    log.info("batch_activated", video_count=600)

Logs identify a user only by their internal UUID (constitution Principle II). Every line,
including those of libraries and exceptions, passes through `_redact`, which removes e-mail
addresses, passwords, tokens and keys. That is a safety net: it cannot recognise a person's
name inside a sentence, so do not log personal data in the first place.
"""

import logging
import re
import sys
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any
from uuid import UUID, uuid4

import structlog
from structlog.typing import EventDict, Processor, WrappedLogger

REDACTED = "[redacted]"
_MAX_DEPTH = 6

# Field names whose value is never logged, compared in lower case without "_" and "-".
_PRIVATE_FIELD = re.compile(
    r"password|passwd|token|secret|authorization|cookie|apikey|credential|email"
    r"|displayname|fullname|firstname|lastname|username"
)

# Private values inside text, such as error messages and web addresses.
_PRIVATE_TEXT: tuple[tuple[re.Pattern[str], str], ...] = (
    # User and password in an address: scheme://user:password@host
    (re.compile(r"://[^/\s]{1,512}@"), f"://{REDACTED}@"),
    (re.compile(r"[\w.+%-]{1,64}(?:@|%40)[\w-]{1,63}(?:\.[\w-]{1,63})+", re.I), REDACTED),
    (re.compile(r"\bbearer\s+[\w.~+/=-]+", re.I), f"Bearer {REDACTED}"),
    (re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]*"), REDACTED),  # JWT
    (re.compile(r"([?&](?:key|code)=)[^&\s\"']+", re.I), rf"\1{REDACTED}"),
    (
        re.compile(r"((?:password|token|secret|api_?key)[\"']?\s*[=:]\s*[\"']?)[^\"'&\s,}]+", re.I),
        rf"\1{REDACTED}",
    ),
)

_REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")


def _redact_text(text: str) -> str:
    for pattern, replacement in _PRIVATE_TEXT:
        text = pattern.sub(replacement, text)
    return text


def _redact_value(value: object, depth: int = 0) -> object:
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, str | UUID | BaseException):
        return _redact_text(str(value))
    if isinstance(value, date | datetime):
        return value.isoformat()
    if depth < _MAX_DEPTH:
        if isinstance(value, Mapping):
            return _redact_fields(value, depth + 1)
        if isinstance(value, list | tuple | set | frozenset):
            return [_redact_value(item, depth + 1) for item in value]
    # The text form of other objects, such as a database row, may show personal data.
    return f"<{type(value).__name__}>"


def _redact_fields(fields: Mapping[Any, object], depth: int = 0) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in fields.items():
        name = str(key)
        private = _PRIVATE_FIELD.search(name.lower().replace("_", "").replace("-", ""))
        result[_redact_text(name)] = REDACTED if private else _redact_value(value, depth)
    return result


def _redact(_logger: WrappedLogger, _method: str, event_dict: EventDict) -> EventDict:
    return _redact_fields(event_dict)


class _SafeHandler(logging.StreamHandler[Any]):
    """Python's own handler prints the raw arguments when a log call fails; this one does not."""

    def handleError(self, record: logging.LogRecord) -> None:  # noqa: N802
        sys.stderr.write(f"Could not write a log line from {record.name}:{record.lineno}\n")


def configure_logging(level: int = logging.INFO) -> None:
    """Send all logs, including those of libraries, to standard output as JSON lines.

    Call it once when a process starts.
    """
    shared: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        # Real time on purpose: `dev freeze-time` must not change when something was logged.
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *shared,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )

    handler = _SafeHandler(sys.stdout)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=shared,
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                structlog.processors.format_exc_info,
                _redact,  # after the exception became text, right before writing
                structlog.processors.JSONRenderer(),
            ],
        )
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)

    # Uvicorn adds its own plain-text handlers; use ours instead.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers = []
        logger.propagate = True
    # These write a line per request with the client's IP address or the full web address,
    # which can hold the YouTube API key.
    for name in ("uvicorn.access", "httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a logger; pass `__name__`."""
    return structlog.stdlib.get_logger(name)


def bind_request_id(incoming: str | None = None) -> str:
    """Start a new request: every following log line carries its ID, which is returned.

    `incoming` is the ID sent by the caller. It is used only if it is a plain identifier.
    Everything bound for a previous request, such as its user, is forgotten.
    """
    valid = incoming is not None and _REQUEST_ID.fullmatch(incoming)
    request_id = incoming if incoming is not None and valid else str(uuid4())
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)
    return request_id


def bind_user_id(user_id: UUID) -> None:
    """Add the signed-in user's internal ID to every following log line of this request."""
    if not isinstance(user_id, UUID):
        raise TypeError("Users are logged by their internal UUID only")
    structlog.contextvars.bind_contextvars(user_id=str(user_id))
