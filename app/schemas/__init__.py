# app/schemas/__init__.py
"""Pydantic schemas and DTOs for the Hotel Receptionist system."""
from app.schemas.customer import CustomerCreateDTO, CustomerDTO, CustomerUpdateDTO
from app.schemas.hotel_info import HotelAmenitiesDTO, HotelPoliciesDTO, HotelProfileDTO
from app.schemas.room import OccupancySummaryDTO, RoomDTO, RoomRateQuoteDTO
from app.schemas.booking import (
    BookingCancellationDTO,
    BookingCreateDTO,
    BookingDTO,
    BookingUpdateDTO,
    CheckInResultDTO,
    CheckOutResultDTO,
)
from app.schemas.operations import (
    CleaningTaskCreateDTO,
    CleaningTaskDTO,
    CleaningTaskUpdateDTO,
    DailyOperationalReportDTO,
    MaintenanceRequestCreateDTO,
    MaintenanceRequestDTO,
    MaintenanceRequestUpdateDTO,
)

__all__ = [
    "CustomerDTO",
    "CustomerCreateDTO",
    "CustomerUpdateDTO",
    "HotelProfileDTO",
    "HotelPoliciesDTO",
    "HotelAmenitiesDTO",
    "RoomDTO",
    "RoomRateQuoteDTO",
    "OccupancySummaryDTO",
    "BookingDTO",
    "BookingCreateDTO",
    "BookingUpdateDTO",
    "BookingCancellationDTO",
    "CheckInResultDTO",
    "CheckOutResultDTO",
    "CleaningTaskDTO",
    "CleaningTaskCreateDTO",
    "CleaningTaskUpdateDTO",
    "MaintenanceRequestDTO",
    "MaintenanceRequestCreateDTO",
    "MaintenanceRequestUpdateDTO",
    "DailyOperationalReportDTO",
]
