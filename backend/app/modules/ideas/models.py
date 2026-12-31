"""Saved idea table (data-model.md §6)."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, pg_enum


class IdeaItemType(StrEnum):
    VIDEO = "video"
    TREND = "trend"


class SavedIdea(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A saved video or trend, with a copy that outlives the original (FR-025)."""

    __tablename__ = "saved_ideas"
    __table_args__ = (
        UniqueConstraint("user_id", "source_key"),
        CheckConstraint(
            "item_type <> 'video' OR snapshot_metadata ? 'original_url'",
            name="video_original_url",
        ),
        CheckConstraint("char_length(note) <= 500", name="note_length"),
        Index("ix_saved_ideas_user_id_created_at", "user_id", text("created_at DESC")),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    item_type: Mapped[IdeaItemType] = mapped_column(pg_enum(IdeaItemType, "idea_item_type"))
    # The one matching `item_type` is set on save, and becomes NULL if the original is deleted.
    video_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("videos.id", ondelete="SET NULL"))
    trend_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("trends.id", ondelete="SET NULL"))
    # `youtube:{platform_video_id}` or `trend:{kind}:{key}`; stays when the original is deleted.
    source_key: Mapped[str] = mapped_column(String(160))
    note: Mapped[str | None]
    # Built by the server, never from client data.
    snapshot_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Last refresh for the API data rule (research.md R-17).
    snapshot_refreshed_at: Mapped[datetime] = mapped_column(server_default=func.now())
