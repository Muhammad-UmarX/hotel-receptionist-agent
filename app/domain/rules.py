"""
app/domain/rules.py
────────────────────
Pure business rule functions — no ORM, no I/O, no LLM.
All functions are deterministic and fully unit-testable.

Responsibilities:
  - Date and occupancy validation
  - Price calculation (using Decimal)
  - Status transition validation
  - Booking reference generation
  - Guest field validation
"""
from __future__ import annotations

import random
import re
import string
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import NamedTuple

from app.domain.enums import (
    BookingStatus,
    CleaningTaskStatus,
    MaintenanceStatus,
    RoomStatus,
    RoomType,
)


# ─────────────────────────────────────────────────────────────────────────────
# Date helpers
# ─────────────────────────────────────────────────────────────────────────────

def today_utc() -> date:
    return datetime.now(timezone.utc).date()


def validate_booking_dates(
    check_in: date,
    check_out: date,
    allow_past: bool = False,
) -> None:
    """
    Validate that booking dates form a valid half-open interval [check_in, check_out).

    Raises:
        InvalidDateRangeError: If check_in >= check_out.
        PastDateError:         If check_in is in the past and allow_past is False.
    """
    from app.core.exceptions import InvalidDateRangeError, PastDateError

    if check_in >= check_out:
        raise InvalidDateRangeError(
            message="Check-in date must be strictly before check-out date",
            details={"check_in": str(check_in), "check_out": str(check_out)},
        )
    if not allow_past and check_in < today_utc():
        raise PastDateError(
            message="Check-in date cannot be in the past",
            details={"check_in": str(check_in), "today": str(today_utc())},
        )


def calculate_nights(check_in: date, check_out: date) -> int:
    """Return the number of nights between check_in and check_out."""
    return (check_out - check_in).days


# ─────────────────────────────────────────────────────────────────────────────
# Occupancy validation
# ─────────────────────────────────────────────────────────────────────────────

def validate_occupancy(guest_count: int, room_capacity: int) -> None:
    """
    Ensure the requested guest count does not exceed the room's capacity.

    Raises:
        OccupancyExceededError: If guest_count > room_capacity.
        ValidationError:        If guest_count < 1.
    """
    from app.core.exceptions import OccupancyExceededError, ValidationError

    if guest_count < 1:
        raise ValidationError(
            message="Guest count must be at least 1",
            error_code="INVALID_GUEST_COUNT",
            details={"guest_count": guest_count},
        )
    if guest_count > room_capacity:
        raise OccupancyExceededError(
            message=f"Room capacity is {room_capacity} but {guest_count} guests were requested",
            details={"guest_count": guest_count, "room_capacity": room_capacity},
        )


# ─────────────────────────────────────────────────────────────────────────────
# Pricing
# ─────────────────────────────────────────────────────────────────────────────

class PriceBreakdown(NamedTuple):
    nights: int
    base_price_per_night: Decimal
    subtotal: Decimal
    tax_rate_percent: Decimal
    tax_amount: Decimal
    total: Decimal


def calculate_booking_price(
    base_price_per_night: Decimal,
    check_in: date,
    check_out: date,
    tax_rate_percent: Decimal = Decimal("10"),
) -> PriceBreakdown:
    """
    Calculate full price breakdown for a booking.
    All arithmetic uses Decimal to avoid floating-point imprecision.

    Args:
        base_price_per_night: Room's ROOM.BasePrice (DECIMAL(10,2)).
        check_in:             Inclusive check-in date.
        check_out:            Exclusive check-out date.
        tax_rate_percent:     Tax rate (default 10%).

    Returns:
        PriceBreakdown named tuple with all components.
    """
    nights = calculate_nights(check_in, check_out)
    subtotal = (base_price_per_night * nights).quantize(Decimal("0.01"))
    tax_amount = (subtotal * tax_rate_percent / Decimal("100")).quantize(Decimal("0.01"))
    total = subtotal + tax_amount
    return PriceBreakdown(
        nights=nights,
        base_price_per_night=base_price_per_night,
        subtotal=subtotal,
        tax_rate_percent=tax_rate_percent,
        tax_amount=tax_amount,
        total=total,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Booking reference generation
# ─────────────────────────────────────────────────────────────────────────────

def generate_booking_ref(check_in: date | None = None) -> str:
    """
    Generate a unique, human-readable booking reference.
    Format: HK-YYYYMM-XXXXX (e.g., HK-202610-A3B7F)

    Args:
        check_in: Used to embed year+month; defaults to today.

    Returns:
        A reference string that is highly likely to be unique.
        The caller must still enforce uniqueness at the database level.
    """
    d = check_in or today_utc()
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=5))
    return f"HK-{d.strftime('%Y%m')}-{suffix}"


