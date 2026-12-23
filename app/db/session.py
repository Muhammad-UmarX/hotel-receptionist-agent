"""
app/db/session.py
─────────────────
Session factory and FastAPI dependency for database access.

Usage in services:
    from app.db.session import get_db
    with get_db() as session:
        result = session.execute(select(Room))

Usage in FastAPI routes (via DI):
    @router.get("/rooms")
    def list_rooms(db: Session = Depends(db_dependency)):
        ...
"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy.orm import Session, sessionmaker

from app.db.engine import get_engine

# Session factory — created lazily on first use
_SessionLocal: sessionmaker[Session] | None = None


def _get_session_factory() -> sessionmaker[Session]:
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,  # Prevent lazy-load after commit
        )
    return _SessionLocal


@contextmanager
def get_db() -> Generator[Session, None, None]:
    """
    Context manager that provides a database session with automatic
    commit-on-success and rollback-on-exception.

    This is the preferred way to obtain sessions in service layer code.

    Example:
        with get_db() as session:
            customer = session.get(Customer, customer_id)

    Raises:
        Any exception from the enclosed block after rolling back the session.
    """
    factory = _get_session_factory()
    session: Session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def db_dependency() -> Generator[Session, None, None]:
    """
    FastAPI Depends() compatible generator that yields a database session.
    FastAPI will call next() to get the session and then trigger the finally
    block (via generator.close()) when the request completes.

    Usage:
        @router.get("/")
        def endpoint(db: Session = Depends(db_dependency)):
            ...
    """
    factory = _get_session_factory()
    session: Session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def configure_session_factory(database_url: str) -> None:
    """
    Reconfigure the session factory to use a different engine.
    Used in tests to point at an isolated test database.

    Call at the start of a test session, before any session is opened.
    """
    global _SessionLocal
    from app.db.engine import create_db_engine

    engine = create_db_engine(database_url)
    _SessionLocal = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
