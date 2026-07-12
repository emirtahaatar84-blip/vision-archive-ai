"""
VisionArchive AI — Audit Log Model

Immutable audit trail for security-sensitive actions.
Essential for SaaS compliance (GDPR, SOC 2).
"""
import uuid

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class AuditLog(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Write-once audit log for all user actions.
    
    Design decisions:
    - No soft delete, no update — audit rows are immutable
    - user_id is nullable: captures unauthenticated actions (failed logins)
    - JSONB metadata for flexible per-action context
    - INET for IP address storage (supports both IPv4 and IPv6)
    """
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_user_id", "user_id"),
        Index("ix_audit_action", "action"),
        Index("ix_audit_created_at", "created_at"),
    )

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        comment="NULL for unauthenticated actions (e.g., failed login attempts)"
    )
    action: Mapped[str] = mapped_column(
        String(100), nullable=False,
        comment="e.g., user.login, photo.delete, album.share, drive.sync"
    )
    resource_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(INET, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    extra_data: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True,
        comment="Action-specific context — e.g., {old_album_id, new_album_id}"
    )
    status: Mapped[str] = mapped_column(
        String(20), default="success", nullable=False,
        comment="success | failure | error"
    )

    def __repr__(self) -> str:
        return f"<AuditLog action={self.action!r} user_id={self.user_id} status={self.status}>"
