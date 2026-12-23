"""
app/db/repositories/cleaning_task.py
─────────────────────────────────────
CleaningTask repository — data-access layer for CLEANING_TASK table.
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.db.models.cleaning_task import CleaningTask
from app.db.repositories.base import BaseRepository
from app.domain.enums import CleaningTaskStatus


class CleaningTaskRepository(BaseRepository[CleaningTask]):
    model_class = CleaningTask

    def list_by_room(self, room_id: int, active_only: bool = False) -> Sequence[CleaningTask]:
        """List cleaning tasks for a room, optionally only active (non-terminal) tasks."""
        stmt = select(CleaningTask).where(CleaningTask.RoomId == room_id)
        if active_only:
            stmt = stmt.where(
                CleaningTask.Status.notin_(
                    [
                        CleaningTaskStatus.DONE,
                        CleaningTaskStatus.CANCELLED,
                    ]
                )
            )
        stmt = stmt.order_by(CleaningTask.Created_at.desc())
        return self._session.scalars(stmt).all()

    def list_by_staff(self, staff_id: int) -> Sequence[CleaningTask]:
        """List tasks assigned to a specific staff member."""
        stmt = (
            select(CleaningTask)
            .where(CleaningTask.StaffId == staff_id)
            .order_by(CleaningTask.Created_at.desc())
        )
        return self._session.scalars(stmt).all()

    def list_pending(self, limit: int = 50) -> Sequence[CleaningTask]:
        """List pending/assigned/in-progress tasks, ordered by priority and creation time."""
        stmt = (
            select(CleaningTask)
            .options(joinedload(CleaningTask.room))
            .where(
                CleaningTask.Status.in_(
                    [
                        CleaningTaskStatus.PENDING,
                        CleaningTaskStatus.ASSIGNED,
                        CleaningTaskStatus.IN_PROGRESS,
                    ]
                )
            )
            .order_by(
                # HIGH first, then NORMAL, then LOW
                CleaningTask.Priority.desc(),
                CleaningTask.Created_at,
            )
            .limit(limit)
        )
        return self._session.scalars(stmt).unique().all()
