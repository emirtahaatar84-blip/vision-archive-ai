"""
VisionArchive AI — Photo & Album Models

Core domain entities for photo management. Designed for:
- Multi-tenancy: every row has user_id (FK + index)
- AI metadata storage: JSONB columns for flexible Gemini output
- Google Drive sync: stores Drive file IDs for bidirectional sync
"""
import uuid
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Album(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """
    A collection of photos owned by a single user (tenant).
    Albums can be synced from a Google Drive folder.
    """
    __tablename__ = "albums"
    __table_args__ = (
        Index("ix_albums_user_id", "user_id"),        # Filter by tenant
        Index("ix_albums_user_slug", "user_id", "slug", unique=True),  # Unique per tenant
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_photo_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    photo_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Google Drive sync metadata
    drive_folder_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    last_synced_at: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # --- Relationships ---
    user: Mapped["User"] = relationship(back_populates="albums")  # type: ignore[name-defined]
    photos: Mapped[list["Photo"]] = relationship(
        back_populates="album",
        foreign_keys="Photo.album_id",
        lazy="select",
    )

    def __repr__(self) -> str:
        return f"<Album id={self.id} name={self.name!r} user_id={self.user_id}>"


class Photo(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """
    Represents a single photo asset owned by a user.

    AI Metadata Strategy:
    - `ai_tags`: flat list of string tags (["sunset", "beach"]) — indexed via GIN
    - `ai_analysis`: full Gemini response as JSONB — flexible, no schema migration needed
    - `ai_embeddings_id`: references a vector store (pgvector table) for similarity search

    Storage Strategy:
    - `storage_path`: relative path in local/GCS backend
    - `drive_file_id`: Google Drive file ID for sync operations
    - `thumbnail_path`: pre-generated thumbnail for fast gallery rendering
    """
    __tablename__ = "photos"
    __table_args__ = (
        Index("ix_photos_user_id", "user_id"),                      # Tenant isolation
        Index("ix_photos_user_album", "user_id", "album_id"),       # Album view
        Index("ix_photos_ai_tags_gin", "ai_tags", postgresql_using="gin"),  # Tag search
        Index("ix_photos_drive_file", "drive_file_id"),             # Drive sync lookup
        Index("ix_photos_taken_at", "taken_at"),                    # Date range queries
        CheckConstraint("file_size_bytes > 0", name="ck_photos_file_size_positive"),
    )

    # --- Ownership (Multi-tenancy) ---
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    album_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("albums.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # --- File Metadata ---
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(500), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # --- Storage Paths ---
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    thumbnail_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    optimized_path: Mapped[str | None] = mapped_column(
        Text, nullable=True,
        comment="WEBP-optimized version used for AI inference (token efficiency)"
    )

    # --- Google Drive Sync ---
    drive_file_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    drive_parent_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    drive_md5: Mapped[str | None] = mapped_column(String(64), nullable=True)
    drive_sync_status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False,
        comment="pending | synced | conflict | error"
    )

    # --- EXIF / Camera Metadata ---
    taken_at: Mapped[str | None] = mapped_column(String(50), nullable=True)
    camera_make: Mapped[str | None] = mapped_column(String(100), nullable=True)
    camera_model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    focal_length: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    aperture: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    iso: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)

    # --- AI Analysis (Gemini 1.5 Flash) ---
    ai_processed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    ai_tags: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True,
        comment="Flat string tags extracted by Gemini — GIN indexed for fast search"
    )
    ai_caption: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_analysis: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True,
        comment="Full structured Gemini response — flexible schema for future AI fields"
    )
    ai_embeddings_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True,
        comment="FK to pgvector embeddings table — used for semantic similarity search"
    )
    ai_tokens_used: Mapped[int | None] = mapped_column(
        Integer, nullable=True,
        comment="Track token consumption per photo for cost monitoring"
    )

    # --- Relationships ---
    user: Mapped["User"] = relationship(back_populates="photos")  # type: ignore[name-defined]
    album: Mapped["Album | None"] = relationship(
        back_populates="photos",
        foreign_keys=[album_id],
    )

    def __repr__(self) -> str:
        return f"<Photo id={self.id} filename={self.filename!r} user_id={self.user_id}>"
