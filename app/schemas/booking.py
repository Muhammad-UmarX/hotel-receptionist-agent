"""
app/schemas/booking.py
──────────────────────
Pydantic schemas and DTOs for booking management, cancellations, and check-in/out.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import BookingStatus, RoomStatus
from app.schemas.customer import CustomerDTO
from app.schemas.room import RoomDTO


class BookingDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    booking_id: int = Field(..., validation_alias="BookingId", description="Unique booking ID")
    customer_id: int = Field(..., validation_alias="CustomerId", description="Associated guest ID")
    room_id: int = Field(..., validation_alias="RoomId", description="Assigned room ID")
    check_in: date = Field(..., validation_alias="CheckIn", description="Scheduled check-in date")
    check_out: date = Field(
        ..., validation_alias="CheckOut", description="Scheduled check-out date"
    )
    status: BookingStatus = Field(
        ..., validation_alias="Status", description="Current booking status"
    )
    booking_ref: str | None = Field(
        default=None, validation_alias="BookingRef", description="Human-readable booking reference"
    )
    checked_in_at: datetime | None = Field(
        default=None, validation_alias="CheckedIn_at", description="Actual check-in timestamp"
    )
    checked_out_at: datetime | None = Field(
        default=None, validation_alias="CheckedOut_at", description="Actual check-out timestamp"
    )
    notes: str | None = Field(
        default=None, validation_alias="Notes", description="Special requests or internal notes"
    )
    idempotency_key: str | None = Field(
        default=None, validation_alias="IdempotencyKey", description="Client idempotency key"
    )
    version: int | None = Field(
        default=1, validation_alias="version", description="Optimistic locking version"
    )
    created_at: datetime | None = Field(
        default=None, validation_alias="Created_at", description="Booking creation timestamp"
    )

    customer: CustomerDTO | None = Field(default=None, description="Eagerly loaded customer info")
    room: RoomDTO | None = Field(default=None, description="Eagerly loaded room info")


class BookingCreateDTO(BaseModel):
    customer_id: int = Field(..., gt=0, description="Customer database ID")
    room_id: int = Field(..., gt=0, description="Room database ID")
    check_in: date = Field(..., description="Check-in date (inclusive)")
    check_out: date = Field(..., description="Check-out date (exclusive)")
    guest_count: int = Field(default=1, ge=1, description="Number of guests staying")
    notes: str | None = Field(default=None, max_length=500, description="Optional booking notes")
    idempotency_key: str | None = Field(
        default=None, max_length=64, description="Optional unique key to prevent duplicate booking"
    )


class BookingUpdateDTO(BaseModel):
    check_in: date | None = Field(default=None, description="New check-in date")
    check_out: date | None = Field(default=None, description="New check-out date")
    room_id: int | None = Field(default=None, gt=0, description="New room ID")
    notes: str | None = Field(default=None, max_length=500, description="Updated notes")
    expected_version: int | None = Field(
        default=None, description="Current version for optimistic locking"
    )


class BookingCancellationDTO(BaseModel):
    booking_id: int
    booking_ref: str | None
    status: BookingStatus
    cancellation_fee_percent: Decimal
    cancellation_fee: Decimal
    refund_amount: Decimal
    cancelled_at: datetime
    notes: str | None = None


class CheckInResultDTO(BaseModel):
    booking_id: int
    booking_ref: str | None
    room_id: int
    room_no: str
    checked_in_at: datetime
    status: BookingStatus


class CheckOutResultDTO(BaseModel):
    booking_id: int
    booking_ref: str | None
    room_id: int
    room_no: str
    checked_out_at: datetime
    status: BookingStatus
    room_status: RoomStatus
