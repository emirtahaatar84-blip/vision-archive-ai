"""
VisionArchive AI — Reference Photo Upload Router
"""
from fastapi import APIRouter, Form, HTTPException, UploadFile, status

from app.api.deps import CurrentUserDep, DbDep
from app.services.reference_service import upload_reference_photo

router = APIRouter()


@router.post("/upload", summary="Referans fotoğraf yükle")
async def upload_reference(
    current_user: CurrentUserDep,
    db: DbDep,
    label: str = Form(..., description="Referans etiketi: 'Dedem', 'Kedim' vb."),
    file: UploadFile = Form(...),
):
    """
    Multipart form-data ile referans fotoğraf yükler.
    Body:
      - label: string (zorunlu) — "Dedem", "Kedim" vb.
      - file: image file (zorunlu) — JPEG, PNG, WebP, HEIC

    Returns: { photo_id, album_id, album_name, message }
    """
    if not label or not label.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Etiket boş bırakılamaz.",
        )

    result = await upload_reference_photo(
        user_id=current_user.id,
        label=label.strip(),
        file=file,
        db=db,
    )

    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("message", "Yükleme başarısız."),
        )

    return result


@router.get("/list", summary="Kullanıcının referans albümleri")
async def list_references(current_user: CurrentUserDep, db: DbDep):
    """
    Kullanıcının referans fotoğraf albümlerini listeler.
    New Reference modal'ındaki mevcut referanslar için.
    """
    from sqlalchemy import select, desc
    from app.db.models.photo import Album
    result = await db.execute(
        select(Album).where(
            Album.user_id == current_user.id,
            Album.deleted_at.is_(None),
        ).order_by(desc(Album.created_at))
    )
    albums = result.scalars().all()
    return {
        "references": [
            {
                "id": str(a.id),
                "name": a.name,
                "photo_count": a.photo_count,
            }
            for a in albums
        ]
    }
