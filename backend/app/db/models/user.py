"""
VisionArchive AI — User Model

Core multi-tenancy anchor. Every other resource (Album, Photo, etc.)
references `User.id` to enforce tenant isolation at the database level.
"""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """
    Represents a SaaS tenant/user. Supports both email/password and
    Google OAuth sign-in (they can be linked on the same account).

    Multi-tenancy strategy: Every query in the system MUST filter by
    user_id. No cross-tenant data leakage is possible at SQL level.
    """
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", name="uq_users_email"),
    )

    # --- Identity ---
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    display_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # --- Local Auth (optional — user may be OAuth-only) ---
    hashed_password: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # --- Subscription / Plan ---
    plan: Mapped[str] = mapped_column(
        String(50), default="free", nullable=False, index=True
    )
    storage_used_bytes: Mapped[int] = mapped_column(default=0, nullable=False)

    # --- Relationships ---
    oauth_accounts: Mapped[list["OAuthAccount"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="select"
    )
    google_credentials: Mapped[list["GoogleCredential"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="select"
    )
    albums: Mapped[list["Album"]] = relationship(  # type: ignore[name-defined]
        back_populates="user", cascade="all, delete-orphan", lazy="select"
    )
    photos: Mapped[list["Photo"]] = relationship(  # type: ignore[name-defined]
        back_populates="user", cascade="all, delete-orphan", lazy="select"
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email} plan={self.plan}>"


class OAuthAccount(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Links a user to a third-party OAuth provider account.
    Allows one user to have multiple OAuth providers (Google, Apple, etc.)
    """
    __tablename__ = "oauth_accounts"
    __table_args__ = (
        UniqueConstraint("provider", "provider_account_id", name="uq_oauth_provider_account"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,  # Critical: always filter by user_id
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)        # "google", "apple"
    provider_account_id: Mapped[str] = mapped_column(String(255), nullable=False)
    provider_email: Mapped[str | None] = mapped_column(String(320), nullable=True)

    # --- Relationships ---
    user: Mapped["User"] = relationship(back_populates="oauth_accounts")

    def __repr__(self) -> str:
        return f"<OAuthAccount user_id={self.user_id} provider={self.provider}>"


class GoogleCredential(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Stores encrypted Google OAuth tokens for Drive API access.
    Tokens are scoped per user — one user may have multiple linked
    Google accounts in the future.

    SECURITY: token_data is stored as JSONB and should be encrypted
    at-rest using application-level encryption (AES-256) before insertion.
    """
    __tablename__ = "google_credentials"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,  # One active Google token per user (for MVP)
        index=True,
    )
    google_email: Mapped[str] = mapped_column(String(320), nullable=False)
    google_user_id: Mapped[str] = mapped_column(String(255), nullable=False)

    # Encrypted token blob: {access_token, refresh_token, token_uri, scopes}
    token_data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # --- Relationships ---
    user: Mapped["User"] = relationship(back_populates="google_credentials")

    def __repr__(self) -> str:
        return f"<GoogleCredential user_id={self.user_id} google_email={self.google_email}>"
