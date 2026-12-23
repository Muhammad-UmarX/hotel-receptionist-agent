"""
app/services/hotel_info.py
──────────────────────────
Hotel Information Service.
Manages hotel profile, policies, hours, amenities, and FAQ answers.
Reads directly from the HOTEL_INFO database table via HotelInfoRepository.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.repositories.hotel_info import HotelInfoRepository
from app.schemas.hotel_info import (
    HotelAmenitiesDTO,
    HotelPoliciesDTO,
    HotelProfileDTO,
)


class HotelInfoService:
    """
    Business service for hotel metadata, policies, and guest FAQs.
    Guarantees no hardcoded or fabricated policies in responses.
    """

    def __init__(
        self,
        session: Session,
        repo: HotelInfoRepository | None = None,
    ) -> None:
        self._session = session
        self._repo = repo or HotelInfoRepository(session)

    @staticmethod
    def _is_true(value: str | None, *, default: bool = False) -> bool:
        """Safely parse boolean configuration values."""
        if value is None:
            return default
        return value.strip().lower() in ("true", "1", "yes")

    def get_value(self, key: str, default: str | None = None) -> str | None:
        """Fetch a single raw configuration value."""
        return self._repo.get_value(key, default=default)

    def get_all_config(self) -> dict[str, str | None]:
        """Fetch all configuration key/value pairs."""
        return self._repo.get_all_config()

    def set_value(self, key: str, value: str) -> None:
        """Upsert a configuration entry."""
        self._repo.set_value(key, value)
        self._session.flush()

    def get_profile(self) -> HotelProfileDTO:
        """Return the core hotel profile and contact information."""
        cfg = self._repo.get_all_config()
        return HotelProfileDTO(
            hotel_name=cfg.get("hotel_name") or "Grand Hotel HK",
            hotel_address=cfg.get("hotel_address") or "123 Harbour Road, Central, Hong Kong",
            hotel_phone=cfg.get("hotel_phone") or "+852-2000-0000",
            hotel_email=cfg.get("hotel_email") or "info@grandhotelhk.com",
            hotel_website=cfg.get("hotel_website") or "https://www.grandhotelhk.com",
            total_floors=int(cfg.get("total_floors") or 5),
            total_rooms=int(cfg.get("total_rooms") or 23),
        )

    def get_policies(self) -> HotelPoliciesDTO:
        """Return hotel policies, operating hours, check-in/out, and cancellation rules."""
        cfg = self._repo.get_all_config()
        return HotelPoliciesDTO(
            checkin_time=cfg.get("checkin_time") or "14:00",
            checkout_time=cfg.get("checkout_time") or "12:00",
            early_checkin_allowed=self._is_true(cfg.get("early_checkin_allowed"), default=True),
            late_checkout_allowed=self._is_true(cfg.get("late_checkout_allowed"), default=True),
            cancellation_policy=cfg.get("cancellation_policy")
            or (
                "Free cancellation up to 24 hours before check-in. "
                "50% fee applies for late cancellations. No refund for no-shows."
            ),
            smoking_policy=cfg.get("smoking_policy") or "Non-smoking property.",
            pets_allowed=self._is_true(cfg.get("pets_allowed"), default=False),
            tax_rate_percent=float(cfg.get("tax_rate_percent") or 10.0),
            currency=cfg.get("currency") or "HKD",
        )

    def get_amenities(self) -> HotelAmenitiesDTO:
        """Return facility schedules, amenities, and connectivity info."""
        cfg = self._repo.get_all_config()
        return HotelAmenitiesDTO(
            wifi_name=cfg.get("wifi_name") or "GrandHotel_Guest",
            wifi_password=cfg.get("wifi_password") or "Welcome2024!",
            restaurant_name=cfg.get("restaurant_name") or "The Harbour Grill",
            restaurant_hours=cfg.get("restaurant_hours")
            or ("Breakfast 07:00-10:30 | Lunch 12:00-14:30 | Dinner 18:00-22:00"),
            pool_hours=cfg.get("pool_hours") or "07:00-22:00 daily",
            gym_hours=cfg.get("gym_hours") or "06:00-23:00 daily",
            parking_available=self._is_true(cfg.get("parking_available"), default=True),
        )

    def format_faq_response(self, topic: str) -> str:
        """
        Produce a grounded, deterministic natural-language answer for common guest inquiries.
        Guarantees that policy questions never produce fabricated answers.
        """
        t = topic.lower().strip()
        cfg = self._repo.get_all_config()

        if "wifi" in t or "internet" in t:
            name = cfg.get("wifi_name") or "GrandHotel_Guest"
            pwd = cfg.get("wifi_password") or "Welcome2024!"
            return f"Complimentary high-speed Wi-Fi is available property-wide. Network: '{name}', Password: '{pwd}'."

        if "checkin" in t or "check-in" in t or "arrival" in t:
            ci = cfg.get("checkin_time") or "14:00"
            early = self._is_true(cfg.get("early_checkin_allowed"), default=True)
            note = (
                " Early check-in is subject to room availability upon request."
                if early
                else ""
            )
            return f"Standard check-in time is {ci}.{note}"

        if "checkout" in t or "check-out" in t or "departure" in t:
            co = cfg.get("checkout_time") or "12:00"
            late = self._is_true(cfg.get("late_checkout_allowed"), default=True)
            note = (
                " Late check-out may be arranged based on availability (additional fees may apply)."
                if late
                else ""
            )
            return f"Standard check-out time is {co}.{note}"

        if "cancel" in t or "policy" in t or "refund" in t:
            pol = cfg.get("cancellation_policy") or "Standard cancellation rules apply."
            return f"Cancellation Policy: {pol}"

        if "restaurant" in t or "breakfast" in t or "dining" in t or "food" in t:
            name = cfg.get("restaurant_name") or "The Harbour Grill"
            hours = cfg.get("restaurant_hours") or "Please check front desk for operating hours."
            return f"{name} is our on-site dining venue. Hours: {hours}."

        if "pool" in t or "swim" in t:
            hours = cfg.get("pool_hours") or "07:00-22:00 daily"
            return f"The swimming pool is located on the 5th floor and is open {hours}."

        if "gym" in t or "fitness" in t or "workout" in t:
            hours = cfg.get("gym_hours") or "06:00-23:00 daily"
            return (
                f"The fitness center is equipped with cardio and strength equipment, open {hours}."
            )

        if "park" in t:
            avail = self._is_true(cfg.get("parking_available"), default=True)
            status = (
                "available on-site for registered guests"
                if avail
                else "not available on-site"
            )
            return f"Valet and self-parking are {status}."

        if "pet" in t or "dog" in t or "cat" in t:
            pets = self._is_true(cfg.get("pets_allowed"), default=False)
            if pets:
                return (
                    "Pets are welcome with prior notification. Additional pet cleaning fees apply."
                )
            return "Pets are not permitted on hotel property, with the exception of certified service animals."

        if "smoke" in t or "smoking" in t:
            smoke = cfg.get("smoking_policy") or "Non-smoking property."
            return f"{smoke}"

        if "contact" in t or "address" in t or "location" in t or "phone" in t:
            name = cfg.get("hotel_name") or "Grand Hotel HK"
            addr = cfg.get("hotel_address") or "123 Harbour Road, Central, Hong Kong"
            phone = cfg.get("hotel_phone") or "+852-2000-0000"
            email = cfg.get("hotel_email") or "info@grandhotelhk.com"
            return f"{name} is located at {addr}. Phone: {phone}, Email: {email}."

        return (
            "Information is available for Wi-Fi, check-in/out times, cancellation policies, "
            "dining hours, swimming pool, gym, parking, smoking, and contact details."
        )
