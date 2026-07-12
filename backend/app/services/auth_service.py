"""
VisionArchive AI — Auth Service

JWT token üretme/doğrulama ve Google OAuth kullanıcı upsert işlemleri.
"""
import uuid
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models.user import GoogleCredential, OAuthAccount, User

settings = get_settings()

# ─── JWT ─────────────────────────────────────────────────────────────────────

def create_access_token(user_id: uuid.UUID) -> str:
    """HS256 signed JWT — expires in jwt_access_token_expire_minutes."""
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.jwt_access_token_expire_minutes
    )
    payload = {
        "sub": str(user_id),
        "exp": expire,
        "type": "access",
    }
    return jwt.encode(payload, settings.app_secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token(user_id: uuid.UUID) -> str:
    """Long-lived refresh token — expires in jwt_refresh_token_expire_days."""
    expire = datetime.now(timezone.utc) + timedelta(
        days=settings.jwt_refresh_token_expire_days
    )
    payload = {
        "sub": str(user_id),
        "exp": expire,
        "type": "refresh",
    }
    return jwt.encode(payload, settings.app_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    """
    Decode and verify JWT. Raises JWTError on invalid/expired token.
    Caller should wrap in try/except JWTError.
    """
    return jwt.decode(token, settings.app_secret_key, algorithms=[settings.jwt_algorithm])


# ─── Google OAuth User Upsert ────────────────────────────────────────────────

async def get_or_create_user_from_google(
    google_user_info: dict,
    token_data: dict,
    db: AsyncSession,
) -> User:
    """
    Upsert user from Google OAuth callback.

    Flow:
      1. Check if OAuthAccount row exists for this google sub
      2. If yes → return linked User
      3. If no → check if User with same email exists (link accounts)
      4. If no → create new User + OAuthAccount + GoogleCredential
    """
    google_sub = google_user_info["sub"]
    email = google_user_info.get("email", "")
    display_name = google_user_info.get("name")
    avatar_url = google_user_info.get("picture")

    # 1. Existing OAuth account?
    stmt = select(OAuthAccount).where(
        OAuthAccount.provider == "google",
        OAuthAccount.provider_account_id == google_sub,
    )
    result = await db.execute(stmt)
    oauth_account = result.scalar_one_or_none()

    if oauth_account:
        # Fetch linked user
        user = await db.get(User, oauth_account.user_id)
    else:
        # 3. Email already in system?
        stmt = select(User).where(User.email == email)
        result = await db.execute(stmt)
        user = result.scalar_one_or_none()

        if not user:
            # 4. Create fresh user
            user = User(
                email=email,
                display_name=display_name,
                avatar_url=avatar_url,
                is_active=True,
                is_verified=True,  # Google verified the email
                email_verified_at=datetime.now(timezone.utc),
            )
            db.add(user)
            await db.flush()  # Get user.id before insert

        # Create OAuth linkage
        oauth_account = OAuthAccount(
            user_id=user.id,
            provider="google",
            provider_account_id=google_sub,
            provider_email=email,
        )
        db.add(oauth_account)

    # Always update Google credentials (refresh token may rotate)
    stmt = select(GoogleCredential).where(GoogleCredential.user_id == user.id)
    result = await db.execute(stmt)
    cred = result.scalar_one_or_none()

    if cred:
        cred.token_data = token_data
        cred.is_valid = True
    else:
        cred = GoogleCredential(
            user_id=user.id,
            google_email=email,
            google_user_id=google_sub,
            token_data=token_data,
        )
        db.add(cred)

    # Update profile info
    if display_name and not user.display_name:
        user.display_name = display_name
    if avatar_url and not user.avatar_url:
        user.avatar_url = avatar_url

    await db.commit()
    await db.refresh(user)
    return user
