"""
VisionArchive AI — Auth API Router

Google OAuth 2.0 flow + JWT token management.

Flow:
  1. Frontend → GET /api/v1/auth/google → Google login URL'i al
  2. Kullanıcı Google'da oturum açar
  3. Google → GET /api/v1/auth/google/callback?code=... → JWT token ver
  4. Frontend JWT'yi saklar (localStorage)
  5. Korunan endpointlere Authorization: Bearer <token> ile istek atar
"""
from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests
from google_auth_oauthlib.flow import Flow

from app.api.deps import CurrentUserDep, DbDep
from app.core.config import get_settings
from app.services.auth_service import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_or_create_user_from_google,
)

router = APIRouter()
settings = get_settings()

# Google OAuth scopes — Drive ve Google Photos erişimleri dahil
SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/photoslibrary.readonly",
]



def _build_flow() -> Flow:
    """Google OAuth Flow oluşturur — her istek için yeni instance."""
    return Flow.from_client_config(
        client_config={
            "web": {
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uris": [settings.google_redirect_uri],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        },
        scopes=SCOPES,
        redirect_uri=settings.google_redirect_uri,
    )


@router.get("/google", summary="Google OAuth giriş URL'ini al")
async def google_login():
    """
    Frontend bu URL'i açar → kullanıcı Google'a yönlendirilir.
    Returns: { auth_url: "https://accounts.google.com/..." }
    """
    flow = _build_flow()
    auth_url, _ = flow.authorization_url(
        access_type="offline",      # Refresh token almak için
        include_granted_scopes="true",
        prompt="consent",           # Her seferinde refresh token garantile
    )
    return {"auth_url": auth_url}


@router.get("/google/callback", summary="Google OAuth callback — token exchange")
async def google_callback(code: str, db: DbDep):
    """
    Google bu endpoint'e code parametresiyle yönlendirir.
    Token exchange yapar, kullanıcı upsert eder, JWT döner.
    Frontend buradan JWT'yi alıp localStorage'a yazar.
    """
    if not code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Authorization code eksik.",
        )

    try:
        flow = _build_flow()
        flow.fetch_token(code=code)
        credentials = flow.credentials

        # Google ID token'dan kullanıcı bilgisi al
        id_info = google_id_token.verify_oauth2_token(
            credentials.id_token,
            google_requests.Request(),
            settings.google_client_id,
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Google token doğrulama başarısız: {str(e)}",
        )

    # Kullanıcı upsert
    token_data = {
        "access_token": credentials.token,
        "refresh_token": credentials.refresh_token,
        "token_uri": credentials.token_uri,
        "scopes": list(credentials.scopes or []),
    }
    user = await get_or_create_user_from_google(id_info, token_data, db)

    # JWT üret
    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)

    # Frontend'e token ile yönlendir (hash fragment — URL'de görünmez)
    frontend_url = f"{settings.frontend_url}/index.html#access_token={access_token}&refresh_token={refresh_token}"
    return RedirectResponse(url=frontend_url)


@router.post("/refresh", summary="Access token yenile")
async def refresh_token(refresh_token: str):
    """Refresh token → yeni access token. Body: { refresh_token: "..." }"""
    from jose import JWTError
    try:
        payload = decode_token(refresh_token)
        if payload.get("type") != "refresh":
            raise JWTError("Not a refresh token")
        import uuid
        user_id = uuid.UUID(payload["sub"])
    except (JWTError, KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token geçersiz veya süresi dolmuş.",
        )

    new_access_token = create_access_token(user_id)
    return {"access_token": new_access_token, "token_type": "bearer"}


@router.get("/me", summary="Giriş yapan kullanıcı bilgisi")
async def get_me(current_user: CurrentUserDep):
    """JWT doğrulama gerektirir. Kullanıcı profil bilgisini döner."""
    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "display_name": current_user.display_name,
        "avatar_url": current_user.avatar_url,
        "plan": current_user.plan,
        "storage_used_bytes": current_user.storage_used_bytes,
        "is_verified": current_user.is_verified,
        "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
    }


@router.post("/logout", summary="Oturumu kapat")
async def logout(current_user: CurrentUserDep):
    """
    Şu an stateless JWT kullandığımız için gerçek token invalidation yok.
    Frontend localStorage'daki token'ı siler.
    İlerleyen aşamada Redis'te token blacklist eklenecek.
    """
    return {"message": "Başarıyla çıkış yapıldı."}


@router.post("/dev-login", summary="Geliştirici Girişi (Bypass)")
async def dev_login(db: DbDep):
    """
    Local testler için Google OAuth'u bypass eden geliştirici girişi.
    Her zaman geçerli bir test kullanıcısı oluşturur ve JWT döner.
    """
    from datetime import datetime, timezone
    from sqlalchemy import select
    from app.db.models.user import User

    # Test kullanıcısı var mı kontrol et
    stmt = select(User).where(User.email == "dev@visionarchive.local")
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if not user:
        # Test kullanıcısı oluştur
        user = User(
            email="dev@visionarchive.local",
            display_name="Developer Mode",
            avatar_url="https://www.gravatar.com/avatar/00000000000000000000000000000000?d=mp&f=y",
            is_active=True,
            is_verified=True,
            email_verified_at=datetime.now(timezone.utc),
        )
        db.add(user)
        await db.commit()
        await db.refresh(user)

    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }
