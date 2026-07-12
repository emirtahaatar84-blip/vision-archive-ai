# VisionArchive AI

> **AI-powered photo management SaaS** with Google Drive integration and Gemini 1.5 Flash analysis.

## Quick Start (Local Dev)

```bash
# 1. Clone & enter project
cd visionarchive

# 2. Set up environment
cp .env.example .env
# Edit .env and fill in your credentials

# 3. Start infrastructure
docker compose up -d

# 4. Set up Python env
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 5. Run DB migrations
alembic upgrade head

# 6. Start API server
uvicorn app.main:app --reload --port 8000

# 7. Start Celery worker (new terminal)
celery -A app.workers.celery_app worker --loglevel=info

# 8. Start Celery Beat scheduler (new terminal)
celery -A app.workers.celery_app beat --loglevel=info
```

## Project Structure

```
visionarchive/
├── .env.example              # Environment template (commit this)
├── .gitignore                # Blocks .env, credentials, uploads
├── docker-compose.yml        # PostgreSQL + Redis + pgAdmin
├── db/
│   └── init.sql              # DB extensions + roles (auto-run by Docker)
│
├── backend/
│   ├── requirements.txt      # Python dependencies
│   ├── alembic/
│   │   └── env.py            # Async migration runner
│   └── app/
│       ├── main.py           # FastAPI app entry point
│       ├── core/
│       │   ├── config.py     # Pydantic settings (all env vars)
│       │   └── database.py   # Async SQLAlchemy engine + session factory
│       ├── db/
│       │   ├── base.py       # DeclarativeBase + Mixins (UUID, Timestamp, SoftDelete)
│       │   └── models/
│       │       ├── __init__.py   # Model registry (Alembic discovery)
│       │       ├── user.py       # User, OAuthAccount, GoogleCredential
│       │       ├── photo.py      # Photo, Album (AI fields + Drive sync)
│       │       └── audit.py      # AuditLog (immutable, compliance)
│       ├── services/
│       │   └── image_optimizer.py  # Pillow: resize+WEBP → token efficiency
│       └── workers/
│           ├── celery_app.py   # Celery config + beat schedule
│           └── tasks/
│               └── ai_analysis.py  # Gemini photo analysis pipeline
│
└── frontend/                 # (Next phase)
    └── ...
```

## Architecture Decisions

| Concern | Choice | Rationale |
|---|---|---|
| API Framework | FastAPI + asyncio | Native async for non-blocking I/O; auto OpenAPI docs |
| ORM | SQLAlchemy 2.0 async | Type-safe mapped columns; async session management |
| Task Queue | Celery + Redis | AI tasks take 2-10s; must not block API |
| Multi-tenancy | Shared DB, row-level `user_id` | Simple, cost-efficient for SaaS MVP |
| AI Model | Gemini 1.5 Flash | Best cost/performance ratio for batch photo analysis |
| Token Efficiency | Pillow resize → WEBP | ~60% token reduction vs raw JPEG upload |
| Primary Keys | UUID v4 | Prevents enumeration attacks; safe for distributed systems |
| Soft Delete | `deleted_at` nullable column | Enables undo, GDPR erasure audit trail |
| Config | pydantic-settings | Typed, validated, cached; fails loudly on missing required vars |

## Security Notes

- ❌ **Never** hardcode API keys, passwords, or `credentials.json`
- ✅ All secrets live in `.env` (excluded from git via `.gitignore`)
- ✅ `GoogleCredential.token_data` should be AES-256 encrypted before insertion
- ✅ Every DB query filters by `user_id` (multi-tenancy isolation)
- ✅ `AuditLog` is write-once and immutable for compliance
