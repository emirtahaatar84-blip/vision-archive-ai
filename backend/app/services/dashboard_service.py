"""
VisionArchive AI — Dashboard Service

Dashboard için gerekli tüm aggregation sorgularını barındırır.
Tüm sorgular user_id ile filtrelenir — multi-tenancy garantisi.
"""
import uuid
from typing import Any

from sqlalchemy import func, select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.photo import Album, Photo
from app.db.models.task import CeleryTask
from app.db.models.user import User


async def get_dashboard_stats(user_id: uuid.UUID, db: AsyncSession) -> dict[str, Any]:
    """
    Ana dashboard istatistikleri — Welcome banner'daki sayaçlar için.
    Returns: photos_analyzed, people_recognized, objects_identified, collections_count
    """
    # Toplam fotoğraf sayısı
    photo_count_result = await db.execute(
        select(func.count(Photo.id)).where(
            Photo.user_id == user_id,
            Photo.deleted_at.is_(None),
        )
    )
    total_photos = photo_count_result.scalar_one() or 0

    # AI işlenmiş fotoğraflar
    ai_processed_result = await db.execute(
        select(func.count(Photo.id)).where(
            Photo.user_id == user_id,
            Photo.ai_processed == True,  # noqa: E712
            Photo.deleted_at.is_(None),
        )
    )
    ai_processed = ai_processed_result.scalar_one() or 0

    # Koleksiyon (album) sayısı
    album_count_result = await db.execute(
        select(func.count(Album.id)).where(
            Album.user_id == user_id,
            Album.deleted_at.is_(None),
        )
    )
    total_albums = album_count_result.scalar_one() or 0

    # Storage kullanımı (user tablosundan)
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    storage_bytes = user.storage_used_bytes if user else 0

    return {
        "photos_analyzed": total_photos,
        "ai_processed": ai_processed,
        "people_recognized": 0,       # Gelecekte face-recognition verisinden gelecek
        "objects_identified": 0,      # Gelecekte AI tag aggregation'dan gelecek
        "collections_count": total_albums,
        "storage_used_bytes": storage_bytes,
        "storage_used_gb": round(storage_bytes / (1024 ** 3), 2),
    }


async def get_recent_collections(
    user_id: uuid.UUID,
    db: AsyncSession,
    limit: int = 6,
) -> list[dict[str, Any]]:
    """En son güncellenen N koleksiyonu döndürür — collection card'ları için."""
    result = await db.execute(
        select(Album)
        .where(Album.user_id == user_id, Album.deleted_at.is_(None))
        .order_by(desc(Album.updated_at))
        .limit(limit)
    )
    albums = result.scalars().all()

    return [
        {
            "id": str(a.id),
            "name": a.name,
            "photo_count": a.photo_count,
            "cover_photo_id": str(a.cover_photo_id) if a.cover_photo_id else None,
            "cover_url": None,  # Thumbnail servisi eklenince doldurulacak
            "updated_at": a.updated_at.isoformat() if a.updated_at else None,
        }
        for a in albums
    ]


async def get_recent_activity(
    user_id: uuid.UUID,
    db: AsyncSession,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Son N CeleryTask kaydını aktivite akışı olarak döndürür."""
    result = await db.execute(
        select(CeleryTask)
        .where(CeleryTask.user_id == user_id)
        .order_by(desc(CeleryTask.created_at))
        .limit(limit)
    )
    tasks = result.scalars().all()

    type_labels = {
        "drive_sync": "Google Drive Sync",
        "ai_analysis": "AI Photo Analysis",
        "reference_upload": "Reference Photo Upload",
    }

    return [
        {
            "id": str(t.id),
            "task_type": t.task_type,
            "label": type_labels.get(t.task_type, t.task_type),
            "status": t.status,
            "result_summary": t.result_summary,
            "processed_count": t.processed_count,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t in tasks
    ]


async def get_active_task(
    user_id: uuid.UUID,
    db: AsyncSession,
) -> dict[str, Any] | None:
    """
    Çalışan veya pending Celery task varsa döndürür.
    AI Processing progress bar için polling endpoint'i kullanır.
    """
    result = await db.execute(
        select(CeleryTask)
        .where(
            CeleryTask.user_id == user_id,
            CeleryTask.status.in_(["pending", "running"]),
        )
        .order_by(desc(CeleryTask.created_at))
        .limit(1)
    )
    task = result.scalar_one_or_none()

    if not task:
        return None

    return {
        "id": str(task.id),
        "task_type": task.task_type,
        "status": task.status,
        "progress_pct": task.progress_pct,
        "processed_count": task.processed_count,
        "total_count": task.total_count,
        "celery_task_id": task.celery_task_id,
    }
