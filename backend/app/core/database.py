"""
VisionArchive AI — SQLAlchemy 2.0 Async Database Engine & Session Factory
"""
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

settings = get_settings()

# --- Engine -----------------------------------------------------------------
# NullPool is used for Celery workers to avoid shared connections across
# processes. FastAPI uses the default async pool.
engine: AsyncEngine = create_async_engine(
    settings.async_database_url,
    echo=settings.db_echo,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_pre_ping=True,   # Detect stale connections automatically
)

# --- Session Factory --------------------------------------------------------
AsyncSessionFactory: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,  # Avoids lazy-loading errors after commit
    autoflush=False,
)


async def get_db_session() -> AsyncSession:
    """
    FastAPI dependency that yields an async DB session per request.
    Usage: session: AsyncSession = Depends(get_db_session)
    """
    async with AsyncSessionFactory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
