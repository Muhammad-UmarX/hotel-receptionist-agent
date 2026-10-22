"""
app/agent/tools.py
──────────────────
Domain tools for the Hotel Receptionist AI Agent.
Wraps core business services into LangChain-compatible tools with validated Pydantic schemas,
structured error handling, and explicit operational category tags.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Sequence
from sqlalchemy.orm import Session

from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

from app.core.exceptions import HotelAgentError
from app.db.repositories.booking import BookingRepository
from app.db.repositories.cleaning_task import CleaningTaskRepository
from app.db.repositories.customer import CustomerRepository
from app.db.repositories.hotel_info import HotelInfoRepository
from app.db.repositories.maintenance_request import MaintenanceRequestRepository
from app.db.repositories.room import RoomRepository
from app.domain.enums import (
    ApprovalCategory,
    BookingStatus,
    CleaningTaskType,
    RoomStatus,
    RoomType,
    TaskPriority,
)
from app.schemas.booking import BookingCreateDTO, BookingUpdateDTO
from app.schemas.customer import CustomerCreateDTO
from app.schemas.operations import CleaningTaskCreateDTO, MaintenanceRequestCreateDTO
from app.services.availability import AvailabilityService
from app.services.checkin_out import CheckInOutService
from app.services.guests import GuestService
from app.services.hotel_info import HotelInfoService
from app.services.housekeeping import HousekeepingService
from app.services.reporting import ReportingService
from app.services.reservations import ReservationService
from app.services.rooms import RoomManagementService


@dataclass
class HotelServices:
    hotel_info: HotelInfoService
    availability: AvailabilityService
    guests: GuestService
    reservations: ReservationService
    checkin_out: CheckInOutService
    rooms: RoomManagementService
    housekeeping: HousekeepingService
    reporting: ReportingService

    @classmethod
    def from_session(cls, session: Session) -> HotelServices:
        booking_repo = BookingRepository(session)
        room_repo = RoomRepository(session)
        customer_repo = CustomerRepository(session)
        hotel_info_repo = HotelInfoRepository(session)
        cleaning_repo = CleaningTaskRepository(session)
        maintenance_repo = MaintenanceRequestRepository(session)

        return cls(
            hotel_info=HotelInfoService(session=session, repo=hotel_info_repo),
            availability=AvailabilityService(
                session=session, room_repo=room_repo, hotel_info_repo=hotel_info_repo
            ),
            guests=GuestService(session=session, customer_repo=customer_repo),
            reservations=ReservationService(
                booking_repo=booking_repo, room_repo=room_repo, customer_repo=customer_repo
            ),
            checkin_out=CheckInOutService(
                booking_repo=booking_repo, room_repo=room_repo, cleaning_repo=cleaning_repo
            ),
            rooms=RoomManagementService(room_repo=room_repo, booking_repo=booking_repo),
            housekeeping=HousekeepingService(
                cleaning_repo=cleaning_repo,
                maintenance_repo=maintenance_repo,
                room_repo=room_repo,
            ),
            reporting=ReportingService(
                booking_repo=booking_repo,
                room_repo=room_repo,
                cleaning_repo=cleaning_repo,
                maintenance_repo=maintenance_repo,
            ),
        )


def _format_result(data: Any = None, error: str | None = None, error_code: str | None = None) -> dict[str, Any]:
    if error:
        return {"success": False, "error": error, "error_code": error_code or "OPERATION_FAILED"}
    return {"success": True, "data": data}


def create_hotel_tools(services: HotelServices) -> list[BaseTool]:
    """Construct and register all domain tools bound to the active service container."""

    # ── Category A: Hotel Info & Queries ──────────────────────────────────────

    class FAQInput(BaseModel):
        topic: str = Field(..., description="Topic of interest: wifi, parking, pool, gym, dining, checkin, checkout, cancel, pets, smoking, address")

    @tool(args_schema=FAQInput)
    def get_hotel_faq(topic: str) -> dict[str, Any]:
        """Answer general hotel questions (Wi-Fi password, parking, pool hours, dining, checkin/out policies)."""
        try:
            answer = services.hotel_info.format_faq_response(topic)
            return _format_result(answer)
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    @tool
    def get_hotel_profile() -> dict[str, Any]:
        """Get hotel name, full address, contact telephone, email, total floors and rooms."""
        try:
            profile = services.hotel_info.get_profile()
            return _format_result(profile.model_dump())
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    @tool
    def get_hotel_policies() -> dict[str, Any]:
        """Get official hotel policies on check-in time, check-out time, cancellations, pets, smoking, and taxes."""
        try:
            policies = services.hotel_info.get_policies()
            return _format_result(policies.model_dump())
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    # ── Category A: Availability & Rate Quotes ────────────────────────────────

    class SearchAvailabilityInput(BaseModel):
        check_in: str = Field(..., description="Check-in date in YYYY-MM-DD format (inclusive)")
        check_out: str = Field(..., description="Check-out date in YYYY-MM-DD format (exclusive)")
        room_type: str | None = Field(default=None, description="Optional category filter: STANDARD, DELUXE, SUITE")
        guest_count: int | None = Field(default=None, description="Number of staying guests to check capacity")

    @tool(args_schema=SearchAvailabilityInput)
    def search_room_availability(
        check_in: str, check_out: str, room_type: str | None = None, guest_count: int | None = None
    ) -> dict[str, Any]:
        """
        Search available rooms for target dates. Returns structured rate quotations
        including nightly base price, taxes, subtotal, and total stay cost.
        """
        try:
            d_in = date.fromisoformat(check_in)
            d_out = date.fromisoformat(check_out)
            rt = RoomType(room_type.upper()) if room_type else None
            quotes = services.availability.search_available_rooms(
                check_in=d_in, check_out=d_out, room_type=rt, guests=guest_count
            )
            return _format_result([q.model_dump(mode="json") for q in quotes])
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)
        except ValueError as e:
            return _format_result(error=f"Invalid date format or room type: {e}", error_code="INVALID_ARGUMENT")

    # ── Category B: Guest Management ──────────────────────────────────────────

    class GuestCreateInput(BaseModel):
        full_name: str = Field(..., description="Guest full legal name")
        phone: str = Field(..., description="Primary phone number (E.164 compatible)")
        email: str | None = Field(default=None, description="Guest email address")

    @tool(args_schema=GuestCreateInput)
    def create_or_get_guest(full_name: str, phone: str, email: str | None = None) -> dict[str, Any]:
        """
        Look up an existing guest profile by phone number or create a new profile idempotently.
        """
        try:
            customer = services.guests.create_or_get_guest(name=full_name, phone=phone, email=email)
            return _format_result(customer.model_dump())
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    class GuestLookupInput(BaseModel):
        phone: str | None = Field(default=None, description="Phone number")
        customer_id: int | None = Field(default=None, description="Customer database ID")

    @tool(args_schema=GuestLookupInput)
    def get_guest_profile(phone: str | None = None, customer_id: int | None = None) -> dict[str, Any]:
        """Look up guest contact details and identification by phone or customer ID."""
        try:
            if phone:
                customer = services.guests.get_guest_by_phone(phone)
            elif customer_id:
                customer = services.guests.get_guest_by_id(customer_id)
            else:
                return _format_result(error="Either phone or customer_id must be provided", error_code="MISSING_ARGUMENT")
            return _format_result(customer.model_dump())
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    # ── Category C: Reservation Management ────────────────────────────────────

    class ReservationCreateInput(BaseModel):
        customer_id: int = Field(..., description="Customer ID making the reservation")
        room_id: int = Field(..., description="Specific room ID to reserve")
        check_in: str = Field(..., description="Check-in date (YYYY-MM-DD)")
        check_out: str = Field(..., description="Check-out date (YYYY-MM-DD)")
        guest_count: int = Field(default=1, description="Number of guests")
        notes: str | None = Field(default=None, description="Special requests or instructions")
        idempotency_key: str | None = Field(default=None, description="Client idempotency key")

    @tool(args_schema=ReservationCreateInput)
    def create_reservation(
        customer_id: int,
        room_id: int,
        check_in: str,
        check_out: str,
        guest_count: int = 1,
        notes: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """
        Book a hotel room. High-impact Category C action that commits room inventory.
        Requires explicit confirmation from the guest before executing.
        """
        try:
            d_in = date.fromisoformat(check_in)
            d_out = date.fromisoformat(check_out)
            dto = BookingCreateDTO(
                customer_id=customer_id,
                room_id=room_id,
                check_in=d_in,
                check_out=d_out,
                guest_count=guest_count,
                notes=notes,
                idempotency_key=idempotency_key,
            )
            booking = services.reservations.create_reservation(dto)
            return _format_result(booking.model_dump(mode="json"))
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)
        except ValueError as e:
            return _format_result(error=f"Invalid date format: {e}", error_code="INVALID_ARGUMENT")

    class ReservationLookupInput(BaseModel):
        booking_ref: str | None = Field(default=None, description="Booking reference code (e.g. HK-202610-A1B2C)")
        booking_id: int | None = Field(default=None, description="Booking database ID")

    @tool(args_schema=ReservationLookupInput)
    def get_reservation_details(
        booking_ref: str | None = None, booking_id: int | None = None
    ) -> dict[str, Any]:
        """Look up full details of an existing reservation by booking reference or ID."""
        try:
            if booking_ref:
                booking = services.reservations.get_reservation_by_ref(booking_ref)
            elif booking_id:
                booking = services.reservations.get_reservation(booking_id)
            else:
                return _format_result(error="Either booking_ref or booking_id must be provided", error_code="MISSING_ARGUMENT")
            return _format_result(booking.model_dump(mode="json"))
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    class ListGuestBookingsInput(BaseModel):
        customer_id: int = Field(..., description="Customer ID")

    @tool(args_schema=ListGuestBookingsInput)
    def list_guest_reservations(customer_id: int) -> dict[str, Any]:
        """Retrieve booking history and upcoming reservations for a specific guest."""
        try:
            bookings = services.reservations.list_reservations(customer_id=customer_id)
            return _format_result([b.model_dump(mode="json") for b in bookings])
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    class ReservationCancelInput(BaseModel):
        booking_id: int = Field(..., description="Booking ID to cancel")
        reason: str | None = Field(default=None, description="Reason for cancellation")

    @tool(args_schema=ReservationCancelInput)
    def cancel_reservation(booking_id: int, reason: str | None = None) -> dict[str, Any]:
        """
        Cancel a reservation and compute applicable cancellation fees and refunds.
        High-impact Category C action. Requires user confirmation.
        """
        try:
            cancellation = services.reservations.cancel_reservation(booking_id, reason=reason)
            return _format_result(cancellation.model_dump(mode="json"))
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    class ReservationModifyInput(BaseModel):
        booking_id: int = Field(..., description="Booking ID to modify")
        check_in: str | None = Field(default=None, description="New check-in date (YYYY-MM-DD)")
        check_out: str | None = Field(default=None, description="New check-out date (YYYY-MM-DD)")
        room_id: int | None = Field(default=None, description="New room ID if switching rooms")
        notes: str | None = Field(default=None, description="Updated notes")

    @tool(args_schema=ReservationModifyInput)
    def modify_reservation(
        booking_id: int,
        check_in: str | None = None,
        check_out: str | None = None,
        room_id: int | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """
        Modify dates or room for an active reservation with availability re-validation.
        High-impact Category C action.
        """
        try:
            d_in = date.fromisoformat(check_in) if check_in else None
            d_out = date.fromisoformat(check_out) if check_out else None
            dto = BookingUpdateDTO(check_in=d_in, check_out=d_out, room_id=room_id, notes=notes)
            updated = services.reservations.modify_reservation(booking_id, dto)
            return _format_result(updated.model_dump(mode="json"))
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    # ── Category C: Front Desk Check-in / Check-out ───────────────────────────

    class CheckInInput(BaseModel):
        booking_id: int = Field(..., description="Booking ID to check in")
        room_id: int | None = Field(default=None, description="Optional room re-assignment at check-in")

    @tool(args_schema=CheckInInput)
    def check_in_guest(booking_id: int, room_id: int | None = None) -> dict[str, Any]:
        """
        Check in an arriving guest. Marks booking CHECKED_IN and room OCCUPIED.
        Front-desk staff operation.
        """
        try:
            result = services.checkin_out.check_in(booking_id, room_id=room_id)
            return _format_result(result.model_dump(mode="json"))
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    class CheckOutInput(BaseModel):
        booking_id: int = Field(..., description="Booking ID to check out")

    @tool(args_schema=CheckOutInput)
    def check_out_guest(booking_id: int) -> dict[str, Any]:
        """
        Check out a departing guest. Marks booking CHECKED_OUT, marks room DIRTY,
        and automatically dispatches a turnover cleaning task.
        """
        try:
            result = services.checkin_out.check_out(booking_id)
            return _format_result(result.model_dump(mode="json"))
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    class DateFilterInput(BaseModel):
        target_date: str | None = Field(default=None, description="Target date in YYYY-MM-DD format (default today)")

    @tool(args_schema=DateFilterInput)
    def get_daily_arrivals(target_date: str | None = None) -> dict[str, Any]:
        """Retrieve list of guests scheduled to check in on target date."""
        try:
            d = date.fromisoformat(target_date) if target_date else None
            arrivals = services.checkin_out.get_expected_arrivals(d)
            return _format_result([b.model_dump(mode="json") for b in arrivals])
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    @tool(args_schema=DateFilterInput)
    def get_daily_departures(target_date: str | None = None) -> dict[str, Any]:
        """Retrieve list of guests scheduled to check out on target date."""
        try:
            d = date.fromisoformat(target_date) if target_date else None
            departures = services.checkin_out.get_expected_departures(d)
            return _format_result([b.model_dump(mode="json") for b in departures])
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    @tool
    def get_overdue_checkouts() -> dict[str, Any]:
        """Find guests whose checkout date has passed but who remain checked in."""
        try:
            overdue = services.checkin_out.get_overdue_checkouts()
            return _format_result([b.model_dump(mode="json") for b in overdue])
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    # ── Category B & C: Operations, Housekeeping, Maintenance ─────────────────

    class ListRoomsInput(BaseModel):
        status: str | None = Field(default=None, description="Filter: AVAILABLE, OCCUPIED, DIRTY, CLEANING, MAINTENANCE")
        room_type: str | None = Field(default=None, description="Filter: STANDARD, DELUXE, SUITE")

    @tool(args_schema=ListRoomsInput)
    def list_rooms(status: str | None = None, room_type: str | None = None) -> dict[str, Any]:
        """List physical rooms with their operational status and categories."""
        try:
            st = RoomStatus(status.upper()) if status else None
            rt = RoomType(room_type.upper()) if room_type else None
            rooms = services.rooms.list_rooms(status=st, room_type=rt)
            return _format_result([r.model_dump() for r in rooms])
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    class UpdateRoomStatusInput(BaseModel):
        room_id: int = Field(..., description="Target room ID")
        new_status: str = Field(..., description="New status: AVAILABLE, OCCUPIED, DIRTY, CLEANING, MAINTENANCE")

    @tool(args_schema=UpdateRoomStatusInput)
    def update_room_status(room_id: int, new_status: str) -> dict[str, Any]:
        """Update operational status of a physical room (e.g. mark clean or out of service)."""
        try:
            st = RoomStatus(new_status.upper())
            room = services.rooms.update_room_status(room_id, st)
            return _format_result(room.model_dump())
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    class CleaningTaskInput(BaseModel):
        room_id: int = Field(..., description="Room to clean")
        task_type: str = Field(default="TURNOVER", description="Task type: DAILY, TURNOVER, DEEP_CLEAN, TOUCH_UP")
        priority: str = Field(default="NORMAL", description="Priority: LOW, NORMAL, HIGH")
        notes: str | None = Field(default=None, description="Special cleaning instructions")

    @tool(args_schema=CleaningTaskInput)
    def create_cleaning_task(
        room_id: int, task_type: str = "TURNOVER", priority: str = "NORMAL", notes: str | None = None
    ) -> dict[str, Any]:
        """Create a housekeeping cleaning task for a room."""
        try:
            tt = CleaningTaskType(task_type.upper())
            p = TaskPriority(priority.upper())
            dto = CleaningTaskCreateDTO(room_id=room_id, task_type=tt, priority=p, notes=notes)
            task = services.housekeeping.create_cleaning_task(dto)
            return _format_result(task.model_dump(mode="json"))
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    class MaintenanceRequestInput(BaseModel):
        room_id: int = Field(..., description="Room requiring maintenance")
        note: str = Field(..., description="Description of the repair or issue")

    @tool(args_schema=MaintenanceRequestInput)
    def create_maintenance_request(room_id: int, note: str) -> dict[str, Any]:
        """Submit a room maintenance or facility repair request."""
        try:
            dto = MaintenanceRequestCreateDTO(room_id=room_id, note=note)
            mr = services.housekeeping.create_maintenance_request(dto)
            return _format_result(mr.model_dump(mode="json"))
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    @tool(args_schema=DateFilterInput)
    def get_operational_summary(target_date: str | None = None) -> dict[str, Any]:
        """Generate comprehensive daily front-desk operational metrics and occupancy summary."""
        try:
            d = date.fromisoformat(target_date) if target_date else None
            summary = services.reporting.get_daily_operational_summary(d)
            return _format_result(summary.model_dump(mode="json"))
        except HotelAgentError as e:
            return _format_result(error=e.message, error_code=e.error_code)

    return [
        get_hotel_faq,
        get_hotel_profile,
        get_hotel_policies,
        search_room_availability,
        create_or_get_guest,
        get_guest_profile,
        create_reservation,
        get_reservation_details,
        list_guest_reservations,
        cancel_reservation,
        modify_reservation,
        check_in_guest,
        check_out_guest,
        get_daily_arrivals,
        get_daily_departures,
        get_overdue_checkouts,
        list_rooms,
        update_room_status,
        create_cleaning_task,
        create_maintenance_request,
        get_operational_summary,
    ]
