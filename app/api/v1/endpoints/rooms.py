"""
app/api/v1/endpoints/rooms.py
─────────────────────────────
Room inventory, availability search, and rate quotation endpoints.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, status

from app.agent.tools import HotelServices
from app.api.dependencies import get_services
from app.domain.enums import RoomStatus, RoomType
from app.schemas.api import APIResponse
from app.schemas.room import RoomDTO, RoomRateQuoteDTO

router = APIRouter(prefix="/rooms", tags=["Rooms & Availability"])


@router.get(
    "/availability",
    response_model=APIResponse[list[RoomRateQuoteDTO]],
    status_code=status.HTTP_200_OK,
    summary="Search room availability and stay quotations",
    description="Calculate exact stay rates, taxes, and availability for given dates and guest count.",
)
def search_availability(
    check_in: date = Query(..., description="Check-in date (YYYY-MM-DD)."),
    check_out: date = Query(..., description="Check-out date (YYYY-MM-DD)."),
    room_type: RoomType | None = Query(default=None, description="Optional room category filter."),
    guests: int | None = Query(default=None, ge=1, le=10, description="Number of guests."),
    services: HotelServices = Depends(get_services),
) -> APIResponse[list[RoomRateQuoteDTO]]:
    quotes = services.availability.search_available_rooms(
        check_in=check_in,
        check_out=check_out,
        room_type=room_type,
        guests=guests,
    )
    return APIResponse(success=True, data=quotes)


@router.get(
    "/{room_id}",
    response_model=APIResponse[RoomDTO],
    status_code=status.HTTP_200_OK,
    summary="Get room details",
    description="Retrieve details and physical status for a specific room.",
)
def get_room_details(
    room_id: int,
    services: HotelServices = Depends(get_services),
) -> APIResponse[RoomDTO]:
    room = services.rooms.get_room(room_id)
    return APIResponse(success=True, data=room)


@router.get(
    "",
    response_model=APIResponse[list[RoomDTO]],
    status_code=status.HTTP_200_OK,
    summary="List rooms",
    description="List all hotel rooms with optional category and operational status filters.",
)
def list_rooms(
    status: RoomStatus | None = Query(default=None, description="Filter by room status."),
    room_type: RoomType | None = Query(default=None, description="Filter by room category."),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    services: HotelServices = Depends(get_services),
) -> APIResponse[list[RoomDTO]]:
    rooms = services.rooms.list_rooms(
        status=status,
        room_type=room_type,
        offset=offset,
        limit=limit,
    )
    return APIResponse(success=True, data=list(rooms))
