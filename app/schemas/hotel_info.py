"""
app/schemas/hotel_info.py
─────────────────────────
Pydantic schemas and DTOs for hotel information, policies, and amenities.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class HotelProfileDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    hotel_name: str = Field(default="Grand Hotel HK")
    hotel_address: str = Field(default="")
    hotel_phone: str = Field(default="")
    hotel_email: str = Field(default="")
    hotel_website: str = Field(default="")
    total_floors: int = Field(default=5)
    total_rooms: int = Field(default=23)


class HotelPoliciesDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    checkin_time: str = Field(default="14:00")
    checkout_time: str = Field(default="12:00")
    early_checkin_allowed: bool = Field(default=True)
    late_checkout_allowed: bool = Field(default=True)
    cancellation_policy: str = Field(default="")
    smoking_policy: str = Field(default="")
    pets_allowed: bool = Field(default=False)
    tax_rate_percent: float = Field(default=10.0)
    currency: str = Field(default="HKD")


class HotelAmenitiesDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    wifi_name: str = Field(default="")
    wifi_password: str = Field(default="")
    restaurant_name: str = Field(default="")
    restaurant_hours: str = Field(default="")
    pool_hours: str = Field(default="")
    gym_hours: str = Field(default="")
    parking_available: bool = Field(default=True)


class ConfigUpdateDTO(BaseModel):
    config_key: str
    config_value: str
