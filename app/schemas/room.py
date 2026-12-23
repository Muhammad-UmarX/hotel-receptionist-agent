"""
app/schemas/room.py
───────────────────
Pydantic schemas and DTOs for rooms, availability search, and rate quotes.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import RoomStatus, RoomType


class RoomDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    room_id: int = Field(..., validation_alias="RoomId", description="Unique room database ID")
    room_no: str = Field(..., validation_alias="RoomNo", description="Room door number, e.g. 101")
    room_type: RoomType = Field(..., validation_alias="RoomType", description="Room classification")
    base_price: Decimal = Field(
        ..., validation_alias="BasePrice", description="Nightly base rate before taxes"
    )
    capacity: int = Field(..., validation_alias="Capacity", description="Maximum guest occupancy")
    status: RoomStatus = Field(
        ..., validation_alias="Status", description="Current operational status"
    )


class RoomRateQuoteDTO(BaseModel):
    """
    Quotation for a specific room over requested dates.
    Carries explicit flag distinguishing quotations from confirmed reservations.
    """

    model_config = ConfigDict(from_attributes=True)

    is_quotation: bool = Field(default=True, description="Always True for pre-booking quotes")
    room_id: int
    room_no: str
    room_type: RoomType
    capacity: int
    check_in: date
    check_out: date
    nights: int
    nightly_rate: Decimal
    subtotal: Decimal
    tax_rate_percent: Decimal
    tax_amount: Decimal
    total_estimated_cost: Decimal
    currency: str = Field(default="HKD")


class OccupancySummaryDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    total_rooms: int
    counts_by_status: dict[str, int]
    available_count: int
    occupied_count: int
    dirty_count: int
    cleaning_count: int
    maintenance_count: int
