"""
app/db/models/maintenance_request.py
─────────────────────────────────────
ORM model mapping to the MAINTENANCE_REQUEST table in hotel_hk.
"""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import BigInteger, DATETIME, Enum as SAEnum, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base
from app.domain.enums import MaintenanceStatus

if TYPE_CHECKING:
    from app.db.models.room import Room


class MaintenanceRequest(Base):
    __tablename__ = "MAINTENANCE_REQUEST"
    __table_args__ = (
        Index("ix_mr_room_status", "RoomId", "Status"),
    )

    RequestId: Mapped[int] = mapped_column(
        "RequestId", BigInteger, primary_key=True, autoincrement=True
    )
    RoomId: Mapped[int] = mapped_column(
        "RoomId",
        BigInteger,
        ForeignKey("ROOM.RoomId", onupdate="RESTRICT", ondelete="RESTRICT"),
        nullable=False,
    )
    Status: Mapped[MaintenanceStatus] = mapped_column(
        "Status",
        SAEnum(MaintenanceStatus, name="maintenance_status", create_constraint=False),
        nullable=False,
        default=MaintenanceStatus.OPEN,
        server_default="OPEN",
    )
    Created_at: Mapped[datetime] = mapped_column(
        "Created_at", DATETIME, nullable=False, server_default=func.now()
    )
    Note: Mapped[Optional[str]] = mapped_column("Note", String(255), nullable=True)

    # Relationships
    room: Mapped["Room"] = relationship(
        "Room", back_populates="maintenance_requests", lazy="select"
    )

    def __repr__(self) -> str:
        return (
            f"<MaintenanceRequest id={self.RequestId} room={self.RoomId} "
            f"status={self.Status.value}>"
        )
