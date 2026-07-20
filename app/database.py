"""
SQLAlchemy engine and session setup.

This is the single source of truth for how the app talks to Postgres.
`Base` is imported by every model file so they all register on the same
metadata object (required for `Base.metadata.create_all()` to see them).
`get_db` is a FastAPI dependency that yields a session per-request and
guarantees it closes, even if the request raises an exception.
"""
import logging

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

logger = logging.getLogger(__name__)

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """FastAPI dependency: one DB session per request, always closed after."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """
    Create all tables if they don't exist.

    Using create_all() instead of Alembic migrations is a deliberate scope
    cut for a 4-6 hour assignment — it's fine for a from-scratch schema
    with no prior migration history. A production app would use Alembic.
    """
    # Import models here (not at module top) so they register with Base
    # before create_all() runs, without creating a circular import.
    from app.models import document, share, user  # noqa: F401

    logger.info("Ensuring database tables exist...")
    Base.metadata.create_all(bind=engine)
    logger.info("Database ready.")
