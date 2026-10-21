"""
app/db/models/cleaning_task.py
───────────────────────────────
ORM model mapping to the CLEANING_TASK table in hotel_hk.
"""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    BigInteger,
    DATETIME,
    Enum as SAEnum,
    ForeignKey,
    Index,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base
from app.domain.enums import CleaningTaskStatus, CleaningTaskType, TaskPriority

if TYPE_CHECKING:
    from app.db.models.room import Room
    from app.db.models.staff import Staff


class CleaningTask(Base):
    __tablename__ = "CLEANING_TASK"
    __table_args__ = (
        Index("ix_task_room_status", "RoomId", "Status"),
        Index("ix_task_staff_status", "StaffId", "Status"),
    )

    TaskId: Mapped[int] = mapped_column(
        "TaskId", BigInteger, primary_key=True, autoincrement=True
    )
    RoomId: Mapped[int] = mapped_column(
        "RoomId",
        BigInteger,
        ForeignKey("ROOM.RoomId", onupdate="RESTRICT", ondelete="RESTRICT"),
        nullable=False,
    )
    StaffId: Mapped[Optional[int]] = mapped_column(
        "StaffId",
        BigInteger,
        ForeignKey("STAFF.StaffId", onupdate="RESTRICT", ondelete="SET NULL"),
        nullable=True,
    )
    TaskType: Mapped[CleaningTaskType] = mapped_column(
        "TaskType",
        SAEnum(CleaningTaskType, name="task_type", create_constraint=False),
        nullable=False,
        default=CleaningTaskType.TURNOVER,
        server_default="TURNOVER",
    )
    Status: Mapped[CleaningTaskStatus] = mapped_column(
        "Status",
        SAEnum(CleaningTaskStatus, name="cleaning_status", create_constraint=False),
        nullable=False,
        default=CleaningTaskStatus.PENDING,
        server_default="PENDING",
    )
    Priority: Mapped[TaskPriority] = mapped_column(
        "Priority",
        SAEnum(TaskPriority, name="task_priority", create_constraint=False),
        nullable=False,
        default=TaskPriority.NORMAL,
        server_default="NORMAL",
    )
    Created_at: Mapped[datetime] = mapped_column(
        "Created_at", DATETIME, nullable=False, server_default=func.now()
    )
    Started_at: Mapped[Optional[datetime]] = mapped_column(
        "Started_at", DATETIME, nullable=True
    )
    Done_at: Mapped[Optional[datetime]] = mapped_column(
        "Done_at", DATETIME, nullable=True
    )
    Note: Mapped[Optional[str]] = mapped_column("Note", String(255), nullable=True)

    # Relationships
    room: Mapped["Room"] = relationship(
        "Room", back_populates="cleaning_tasks", lazy="select"
    )
    staff: Mapped[Optional["Staff"]] = relationship(
        "Staff", back_populates="cleaning_tasks", lazy="select"
    )

    def __repr__(self) -> str:
        return (
            f"<CleaningTask id={self.TaskId} room={self.RoomId} "
            f"type={self.TaskType.value} status={self.Status.value}>"
        )
