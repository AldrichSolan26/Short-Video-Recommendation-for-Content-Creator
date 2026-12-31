"""Trend tables (data-model.md §4)."""

import uuid
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Double,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, pg_enum


class TrendKind(StrEnum):
    TOPIC = "topic"
    HASHTAG = "hashtag"
    SOUND = "sound"


class TrendLabel(StrEnum):
    NEW = "new"
    RISING = "rising"
    FALLING = "falling"


class Trend(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A topic, hashtag or sound that is followed from batch to batch."""

    __tablename__ = "trends"
    __table_args__ = (UniqueConstraint("kind", "key"),)

    kind: Mapped[TrendKind] = mapped_column(pg_enum(TrendKind, "trend_kind"))
    # Niche slug, hashtag text or normalised sound name, depending on `kind`.
    key: Mapped[str] = mapped_column(String(140))
    display_name: Mapped[str] = mapped_column(String(140))
    # Set only for `topic` trends.
    topic_niche_id: Mapped[int | None] = mapped_column(SmallInteger, ForeignKey("niches.id"))
    first_seen_batch_id: Mapped[uuid.UUID]


class TrendSnapshot(Base):
    """One trend in one batch and niche scope. Kept for 30 days."""

    __tablename__ = "trend_snapshots"
    __table_args__ = (
        # NULLS NOT DISTINCT: the "all niches" scope (NULL) may also appear only once.
        UniqueConstraint("batch_id", "trend_id", "niche_id", postgresql_nulls_not_distinct=True),
        # data-model.md also lists `kind` here, but that column belongs to `trends`.
        Index("ix_trend_snapshots_batch_id_niche_id_rank", "batch_id", "niche_id", "rank"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ingestion_batches.id", ondelete="CASCADE")
    )
    trend_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("trends.id", ondelete="CASCADE"))
    # NULL = all niches.
    niche_id: Mapped[int | None] = mapped_column(SmallInteger)
    # Sum of `views_gained_24h` of the trend's videos.
    daily_popularity: Mapped[int] = mapped_column(BigInteger)
    video_count: Mapped[int]
    # Popularity with 7-day decay (research.md R-13).
    ranking_score: Mapped[float] = mapped_column(Double)
    # Starts at 1 within each batch, scope and kind.
    rank: Mapped[int]
    # Compared with the previous successful batch (FR-022).
    label: Mapped[TrendLabel] = mapped_column(pg_enum(TrendLabel, "trend_label"))
    # Both NULL when the label is `new`.
    previous_popularity: Mapped[int | None] = mapped_column(BigInteger)
    change_pct: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))
    # At most 20, best `trending_score` first.
    top_video_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(Uuid), default=list, server_default=text("'{}'")
    )
