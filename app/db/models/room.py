"""
app/db/models/room.py
─────────────────────
ORM model mapping to the ROOM table in hotel_hk.

Table layout (as defined in 00_schema.sql):
  RoomId    BIGINT UNSIGNED PK AUTO_INCREMENT
  RoomNo    VARCHAR(10) NOT NULL  UNIQUE
  RoomType  ENUM('STANDARD','DELUXE','SUITE') NOT NULL
  Capacity  TINYINT UNSIGNED NOT NULL
  BasePrice DECIMAL(10,2) NOT NULL
  Status    ENUM('AVAILABLE','OCCUPIED','DIRTY','CLEANING','MAINTENANCE')
            NOT NULL DEFAULT 'AVAILABLE'
"""
from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DECIMAL, Enum as SAEnum, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base
from app.domain.enums import RoomStatus, RoomType

if TYPE_CHECKING:
    from app.db.models.booking import Booking
    from app.db.models.cleaning_task import CleaningTask
    from app.db.models.maintenance_request import MaintenanceRequest


class Room(Base):
    __tablename__ = "ROOM"

    RoomId: Mapped[int] = mapped_column(
        "RoomId", BigInteger, primary_key=True, autoincrement=True
    )
    RoomNo: Mapped[str] = mapped_column(
        "RoomNo", String(10), nullable=False, unique=True, index=True
    )
    RoomType: Mapped[RoomType] = mapped_column(
        "RoomType",
        SAEnum(RoomType, name="room_type", create_constraint=False),
        nullable=False,
    )
    Capacity: Mapped[int] = mapped_column("Capacity", SmallInteger, nullable=False)
    BasePrice: Mapped[Decimal] = mapped_column(
        "BasePrice", DECIMAL(precision=10, scale=2), nullable=False
    )
    Status: Mapped[RoomStatus] = mapped_column(
        "Status",
        SAEnum(RoomStatus, name="room_status", create_constraint=False),
        nullable=False,
        default=RoomStatus.AVAILABLE,
        server_default="AVAILABLE",
    )

    # Relationships
    bookings: Mapped[list["Booking"]] = relationship(
        "Booking", back_populates="room", lazy="select"
    )
    cleaning_tasks: Mapped[list["CleaningTask"]] = relationship(
        "CleaningTask", back_populates="room", lazy="select"
    )
    maintenance_requests: Mapped[list["MaintenanceRequest"]] = relationship(
        "MaintenanceRequest", back_populates="room", lazy="select"
    )

    def __repr__(self) -> str:
        return (
            f"<Room id={self.RoomId} no={self.RoomNo!r} "
            f"type={self.RoomType.value} status={self.Status.value}>"
        )
