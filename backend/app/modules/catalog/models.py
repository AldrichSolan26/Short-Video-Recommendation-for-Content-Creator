"""Daily catalog tables: batches, videos and their popularity (data-model.md §4)."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    REAL,
    BigInteger,
    CheckConstraint,
    Double,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, pg_enum


class BatchStatus(StrEnum):
    RUNNING = "running"
    READY = "ready"
    ACTIVE = "active"
    RETIRED = "retired"
    FAILED = "failed"


class VideoAvailability(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


class IngestionBatch(UUIDPrimaryKeyMixin, Base):
    """One attempt at the daily update. State machine: research.md R-05."""

    __tablename__ = "ingestion_batches"
    __table_args__ = (
        # At most one active batch.
        Index(
            "one_active_batch", "status", unique=True, postgresql_where=text("status = 'active'")
        ),
        # At most one successful batch per day.
        Index(
            "uq_ingestion_batches_successful_batch_date",
            "batch_date",
            unique=True,
            postgresql_where=text("status IN ('ready', 'active', 'retired')"),
        ),
        Index("ix_ingestion_batches_status_batch_date", "status", text("batch_date DESC")),
    )

    # The UTC day the batch serves: the run date + 1 day.
    batch_date: Mapped[date]
    # 1 = 23:00 run, 2 = 23:30 retry, 3 or more = manual.
    attempt: Mapped[int] = mapped_column(SmallInteger)
    status: Mapped[BatchStatus] = mapped_column(
        pg_enum(BatchStatus, "batch_status"),
        default=BatchStatus.RUNNING,
        server_default=BatchStatus.RUNNING.value,
    )
    sources: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=list, server_default=text("'{}'")
    )
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]
    # Shown to creators as "last updated" (FR-008).
    activated_at: Mapped[datetime | None]
    # The counts stay NULL until the run reaches the step that produces them.
    video_count: Mapped[int | None]
    trend_count: Mapped[int | None]
    # Average of the last 7 successful batches; NULL for the first batch.
    expected_video_count: Mapped[int | None]
    quota_units_used: Mapped[int | None]
    failure_reason: Mapped[str | None] = mapped_column(String(40))
    stats: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'"))


class Video(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A source video, updated in place across batches."""

    __tablename__ = "videos"
    __table_args__ = (
        UniqueConstraint("platform", "platform_video_id"),
        CheckConstraint("duration_seconds BETWEEN 1 AND 180", name="duration_seconds"),
        Index("ix_videos_hashtags", "hashtags", postgresql_using="gin"),
        Index("ix_videos_niche_ids", "niche_ids", postgresql_using="gin"),
    )

    platform: Mapped[str] = mapped_column(String(20))
    platform_video_id: Mapped[str] = mapped_column(String(64))
    original_url: Mapped[str]
    channel_id: Mapped[str] = mapped_column(String(64))
    channel_name: Mapped[str] = mapped_column(String(200))
    channel_url: Mapped[str]
    title: Mapped[str]
    # Truncated to 2,000 characters by the pipeline.
    caption: Mapped[str]
    # Lower-case, without `#`.
    hashtags: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=list, server_default=text("'{}'")
    )
    # Niches are assigned after the video is stored (pipeline.md step 5), so until then
    # `niche_ids` is empty and `primary_niche_id` is NULL.
    niche_ids: Mapped[list[int]] = mapped_column(
        ARRAY(SmallInteger), default=list, server_default=text("'{}'")
    )
    primary_niche_id: Mapped[int | None] = mapped_column(SmallInteger, ForeignKey("niches.id"))
    source_topics: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=list, server_default=text("'{}'")
    )
    # NULL for YouTube, which does not provide it.
    sound_name: Mapped[str | None]
    duration_seconds: Mapped[int] = mapped_column(SmallInteger)
    published_at: Mapped[datetime]
    thumbnail_url: Mapped[str]
    language: Mapped[str | None] = mapped_column(String(10))
    availability: Mapped[VideoAvailability] = mapped_column(
        pg_enum(VideoAvailability, "video_availability"),
        default=VideoAvailability.AVAILABLE,
        server_default=VideoAvailability.AVAILABLE.value,
    )
    unavailable_since: Mapped[datetime | None]
    first_seen_batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ingestion_batches.id"))
    last_seen_batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ingestion_batches.id"))


class VideoSnapshot(Base):
    """Popularity of one video in one batch. Kept for 30 days (FR-005)."""

    __tablename__ = "video_snapshots"
    __table_args__ = (
        CheckConstraint("view_count >= 0", name="view_count"),
        Index("ix_video_snapshots_video_id_captured_at", "video_id", text("captured_at DESC")),
        Index(
            "ix_video_snapshots_batch_id_trending_score",
            "batch_id",
            text("trending_score DESC"),
            postgresql_where=text("in_catalog"),
        ),
    )

    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ingestion_batches.id", ondelete="CASCADE"), primary_key=True
    )
    video_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"), primary_key=True
    )
    captured_at: Mapped[datetime]
    view_count: Mapped[int] = mapped_column(BigInteger)
    # NULL, not 0, when the source hides the count (FR-003).
    like_count: Mapped[int | None] = mapped_column(BigInteger)
    comment_count: Mapped[int | None] = mapped_column(BigInteger)
    views_gained_24h: Mapped[int] = mapped_column(BigInteger)
    # NULL on first sighting.
    growth_pct: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    trending_score: Mapped[float] = mapped_column(Double)
    # Percentile within the batch, 0 to 1.
    trend_norm: Mapped[float] = mapped_column(REAL)
    in_catalog: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Inputs for the later ML ranker (research.md R-07).
    features: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'")
    )
