"""
VisionArchive AI — Drive Sync Service

Google Drive senkronizasyonunu Celery'e devreder.
Senkronizasyon başlatmak için kullanıcının geçerli bir GoogleCredential'a ihtiyacı var.
"""
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.task import CeleryTask
from app.db.models.user import GoogleCredential


async def initiate_drive_sync(user_id: uuid.UUID, db: AsyncSession) -> dict:
    """
    Google Drive sync işlemini başlatır.

    1. Kullanıcının Google credential'ı var mı kontrol eder
    2. DB'ye CeleryTask kaydı oluşturur (status=pending)
    3. Celery'e task gönderir (task_id CeleryTask'a yazılır)
    4. Frontend'e task_id döner → polling için

    Not: Celery import'u lazy yapılıyor — import sırası sorunlarını önlemek için.
    """
    # Geçerli Google credential var mı?
    result = await db.execute(
        select(GoogleCredential).where(
            GoogleCredential.user_id == user_id,
            GoogleCredential.is_valid == True,  # noqa: E712
        )
    )
    credential = result.scalar_one_or_none()

    if not credential:
        return {
            "success": False,
            "error": "no_google_credentials",
            "message": "Google hesabınızı bağlamak için önce Google ile giriş yapın.",
        }

    # DB'ye task kaydı oluştur
    task_record = CeleryTask(
        user_id=user_id,
        task_type="drive_sync",
        status="pending",
        progress_pct=0.0,
    )
    db.add(task_record)
    await db.flush()  # task_record.id oluşsun

    # Celery task'ı gönder (lazy import)
    try:
        from app.workers.tasks.drive_sync import sync_user_drive
        celery_result = sync_user_drive.delay(
            str(user_id),
            str(task_record.id),
        )
        task_record.celery_task_id = celery_result.id
        task_record.status = "running"
    except Exception as e:
        # Celery erişilemiyorsa bile task kaydı kalır — debug için
        task_record.status = "pending"
        task_record.error_msg = f"Celery dispatch failed: {str(e)}"

    await db.commit()

    return {
        "success": True,
        "task_id": str(task_record.id),
        "celery_task_id": task_record.celery_task_id,
        "message": "Google Drive senkronizasyonu başlatıldı.",
    }
