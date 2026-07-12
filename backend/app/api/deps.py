"""
VisionArchive AI — FastAPI Dependency Injection

Tüm route'ların kullandığı ortak bağımlılıklar:
  - get_db()            → AsyncSession per-request
  - get_current_user()  → JWT doğrulama + User dön
  - require_active_user → is_active kontrolü
"""
import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.db.models.user import User
from app.services.auth_service import decode_token

# Bearer token schema — "Authorization: Bearer <token>"
_bearer = HTTPBearer(auto_error=False)

# ─── DB Dependency ───────────────────────────────────────────────────────────

DbDep = Annotated[AsyncSession, Depends(get_db_session)]


# ─── Auth Dependencies ───────────────────────────────────────────────────────

async def get_current_user(
    db: DbDep,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> User:
    """
    JWT token'ı header'dan çıkarır, doğrular ve User objesini döner.

    Raises 401 if:
      - Token header yok
      - Token imzası geçersiz
      - Token süresi dolmuş
      - User DB'de yok
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Giriş yapmanız gerekiyor.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_token(credentials.credentials)
        token_type = payload.get("type")
        if token_type != "access":
            raise JWTError("Not an access token")
        user_id = uuid.UUID(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token geçersiz veya süresi dolmuş.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Kullanıcı bulunamadı.",
        )
    return user


async def require_active_user(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Aktif olmayan (banned/deleted) kullanıcıları reddeder."""
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Hesabınız devre dışı bırakılmış.",
        )
    if current_user.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Hesabınız silinmiş.",
        )
    return current_user


# Shorthand annotated types — route fonksiyonlarında temiz kullanım için
CurrentUserDep = Annotated[User, Depends(require_active_user)]
