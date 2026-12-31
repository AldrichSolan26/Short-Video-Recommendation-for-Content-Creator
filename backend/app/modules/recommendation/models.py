"""Interest profile and serving log tables (data-model.md §5)."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import REAL, ForeignKey, Index, String, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, pg_enum, uuid7


class FeedReason(StrEnum):
    NICHE = "niche"
    RELATED_NICHE = "related_niche"
    POPULAR = "popular"
    EXPLORATION = "exploration"
    COLD_START = "cold_start"
    PREVIOUS_BATCH = "previous_batch"
    REWATCH_OLDEST = "rewatch_oldest"


def empty_weights() -> dict[str, Any]:
    """Return the `weights` of a new or reset profile."""
    return {"schema_version": 1, "half_life_hours": 168, "entries": {}}


class InterestProfile(Base):
    """What a creator likes, learned from viewing events."""

    __tablename__ = "interest_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # Always assign a new dict: changes made inside the current one are not detected.
    weights: Mapped[dict[str, Any]] = mapped_column(JSONB, default=empty_weights)
    # Increases on every update.
    version: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    # Events applied since the last reset.
    event_count: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    last_reset_at: Mapped[datetime | None]
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class ServedItem(Base):
    """A video served by `GET /feed`, with the features that ranked it (research.md R-23).

    Training data for the later ML ranker. Deleted on reset and account deletion.
    """

    __tablename__ = "served_items"
    __table_args__ = (
        Index("ix_served_items_user_id_served_at", "user_id", text("served_at DESC")),
        Index("ix_served_items_served_at", "served_at"),
    )

    feed_item_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    session_id: Mapped[uuid.UUID]
    batch_id: Mapped[uuid.UUID]
    video_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("videos.id", ondelete="SET NULL"))
    position: Mapped[int]
    reason: Mapped[FeedReason] = mapped_column(pg_enum(FeedReason, "feed_reason"))
    ranker_version: Mapped[str] = mapped_column(String(40))
    score: Mapped[float] = mapped_column(REAL)
    features: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # The row is written after the response, so pass the time the item was really served.
    served_at: Mapped[datetime]
