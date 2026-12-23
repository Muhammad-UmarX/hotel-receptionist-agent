"""
app/services/rooms.py
─────────────────────
Room management service for physical inventory, status transitions, and room inspections.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.core.exceptions import RoomNotFoundError
from app.db.repositories.booking import BookingRepository
from app.db.repositories.room import RoomRepository
from app.domain.enums import RoomStatus, RoomType
from app.domain.rules import validate_room_status_transition
from app.schemas.room import RoomDTO


class RoomManagementService:
    def __init__(
        self,
        room_repo: RoomRepository,
        booking_repo: BookingRepository,
    ) -> None:
        self._room_repo = room_repo
        self._booking_repo = booking_repo

    def get_room(self, room_id: int) -> RoomDTO:
        """Fetch room details by primary key."""
        room = self._room_repo.get_by_id(room_id)
        if room is None:
            raise RoomNotFoundError(
                message=f"Room with ID {room_id} does not exist",
                details={"room_id": room_id},
            )
        return RoomDTO.model_validate(room)

    def get_room_by_number(self, room_no: str) -> RoomDTO:
        """Fetch room details by room door number (e.g. '101')."""
        room = self._room_repo.get_by_room_no(room_no)
        if room is None:
            raise RoomNotFoundError(
                message=f"Room with number {room_no!r} does not exist",
                details={"room_no": room_no},
            )
        return RoomDTO.model_validate(room)

    def list_rooms(
        self,
        status: RoomStatus | None = None,
        room_type: RoomType | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> Sequence[RoomDTO]:
        """List rooms with optional status or classification filters."""
        if status is not None:
            rooms = self._room_repo.list_by_status(status)
        elif room_type is not None:
            rooms = self._room_repo.list_by_type(room_type)
        else:
            rooms = self._room_repo.get_all(offset=offset, limit=limit)
        return [RoomDTO.model_validate(r) for r in rooms]

    def update_room_status(self, room_id: int, new_status: RoomStatus) -> RoomDTO:
        """
        Update the operational status of a physical room with legal transition validation.
        """
        room = self._room_repo.get_by_id(room_id)
        if room is None:
            raise RoomNotFoundError(
                message=f"Room with ID {room_id} does not exist",
                details={"room_id": room_id},
            )

        validate_room_status_transition(room.Status, new_status)
        room.Status = new_status
        return RoomDTO.model_validate(room)

    def mark_clean(self, room_id: int) -> RoomDTO:
        """Convenience method to transition room from DIRTY/CLEANING to AVAILABLE."""
        return self.update_room_status(room_id, RoomStatus.AVAILABLE)

    def mark_dirty(self, room_id: int) -> RoomDTO:
        """Convenience method to transition room to DIRTY."""
        return self.update_room_status(room_id, RoomStatus.DIRTY)

    def mark_maintenance(self, room_id: int) -> RoomDTO:
        """Convenience method to transition room to MAINTENANCE."""
        return self.update_room_status(room_id, RoomStatus.MAINTENANCE)
