"""
VisionArchive AI — Google Drive API Router
"""
from fastapi import APIRouter

from app.api.deps import CurrentUserDep, DbDep
from app.services.drive_service import initiate_drive_sync

router = APIRouter()


@router.post("/sync", summary="Google Drive senkronizasyonu başlat")
async def drive_sync(current_user: CurrentUserDep, db: DbDep):
    """
    Google Drive'dan fotoğrafları çekme işlemini başlatır.
    Kullanıcının geçerli Google credential'ı olmalı (Google ile giriş yapmış olmalı).
    Returns: { task_id, message } — frontend bu task_id ile progress'i takip eder.
    """
    result = await initiate_drive_sync(current_user.id, db)
    return result
