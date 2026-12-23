"""
app/api/v1/endpoints/operations.py
──────────────────────────────────
Front-desk and back-of-house operational endpoints:
Check-in, Check-out, Room Status changes, and Daily Operational Reports.
All endpoints require staff privileges (Receptionist, Manager, or System).
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field

from app.agent.tools import HotelServices
from app.api.dependencies import get_services, require_staff
from app.core.security import Actor
from app.domain.enums import RoomStatus
from app.schemas.api import APIResponse
from app.schemas.booking import CheckInResultDTO, CheckOutResultDTO
from app.schemas.operations import (
    DailyOperationalReportDTO,
    MaintenanceRequestCreateDTO,
    MaintenanceRequestDTO,
)
from app.schemas.room import RoomDTO

router = APIRouter(prefix="/operations", tags=["Operations & Front Desk"])


class CheckInRequestDTO(BaseModel):
    booking_id: int = Field(..., description="ID of the reservation checking in.")
    room_id: int | None = Field(default=None, description="Optional physical room override.")


class CheckOutRequestDTO(BaseModel):
    booking_id: int = Field(..., description="ID of the reservation checking out.")


class UpdateRoomStatusRequestDTO(BaseModel):
    status: RoomStatus = Field(..., description="New physical room status.")


@router.post(
    "/check-in",
    response_model=APIResponse[CheckInResultDTO],
    status_code=status.HTTP_200_OK,
    summary="Check in guest",
    description="Transition booking to CHECKED_IN and mark room OCCUPIED. Requires staff role.",
)
def check_in_guest(
    payload: CheckInRequestDTO,
    actor: Actor = Depends(require_staff),
    services: HotelServices = Depends(get_services),
) -> APIResponse[CheckInResultDTO]:
    result = services.checkin_out.check_in(
        booking_id=payload.booking_id,
        room_id=payload.room_id,
    )
    return APIResponse(success=True, data=result)


@router.post(
    "/check-out",
    response_model=APIResponse[CheckOutResultDTO],
    status_code=status.HTTP_200_OK,
    summary="Check out guest",
    description="Transition booking to CHECKED_OUT, mark room DIRTY, and create cleaning task. Requires staff role.",
)
def check_out_guest(
    payload: CheckOutRequestDTO,
    actor: Actor = Depends(require_staff),
    services: HotelServices = Depends(get_services),
) -> APIResponse[CheckOutResultDTO]:
    result = services.checkin_out.check_out(booking_id=payload.booking_id)
    return APIResponse(success=True, data=result)


@router.get(
    "/daily-report",
    response_model=APIResponse[DailyOperationalReportDTO],
    status_code=status.HTTP_200_OK,
    summary="Daily operational summary report",
    description="Aggregate arrivals, departures, overdue checkouts, housekeeping, and occupancy. Requires staff role.",
)
def get_daily_report(
    report_date: date | None = Query(
        default=None, description="Target report date (defaults to today UTC)."
    ),
    actor: Actor = Depends(require_staff),
    services: HotelServices = Depends(get_services),
) -> APIResponse[DailyOperationalReportDTO]:
    report = services.reporting.get_daily_operational_summary(report_date=report_date)
    return APIResponse(success=True, data=report)


@router.patch(
    "/rooms/{room_id}/status",
    response_model=APIResponse[RoomDTO],
    status_code=status.HTTP_200_OK,
    summary="Update room status",
    description="Change physical status of a room (e.g. mark clean or maintenance). Requires staff role.",
)
def update_room_status(
    room_id: int,
    payload: UpdateRoomStatusRequestDTO,
    actor: Actor = Depends(require_staff),
    services: HotelServices = Depends(get_services),
) -> APIResponse[RoomDTO]:
    room = services.rooms.update_room_status(room_id=room_id, new_status=payload.status)
    return APIResponse(success=True, data=room)


@router.post(
    "/maintenance",
    response_model=APIResponse[MaintenanceRequestDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Create maintenance ticket",
    description="Log a maintenance issue for a room. Requires staff role.",
)
def create_maintenance_ticket(
    payload: MaintenanceRequestCreateDTO,
    actor: Actor = Depends(require_staff),
    services: HotelServices = Depends(get_services),
) -> APIResponse[MaintenanceRequestDTO]:
    ticket = services.housekeeping.create_maintenance_request(payload)
    return APIResponse(success=True, data=ticket)
