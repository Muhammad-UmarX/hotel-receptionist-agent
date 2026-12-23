"""
tests/unit/test_services.py
───────────────────────────
Unit tests for Slice 3 services (HotelInfoService, AvailabilityService, GuestService).
Tests use mocked or isolated mock repositories to verify business logic, validations,
quotation pricing, and error handling with zero database side effects.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from app.core.exceptions import (
    CustomerNotFoundError,
    DuplicateGuestError,
    InvalidDateRangeError,
    PastDateError,
    RoomNotFoundError,
    ValidationError,
)
from app.db.models.customer import Customer
from app.db.models.room import Room
from app.domain.enums import RoomStatus, RoomType
from app.schemas.customer import CustomerDTO
from app.schemas.hotel_info import HotelAmenitiesDTO, HotelPoliciesDTO, HotelProfileDTO
from app.schemas.room import OccupancySummaryDTO, RoomDTO, RoomRateQuoteDTO
from app.services.availability import AvailabilityService
from app.services.guests import GuestService
from app.services.hotel_info import HotelInfoService

# ─────────────────────────────────────────────────────────────────────────────
# TestHotelInfoService
# ─────────────────────────────────────────────────────────────────────────────


class TestHotelInfoService:
    @pytest.fixture()
    def mock_repo(self):
        repo = MagicMock()
        repo.get_all_config.return_value = {
            "hotel_name": "Grand Hotel HK",
            "hotel_address": "123 Harbour Road, Central, Hong Kong",
            "hotel_phone": "+852-2000-0000",
            "hotel_email": "info@grandhotelhk.com",
            "hotel_website": "https://www.grandhotelhk.com",
            "total_floors": "5",
            "total_rooms": "23",
            "checkin_time": "14:00",
            "checkout_time": "12:00",
            "early_checkin_allowed": "true",
            "late_checkout_allowed": "true",
            "cancellation_policy": "Free cancellation up to 24 hours before check-in.",
            "smoking_policy": "Non-smoking property.",
            "pets_allowed": "false",
            "tax_rate_percent": "10",
            "currency": "HKD",
            "wifi_name": "GrandHotel_Guest",
            "wifi_password": "Welcome2024!",
            "restaurant_name": "The Harbour Grill",
            "restaurant_hours": "07:00-22:00",
            "pool_hours": "07:00-22:00 daily",
            "gym_hours": "06:00-23:00 daily",
            "parking_available": "true",
        }
        return repo

    @pytest.fixture()
    def service(self, mock_repo):
        session = MagicMock()
        return HotelInfoService(session=session, repo=mock_repo)

    def test_get_profile(self, service: HotelInfoService) -> None:
        profile = service.get_profile()
        assert isinstance(profile, HotelProfileDTO)
        assert profile.hotel_name == "Grand Hotel HK"
        assert profile.total_rooms == 23

    def test_get_policies(self, service: HotelInfoService) -> None:
        policies = service.get_policies()
        assert isinstance(policies, HotelPoliciesDTO)
        assert policies.checkin_time == "14:00"
        assert policies.checkout_time == "12:00"
        assert policies.tax_rate_percent == 10.0
        assert policies.early_checkin_allowed is True
        assert policies.pets_allowed is False

    def test_get_amenities(self, service: HotelInfoService) -> None:
        amenities = service.get_amenities()
        assert isinstance(amenities, HotelAmenitiesDTO)
        assert amenities.wifi_name == "GrandHotel_Guest"
        assert amenities.wifi_password == "Welcome2024!"
        assert amenities.parking_available is True

    def test_get_value(self, service: HotelInfoService, mock_repo) -> None:
        mock_repo.get_value.return_value = "HKD"
        val = service.get_value("currency", default="USD")
        assert val == "HKD"
        mock_repo.get_value.assert_called_once_with("currency", default="USD")

    def test_set_value(self, service: HotelInfoService, mock_repo) -> None:
        service.set_value("wifi_password", "SecretPass2026")
        mock_repo.set_value.assert_called_once_with("wifi_password", "SecretPass2026")

    @pytest.mark.parametrize(
        ("topic", "expected_substring"),
        [
            ("wifi", "Welcome2024!"),
            ("internet", "GrandHotel_Guest"),
            ("checkin", "14:00"),
            ("check-in", "14:00"),
            ("checkout", "12:00"),
            ("cancel", "Free cancellation"),
            ("restaurant", "The Harbour Grill"),
            ("dining", "The Harbour Grill"),
            ("pool", "5th floor"),
            ("gym", "fitness"),
            ("parking", "available on-site"),
            ("pets", "not permitted"),
            ("smoking", "Non-smoking"),
            ("address", "123 Harbour Road"),
            ("unknown_topic_xyz", "Information is available for"),
        ],
    )
    def test_format_faq_response(
        self,
        service: HotelInfoService,
        topic: str,
        expected_substring: str,
    ) -> None:
        resp = service.format_faq_response(topic)
        assert expected_substring in resp


# ─────────────────────────────────────────────────────────────────────────────
# TestAvailabilityService
# ─────────────────────────────────────────────────────────────────────────────


class TestAvailabilityService:
    @pytest.fixture()
    def mock_room_repo(self):
        repo = MagicMock()
        room1 = Room(
            RoomId=1,
            RoomNo="101",
            RoomType=RoomType.STANDARD,
            BasePrice=Decimal("500.00"),
            Capacity=1,
            Status=RoomStatus.AVAILABLE,
        )
        room2 = Room(
            RoomId=2,
            RoomNo="201",
            RoomType=RoomType.DELUXE,
            BasePrice=Decimal("800.00"),
            Capacity=2,
            Status=RoomStatus.AVAILABLE,
        )
        repo.get_available_rooms.return_value = [room1, room2]
        repo.get_by_id.side_effect = lambda rid: room1 if rid == 1 else None
        repo.get_by_room_no.side_effect = lambda rno: room1 if rno == "101" else None
        repo.get_occupancy_summary.return_value = {
            "AVAILABLE": 18,
            "OCCUPIED": 3,
            "DIRTY": 1,
            "CLEANING": 1,
            "MAINTENANCE": 0,
        }
        return repo

    @pytest.fixture()
    def mock_hotel_info_repo(self):
        repo = MagicMock()
        repo.get_value.return_value = "10"
        return repo

    @pytest.fixture()
    def service(self, mock_room_repo, mock_hotel_info_repo):
        session = MagicMock()
        return AvailabilityService(
            session=session,
            room_repo=mock_room_repo,
            hotel_info_repo=mock_hotel_info_repo,
        )

    def test_search_available_rooms_success(self, service: AvailabilityService) -> None:
        check_in = date.today() + timedelta(days=2)
        check_out = date.today() + timedelta(days=4)  # 2 nights

        quotes = service.search_available_rooms(check_in, check_out)
        assert len(quotes) == 2

        q1 = quotes[0]
        assert isinstance(q1, RoomRateQuoteDTO)
        assert q1.is_quotation is True
        assert q1.room_no == "101"
        assert q1.nights == 2
        assert q1.nightly_rate == Decimal("500.00")
        assert q1.subtotal == Decimal("1000.00")
        assert q1.tax_rate_percent == Decimal("10")
        assert q1.tax_amount == Decimal("100.00")
        assert q1.total_estimated_cost == Decimal("1100.00")

    def test_search_available_rooms_past_checkin_raises(
        self,
        service: AvailabilityService,
    ) -> None:
        past_date = date.today() - timedelta(days=1)
        future_date = date.today() + timedelta(days=2)
        with pytest.raises(PastDateError):
            service.search_available_rooms(past_date, future_date)

    def test_search_available_rooms_invalid_range_raises(
        self,
        service: AvailabilityService,
    ) -> None:
        d1 = date.today() + timedelta(days=5)
        d2 = date.today() + timedelta(days=3)
        with pytest.raises(InvalidDateRangeError):
            service.search_available_rooms(d1, d2)

    def test_search_available_rooms_same_dates_raises(
        self,
        service: AvailabilityService,
    ) -> None:
        d = date.today() + timedelta(days=3)
        with pytest.raises(InvalidDateRangeError):
            service.search_available_rooms(d, d)

    def test_search_available_rooms_filter_by_type(
        self,
        service: AvailabilityService,
        mock_room_repo,
    ) -> None:
        check_in = date.today() + timedelta(days=1)
        check_out = date.today() + timedelta(days=2)

        service.search_available_rooms(check_in, check_out, room_type="deluxe")
        mock_room_repo.get_available_rooms.assert_called_once_with(
            check_in=check_in,
            check_out=check_out,
            room_type=RoomType.DELUXE,
            min_capacity=None,
        )

    def test_search_available_rooms_invalid_type_returns_empty(
        self,
        service: AvailabilityService,
    ) -> None:
        check_in = date.today() + timedelta(days=1)
        check_out = date.today() + timedelta(days=2)
        res = service.search_available_rooms(check_in, check_out, room_type="invalid_castle")
        assert res == []

    def test_check_room_available_true(self, service: AvailabilityService) -> None:
        check_in = date.today() + timedelta(days=1)
        check_out = date.today() + timedelta(days=2)
        assert service.check_room_available(1, check_in, check_out) is True

    def test_check_room_available_false(self, service: AvailabilityService) -> None:
        check_in = date.today() + timedelta(days=1)
        check_out = date.today() + timedelta(days=2)
        assert service.check_room_available(999, check_in, check_out) is False

    def test_get_room_by_id_found(self, service: AvailabilityService) -> None:
        room = service.get_room_by_id(1)
        assert isinstance(room, RoomDTO)
        assert room.room_id == 1
        assert room.room_no == "101"

    def test_get_room_by_id_not_found(self, service: AvailabilityService) -> None:
        with pytest.raises(RoomNotFoundError):
            service.get_room_by_id(999)

    def test_get_room_by_number_found(self, service: AvailabilityService) -> None:
        room = service.get_room_by_number("101")
        assert isinstance(room, RoomDTO)
        assert room.room_no == "101"

    def test_get_room_by_number_not_found(self, service: AvailabilityService) -> None:
        with pytest.raises(RoomNotFoundError):
            service.get_room_by_number("999")

    def test_get_occupancy_summary(self, service: AvailabilityService) -> None:
        occ = service.get_occupancy_summary()
        assert isinstance(occ, OccupancySummaryDTO)
        assert occ.total_rooms == 23
        assert occ.available_count == 18
        assert occ.occupied_count == 3
        assert occ.dirty_count == 1
        assert occ.cleaning_count == 1
        assert occ.maintenance_count == 0


# ─────────────────────────────────────────────────────────────────────────────
# TestGuestService
# ─────────────────────────────────────────────────────────────────────────────


class TestGuestService:
    @pytest.fixture()
    def mock_customer_repo(self):
        repo = MagicMock()
        existing = Customer(
            CustomerId=10,
            FullName="Alice Wonderland",
            Phone="+852-9876-5432",
            Email="alice@wonderland.com",
        )
        repo.get_by_phone.side_effect = lambda p: existing if p == "+852-9876-5432" else None
        repo.get_by_id.side_effect = lambda cid: existing if cid == 10 else None
        repo.search_by_name.side_effect = lambda q, limit=20: (
            [existing] if "alice" in q.lower() else []
        )
        return repo

    @pytest.fixture()
    def service(self, mock_customer_repo):
        session = MagicMock()
        return GuestService(session=session, customer_repo=mock_customer_repo)

    def test_create_or_get_guest_existing_idempotent(
        self,
        service: GuestService,
        mock_customer_repo,
    ) -> None:
        # Same phone, should return existing customer without creating new record
        guest = service.create_or_get_guest(
            name="Alice Wonderland",
            phone="+852-9876-5432",
            email="alice@wonderland.com",
        )
        assert isinstance(guest, CustomerDTO)
        assert guest.customer_id == 10
        assert guest.full_name == "Alice Wonderland"
        mock_customer_repo.add.assert_not_called()

    def test_create_or_get_guest_new(
        self,
        service: GuestService,
        mock_customer_repo,
    ) -> None:
        # Assign simulated CustomerId on add
        def fake_create(c):
            c.CustomerId = 99
            return c

        mock_customer_repo.add.side_effect = fake_create

        guest = service.create_or_get_guest(
            name="Bob Builder",
            phone="+852-1234-5678",
            email="bob@builder.com",
        )
        assert isinstance(guest, CustomerDTO)
        assert guest.customer_id == 99
        assert guest.full_name == "Bob Builder"
        assert guest.phone == "+852-1234-5678"
        mock_customer_repo.add.assert_called_once()

    def test_create_or_get_guest_invalid_phone_raises(
        self,
        service: GuestService,
    ) -> None:
        with pytest.raises(ValidationError):
            service.create_or_get_guest(
                name="Bad Phone",
                phone="123",  # too short
            )

    def test_create_or_get_guest_invalid_email_raises(
        self,
        service: GuestService,
    ) -> None:
        with pytest.raises(ValidationError):
            service.create_or_get_guest(
                name="Bad Email",
                phone="+852-9999-0000",
                email="not-an-email",
            )

    def test_create_or_get_guest_blank_name_raises(
        self,
        service: GuestService,
    ) -> None:
        with pytest.raises(ValidationError):
            service.create_or_get_guest(
                name="   ",
                phone="+852-9999-0000",
            )

    def test_get_guest_by_id_found(self, service: GuestService) -> None:
        guest = service.get_guest_by_id(10)
        assert isinstance(guest, CustomerDTO)
        assert guest.customer_id == 10

    def test_get_guest_by_id_not_found(self, service: GuestService) -> None:
        with pytest.raises(CustomerNotFoundError):
            service.get_guest_by_id(999)

    def test_get_guest_by_phone_found(self, service: GuestService) -> None:
        guest = service.get_guest_by_phone("+852-9876-5432")
        assert isinstance(guest, CustomerDTO)
        assert guest.customer_id == 10

    def test_get_guest_by_phone_not_found(self, service: GuestService) -> None:
        with pytest.raises(CustomerNotFoundError):
            service.get_guest_by_phone("+852-0000-0000")

    def test_search_guests_found(self, service: GuestService) -> None:
        res = service.search_guests("alice")
        assert len(res) == 1
        assert res[0].full_name == "Alice Wonderland"

    def test_search_guests_empty_query(self, service: GuestService) -> None:
        assert service.search_guests("") == []
        assert service.search_guests("   ") == []

    def test_update_guest_success(
        self,
        service: GuestService,
        mock_customer_repo,
    ) -> None:
        updated = service.update_guest(
            customer_id=10,
            name="Alice New Name",
            email="alice.new@wonderland.com",
        )
        assert updated.full_name == "Alice New Name"
        assert updated.email == "alice.new@wonderland.com"

    def test_update_guest_duplicate_phone_raises(
        self,
        service: GuestService,
        mock_customer_repo,
    ) -> None:
        # Another customer exists with phone +852-1111-2222
        other_customer = Customer(
            CustomerId=20,
            FullName="Charlie",
            Phone="+852-1111-2222",
        )
        mock_customer_repo.get_by_phone.side_effect = lambda p: (
            other_customer if p == "+852-1111-2222" else None
        )

        with pytest.raises(DuplicateGuestError):
            service.update_guest(customer_id=10, phone="+852-1111-2222")

    def test_update_guest_not_found_raises(self, service: GuestService) -> None:
        with pytest.raises(CustomerNotFoundError):
            service.update_guest(customer_id=999, name="Ghost")

    def test_update_guest_blank_name_raises(self, service: GuestService) -> None:
        with pytest.raises(ValidationError):
            service.update_guest(customer_id=10, name="  ")
