-- Executed once on first initialisation of the PostgreSQL data volume.
-- pgvector is enabled now so the future RAG / agent-memory phase needs no
-- infrastructure change. Alembic also issues CREATE EXTENSION IF NOT EXISTS.
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS citext;
