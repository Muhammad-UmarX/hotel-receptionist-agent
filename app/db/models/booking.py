"""
app/db/models/booking.py
─────────────────────────
ORM model mapping to the BOOKING table in hotel_hk.

Original columns (00_schema.sql):
  BookingId  BIGINT UNSIGNED PK AUTO_INCREMENT
  CustomerId BIGINT UNSIGNED NOT NULL FK→CUSTOMER
  RoomId     BIGINT UNSIGNED NOT NULL FK→ROOM
  CheckIn    DATE NOT NULL
  CheckOut   DATE NOT NULL
  Status     ENUM('RESERVED','CHECKED_IN','CHECKED_OUT','CANCELLED') DEFAULT 'RESERVED'
  Created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP

Extended columns (added via apply_schema_extensions.py):
  BookingRef      VARCHAR(20)  NULL  UNIQUE  — human-readable ref (HK-YYYYMM-XXXXX)
  CheckedIn_at    DATETIME     NULL          — actual check-in timestamp
  CheckedOut_at   DATETIME     NULL          — actual check-out timestamp
  Notes           TEXT         NULL
  IdempotencyKey  VARCHAR(64)  NULL  UNIQUE  — duplicate-request protection
  version         INT UNSIGNED NOT NULL DEFAULT 1  — optimistic locking
"""
from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    BigInteger,
    Date,
    DATETIME,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TIMESTAMP,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base
from app.domain.enums import BookingStatus

if TYPE_CHECKING:
    from app.db.models.customer import Customer
    from app.db.models.payment import Payment
    from app.db.models.room import Room


class Booking(Base):
    __tablename__ = "BOOKING"
    __table_args__ = (
        Index("ix_booking_customer", "CustomerId", "Created_at"),
        Index("ix_booking_room_dates", "RoomId", "CheckIn", "CheckOut"),
    )

    # ── Core columns ──────────────────────────────────────────────────────────
    BookingId: Mapped[int] = mapped_column(
        "BookingId", BigInteger, primary_key=True, autoincrement=True
    )
    CustomerId: Mapped[int] = mapped_column(
        "CustomerId",
        BigInteger,
        ForeignKey("CUSTOMER.CustomerId", onupdate="RESTRICT", ondelete="RESTRICT"),
        nullable=False,
    )
    RoomId: Mapped[int] = mapped_column(
        "RoomId",
        BigInteger,
        ForeignKey("ROOM.RoomId", onupdate="RESTRICT", ondelete="RESTRICT"),
        nullable=False,
    )
    CheckIn: Mapped[date] = mapped_column("CheckIn", Date, nullable=False)
    CheckOut: Mapped[date] = mapped_column("CheckOut", Date, nullable=False)
    Status: Mapped[BookingStatus] = mapped_column(
        "Status",
        SAEnum(BookingStatus, name="booking_status", create_constraint=False),
        nullable=False,
        default=BookingStatus.RESERVED,
        server_default="RESERVED",
    )
    Created_at: Mapped[datetime] = mapped_column(
        "Created_at",
        TIMESTAMP,
        nullable=False,
        server_default=func.current_timestamp(),
    )

    # ── Extended columns (added by schema extension) ───────────────────────────
    BookingRef: Mapped[Optional[str]] = mapped_column(
        "BookingRef", String(20), nullable=True, unique=True, index=True
    )
    CheckedIn_at: Mapped[Optional[datetime]] = mapped_column(
        "CheckedIn_at", DATETIME, nullable=True
    )
    CheckedOut_at: Mapped[Optional[datetime]] = mapped_column(
        "CheckedOut_at", DATETIME, nullable=True
    )
    Notes: Mapped[Optional[str]] = mapped_column("Notes", Text, nullable=True)
    IdempotencyKey: Mapped[Optional[str]] = mapped_column(
        "IdempotencyKey", String(64), nullable=True, unique=True, index=True
    )
    version: Mapped[int] = mapped_column(
        "version", Integer, nullable=False, default=1, server_default="1"
    )

    # ── Relationships ─────────────────────────────────────────────────────────
    customer: Mapped["Customer"] = relationship(
        "Customer", back_populates="bookings", lazy="select"
    )
    room: Mapped["Room"] = relationship(
        "Room", back_populates="bookings", lazy="select"
    )
    payment: Mapped[Optional["Payment"]] = relationship(
        "Payment", back_populates="booking", uselist=False, lazy="select"
    )

    def __repr__(self) -> str:
        return (
            f"<Booking id={self.BookingId} ref={self.BookingRef!r} "
            f"status={self.Status.value} "
            f"check_in={self.CheckIn} check_out={self.CheckOut}>"
        )
