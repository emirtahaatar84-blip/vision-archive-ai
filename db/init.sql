-- VisionArchive AI — PostgreSQL Initialization Script
-- Runs once on first `docker compose up` via docker-entrypoint-initdb.d

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Enable full-text search (used for photo caption search)
CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- pgvector: vector similarity search for AI embeddings (install separately if needed)
-- CREATE EXTENSION IF NOT EXISTS "vector";

-- Create application role with minimal permissions (principle of least privilege)
-- The DB user from .env should be this role
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'visionarchive_app') THEN
        CREATE ROLE visionarchive_app LOGIN;
    END IF;
END
$$;

COMMENT ON DATABASE visionarchive IS 'VisionArchive AI — Photo management SaaS database';
