"""Niche (topic) table (data-model.md §3)."""

from sqlalchemy import SmallInteger, String, Text, text, true
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Niche(Base):
    """A topic that creators choose and videos are classified into. Seeded by migration."""

    __tablename__ = "niches"

    # Assigned by hand, never generated: the IDs are used in Redis keys and the API.
    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    search_queries: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=list, server_default=text("'{}'")
    )
    # Lower-case words and hashtags used to classify videos.
    keywords: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=list, server_default=text("'{}'")
    )
    youtube_category_ids: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=list, server_default=text("'{}'")
    )
    # Used when a niche has few videos today (research.md R-11).
    related_niche_ids: Mapped[list[int]] = mapped_column(
        ARRAY(SmallInteger), default=list, server_default=text("'{}'")
    )
    # False for `general`, which collects videos that match no niche.
    is_selectable: Mapped[bool] = mapped_column(default=True, server_default=true())
    sort_order: Mapped[int] = mapped_column(SmallInteger)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
