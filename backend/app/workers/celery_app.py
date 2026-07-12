"""
VisionArchive AI — Celery Worker Configuration

Async task queue for AI processing and Drive sync operations.
Workers are intentionally separated from the FastAPI process to:
  1. Prevent long AI calls from blocking API response times
  2. Allow independent horizontal scaling of worker nodes
  3. Enable retries with exponential backoff on failures
"""
from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "visionarchive",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.workers.tasks.ai_analysis",
        "app.workers.tasks.drive_sync",
    ],
)

celery_app.conf.update(
    # --- Serialization ---
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,

    # --- Task Behavior ---
    task_acks_late=True,                # Ack only after success — prevents message loss
    task_reject_on_worker_lost=True,    # Re-queue on worker crash
    worker_prefetch_multiplier=1,       # One task at a time per worker (AI tasks are heavy)

    # --- Retry Policy (default for all tasks) ---
    task_max_retries=3,
    task_default_retry_delay=60,        # 60 seconds between retries

    # --- Result Expiry ---
    result_expires=3600,               # 1 hour — results not stored long-term

    # --- Rate Limits (protect Gemini API quota) ---
    task_annotations={
        "app.workers.tasks.ai_analysis.analyze_photo": {
            "rate_limit": "30/m",      # Max 30 Gemini calls per minute per worker
        }
    },

    # --- Beat Schedule (periodic tasks) ---
    beat_schedule={
        "drive-sync-all-users": {
            "task": "app.workers.tasks.drive_sync.sync_all_users_drives",
            "schedule": 300.0,          # Every 5 minutes
        },
    },
)
