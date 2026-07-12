"""
VisionArchive AI — Drive Sync Celery Task

Google Drive'dan fotoğraf indirme ve senkronizasyon worker'ı.
Task başladığında DB'deki CeleryTask kaydını progress ile günceller.

NOT: Bu şu an bir STUB implementasyon.
     Google Drive API entegrasyonu bir sonraki sprint'te eklenecek.
     Şu an progress simülasyonu yapıyor — gerçek sync'in yapısını gösterir.
"""
import time
import uuid

from celery import Task
from celery.utils.log import get_task_logger
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.workers.celery_app import celery_app

logger = get_task_logger(__name__)
settings = get_settings()


def _get_sync_session() -> Session:
    """
    Celery worker'ları için senkron DB session (asyncio desteklenmiyor).
    NullPool — her task için yeni connection açar, hemen kapatır.
    """
    from sqlalchemy.pool import NullPool
    engine = create_engine(
        settings.database_url,  # sync URL (postgresql://)
        poolclass=NullPool,
    )
    return Session(engine)


@celery_app.task(
    bind=True,
    name="app.workers.tasks.drive_sync.sync_user_drive",
    max_retries=3,
    default_retry_delay=60,
    soft_time_limit=3600,  # 1 saat soft limit
    time_limit=3900,       # 1 saat 5 dk hard limit
)
def sync_user_drive(self: Task, user_id: str, task_db_id: str):
    """
    Kullanıcının Google Drive'ını senkronize eder.

    Adımlar:
    1. Kullanıcının Google credential'ını al
    2. Drive API'yi çağır → dosya listesi al
    3. Yeni/değişmiş fotoğrafları indir
    4. Her N fotoğrafta DB'deki progress'i güncelle
    5. Tamamlandığında ai_analysis task'ını tetikle

    Bu stub versiyonu gerçek akışı simüle ediyor.
    """
    task_uuid = uuid.UUID(task_db_id)

    with _get_sync_session() as db:
        from app.db.models.task import CeleryTask
        task_record = db.get(CeleryTask, task_uuid)

        if not task_record:
            logger.error(f"CeleryTask bulunamadı: {task_db_id}")
            return

        try:
            # Task başladı
            task_record.status = "running"
            task_record.celery_task_id = self.request.id
            db.commit()

            # === STUB: Gerçek Drive sync akışını simüle eder ===
            # Gerçek implementasyonda burası:
            #   credentials = GoogleCredential.token_data
            #   service = build('drive', 'v3', credentials=creds)
            #   results = service.files().list(...).execute()
            #   for file in results['files']:
            #       download_and_save(file)
            #       update_progress(...)

            TOTAL_SIMULATED = 100  # Gerçekte Drive dosya sayısı
            task_record.total_count = TOTAL_SIMULATED

            for i in range(0, TOTAL_SIMULATED + 1, 5):
                time.sleep(2)  # Gerçekte: download süresini simüle eder

                task_record.processed_count = i
                task_record.progress_pct = (i / TOTAL_SIMULATED) * 100
                db.commit()

                logger.info(
                    f"Drive sync progress: {i}/{TOTAL_SIMULATED} "
                    f"({task_record.progress_pct:.1f}%) user={user_id}"
                )

            # Tamamlandı
            task_record.status = "success"
            task_record.progress_pct = 100.0
            task_record.result_summary = f"{TOTAL_SIMULATED} fotoğraf başarıyla senkronize edildi."
            db.commit()

            logger.info(f"Drive sync tamamlandı: user={user_id}")

        except Exception as exc:
            logger.error(f"Drive sync hatası: {exc}", exc_info=True)
            task_record.status = "failure"
            task_record.error_msg = str(exc)
            db.commit()
            raise self.retry(exc=exc)


@celery_app.task(name="app.workers.tasks.drive_sync.sync_all_users_drives")
def sync_all_users_drives():
    """
    Beat schedule ile her 5 dakikada tetiklenen periyodik görev.
    Tüm aktif Google credential'ları olan kullanıcılar için sync başlatır.
    """
    with _get_sync_session() as db:
        from app.db.models.user import GoogleCredential
        result = db.execute(
            select(GoogleCredential).where(GoogleCredential.is_valid == True)  # noqa: E712
        )
        credentials = result.scalars().all()

        dispatched = 0
        for cred in credentials:
            from app.db.models.task import CeleryTask
            # Zaten aktif bir sync var mı?
            existing = db.execute(
                select(CeleryTask).where(
                    CeleryTask.user_id == cred.user_id,
                    CeleryTask.task_type == "drive_sync",
                    CeleryTask.status.in_(["pending", "running"]),
                )
            ).scalar_one_or_none()

            if not existing:
                new_task = CeleryTask(
                    user_id=cred.user_id,
                    task_type="drive_sync",
                    status="pending",
                )
                db.add(new_task)
                db.flush()
                sync_user_drive.delay(str(cred.user_id), str(new_task.id))
                dispatched += 1

        db.commit()
        logger.info(f"Periyodik drive sync: {dispatched} kullanıcı için başlatıldı.")
