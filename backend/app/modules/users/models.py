"""Chosen niches and the account deletion audit log (data-model.md §2 and §3)."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, LargeBinary, SmallInteger, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin


class UserNiche(CreatedAtMixin, Base):
    """A niche chosen by a creator. Kept when recommendations are reset (FR-027).

    The service layer allows only selectable niches, at most 8 per user.
    """

    __tablename__ = "user_niches"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    niche_id: Mapped[int] = mapped_column(SmallInteger, ForeignKey("niches.id"), primary_key=True)


class AccountDeletionLog(Base):
    """Proof that an account was deleted, without personal data (FR-031)."""

    __tablename__ = "account_deletion_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # Salted SHA-256 of the user ID. Deliberately not a foreign key: the user is gone.
    user_hash: Mapped[bytes] = mapped_column(LargeBinary)
    deleted_at: Mapped[datetime] = mapped_column(server_default=func.now())
