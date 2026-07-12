"""
VisionArchive AI — SQLAlchemy Declarative Base & Shared Mixins

All models inherit from `Base`. Mixins provide reusable columns to
avoid duplication and enforce consistency across the schema.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """
    Project-wide declarative base.
    Every model file must import and extend this class.
    """
    pass


# ---------------------------------------------------------------------------
# Mixins — composable column sets shared across models
# ---------------------------------------------------------------------------

class UUIDPrimaryKeyMixin:
    """
    Uses UUID v4 as primary key instead of sequential integers.
    Rationale: Prevents enumeration attacks and is safe for distributed inserts.
    """
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )


class TimestampMixin:
    """
    Adds server-side auto-managed created_at / updated_at timestamps.
    Uses timezone-aware UTC datetimes for correctness across deployments.
    """
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class SoftDeleteMixin:
    """
    Marks rows as deleted without physically removing them.
    Use with repository-layer filters: `WHERE deleted_at IS NULL`.
    """
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
        index=True,  # Index for fast "active records" queries
    )

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    def soft_delete(self) -> None:
        self.deleted_at = datetime.now(tz=timezone.utc)
