"""Account tables: users, sign-in identities and tokens (data-model.md §2)."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, LargeBinary, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import CITEXT, ENUM
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin


class UserRole(StrEnum):
    CREATOR = "creator"
    ADMIN = "admin"


class OnboardingStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    SKIPPED = "skipped"


def _pg_enum(enum_class: type[StrEnum], name: str) -> ENUM:
    """Map to a PostgreSQL ENUM that Alembic creates, storing the values, not the member names."""
    return ENUM(
        enum_class,
        name=name,
        values_callable=lambda members: [member.value for member in members],
        create_type=False,
    )


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A creator or admin.

    The service layer ensures that every user has a password or an `AuthIdentity`.
    """

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(CITEXT(), unique=True)
    # Argon2id; NULL for Google-only accounts.
    password_hash: Mapped[str | None]
    display_name: Mapped[str | None] = mapped_column(String(60))
    role: Mapped[UserRole] = mapped_column(
        _pg_enum(UserRole, "user_role"),
        default=UserRole.CREATOR,
        server_default=UserRole.CREATOR.value,
    )
    onboarding_status: Mapped[OnboardingStatus] = mapped_column(
        _pg_enum(OnboardingStatus, "onboarding_status"),
        default=OnboardingStatus.PENDING,
        server_default=OnboardingStatus.PENDING.value,
    )
    # Both NULL until the terms are accepted (FR-030).
    terms_version: Mapped[str | None] = mapped_column(String(20))
    terms_accepted_at: Mapped[datetime | None]
    # IANA name reported by the client, for display only.
    timezone: Mapped[str | None] = mapped_column(String(64))
    email_verified_at: Mapped[datetime | None]
    # Updated at most every 5 minutes, for the admin counts (FR-032).
    last_active_at: Mapped[datetime | None]


class AuthIdentity(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """An external sign-in linked to a user."""

    __tablename__ = "auth_identities"
    __table_args__ = (UniqueConstraint("provider", "provider_subject"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(String(20))
    # The provider's stable user ID (Google `sub`).
    provider_subject: Mapped[str] = mapped_column(String(255))


class RefreshToken(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One refresh token in a rotation family.

    Reusing a revoked token revokes its whole family (research.md R-14).
    """

    __tablename__ = "refresh_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Shared by every rotation of one sign-in.
    family_id: Mapped[uuid.UUID]
    # SHA-256; the token itself is never stored.
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    # The token that took over on rotation.
    replaced_by_id: Mapped[uuid.UUID | None]


class PasswordResetToken(UUIDPrimaryKeyMixin, Base):
    """A single-use password reset token."""

    __tablename__ = "password_reset_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[bytes] = mapped_column(LargeBinary, unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
