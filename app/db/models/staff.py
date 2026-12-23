"""
app/db/models/staff.py
──────────────────────
ORM model mapping to the STAFF table in hotel_hk.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, String
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base
from app.domain.enums import StaffRole

if TYPE_CHECKING:
    from app.db.models.cleaning_task import CleaningTask


class Staff(Base):
    __tablename__ = "STAFF"

    StaffId: Mapped[int] = mapped_column(
        "StaffId", BigInteger, primary_key=True, autoincrement=True
    )
    FullName: Mapped[str] = mapped_column("FullName", String(120), nullable=False)
    Phone: Mapped[str] = mapped_column("Phone", String(30), nullable=False, unique=True)
    Role: Mapped[StaffRole] = mapped_column(
        "Role",
        SAEnum(StaffRole, name="staff_role", create_constraint=False),
        nullable=False,
        default=StaffRole.HOUSEKEEPING,
        server_default="HOUSEKEEPING",
    )
    Is_active: Mapped[bool] = mapped_column(
        "Is_active", Boolean, nullable=False, default=True, server_default="1"
    )

    # Relationships
    cleaning_tasks: Mapped[list[CleaningTask]] = relationship(
        "CleaningTask", back_populates="staff", lazy="select"
    )

    def __repr__(self) -> str:
        return f"<Staff id={self.StaffId} name={self.FullName!r} role={self.Role.value}>"
