"""Alembic migrations environment — async PostgreSQL setup."""
import asyncio
import sys
import os
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

# -----------------------------------------------------------------------
# Path & .env fix
# Alembic çalışma dizini (backend/) ile .env dosyasının yeri (proje kökü)
# farklı olabileceği için her ikisini de path'e ekliyoruz.
# -----------------------------------------------------------------------
BACKEND_DIR = Path(__file__).resolve().parent.parent      # .../aifoto/backend
PROJECT_ROOT = BACKEND_DIR.parent                          # .../aifoto

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# .env dosyasını proje kökünden oku
os.environ.setdefault("ENV_FILE", str(PROJECT_ROOT / ".env"))

# pydantic-settings env_file path'ini override et
from pydantic_settings import SettingsConfigDict  # noqa
import app.core.config as _cfg_module
# Dinamik olarak env_file yolunu güncelle
_cfg_module.Settings.model_config = SettingsConfigDict(
    env_file=str(PROJECT_ROOT / ".env"),
    env_file_encoding="utf-8",
    case_sensitive=False,
    extra="ignore",
)

# Import model registry so Alembic sees all table definitions
from app.db.models import Base  # noqa — registers all models
from app.core.config import get_settings

config = context.config
settings = get_settings()

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.async_database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    engine = create_async_engine(settings.async_database_url)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