# ─────────────────────────────────────────────────────────────────────────────
# Status transition validation
# ─────────────────────────────────────────────────────────────────────────────

# Allowed booking status transitions: {from_status: {allowed_to_statuses}}
_BOOKING_TRANSITIONS: dict[BookingStatus, set[BookingStatus]] = {
    BookingStatus.RESERVED:    {BookingStatus.CHECKED_IN, BookingStatus.CANCELLED},
    BookingStatus.CHECKED_IN:  {BookingStatus.CHECKED_OUT, BookingStatus.CANCELLED},
    BookingStatus.CHECKED_OUT: set(),   # Terminal
    BookingStatus.CANCELLED:   set(),   # Terminal
}

# Allowed room status transitions
_ROOM_TRANSITIONS: dict[RoomStatus, set[RoomStatus]] = {
    RoomStatus.AVAILABLE:    {RoomStatus.OCCUPIED, RoomStatus.MAINTENANCE, RoomStatus.DIRTY},
    RoomStatus.OCCUPIED:     {RoomStatus.DIRTY},   # Checkout trigger sets DIRTY
    RoomStatus.DIRTY:        {RoomStatus.CLEANING, RoomStatus.AVAILABLE},
    RoomStatus.CLEANING:     {RoomStatus.AVAILABLE, RoomStatus.DIRTY},
    RoomStatus.MAINTENANCE:  {RoomStatus.AVAILABLE},
}

# Allowed cleaning task transitions
_CLEANING_TRANSITIONS: dict[CleaningTaskStatus, set[CleaningTaskStatus]] = {
    CleaningTaskStatus.PENDING:     {CleaningTaskStatus.ASSIGNED, CleaningTaskStatus.IN_PROGRESS, CleaningTaskStatus.CANCELLED},
    CleaningTaskStatus.ASSIGNED:    {CleaningTaskStatus.IN_PROGRESS, CleaningTaskStatus.CANCELLED},
    CleaningTaskStatus.IN_PROGRESS: {CleaningTaskStatus.DONE, CleaningTaskStatus.CANCELLED},
    CleaningTaskStatus.DONE:        set(),
    CleaningTaskStatus.CANCELLED:   set(),
}

# Allowed maintenance request transitions
_MAINTENANCE_TRANSITIONS: dict[MaintenanceStatus, set[MaintenanceStatus]] = {
    MaintenanceStatus.OPEN:        {MaintenanceStatus.IN_PROGRESS, MaintenanceStatus.CANCELLED},
    MaintenanceStatus.IN_PROGRESS: {MaintenanceStatus.DONE, MaintenanceStatus.CANCELLED},
    MaintenanceStatus.DONE:        set(),
    MaintenanceStatus.CANCELLED:   set(),
}


def validate_booking_status_transition(
    current: BookingStatus, new: BookingStatus
) -> None:
    """
    Raise InvalidStatusTransitionError if the transition is not allowed.
    """
    from app.core.exceptions import InvalidStatusTransitionError

    allowed = _BOOKING_TRANSITIONS.get(current, set())
    if new not in allowed:
        raise InvalidStatusTransitionError(
            message=f"Cannot transition booking from {current.value} to {new.value}",
            details={
                "current_status": current.value,
                "requested_status": new.value,
                "allowed_transitions": [s.value for s in allowed],
            },
        )


