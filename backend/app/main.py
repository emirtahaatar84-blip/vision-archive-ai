"""
VisionArchive AI — FastAPI Application Entry Point
"""
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings

settings = get_settings()
logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup/shutdown lifecycle."""
    logger.info("VisionArchive AI starting up", env=settings.app_env, version=settings.app_version)
    yield
    logger.info("VisionArchive AI shutting down")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="AI-powered photo management SaaS with Google Drive integration",
    docs_url="/api/docs" if not settings.is_production else None,  # Hide docs in prod
    redoc_url="/api/redoc" if not settings.is_production else None,
    lifespan=lifespan,
)

# --- CORS Middleware ---
allowed_origins = list(settings.allowed_origins)
for dev_origin in ["http://localhost:5500", "http://127.0.0.1:5500", "http://localhost:3000", "http://127.0.0.1:3000"]:
    if dev_origin not in allowed_origins:
        allowed_origins.append(dev_origin)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Health Check ---
@app.get("/health", tags=["System"])
async def health_check():
    return {"status": "healthy", "version": settings.app_version, "env": settings.app_env}


# --- API Routers ---
from app.api.v1 import auth, dashboard, drive, reference, tasks

app.include_router(auth.router, prefix="/api/v1/auth", tags=["Auth"])
app.include_router(dashboard.router, prefix="/api/v1/dashboard", tags=["Dashboard"])
app.include_router(drive.router, prefix="/api/v1/drive", tags=["Google Drive"])
app.include_router(reference.router, prefix="/api/v1/reference", tags=["Reference Photos"])
app.include_router(tasks.router, prefix="/api/v1/tasks", tags=["Tasks"])

