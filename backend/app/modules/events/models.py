"""Viewing event table (data-model.md §5)."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    REAL,
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    SmallInteger,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, pg_enum


class EventType(StrEnum):
    IMPRESSION = "impression"
    VIEW = "view"
    SKIP = "skip"
    NOT_INTERESTED = "not_interested"
    OPEN_ORIGINAL = "open_original"
    # Written by `POST /ideas`, never sent by the client.
    SAVE = "save"


class EventSurface(StrEnum):
    FOR_YOU = "for_you"
    TREND = "trend"
    IDEAS = "ideas"


class ViewingEvent(Base):
    """Something a creator did with a video. Kept until reset or account deletion."""

    __tablename__ = "viewing_events"
    __table_args__ = (
        UniqueConstraint("user_id", "client_event_id"),
        CheckConstraint("watch_ms BETWEEN 0 AND 3600000", name="watch_ms"),
        Index("ix_viewing_events_user_id_occurred_at", "user_id", text("occurred_at DESC")),
        Index(
            "ix_viewing_events_user_id_not_interested",
            "user_id",
            "event_type",
            postgresql_where=text("event_type = 'not_interested'"),
        ),
        Index(
            "ix_viewing_events_feed_item_id",
            "feed_item_id",
            postgresql_where=text("feed_item_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    video_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("videos.id", ondelete="SET NULL"))
    # The batch, session, feed item and position are unknown for some events outside the feed.
    batch_id: Mapped[uuid.UUID | None]
    session_id: Mapped[uuid.UUID | None]
    # Matches `served_items.feed_item_id`. Not a foreign key: that row is written in the
    # background and may arrive after the event.
    feed_item_id: Mapped[uuid.UUID | None]
    # Idempotency key.
    client_event_id: Mapped[uuid.UUID]
    event_type: Mapped[EventType] = mapped_column(pg_enum(EventType, "event_type"))
    surface: Mapped[EventSurface] = mapped_column(pg_enum(EventSurface, "event_surface"))
    position: Mapped[int | None]
    watch_ms: Mapped[int | None]
    duration_ms: Mapped[int | None]
    # Above 1 when the video loops.
    watch_ratio: Mapped[float | None] = mapped_column(REAL)
    loop_count: Mapped[int] = mapped_column(SmallInteger, default=0, server_default=text("0"))
    # Swipe-to-play time (SC-003).
    start_latency_ms: Mapped[int | None]
    # Weight applied to the interest profile (research.md R-09); 0 = no effect.
    signal_weight: Mapped[float] = mapped_column(REAL, default=0.0, server_default=text("0"))
    # `{reason, score, score_components}` of the served item, if there was one.
    context: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    # Client time, limited to the 24 hours before the server time.
    occurred_at: Mapped[datetime]
    received_at: Mapped[datetime] = mapped_column(server_default=func.now())
