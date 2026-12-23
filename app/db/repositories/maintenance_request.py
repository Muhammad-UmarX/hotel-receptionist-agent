"""
app/db/repositories/maintenance_request.py
──────────────────────────────────────────
MaintenanceRequest repository — data-access layer for MAINTENANCE_REQUEST table.
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.db.models.maintenance_request import MaintenanceRequest
from app.db.repositories.base import BaseRepository
from app.domain.enums import MaintenanceStatus


class MaintenanceRequestRepository(BaseRepository[MaintenanceRequest]):
    model_class = MaintenanceRequest

    def list_by_room(self, room_id: int, active_only: bool = False) -> Sequence[MaintenanceRequest]:
        """List maintenance requests for a room."""
        stmt = select(MaintenanceRequest).where(MaintenanceRequest.RoomId == room_id)
        if active_only:
            stmt = stmt.where(
                MaintenanceRequest.Status.notin_(
                    [
                        MaintenanceStatus.DONE,
                        MaintenanceStatus.CANCELLED,
                    ]
                )
            )
        stmt = stmt.order_by(MaintenanceRequest.Created_at.desc())
        return self._session.scalars(stmt).all()

    def list_open(self, limit: int = 50) -> Sequence[MaintenanceRequest]:
        """List open/in-progress maintenance requests."""
        stmt = (
            select(MaintenanceRequest)
            .options(joinedload(MaintenanceRequest.room))
            .where(
                MaintenanceRequest.Status.in_(
                    [
                        MaintenanceStatus.OPEN,
                        MaintenanceStatus.IN_PROGRESS,
                    ]
                )
            )
            .order_by(MaintenanceRequest.Created_at)
            .limit(limit)
        )
        return self._session.scalars(stmt).unique().all()
