"""
app/db/repositories/base.py
────────────────────────────
Base repository providing common CRUD patterns.
Every concrete repository inherits from this and adds domain-specific queries.

Design:
  - Accepts a SQLAlchemy Session from the caller (service layer or DI).
  - Never creates or commits its own session — the caller controls the transaction.
  - Uses parameterized queries only (via SQLAlchemy ORM).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Generic, TypeVar

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """
    Generic repository with common read/write operations.

    Subclasses set ``model_class`` and add domain-specific queries.
    """

    model_class: type[ModelT]

    def __init__(self, session: Session) -> None:
        self._session = session

    # ── Read ──────────────────────────────────────────────────────────────────

    def get_by_id(self, record_id: int) -> ModelT | None:
        """Fetch a single record by primary key. Returns None if not found."""
        return self._session.get(self.model_class, record_id)

    def get_all(
        self,
        offset: int = 0,
        limit: int = 100,
    ) -> Sequence[ModelT]:
        """Fetch records with pagination."""
        stmt = select(self.model_class).offset(offset).limit(limit)
        return self._session.scalars(stmt).all()

    def count(self) -> int:
        """Return the total number of records in the table."""
        stmt = select(func.count()).select_from(self.model_class)
        return self._session.scalar(stmt) or 0

    def exists(self, record_id: int) -> bool:
        """Check whether a record with the given PK exists."""
        return self.get_by_id(record_id) is not None

    # ── Write ─────────────────────────────────────────────────────────────────

    def add(self, entity: ModelT) -> ModelT:
        """Add a new entity to the session (INSERT on flush/commit)."""
        self._session.add(entity)
        self._session.flush()  # Assigns auto-increment PK
        return entity

    # Alias for convenience and backward compatibility
    create = add

    def delete(self, entity: ModelT) -> None:
        """Mark an entity for deletion (DELETE on flush/commit)."""
        self._session.delete(entity)
        self._session.flush()

    def refresh(self, entity: ModelT) -> ModelT:
        """Reload an entity from the database to get updated column values."""
        self._session.refresh(entity)
        return entity
