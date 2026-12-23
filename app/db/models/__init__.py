"""
app/db/models/__init__.py
─────────────────────────
Import all ORM models so SQLAlchemy metadata is populated on import.
"""

from app.db.models.base import Base
from app.db.models.booking import Booking
from app.db.models.cleaning_task import CleaningTask
from app.db.models.customer import Customer
from app.db.models.hotel_info import HotelInfo
from app.db.models.maintenance_request import MaintenanceRequest
from app.db.models.payment import Payment
from app.db.models.room import Room
from app.db.models.staff import Staff

__all__ = [
    "Base",
    "Booking",
    "CleaningTask",
    "Customer",
    "HotelInfo",
    "MaintenanceRequest",
    "Payment",
    "Room",
    "Staff",
]
