"""
app/db/repositories/staff.py
────────────────────────────
Staff repository — data-access layer for the STAFF table.
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select

from app.db.models.staff import Staff
from app.db.repositories.base import BaseRepository
from app.domain.enums import StaffRole


class StaffRepository(BaseRepository[Staff]):
    model_class = Staff

    def list_staff(
        self,
        role: StaffRole | None = None,
        active_only: bool = False,
        offset: int = 0,
        limit: int = 100,
    ) -> Sequence[Staff]:
        """List hotel staff members with optional role and active-status filters."""
        stmt = select(Staff)
        if role is not None:
            stmt = stmt.where(Staff.Role == role)
        if active_only:
            stmt = stmt.where(Staff.Is_active.is_(True))
        stmt = stmt.order_by(Staff.FullName).offset(offset).limit(limit)
        return self._session.scalars(stmt).all()
