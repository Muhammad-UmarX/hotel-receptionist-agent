"""
app/db/repositories/room.py
────────────────────────────
Room repository — data-access layer for ROOM table.
"""
from __future__ import annotations

from datetime import date
from typing import Sequence

from sqlalchemy import select, and_, func

from app.db.models.booking import Booking
from app.db.models.room import Room
from app.db.repositories.base import BaseRepository
from app.domain.enums import BookingStatus, RoomStatus, RoomType


class RoomRepository(BaseRepository[Room]):
    model_class = Room

    def get_by_room_no(self, room_no: str) -> Room | None:
        """Find a room by its unique room number (e.g., '101')."""
        stmt = select(Room).where(Room.RoomNo == room_no)
        return self._session.scalars(stmt).first()

    def list_by_status(self, status: RoomStatus) -> Sequence[Room]:
        """List all rooms with a specific operational status."""
        stmt = select(Room).where(Room.Status == status)
        return self._session.scalars(stmt).all()

    def list_by_type(self, room_type: RoomType) -> Sequence[Room]:
        """List all rooms of a specific category."""
        stmt = select(Room).where(Room.RoomType == room_type)
        return self._session.scalars(stmt).all()

    def get_available_rooms(
        self,
        check_in: date,
        check_out: date,
        room_type: RoomType | None = None,
        min_capacity: int | None = None,
    ) -> Sequence[Room]:
        """
        Find rooms that are available for the given date range.

        A room is available if:
          1. Its status is not MAINTENANCE.
          2. It has no overlapping active bookings (RESERVED or CHECKED_IN)
             in the [check_in, check_out) interval.

        Uses a NOT EXISTS subquery to check for overlapping bookings,
        consistent with the half-open interval logic in the DB triggers.
        """
        # Subquery: overlapping active bookings for the same room
        overlap_exists = (
            select(Booking.BookingId)
            .where(
                Booking.RoomId == Room.RoomId,
                Booking.Status.in_([BookingStatus.RESERVED, BookingStatus.CHECKED_IN]),
                # Overlap: NOT (new checkout <= existing checkin OR new checkin >= existing checkout)
                Booking.CheckIn < check_out,
                Booking.CheckOut > check_in,
            )
            .exists()
        )

        stmt = select(Room).where(
            Room.Status != RoomStatus.MAINTENANCE,
            ~overlap_exists,
        )

        if room_type is not None:
            stmt = stmt.where(Room.RoomType == room_type)
        if min_capacity is not None:
            stmt = stmt.where(Room.Capacity >= min_capacity)

        stmt = stmt.order_by(Room.RoomType, Room.BasePrice, Room.RoomNo)
        return self._session.scalars(stmt).all()

    def is_room_available(self, room_id: int, check_in: date, check_out: date) -> bool:
        """Check if a specific room is available for the given date range."""
        available = self.get_available_rooms(check_in, check_out)
        return any(r.RoomId == room_id for r in available)

    def get_occupancy_summary(self) -> dict[str, int]:
        """
        Return a summary of room counts by status.
        Example: {"AVAILABLE": 15, "OCCUPIED": 5, "DIRTY": 2, ...}
        """
        stmt = (
            select(Room.Status, func.count(Room.RoomId))
            .group_by(Room.Status)
        )
        rows = self._session.execute(stmt).all()
        return {status.value: count for status, count in rows}

    def get_rooms_for_update(self, room_ids: list[int]) -> Sequence[Room]:
        """
        Select rooms with FOR UPDATE lock for atomic operations.
        Used during booking creation and room assignment.
        """
        stmt = (
            select(Room)
            .where(Room.RoomId.in_(room_ids))
            .with_for_update()
        )
        return self._session.scalars(stmt).all()
