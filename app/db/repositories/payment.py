"""
app/db/repositories/payment.py
──────────────────────────────
Payment repository — data-access layer for the PAYMENT table.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, time

from sqlalchemy import and_, select
from sqlalchemy.orm import joinedload

from app.db.models.booking import Booking
from app.db.models.payment import Payment
from app.db.repositories.base import BaseRepository
from app.domain.enums import PaymentStatus


class PaymentRepository(BaseRepository[Payment]):
    model_class = Payment

    def get_by_booking_id(self, booking_id: int) -> Payment | None:
        """Fetch the payment record associated with a booking (1-to-1)."""
        stmt = select(Payment).where(Payment.BookingId == booking_id)
        return self._session.scalars(stmt).first()

    def list_by_status(
        self,
        status: PaymentStatus,
        offset: int = 0,
        limit: int = 100,
    ) -> Sequence[Payment]:
        """List payments filtered by status, most recent first."""
        stmt = (
            select(Payment)
            .where(Payment.Status == status)
            .order_by(Payment.Paid_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return self._session.scalars(stmt).all()

    def list_by_date_range(
        self,
        start_date: date,
        end_date: date,
        status: PaymentStatus | None = None,
    ) -> Sequence[Payment]:
        """
        List payments recorded within [start_date, end_date] inclusive,
        eagerly loading booking and room for revenue breakdown reporting.
        """
        start_dt = datetime.combine(start_date, time.min)
        end_dt = datetime.combine(end_date, time.max)
        conditions = [
            Payment.Paid_at >= start_dt,
            Payment.Paid_at <= end_dt,
        ]
        if status is not None:
            conditions.append(Payment.Status == status)

        stmt = (
            select(Payment)
            .options(joinedload(Payment.booking).joinedload(Booking.room))
            .where(and_(*conditions))
            .order_by(Payment.Paid_at.desc())
        )
        return self._session.scalars(stmt).unique().all()
