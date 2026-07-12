"""
VisionArchive AI — Model Registry

Import all models here so Alembic's `env.py` can discover them
via `Base.metadata` for auto-generated migrations.

Usage in alembic/env.py:
    from app.db.models import *   # noqa — registers all models
    target_metadata = Base.metadata
"""
from app.db.base import Base  # noqa — Base must be imported first
from app.db.models.user import GoogleCredential, OAuthAccount, User  # noqa
from app.db.models.photo import Album, Photo  # noqa
from app.db.models.audit import AuditLog  # noqa
from app.db.models.task import CeleryTask  # noqa

__all__ = [
    "Base",
    "User",
    "OAuthAccount",
    "GoogleCredential",
    "Album",
    "Photo",
    "AuditLog",
    "CeleryTask",
]
