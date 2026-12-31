"""frontdesk_db: shared database layer (ORM models, engine/session factories,
Alembic migrations) for every FrontDesk application.

This package intentionally contains no business logic.
"""

from frontdesk_db.base import Base, utcnow
from frontdesk_db.session import create_engine, create_sessionmaker, session_scope

__all__ = ["Base", "create_engine", "create_sessionmaker", "session_scope", "utcnow"]
