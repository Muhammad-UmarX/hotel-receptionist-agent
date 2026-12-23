"""
app/db/models/payment.py
──────────────────────────
ORM model mapping to the PAYMENT table in hotel_hk.
One-to-one with BOOKING (enforced by UNIQUE KEY on BookingId).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import DATETIME, DECIMAL, BigInteger, ForeignKey, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base
from app.domain.enums import PaymentMethod, PaymentStatus

if TYPE_CHECKING:
    from app.db.models.booking import Booking


class Payment(Base):
    __tablename__ = "PAYMENT"

    PaymentId: Mapped[int] = mapped_column(
        "PaymentId", BigInteger, primary_key=True, autoincrement=True
    )
    BookingId: Mapped[int] = mapped_column(
        "BookingId",
        BigInteger,
        ForeignKey("BOOKING.BookingId", onupdate="RESTRICT", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    Amount: Mapped[Decimal] = mapped_column(
        "Amount", DECIMAL(precision=10, scale=2), nullable=False
    )
    Method: Mapped[PaymentMethod] = mapped_column(
        "Method",
        SAEnum(PaymentMethod, name="payment_method", create_constraint=False),
        nullable=False,
    )
    Paid_at: Mapped[datetime] = mapped_column(
        "Paid_at",
        DATETIME,
        nullable=False,
        server_default=func.current_timestamp(),
    )
    Status: Mapped[PaymentStatus] = mapped_column(
        "Status",
        SAEnum(PaymentStatus, name="payment_status", create_constraint=False),
        nullable=False,
        default=PaymentStatus.PAID,
        server_default="PAID",
    )

    # Relationships
    booking: Mapped[Booking] = relationship("Booking", back_populates="payment", lazy="select")

    def __repr__(self) -> str:
        return (
            f"<Payment id={self.PaymentId} booking={self.BookingId} "
            f"amount={self.Amount} status={self.Status.value}>"
        )
