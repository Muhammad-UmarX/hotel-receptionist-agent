"""
app/db/engine.py
────────────────
SQLAlchemy engine and connection-pool configuration.

Uses SQLAlchemy 2.x with a synchronous engine backed by PyMySQL.
Asynchronous sessions can be layered on top if required by specific routes.

Connection pool is configured via Settings and validated at startup.
"""
from __future__ import annotations

import logging
from typing import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

from app.core.config import get_settings
from app.core.exceptions import DatabaseError, DatabaseUnavailableError

_logger = logging.getLogger("hotel_agent.db.engine")

# Module-level engine singleton; initialized by create_db_engine().
_engine: Engine | None = None


def create_db_engine(database_url: str | None = None) -> Engine:
    """
    Create and configure the SQLAlchemy engine with connection pooling.

    Args:
        database_url: Override the URL from settings (used in tests).

    Returns:
        Configured Engine instance.
    """
    settings = get_settings()
    url = database_url or settings.database_url

    engine = create_engine(
        url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_pre_ping=True,   # Validate connections before use
        pool_recycle=1800,    # Recycle connections after 30 minutes
        echo=settings.db_echo,
        # Ensure MySQL uses UTC for timestamps
        connect_args={"init_command": "SET time_zone='+00:00'"},
    )

    # Enforce UTF-8 on every new connection
    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn: object, connection_record: object) -> None:  # noqa: ARG001
        cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
        cursor.execute("SET NAMES utf8mb4 COLLATE utf8mb4_unicode_ci")
        cursor.execute("SET time_zone='+00:00'")
        cursor.close()

    _logger.info(
        "Database engine created",
        extra={
            "pool_size": settings.db_pool_size,
            "max_overflow": settings.db_max_overflow,
        },
    )
    return engine


def get_engine() -> Engine:
    """
    Return the application-level engine singleton, creating it if needed.
    Call init_engine() at startup to configure the URL explicitly.
    """
    global _engine
    if _engine is None:
        _engine = create_db_engine()
    return _engine


def init_engine(database_url: str | None = None) -> Engine:
    """
    Initialize (or re-initialize) the engine singleton.
    Must be called at application startup before the first request.

    Args:
        database_url: Override URL (used in tests to point at a test DB).
    """
    global _engine
    _engine = create_db_engine(database_url)
    return _engine


def dispose_engine() -> None:
    """
    Dispose of all pooled connections.
    Call during application shutdown or at the end of test teardown.
    """
    global _engine
    if _engine is not None:
        _engine.dispose()
        _logger.info("Database engine disposed")
        _engine = None


def check_db_health() -> dict[str, str | bool]:
    """
    Verify database connectivity with a lightweight query.

    Returns:
        {"status": "ok", "database": db_name} on success.

    Raises:
        DatabaseUnavailableError: If the database cannot be reached.
    """
    settings = get_settings()
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": settings.db_name}
    except OperationalError as exc:
        _logger.error("Database health check failed", extra={"error": str(exc)})
        raise DatabaseUnavailableError(
            message="Database is unavailable",
            details={"db_host": settings.db_host, "db_name": settings.db_name},
        ) from exc
    except Exception as exc:
        _logger.error("Unexpected error during DB health check", exc_info=True)
        raise DatabaseError(
            message="Database health check encountered an unexpected error",
            details={"error_type": type(exc).__name__},
        ) from exc
