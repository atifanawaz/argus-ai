"""
Database session management.

Single source of truth for the SQLAlchemy engine and session factory. All
ORM models import `Base` from here rather than declaring their own
declarative base, so Alembic's autogenerate can discover every model by
importing this module's metadata.

`get_db` is a generator-style FastAPI dependency: it yields a session, the
route handler runs, and the `finally` block guarantees the session is closed
even if the handler raises — this is the standard SQLAlchemy + FastAPI
request-scoped session pattern.
"""
from __future__ import annotations

from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

_settings = get_settings()

# `pool_pre_ping` avoids handing out stale connections after the DB restarts
# or an idle connection is dropped by a proxy/load balancer — cheap insurance
# in a containerized deployment where Postgres and the API scale independently.
engine = create_engine(_settings.database_url, pool_pre_ping=True, future=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    """Shared declarative base for all ORM models in the application."""


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
