"""
app/services/checkin_out.py
───────────────────────────
Check-in and check-out service managing guest arrivals, departures, physical room assignment,
overdue checkout tracking, and automatic turnover cleaning task triggers.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime

from app.core.exceptions import (
    BookingNotFoundError,
    RoomNotAvailableError,
    RoomNotBookableError,
    RoomNotFoundError,
)
from app.db.models.cleaning_task import CleaningTask
from app.db.repositories.booking import BookingRepository
from app.db.repositories.cleaning_task import CleaningTaskRepository
from app.db.repositories.room import RoomRepository
from app.domain.enums import (
    BookingStatus,
    CleaningTaskStatus,
    CleaningTaskType,
    RoomStatus,
    TaskPriority,
)
from app.domain.policies import DEFAULT_POLICIES, HotelPolicies
from app.domain.rules import (
    assert_checkin_eligible,
    assert_checkout_eligible,
    today_utc,
    validate_booking_status_transition,
    validate_room_status_transition,
)
from app.schemas.booking import BookingDTO, CheckInResultDTO, CheckOutResultDTO


class CheckInOutService:
    def __init__(
        self,
        booking_repo: BookingRepository,
        room_repo: RoomRepository,
        cleaning_repo: CleaningTaskRepository,
        policies: HotelPolicies = DEFAULT_POLICIES,
    ) -> None:
        self._booking_repo = booking_repo
        self._room_repo = room_repo
        self._cleaning_repo = cleaning_repo
        self._policies = policies

    def check_in(self, booking_id: int, room_id: int | None = None) -> CheckInResultDTO:
        """
        Execute check-in for an eligible booking:
        - Validates check-in eligibility rules (must be RESERVED, not expired checkout)
        - Transitions booking to CHECKED_IN and stamps CheckedIn_at
        - Transitions assigned room to OCCUPIED
        """
        booking = self._booking_repo.get_by_id(booking_id)
        if booking is None:
            raise BookingNotFoundError(
                message=f"Booking with ID {booking_id} does not exist",
                details={"booking_id": booking_id},
            )

        # 1. Eligibility & status transition checks
        assert_checkin_eligible(booking.Status, booking.CheckIn, booking.CheckOut)
        validate_booking_status_transition(booking.Status, BookingStatus.CHECKED_IN)

        # 2. Room assignment & status check
        target_room_id = room_id or booking.RoomId
        room = self._room_repo.get_by_id(target_room_id)
        if room is None:
            raise RoomNotFoundError(
                message=f"Room with ID {target_room_id} does not exist",
                details={"room_id": target_room_id},
            )

        if target_room_id != booking.RoomId:
            if not self._room_repo.is_room_available(
                target_room_id, booking.CheckIn, booking.CheckOut
            ):
                raise RoomNotAvailableError(
                    message=f"Room {room.RoomNo} is not available for requested booking dates",
                    details={"room_id": target_room_id},
                )
            booking.RoomId = target_room_id

        if room.Status in (RoomStatus.OCCUPIED, RoomStatus.MAINTENANCE):
            raise RoomNotBookableError(
                message=f"Room {room.RoomNo} cannot be checked into (current status: {room.Status.value})",
                details={"room_id": room.RoomId, "room_status": room.Status.value},
            )

        # 3. Transition room to OCCUPIED
        validate_room_status_transition(room.Status, RoomStatus.OCCUPIED)
        room.Status = RoomStatus.OCCUPIED

        # 4. Stamp check-in timestamp and update booking
        now = datetime.now(UTC)
        booking.Status = BookingStatus.CHECKED_IN
        booking.CheckedIn_at = now

        return CheckInResultDTO(
            booking_id=booking.BookingId,
            booking_ref=booking.BookingRef,
            room_id=room.RoomId,
            room_no=room.RoomNo,
            checked_in_at=now,
            status=BookingStatus.CHECKED_IN,
        )

    def check_out(self, booking_id: int) -> CheckOutResultDTO:
        """
        Execute check-out for a currently checked-in booking:
        - Validates checkout eligibility (must be CHECKED_IN)
        - Transitions booking to CHECKED_OUT and stamps CheckedOut_at
        - Transitions room to DIRTY
        - Automatically creates a high-priority TURNOVER cleaning task
        """
        booking = self._booking_repo.get_by_id(booking_id)
        if booking is None:
            raise BookingNotFoundError(
                message=f"Booking with ID {booking_id} does not exist",
                details={"booking_id": booking_id},
            )

        # 1. Eligibility & status transition
        assert_checkout_eligible(booking.Status)
        validate_booking_status_transition(booking.Status, BookingStatus.CHECKED_OUT)

        room = self._room_repo.get_by_id(booking.RoomId)
        if room is None:
            raise RoomNotFoundError(
                message=f"Room with ID {booking.RoomId} does not exist",
                details={"room_id": booking.RoomId},
            )

        # 2. Transition room to DIRTY
        validate_room_status_transition(room.Status, RoomStatus.DIRTY)
        room.Status = RoomStatus.DIRTY

        # 3. Stamp checkout
        now = datetime.now(UTC)
        booking.Status = BookingStatus.CHECKED_OUT
        booking.CheckedOut_at = now

        # 4. Trigger turnover cleaning task
        turnover_task = CleaningTask(
            RoomId=room.RoomId,
            TaskType=CleaningTaskType.TURNOVER,
            Status=CleaningTaskStatus.PENDING,
            Priority=TaskPriority.HIGH,
            Note=f"Turnover cleaning after checkout of booking {booking.BookingRef or booking.BookingId}",
        )
        self._cleaning_repo.add(turnover_task)

        return CheckOutResultDTO(
            booking_id=booking.BookingId,
            booking_ref=booking.BookingRef,
            room_id=room.RoomId,
            room_no=room.RoomNo,
            checked_out_at=now,
            status=BookingStatus.CHECKED_OUT,
            room_status=RoomStatus.DIRTY,
        )

    def get_expected_arrivals(self, target_date: date | None = None) -> Sequence[BookingDTO]:
        """List all bookings scheduled to check in on target date (default today)."""
        d = target_date or today_utc()
        arrivals = self._booking_repo.list_arrivals_by_date(d)
        return [BookingDTO.model_validate(b) for b in arrivals]

    def get_expected_departures(self, target_date: date | None = None) -> Sequence[BookingDTO]:
        """List all bookings scheduled to check out on target date (default today)."""
        d = target_date or today_utc()
        departures = self._booking_repo.list_departures_by_date(d)
        return [BookingDTO.model_validate(b) for b in departures]

    def get_overdue_checkouts(self, today: date | None = None) -> Sequence[BookingDTO]:
        """List all CHECKED_IN bookings whose check-out date has passed."""
        d = today or today_utc()
        overdue = self._booking_repo.list_overdue_checkouts(d)
        return [BookingDTO.model_validate(b) for b in overdue]

    def check_checkin_eligibility(self, booking_id: int) -> dict[str, object]:
        """Read-only check verifying whether a reservation and its room are eligible for check-in."""
        booking = self._booking_repo.get_by_id(booking_id)
        if booking is None:
            raise BookingNotFoundError(
                message=f"Booking with ID {booking_id} does not exist",
                details={"booking_id": booking_id},
            )

        reasons: list[str] = []
        try:
            assert_checkin_eligible(booking.Status, booking.CheckIn, booking.CheckOut)
        except Exception as exc:
            reasons.append(str(exc))

        room = self._room_repo.get_by_id(booking.RoomId)
        room_status = room.Status.value if room else "UNKNOWN"
        if room is None:
            reasons.append(f"Assigned room ID {booking.RoomId} does not exist.")
        elif room.Status != RoomStatus.AVAILABLE:
            reasons.append(
                f"Room {room.RoomNo} is currently {room.Status.value} (must be AVAILABLE)."
            )

        return {
            "booking_id": booking.BookingId,
            "booking_ref": booking.BookingRef,
            "booking_status": booking.Status.value,
            "room_id": booking.RoomId,
            "room_no": room.RoomNo if room else None,
            "room_status": room_status,
            "check_in": str(booking.CheckIn),
            "check_out": str(booking.CheckOut),
            "eligible": len(reasons) == 0,
            "reasons": reasons,
        }
