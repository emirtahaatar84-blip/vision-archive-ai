"""
VisionArchive AI — Tasks Router

Celery task progress polling için endpoint'ler.
Frontend'in AI Processing bar'ı her 3 saniyede /api/v1/tasks/{task_id} çeker.
"""
import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select, desc

from app.api.deps import CurrentUserDep, DbDep
from app.db.models.task import CeleryTask

router = APIRouter()


@router.get("/active", summary="Aktif task listesi")
async def list_active_tasks(current_user: CurrentUserDep, db: DbDep):
    """Kullanıcının tüm aktif (pending/running) task'larını döndürür."""
    result = await db.execute(
        select(CeleryTask).where(
            CeleryTask.user_id == current_user.id,
            CeleryTask.status.in_(["pending", "running"]),
        ).order_by(desc(CeleryTask.created_at))
    )
    tasks = result.scalars().all()
    return {
        "tasks": [_serialize_task(t) for t in tasks],
        "count": len(tasks),
    }


@router.get("/{task_id}", summary="Task durumu ve progress")
async def get_task_status(
    task_id: uuid.UUID,
    current_user: CurrentUserDep,
    db: DbDep,
):
    """
    Belirli bir task'ın güncel durumunu döndürür.
    Frontend her 3 saniyede bu endpoint'i polling yaparak progress bar'ı günceller.
    Task tamamlandığında status='success' veya status='failure' döner.
    """
    task = await db.get(CeleryTask, task_id)

    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task bulunamadı.",
        )

    # Multi-tenant güvenlik — başka kullanıcının task'ına erişim engeli
    if task.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bu task'a erişim yetkiniz yok.",
        )

    return _serialize_task(task)


def _serialize_task(task: CeleryTask) -> dict:
    return {
        "id": str(task.id),
        "task_type": task.task_type,
        "celery_task_id": task.celery_task_id,
        "status": task.status,
        "progress_pct": task.progress_pct,
        "processed_count": task.processed_count,
        "total_count": task.total_count,
        "result_summary": task.result_summary,
        "error_msg": task.error_msg if task.status == "failure" else None,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "updated_at": task.updated_at.isoformat() if task.updated_at else None,
    }
