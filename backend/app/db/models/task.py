"""
VisionArchive AI — CeleryTask Model

Tracks async Celery job progress so the frontend can poll for real-time
status without connecting directly to Redis/Flower.

Strategy:
- Task is created BEFORE dispatching to Celery (status=pending)
- Worker updates progress_pct and processed_count during execution
- Frontend polls GET /api/v1/tasks/{task_id} every 3 seconds
"""
import uuid

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CeleryTask(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Represents a long-running background task (Drive sync, AI analysis).

    Status flow:
        pending → running → success
                          → failure (with error_msg)
                          → revoked (cancelled by user)
    """
    __tablename__ = "celery_tasks"

    # --- Ownership ---
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # --- Task Identity ---
    task_type: Mapped[str] = mapped_column(
        String(50), nullable=False,
        comment="drive_sync | ai_analysis | reference_upload"
    )
    celery_task_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True, index=True,
        comment="Celery AsyncResult ID for direct broker lookup"
    )

    # --- Status ---
    status: Mapped[str] = mapped_column(
        String(20), default="pending", nullable=False, index=True,
        comment="pending | running | success | failure | revoked"
    )
    progress_pct: Mapped[float] = mapped_column(
        Float, default=0.0, nullable=False,
        comment="0.0 to 100.0 — displayed on AI Processing bar"
    )
    processed_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False,
        comment="Number of items processed so far"
    )
    total_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False,
        comment="Total items to process (0 = unknown)"
    )

    # --- Result / Error ---
    result_summary: Mapped[str | None] = mapped_column(
        Text, nullable=True,
        comment="Human-readable completion message"
    )
    error_msg: Mapped[str | None] = mapped_column(
        Text, nullable=True,
        comment="Error detail on failure — not exposed to end users"
    )

    # --- Relationships ---
    user: Mapped["User"] = relationship("User")  # type: ignore[name-defined]

    def __repr__(self) -> str:
        return (
            f"<CeleryTask id={self.id} type={self.task_type} "
            f"status={self.status} progress={self.progress_pct:.1f}%>"
        )
