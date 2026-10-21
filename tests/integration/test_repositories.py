"""
tests/integration/test_repositories.py
───────────────────────────────────────
Integration tests for all repository classes against the live hotel_hk DB.
Each test runs inside a rolled-back transaction (no persistent changes).
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.db.models.booking import Booking
from app.db.models.cleaning_task import CleaningTask
from app.db.models.customer import Customer
from app.db.models.hotel_info import HotelInfo
from app.db.models.maintenance_request import MaintenanceRequest
from app.db.models.room import Room
from app.db.repositories.booking import BookingRepository
from app.db.repositories.cleaning_task import CleaningTaskRepository
from app.db.repositories.customer import CustomerRepository
from app.db.repositories.hotel_info import HotelInfoRepository
from app.db.repositories.maintenance_request import MaintenanceRequestRepository
from app.db.repositories.room import RoomRepository
from app.domain.enums import (
    BookingStatus,
    CleaningTaskStatus,
    CleaningTaskType,
    MaintenanceStatus,
    RoomStatus,
    RoomType,
    TaskPriority,
)


# ═════════════════════════════════════════════════════════════════════════════
# Customer Repository
# ═════════════════════════════════════════════════════════════════════════════

class TestCustomerRepository:
    def test_get_existing_customer(self, db_session) -> None:
        repo = CustomerRepository(db_session)
        # Seed data has Alice Nguyen with phone 0900000001
        customer = repo.get_by_phone("0900000001")
        assert customer is not None
        assert customer.FullName == "Alice Nguyen"

    def test_get_nonexistent_phone(self, db_session) -> None:
        repo = CustomerRepository(db_session)
        assert repo.get_by_phone("0000000000") is None

    def test_create_customer(self, db_session) -> None:
        repo = CustomerRepository(db_session)
        new = Customer(
            FullName="Test User",
            Phone="0999999999",
            Email="test@test.com",
        )
        created = repo.add(new)
        assert created.CustomerId is not None
        assert created.CustomerId > 0

        # Verify fetch
        fetched = repo.get_by_id(created.CustomerId)
        assert fetched is not None
        assert fetched.FullName == "Test User"

    def test_search_by_name(self, db_session) -> None:
        repo = CustomerRepository(db_session)
        results = repo.search_by_name("Alice")
        assert len(results) >= 1
        assert any(c.FullName == "Alice Nguyen" for c in results)

    def test_count(self, db_session) -> None:
        repo = CustomerRepository(db_session)
        assert repo.count() >= 30  # Seed data has 32 customers

    def test_duplicate_phone_raises(self, db_session) -> None:
        """The UNIQUE constraint on Phone should cause an error."""
        repo = CustomerRepository(db_session)
        dup = Customer(FullName="Duplicate", Phone="0900000001")
        with pytest.raises(Exception):  # IntegrityError
            repo.add(dup)


# ═════════════════════════════════════════════════════════════════════════════
# Room Repository
# ═════════════════════════════════════════════════════════════════════════════

class TestRoomRepository:
    def test_get_by_room_no(self, db_session) -> None:
        repo = RoomRepository(db_session)
        room = repo.get_by_room_no("101")
        assert room is not None
        assert room.RoomType == RoomType.STANDARD

    def test_list_by_type(self, db_session) -> None:
        repo = RoomRepository(db_session)
        suites = repo.list_by_type(RoomType.SUITE)
        assert len(suites) >= 1
        assert all(r.RoomType == RoomType.SUITE for r in suites)

    def test_get_available_rooms_future(self, db_session) -> None:
        """Rooms should be available for a date range far in the future."""
        repo = RoomRepository(db_session)
        far_future = date.today() + timedelta(days=365)
        rooms = repo.get_available_rooms(
            check_in=far_future,
            check_out=far_future + timedelta(days=1),
        )
        # Should find most rooms (seed data bookings start from today)
        assert len(rooms) >= 1

    def test_get_available_rooms_filter_by_type(self, db_session) -> None:
        repo = RoomRepository(db_session)
        far_future = date.today() + timedelta(days=365)
        suites = repo.get_available_rooms(
            check_in=far_future,
            check_out=far_future + timedelta(days=1),
            room_type=RoomType.SUITE,
        )
        assert all(r.RoomType == RoomType.SUITE for r in suites)

    def test_get_available_rooms_filter_by_capacity(self, db_session) -> None:
        repo = RoomRepository(db_session)
        far_future = date.today() + timedelta(days=365)
        rooms = repo.get_available_rooms(
            check_in=far_future,
            check_out=far_future + timedelta(days=1),
            min_capacity=4,
        )
        assert all(r.Capacity >= 4 for r in rooms)

    def test_occupancy_summary(self, db_session) -> None:
        repo = RoomRepository(db_session)
        summary = repo.get_occupancy_summary()
        assert "AVAILABLE" in summary
        assert summary["AVAILABLE"] >= 1

    def test_count(self, db_session) -> None:
        repo = RoomRepository(db_session)
        assert repo.count() == 23  # Seed data: 23 rooms


# ═════════════════════════════════════════════════════════════════════════════
# Booking Repository
# ═════════════════════════════════════════════════════════════════════════════

class TestBookingRepository:
    def test_get_existing_booking(self, db_session) -> None:
        repo = BookingRepository(db_session)
        booking = repo.get_by_id(1)
        assert booking is not None
        assert booking.Status in BookingStatus

    def test_get_nonexistent_booking(self, db_session) -> None:
        repo = BookingRepository(db_session)
        assert repo.get_by_id(999999) is None

    def test_list_by_customer(self, db_session) -> None:
        repo = BookingRepository(db_session)
        bookings = repo.list_by_customer(customer_id=1)
        assert len(bookings) >= 1
        assert all(b.CustomerId == 1 for b in bookings)

    def test_list_by_status(self, db_session) -> None:
        repo = BookingRepository(db_session)
        reserved = repo.list_by_status(BookingStatus.RESERVED)
        assert all(b.Status == BookingStatus.RESERVED for b in reserved)

    def test_create_booking(self, db_session) -> None:
        repo = BookingRepository(db_session)
        # Use a far-future date to avoid overlap with seed data
        far_future = date.today() + timedelta(days=500)
        new_booking = Booking(
            CustomerId=1,
            RoomId=1,
            CheckIn=far_future,
            CheckOut=far_future + timedelta(days=1),
            Status=BookingStatus.RESERVED,
            BookingRef="HK-TEST-99999",
        )
        created = repo.add(new_booking)
        assert created.BookingId is not None
        assert created.BookingRef == "HK-TEST-99999"

    def test_get_by_ref(self, db_session) -> None:
        repo = BookingRepository(db_session)
        # Create one first
        far_future = date.today() + timedelta(days=501)
        booking = Booking(
            CustomerId=1,
            RoomId=1,
            CheckIn=far_future,
            CheckOut=far_future + timedelta(days=1),
            Status=BookingStatus.RESERVED,
            BookingRef="HK-TEST-REFXY",
        )
        repo.add(booking)

        found = repo.get_by_ref("HK-TEST-REFXY")
        assert found is not None
        assert found.BookingId == booking.BookingId

    def test_get_by_ref_not_found(self, db_session) -> None:
        repo = BookingRepository(db_session)
        assert repo.get_by_ref("HK-NONEXISTENT") is None

    def test_list_by_date_range(self, db_session) -> None:
        repo = BookingRepository(db_session)
        today = date.today()
        bookings = repo.list_by_date_range(today, today + timedelta(days=7))
        # Seed data has bookings starting from today
        assert len(bookings) >= 1

    def test_optimistic_lock_success(self, db_session) -> None:
        repo = BookingRepository(db_session)
        far_future = date.today() + timedelta(days=502)
        booking = Booking(
            CustomerId=1,
            RoomId=1,
            CheckIn=far_future,
            CheckOut=far_future + timedelta(days=1),
            Status=BookingStatus.RESERVED,
            BookingRef="HK-TEST-LOCKZ",
            version=1,
        )
        repo.add(booking)

        success = repo.update_version(booking, expected_version=1)
        assert success is True
        assert booking.version == 2

    def test_optimistic_lock_failure(self, db_session) -> None:
        repo = BookingRepository(db_session)
        far_future = date.today() + timedelta(days=503)
        booking = Booking(
            CustomerId=1,
            RoomId=1,
            CheckIn=far_future,
            CheckOut=far_future + timedelta(days=1),
            Status=BookingStatus.RESERVED,
            BookingRef="HK-TEST-LOCKF",
            version=1,
        )
        repo.add(booking)

        # Wrong version
        success = repo.update_version(booking, expected_version=99)
        assert success is False

    def test_get_with_relations(self, db_session) -> None:
        repo = BookingRepository(db_session)
        booking = repo.get_with_relations(1)
        assert booking is not None
        assert booking.customer is not None
        assert booking.room is not None

    def test_count(self, db_session) -> None:
        repo = BookingRepository(db_session)
        assert repo.count() >= 100  # Seed data: 100 bookings


# ═════════════════════════════════════════════════════════════════════════════
# CleaningTask Repository
# ═════════════════════════════════════════════════════════════════════════════

class TestCleaningTaskRepository:
    def test_create_task(self, db_session) -> None:
        repo = CleaningTaskRepository(db_session)
        task = CleaningTask(
            RoomId=1,
            TaskType=CleaningTaskType.DAILY,
            Status=CleaningTaskStatus.PENDING,
            Priority=TaskPriority.NORMAL,
            Note="Test task",
        )
        created = repo.add(task)
        assert created.TaskId is not None

    def test_list_by_room(self, db_session) -> None:
        repo = CleaningTaskRepository(db_session)
        # Create a task first
        task = CleaningTask(
            RoomId=1,
            TaskType=CleaningTaskType.DAILY,
            Status=CleaningTaskStatus.PENDING,
            Priority=TaskPriority.NORMAL,
        )
        repo.add(task)

        tasks = repo.list_by_room(room_id=1)
        assert len(tasks) >= 1

    def test_list_pending(self, db_session) -> None:
        repo = CleaningTaskRepository(db_session)
        task = CleaningTask(
            RoomId=1,
            TaskType=CleaningTaskType.DEEP,
            Status=CleaningTaskStatus.PENDING,
            Priority=TaskPriority.HIGH,
        )
        repo.add(task)

        pending = repo.list_pending()
        assert len(pending) >= 1
        assert all(
            t.Status in (CleaningTaskStatus.PENDING, CleaningTaskStatus.ASSIGNED, CleaningTaskStatus.IN_PROGRESS)
            for t in pending
        )


# ═════════════════════════════════════════════════════════════════════════════
# MaintenanceRequest Repository
# ═════════════════════════════════════════════════════════════════════════════

class TestMaintenanceRequestRepository:
    def test_create_request(self, db_session) -> None:
        repo = MaintenanceRequestRepository(db_session)
        req = MaintenanceRequest(
            RoomId=1,
            Status=MaintenanceStatus.OPEN,
            Note="Test maintenance",
        )
        created = repo.add(req)
        assert created.RequestId is not None

    def test_list_by_room(self, db_session) -> None:
        repo = MaintenanceRequestRepository(db_session)
        req = MaintenanceRequest(RoomId=1, Status=MaintenanceStatus.OPEN)
        repo.add(req)

        results = repo.list_by_room(room_id=1)
        assert len(results) >= 1

    def test_list_open(self, db_session) -> None:
        repo = MaintenanceRequestRepository(db_session)
        req = MaintenanceRequest(RoomId=1, Status=MaintenanceStatus.OPEN, Note="Test")
        repo.add(req)

        open_reqs = repo.list_open()
        assert len(open_reqs) >= 1
        assert all(
            r.Status in (MaintenanceStatus.OPEN, MaintenanceStatus.IN_PROGRESS)
            for r in open_reqs
        )


# ═════════════════════════════════════════════════════════════════════════════
# HotelInfo Repository
# ═════════════════════════════════════════════════════════════════════════════

class TestHotelInfoRepository:
    def test_get_existing_key(self, db_session) -> None:
        repo = HotelInfoRepository(db_session)
        value = repo.get_value("hotel_name")
        assert value is not None
        assert "Grand Hotel" in value

    def test_get_nonexistent_key(self, db_session) -> None:
        repo = HotelInfoRepository(db_session)
        assert repo.get_value("nonexistent_key") is None

    def test_get_value_with_default(self, db_session) -> None:
        repo = HotelInfoRepository(db_session)
        assert repo.get_value("missing_key", default="fallback") == "fallback"

    def test_get_all_config(self, db_session) -> None:
        repo = HotelInfoRepository(db_session)
        config = repo.get_all_config()
        assert isinstance(config, dict)
        assert "hotel_name" in config
        assert "checkin_time" in config
        assert len(config) >= 20

    def test_set_value_insert(self, db_session) -> None:
        repo = HotelInfoRepository(db_session)
        repo.set_value("test_key", "test_value")
        assert repo.get_value("test_key") == "test_value"

    def test_set_value_update(self, db_session) -> None:
        repo = HotelInfoRepository(db_session)
        repo.set_value("test_update_key", "original")
        repo.set_value("test_update_key", "updated")
        assert repo.get_value("test_update_key") == "updated"

    def test_count(self, db_session) -> None:
        repo = HotelInfoRepository(db_session)
        assert repo.count() >= 23  # Seeded 23 config entries
