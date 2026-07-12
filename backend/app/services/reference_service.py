"""
VisionArchive AI — Reference Photo Upload Service

Kullanıcının "Dedem", "Kedim" gibi etiketli referans fotoğraflarını yükler.
Her referans fotoğrafı bir Album oluşturur — AI analizi sonraki adımda gelir.
"""
import os
import uuid
from pathlib import Path

import aiofiles
from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models.photo import Album, Photo
from app.db.models.user import User

settings = get_settings()

ALLOWED_MIME_TYPES = {
    "image/jpeg", "image/jpg", "image/png",
    "image/webp", "image/heic", "image/heif",
}
MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB


async def upload_reference_photo(
    user_id: uuid.UUID,
    label: str,
    file: UploadFile,
    db: AsyncSession,
) -> dict:
    """
    Referans fotoğrafı yükler ve Album kaydı oluşturur.

    1. Dosya tipi ve boyut doğrulama
    2. Disk'e kaydet (storage/uploads/<user_id>/references/)
    3. Album yoksa oluştur (label adıyla)
    4. Photo kaydı ekle
    5. Sonucu döndür (AI analizi ilerleyen adımlarda Celery ile yapılacak)
    """
    # Validasyon
    if file.content_type not in ALLOWED_MIME_TYPES:
        return {
            "success": False,
            "error": "invalid_file_type",
            "message": f"Desteklenen formatlar: JPEG, PNG, WebP, HEIC. Gönderilen: {file.content_type}",
        }

    content = await file.read()
    if len(content) > MAX_FILE_SIZE_BYTES:
        return {
            "success": False,
            "error": "file_too_large",
            "message": "Maksimum dosya boyutu 20 MB.",
        }

    # Kayıt dizini
    storage_root = Path(settings.local_storage_path)
    ref_dir = storage_root / str(user_id) / "references"
    ref_dir.mkdir(parents=True, exist_ok=True)

    # Benzersiz dosya adı
    ext = Path(file.filename or "photo.jpg").suffix.lower() or ".jpg"
    saved_filename = f"{uuid.uuid4().hex}{ext}"
    save_path = ref_dir / saved_filename

    async with aiofiles.open(save_path, "wb") as f:
        await f.write(content)

    # Albüm bul veya oluştur
    slug = label.lower().replace(" ", "-")[:255]
    stmt = select(Album).where(
        Album.user_id == user_id,
        Album.slug == slug,
        Album.deleted_at.is_(None),
    )
    result = await db.execute(stmt)
    album = result.scalar_one_or_none()

    if not album:
        album = Album(
            user_id=user_id,
            name=label,
            slug=slug,
            description=f"'{label}' referans fotoğrafları",
            photo_count=0,
        )
        db.add(album)
        await db.flush()

    # Photo kaydı
    relative_path = str(save_path.relative_to(storage_root))
    photo = Photo(
        user_id=user_id,
        album_id=album.id,
        filename=saved_filename,
        original_filename=file.filename or saved_filename,
        mime_type=file.content_type,
        file_size_bytes=len(content),
        storage_path=relative_path,
        drive_sync_status="synced",  # Local upload — no Drive sync needed
    )
    db.add(photo)

    # Album foto sayacını artır
    album.photo_count = (album.photo_count or 0) + 1

    # Kullanıcı storage sayacını güncelle
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    if user:
        user.storage_used_bytes = (user.storage_used_bytes or 0) + len(content)

    await db.commit()
    await db.refresh(photo)

    return {
        "success": True,
        "photo_id": str(photo.id),
        "album_id": str(album.id),
        "album_name": album.name,
        "filename": saved_filename,
        "file_size_bytes": len(content),
        "message": f"'{label}' için referans fotoğrafı yüklendi.",
    }
