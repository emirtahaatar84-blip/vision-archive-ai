"""
VisionArchive AI — Dashboard API Router

Dashboard istatistikleri, koleksiyonlar ve aktivite akışı için endpoint'ler.
Tüm endpoint'ler JWT auth gerektirir.
"""
from fastapi import APIRouter, Query

from app.api.deps import CurrentUserDep, DbDep
from app.services.dashboard_service import (
    get_active_task,
    get_dashboard_stats,
    get_recent_activity,
    get_recent_collections,
)

router = APIRouter()


@router.get("/stats", summary="Dashboard istatistikleri")
async def dashboard_stats(current_user: CurrentUserDep, db: DbDep):
    """
    Welcome banner'daki sayaçlar için:
    photos_analyzed, people_recognized, objects_identified, collections_count
    """
    stats = await get_dashboard_stats(current_user.id, db)
    return stats


@router.get("/collections", summary="Son koleksiyonlar")
async def recent_collections(
    current_user: CurrentUserDep,
    db: DbDep,
    limit: int = Query(default=6, ge=1, le=20),
):
    """Collection card carousel için son N koleksiyonu döndürür."""
    collections = await get_recent_collections(current_user.id, db, limit=limit)
    return {"collections": collections, "count": len(collections)}


@router.get("/activity", summary="Son aktiviteler")
async def recent_activity(
    current_user: CurrentUserDep,
    db: DbDep,
    limit: int = Query(default=5, ge=1, le=20),
):
    """Aktivite akışı — son Celery task kayıtları."""
    activities = await get_recent_activity(current_user.id, db, limit=limit)
    return {"activities": activities}


@router.get("/active-task", summary="Aktif Celery task durumu")
async def active_task(current_user: CurrentUserDep, db: DbDep):
    """
    AI Processing progress bar için polling endpoint'i.
    Frontend 3 saniyede bir bu endpoint'e istek atar.
    Aktif task yoksa null döner.
    """
    task = await get_active_task(current_user.id, db)
    return {"task": task}
