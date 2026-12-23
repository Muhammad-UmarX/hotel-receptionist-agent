"""
app/services/availability.py
────────────────────────────
Availability and Room Search Service.
Handles date-range availability checks, capacity filtering, and stay price quotations.
Enforces half-open interval semantics: [checkin, checkout).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import RoomNotFoundError
from app.db.models.room import Room
from app.db.repositories.hotel_info import HotelInfoRepository
from app.db.repositories.room import RoomRepository
from app.domain.enums import RoomStatus, RoomType
from app.domain.rules import calculate_booking_price, validate_booking_dates
from app.schemas.room import OccupancySummaryDTO, RoomDTO, RoomRateQuoteDTO


class AvailabilityService:
    """
    Business service for room availability search, occupancy, and quotation generation.
    All availability logic strictly adheres to half-open interval overlap math:
    a room is available on the date an existing reservation checks out.
    """

    def __init__(
        self,
        session: Session,
        room_repo: RoomRepository | None = None,
        hotel_info_repo: HotelInfoRepository | None = None,
    ) -> None:
        self._session = session
        self._room_repo = room_repo or RoomRepository(session)
        self._hotel_info_repo = hotel_info_repo or HotelInfoRepository(session)

    def _get_tax_rate(self) -> Decimal:
        """Fetch configured hotel tax rate or default to 10%."""
        tax_str = self._hotel_info_repo.get_value("tax_rate_percent", "10")
        try:
            return Decimal(tax_str or "10")
        except Exception:
            return Decimal("10")

    def search_available_rooms(
        self,
        check_in: date,
        check_out: date,
        room_type: RoomType | str | None = None,
        guests: int | None = None,
    ) -> list[RoomRateQuoteDTO]:
        """
        Search for available rooms matching date range, optional category, and guest count.
        Returns a list of structured quotations with exact pricing breakdown.
        """
        # 1. Enforce domain date rules (raises PastDateError / InvalidDateRangeError)
        validate_booking_dates(check_in, check_out)

        # 2. Normalize room_type parameter if supplied as string
        rt_enum: RoomType | None = None
        if isinstance(room_type, str) and room_type.strip():
            try:
                rt_enum = RoomType(room_type.strip().upper())
            except ValueError:
                # If invalid room type passed, return empty quotes
                return []
        elif isinstance(room_type, RoomType):
            rt_enum = room_type

        # 3. Query repository for available rooms (half-open interval check)
        available_rooms: Sequence[Room] = self._room_repo.get_available_rooms(
            check_in=check_in,
            check_out=check_out,
            room_type=rt_enum,
            min_capacity=guests,
        )

        tax_rate = self._get_tax_rate()
        quotes: list[RoomRateQuoteDTO] = []

        for room in available_rooms:
            pricing = calculate_booking_price(
                base_price_per_night=Decimal(str(room.BasePrice)),
                check_in=check_in,
                check_out=check_out,
                tax_rate_percent=tax_rate,
            )
            quotes.append(
                RoomRateQuoteDTO(
                    is_quotation=True,
                    room_id=room.RoomId,
                    room_no=room.RoomNo,
                    room_type=room.RoomType,
                    capacity=room.Capacity,
                    check_in=check_in,
                    check_out=check_out,
                    nights=pricing.nights,
                    nightly_rate=pricing.base_price_per_night,
                    subtotal=pricing.subtotal,
                    tax_rate_percent=pricing.tax_rate_percent,
                    tax_amount=pricing.tax_amount,
                    total_estimated_cost=pricing.total,
                    currency="HKD",
                )
            )

        return quotes

    def check_room_available(
        self,
        room_id: int,
        check_in: date,
        check_out: date,
    ) -> bool:
        """Verify whether a specific room is free for the target date range."""
        validate_booking_dates(check_in, check_out)
        available = self._room_repo.get_available_rooms(check_in, check_out)
        return any(r.RoomId == room_id for r in available)

    def get_room_by_id(self, room_id: int) -> RoomDTO:
        """Retrieve room details by primary key."""
        room = self._room_repo.get_by_id(room_id)
        if room is None:
            raise RoomNotFoundError(message=f"Room with ID {room_id} not found")
        return RoomDTO.model_validate(room)

    def get_room_by_number(self, room_no: str) -> RoomDTO:
        """Retrieve room details by door number (e.g., '101')."""
        room = self._room_repo.get_by_room_no(room_no)
        if room is None:
            raise RoomNotFoundError(message=f"Room with number '{room_no}' not found")
        return RoomDTO.model_validate(room)

    def get_occupancy_summary(self) -> OccupancySummaryDTO:
        """Return an aggregate breakdown of rooms across operational statuses."""
        counts = self._room_repo.get_occupancy_summary()
        total = sum(counts.values())
        return OccupancySummaryDTO(
            total_rooms=total,
            counts_by_status=counts,
            available_count=counts.get(RoomStatus.AVAILABLE.value, 0),
            occupied_count=counts.get(RoomStatus.OCCUPIED.value, 0),
            dirty_count=counts.get(RoomStatus.DIRTY.value, 0),
            cleaning_count=counts.get(RoomStatus.CLEANING.value, 0),
            maintenance_count=counts.get(RoomStatus.MAINTENANCE.value, 0),
        )

    def find_cheapest_available_room(
        self,
        check_in: date,
        check_out: date,
        room_type: RoomType | str | None = None,
        guests: int | None = None,
    ) -> RoomRateQuoteDTO | None:
        """Return the lowest-priced available room quote for the requested stay, or None."""
        quotes = self.search_available_rooms(
            check_in=check_in,
            check_out=check_out,
            room_type=room_type,
            guests=guests,
        )
        if not quotes:
            return None
        return min(quotes, key=lambda q: q.total_estimated_cost)

    def list_room_types(self) -> list[dict[str, object]]:
        """Summarize room categories with capacities, nightly price ranges, and counts."""
        all_rooms = self._room_repo.get_all(limit=200)
        grouped: dict[RoomType, list[Room]] = {}
        for room in all_rooms:
            grouped.setdefault(room.RoomType, []).append(room)

        summaries: list[dict[str, object]] = []
        for rtype in RoomType:
            rooms_in_cat = grouped.get(rtype, [])
            if not rooms_in_cat:
                continue
            prices = [Decimal(str(r.BasePrice)) for r in rooms_in_cat]
            capacities = [r.Capacity for r in rooms_in_cat]
            available_now = sum(1 for r in rooms_in_cat if r.Status == RoomStatus.AVAILABLE)
            summaries.append(
                {
                    "room_type": rtype.value,
                    "total_rooms": len(rooms_in_cat),
                    "available_now": available_now,
                    "min_capacity": min(capacities),
                    "max_capacity": max(capacities),
                    "min_base_price": str(min(prices)),
                    "max_base_price": str(max(prices)),
                    "currency": "HKD",
                }
            )
        return summaries