def validate_room_status_transition(current: RoomStatus, new: RoomStatus) -> None:
    """Raise InvalidStatusTransitionError if the room status transition is not allowed."""
    from app.core.exceptions import InvalidStatusTransitionError

    allowed = _ROOM_TRANSITIONS.get(current, set())
    if new not in allowed:
        raise InvalidStatusTransitionError(
            message=f"Cannot transition room from {current.value} to {new.value}",
            details={
                "current_status": current.value,
                "requested_status": new.value,
                "allowed_transitions": [s.value for s in allowed],
            },
        )


def validate_cleaning_task_transition(
    current: CleaningTaskStatus, new: CleaningTaskStatus
) -> None:
    """Raise InvalidStatusTransitionError if cleaning task transition is not allowed."""
    from app.core.exceptions import InvalidStatusTransitionError

    allowed = _CLEANING_TRANSITIONS.get(current, set())
    if new not in allowed:
        raise InvalidStatusTransitionError(
            message=f"Cannot transition cleaning task from {current.value} to {new.value}",
            details={
                "current_status": current.value,
                "requested_status": new.value,
                "allowed_transitions": [s.value for s in allowed],
            },
        )


def validate_maintenance_transition(
    current: MaintenanceStatus, new: MaintenanceStatus
) -> None:
    """Raise InvalidStatusTransitionError if maintenance status transition is not allowed."""
    from app.core.exceptions import InvalidStatusTransitionError

    allowed = _MAINTENANCE_TRANSITIONS.get(current, set())
    if new not in allowed:
        raise InvalidStatusTransitionError(
            message=f"Cannot transition maintenance request from {current.value} to {new.value}",
            details={
                "current_status": current.value,
                "requested_status": new.value,
                "allowed_transitions": [s.value for s in allowed],
            },
        )


# ─────────────────────────────────────────────────────────────────────────────
# Guest field validation
# ─────────────────────────────────────────────────────────────────────────────

_PHONE_RE = re.compile(r"^\+?[\d\s\-().]{7,30}$")
_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")


def validate_phone(phone: str) -> None:
    """Raise ValidationError if the phone number format is invalid."""
    from app.core.exceptions import ValidationError

    if not _PHONE_RE.match(phone.strip()):
        raise ValidationError(
            message="Invalid phone number format",
            error_code="INVALID_PHONE",
            details={"phone": phone},
        )


def validate_email(email: str) -> None:
    """Raise ValidationError if the email format is invalid."""
    from app.core.exceptions import ValidationError

    if not _EMAIL_RE.match(email.strip()):
        raise ValidationError(
            message="Invalid email address format",
            error_code="INVALID_EMAIL",
            details={"email": email},
        )


# ─────────────────────────────────────────────────────────────────────────────
# Check-in/check-out eligibility
# ─────────────────────────────────────────────────────────────────────────────

def assert_checkin_eligible(
    booking_status: BookingStatus,
    check_in_date: date,
    check_out_date: date,
) -> None:
    """
    Raise CheckinNotEligibleError if the booking is not ready for check-in.
    Allows check-in on the scheduled check-in date or if the date has passed.
    """
    from app.core.exceptions import CheckinNotEligibleError

    if booking_status != BookingStatus.RESERVED:
        raise CheckinNotEligibleError(
            message=f"Only RESERVED bookings can be checked in (current: {booking_status.value})",
            details={"booking_status": booking_status.value},
        )
    current_date = today_utc()
    if current_date > check_out_date:
        raise CheckinNotEligibleError(
            message="Check-out date has already passed; cannot check in",
            details={"check_out": str(check_out_date), "today": str(current_date)},
        )


def assert_checkout_eligible(booking_status: BookingStatus) -> None:
    """Raise CheckoutNotEligibleError if the booking is not in CHECKED_IN status."""
    from app.core.exceptions import CheckoutNotEligibleError

    if booking_status != BookingStatus.CHECKED_IN:
        raise CheckoutNotEligibleError(
            message=f"Only CHECKED_IN bookings can be checked out (current: {booking_status.value})",
            details={"booking_status": booking_status.value},
        )
