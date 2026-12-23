"""
app/db/repositories/booking.py
───────────────────────────────
Booking repository — data-access layer for BOOKING table.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Any, cast

from sqlalchemy import CursorResult, and_, select, update
from sqlalchemy.orm import joinedload

from app.db.models.booking import Booking
from app.db.repositories.base import BaseRepository
from app.domain.enums import BookingStatus


class BookingRepository(BaseRepository[Booking]):
    model_class = Booking

    def get_all(
        self,
        offset: int = 0,
        limit: int = 500,
    ) -> Sequence[Booking]:
        """Fetch bookings with customer and room eagerly loaded, newest first."""
        stmt = (
            select(Booking)
            .options(joinedload(Booking.customer), joinedload(Booking.room))
            .order_by(Booking.BookingId.desc())
            .offset(offset)
            .limit(limit)
        )
        return self._session.scalars(stmt).unique().all()

    def get_by_ref(self, booking_ref: str) -> Booking | None:
        """Find a booking by its human-readable reference (HK-YYYYMM-XXXXX)."""
        stmt = (
            select(Booking)
            .options(joinedload(Booking.customer), joinedload(Booking.room))
            .where(Booking.BookingRef == booking_ref)
        )
        return self._session.scalars(stmt).first()

    def get_by_idempotency_key(self, key: str) -> Booking | None:
        """Find a booking by its client-supplied idempotency key."""
        stmt = select(Booking).where(Booking.IdempotencyKey == key)
        return self._session.scalars(stmt).first()

    def get_with_relations(self, booking_id: int) -> Booking | None:
        """Fetch a booking with customer and room eagerly loaded."""
        stmt = (
            select(Booking)
            .options(joinedload(Booking.customer), joinedload(Booking.room))
            .where(Booking.BookingId == booking_id)
        )
        return self._session.scalars(stmt).first()

    def list_by_customer(
        self,
        customer_id: int,
        offset: int = 0,
        limit: int = 100,
    ) -> Sequence[Booking]:
        """List bookings for a specific customer, most recent first."""
        stmt = (
            select(Booking)
            .options(joinedload(Booking.customer), joinedload(Booking.room))
            .where(Booking.CustomerId == customer_id)
            .order_by(Booking.BookingId.desc())
            .offset(offset)
            .limit(limit)
        )
        return self._session.scalars(stmt).unique().all()

    def list_by_status(
        self,
        status: BookingStatus,
        offset: int = 0,
        limit: int = 200,
    ) -> Sequence[Booking]:
        """List bookings with a specific status."""
        stmt = (
            select(Booking)
            .options(joinedload(Booking.customer), joinedload(Booking.room))
            .where(Booking.Status == status)
            .order_by(Booking.BookingId.desc())
            .offset(offset)
            .limit(limit)
        )
        return self._session.scalars(stmt).unique().all()

    def list_arrivals_by_date(self, target_date: date) -> Sequence[Booking]:
        """List bookings with check-in on the given date (expected arrivals)."""
        stmt = (
            select(Booking)
            .options(joinedload(Booking.customer), joinedload(Booking.room))
            .where(
                Booking.CheckIn == target_date,
                Booking.Status == BookingStatus.RESERVED,
            )
            .order_by(Booking.BookingId)
        )
        return self._session.scalars(stmt).unique().all()

    def list_departures_by_date(self, target_date: date) -> Sequence[Booking]:
        """List bookings with check-out on the given date (expected departures)."""
        stmt = (
            select(Booking)
            .options(joinedload(Booking.customer), joinedload(Booking.room))
            .where(
                Booking.CheckOut == target_date,
                Booking.Status == BookingStatus.CHECKED_IN,
            )
            .order_by(Booking.BookingId)
        )
        return self._session.scalars(stmt).unique().all()

    def list_overdue_checkouts(self, today: date) -> Sequence[Booking]:
        """
        Find CHECKED_IN bookings whose check-out date has passed.
        These guests should have checked out but haven't.
        """
        stmt = (
            select(Booking)
            .options(joinedload(Booking.customer), joinedload(Booking.room))
            .where(
                Booking.Status == BookingStatus.CHECKED_IN,
                Booking.CheckOut < today,
            )
            .order_by(Booking.CheckOut)
        )
        return self._session.scalars(stmt).unique().all()

    def list_by_date_range(
        self,
        start_date: date,
        end_date: date,
        status: BookingStatus | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> Sequence[Booking]:
        """
        List bookings that overlap with [start_date, end_date).
        Optionally filter by status.
        """
        conditions = [
            Booking.CheckIn < end_date,
            Booking.CheckOut > start_date,
        ]
        if status is not None:
            conditions.append(Booking.Status == status)

        stmt = (
            select(Booking)
            .options(joinedload(Booking.customer), joinedload(Booking.room))
            .where(and_(*conditions))
            .order_by(Booking.CheckIn)
            .offset(offset)
            .limit(limit)
        )
        return self._session.scalars(stmt).unique().all()

    def get_active_bookings_for_room(
        self, room_id: int, start_date: date, end_date: date
    ) -> Sequence[Booking]:
        """Find active bookings for a room overlapping [start_date, end_date)."""
        stmt = select(Booking).where(
            Booking.RoomId == room_id,
            Booking.Status.in_([BookingStatus.RESERVED, BookingStatus.CHECKED_IN]),
            Booking.CheckIn < end_date,
            Booking.CheckOut > start_date,
        )
        return self._session.scalars(stmt).all()

    def get_for_update(self, booking_id: int) -> Booking | None:
        """
        Fetch a booking with a FOR UPDATE row lock.
        Used for modifications and status transitions.
        """
        stmt = select(Booking).where(Booking.BookingId == booking_id).with_for_update()
        return self._session.scalars(stmt).first()

    def update_version(self, booking: Booking, expected_version: int) -> bool:
        """
        Optimistic-lock update: increment version only if it matches expected.
        Returns True if the update succeeded, False if a concurrent modification occurred.
        """
        stmt = (
            update(Booking)
            .where(
                Booking.BookingId == booking.BookingId,
                Booking.version == expected_version,
            )
            .values(version=expected_version + 1)
        )
        result = cast(CursorResult[Any], self._session.execute(stmt))
        if result.rowcount == 0:
            return False
        booking.version = expected_version + 1
        return True
