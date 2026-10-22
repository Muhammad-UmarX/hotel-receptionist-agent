"""
tests/unit/test_slice4_services.py
───────────────────────────────────
Unit tests for Slice 4 services:
  - ReservationService (booking creation, idempotency, dates/occupancy validation, cancellations, modifications)
  - CheckInOutService (check-in, check-out, room turnover task automation, arrivals/departures, overdue checkouts)
  - RoomManagementService (room inventory, status transitions, clean/dirty/maintenance markers)
  - HousekeepingService (cleaning task lifecycle, maintenance request lifecycle, room synchronization)
  - ReportingService (front-desk operational metrics, occupancy summaries)
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from app.core.exceptions import (
    BookingNotFoundError,
    BusinessRuleViolation,
    CheckinNotEligibleError,
    CheckoutNotEligibleError,
    CustomerNotFoundError,
    IdempotentDuplicateError,
    InvalidDateRangeError,
    InvalidStatusTransitionError,
    MaintenanceRequestNotFoundError,
    OccupancyExceededError,
    OptimisticLockError,
    RoomNotAvailableError,
    RoomNotBookableError,
    RoomNotFoundError,
    TaskNotFoundError,
)
from app.db.models.booking import Booking
from app.db.models.cleaning_task import CleaningTask
from app.db.models.customer import Customer
from app.db.models.maintenance_request import MaintenanceRequest
from app.db.models.room import Room
from app.domain.enums import (
    BookingStatus,
    CleaningTaskStatus,
    CleaningTaskType,
    MaintenanceStatus,
    RoomStatus,
    RoomType,
    TaskPriority,
)
from app.domain.policies import HotelPolicies
from app.schemas.booking import (
    BookingCreateDTO,
    BookingUpdateDTO,
)
from app.schemas.operations import (
    CleaningTaskCreateDTO,
    CleaningTaskUpdateDTO,
    MaintenanceRequestCreateDTO,
    MaintenanceRequestUpdateDTO,
)
from app.services.checkin_out import CheckInOutService
from app.services.housekeeping import HousekeepingService
from app.services.reporting import ReportingService
from app.services.reservations import ReservationService
from app.services.rooms import RoomManagementService


# ─────────────────────────────────────────────────────────────────────────────
# TestReservationService
# ─────────────────────────────────────────────────────────────────────────────

class TestReservationService:
    @pytest.fixture()
    def repos(self):
        booking_repo = MagicMock()
        room_repo = MagicMock()
        customer_repo = MagicMock()
        return booking_repo, room_repo, customer_repo

    @pytest.fixture()
    def service(self, repos):
        booking_repo, room_repo, customer_repo = repos
        return ReservationService(
            booking_repo=booking_repo,
            room_repo=room_repo,
            customer_repo=customer_repo,
            policies=HotelPolicies(),
        )

    def test_create_reservation_success(self, service, repos):
        booking_repo, room_repo, customer_repo = repos
        booking_repo.get_by_idempotency_key.return_value = None

        customer = Customer(CustomerId=1, FullName="Alice Wong", Phone="+852-9111-2222")
        customer_repo.get_by_id.return_value = customer

        room = Room(
            RoomId=10,
            RoomNo="101",
            RoomType=RoomType.STANDARD,
            Capacity=2,
            BasePrice=Decimal("800.00"),
            Status=RoomStatus.AVAILABLE,
        )
        room_repo.get_by_id.return_value = room
        room_repo.is_room_available.return_value = True

        future_in = date.today() + timedelta(days=10)
        future_out = date.today() + timedelta(days=13)

        def mock_add(entity):
            entity.BookingId = 99
            return entity

        booking_repo.add.side_effect = mock_add

        dto = BookingCreateDTO(
            customer_id=1,
            room_id=10,
            check_in=future_in,
            check_out=future_out,
            guest_count=2,
            notes="Late arrival requested",
            idempotency_key="unique-key-1",
        )
        res = service.create_reservation(dto)

        assert res.booking_id == 99
        assert res.status == BookingStatus.RESERVED
        assert res.booking_ref.startswith(f"HK-{future_in.strftime('%Y%m')}-")
        booking_repo.add.assert_called_once()

    def test_create_reservation_idempotent_duplicate_same_details(self, service, repos):
        booking_repo, _, _ = repos
        future_in = date.today() + timedelta(days=10)
        future_out = date.today() + timedelta(days=13)

        existing = Booking(
            BookingId=42,
            CustomerId=1,
            RoomId=10,
            CheckIn=future_in,
            CheckOut=future_out,
            Status=BookingStatus.RESERVED,
            BookingRef="HK-202610-EXIST",
            IdempotencyKey="dup-key",
            version=1,
        )
        booking_repo.get_by_idempotency_key.return_value = existing

        dto = BookingCreateDTO(
            customer_id=1,
            room_id=10,
            check_in=future_in,
            check_out=future_out,
            idempotency_key="dup-key",
        )
        res = service.create_reservation(dto)
        assert res.booking_id == 42
        booking_repo.add.assert_not_called()

    def test_create_reservation_idempotent_duplicate_different_details_raises(
        self, service, repos
    ):
        booking_repo, _, _ = repos
        future_in = date.today() + timedelta(days=10)
        future_out = date.today() + timedelta(days=13)

        existing = Booking(
            BookingId=42,
            CustomerId=1,
            RoomId=10,
            CheckIn=future_in,
            CheckOut=future_out,
            Status=BookingStatus.RESERVED,
            IdempotencyKey="dup-key",
        )
        booking_repo.get_by_idempotency_key.return_value = existing

        dto = BookingCreateDTO(
            customer_id=2,  # Different customer
            room_id=10,
            check_in=future_in,
            check_out=future_out,
            idempotency_key="dup-key",
        )
        with pytest.raises(IdempotentDuplicateError):
            service.create_reservation(dto)

    def test_create_reservation_customer_not_found_raises(self, service, repos):
        _, _, customer_repo = repos
        customer_repo.get_by_id.return_value = None

        dto = BookingCreateDTO(
            customer_id=999,
            room_id=1,
            check_in=date.today() + timedelta(days=1),
            check_out=date.today() + timedelta(days=2),
        )
        with pytest.raises(CustomerNotFoundError):
            service.create_reservation(dto)

    def test_create_reservation_invalid_dates_raises(self, service, repos):
        _, _, customer_repo = repos
        customer_repo.get_by_id.return_value = Customer(CustomerId=1, FullName="A", Phone="+123")

        dto = BookingCreateDTO(
            customer_id=1,
            room_id=1,
            check_in=date.today() + timedelta(days=5),
            check_out=date.today() + timedelta(days=5),
        )
        with pytest.raises(InvalidDateRangeError):
            service.create_reservation(dto)

    def test_create_reservation_room_not_found_raises(self, service, repos):
        _, room_repo, customer_repo = repos
        customer_repo.get_by_id.return_value = Customer(CustomerId=1, FullName="A", Phone="+123")
        room_repo.get_by_id.return_value = None

        dto = BookingCreateDTO(
            customer_id=1,
            room_id=999,
            check_in=date.today() + timedelta(days=1),
            check_out=date.today() + timedelta(days=2),
        )
        with pytest.raises(RoomNotFoundError):
            service.create_reservation(dto)

    def test_create_reservation_occupancy_exceeded_raises(self, service, repos):
        _, room_repo, customer_repo = repos
        customer_repo.get_by_id.return_value = Customer(CustomerId=1, FullName="A", Phone="+123")
        room_repo.get_by_id.return_value = Room(
            RoomId=1, RoomNo="101", RoomType=RoomType.STANDARD, Capacity=2, BasePrice=Decimal("500")
        )

        dto = BookingCreateDTO(
            customer_id=1,
            room_id=1,
            check_in=date.today() + timedelta(days=1),
            check_out=date.today() + timedelta(days=2),
            guest_count=4,  # Exceeds capacity 2
        )
        with pytest.raises(OccupancyExceededError):
            service.create_reservation(dto)

    def test_create_reservation_room_in_maintenance_raises(self, service, repos):
        _, room_repo, customer_repo = repos
        customer_repo.get_by_id.return_value = Customer(CustomerId=1, FullName="A", Phone="+123")
        room_repo.get_by_id.return_value = Room(
            RoomId=1,
            RoomNo="101",
            RoomType=RoomType.STANDARD,
            Capacity=2,
            BasePrice=Decimal("500"),
            Status=RoomStatus.MAINTENANCE,
        )

        dto = BookingCreateDTO(
            customer_id=1,
            room_id=1,
            check_in=date.today() + timedelta(days=1),
            check_out=date.today() + timedelta(days=2),
        )
        with pytest.raises(RoomNotBookableError):
            service.create_reservation(dto)

    def test_create_reservation_room_unavailable_raises(self, service, repos):
        _, room_repo, customer_repo = repos
        customer_repo.get_by_id.return_value = Customer(CustomerId=1, FullName="A", Phone="+123")
        room_repo.get_by_id.return_value = Room(
            RoomId=1,
            RoomNo="101",
            RoomType=RoomType.STANDARD,
            Capacity=2,
            BasePrice=Decimal("500"),
            Status=RoomStatus.AVAILABLE,
        )
        room_repo.is_room_available.return_value = False

        dto = BookingCreateDTO(
            customer_id=1,
            room_id=1,
            check_in=date.today() + timedelta(days=1),
            check_out=date.today() + timedelta(days=2),
        )
        with pytest.raises(RoomNotAvailableError):
            service.create_reservation(dto)

    def test_get_reservation_found(self, service, repos):
        booking_repo, _, _ = repos
        booking = Booking(
            BookingId=1,
            CustomerId=2,
            RoomId=3,
            CheckIn=date.today(),
            CheckOut=date.today() + timedelta(days=1),
            Status=BookingStatus.RESERVED,
        )
        booking_repo.get_with_relations.return_value = booking

        dto = service.get_reservation(1)
        assert dto.booking_id == 1

    def test_get_reservation_not_found_raises(self, service, repos):
        booking_repo, _, _ = repos
        booking_repo.get_with_relations.return_value = None
        booking_repo.get_by_id.return_value = None

        with pytest.raises(BookingNotFoundError):
            service.get_reservation(999)

    def test_get_reservation_by_ref_found(self, service, repos):
        booking_repo, _, _ = repos
        booking = Booking(
            BookingId=1,
            CustomerId=2,
            RoomId=3,
            CheckIn=date.today(),
            CheckOut=date.today() + timedelta(days=1),
            Status=BookingStatus.RESERVED,
            BookingRef="HK-202610-TEST1",
        )
        booking_repo.get_by_ref.return_value = booking

        dto = service.get_reservation_by_ref("HK-202610-TEST1")
        assert dto.booking_ref == "HK-202610-TEST1"

    def test_get_reservation_by_ref_not_found_raises(self, service, repos):
        booking_repo, _, _ = repos
        booking_repo.get_by_ref.return_value = None

        with pytest.raises(BookingNotFoundError):
            service.get_reservation_by_ref("HK-NONEXIST")

    def test_cancel_reservation_success_within_window(self, service, repos):
        booking_repo, room_repo, _ = repos
        future_checkin = date.today() + timedelta(days=5)  # Far in advance -> 0 fee
        booking = Booking(
            BookingId=1,
            CustomerId=2,
            RoomId=3,
            CheckIn=future_checkin,
            CheckOut=future_checkin + timedelta(days=2),
            Status=BookingStatus.RESERVED,
            BookingRef="HK-202610-CANCEL",
        )
        booking_repo.get_by_id.return_value = booking
        room_repo.get_by_id.return_value = Room(
            RoomId=3, RoomNo="301", RoomType=RoomType.STANDARD, Capacity=2, BasePrice=Decimal("1000")
        )

        res = service.cancel_reservation(1, reason="Change of plans")
        assert res.status == BookingStatus.CANCELLED
        assert res.cancellation_fee_percent == Decimal("0")
        assert res.cancellation_fee == Decimal("0.00")
        assert booking.Status == BookingStatus.CANCELLED

    def test_cancel_reservation_already_cancelled_raises(self, service, repos):
        booking_repo, _, _ = repos
        booking = Booking(
            BookingId=1,
            CustomerId=2,
            RoomId=3,
            CheckIn=date.today(),
            CheckOut=date.today() + timedelta(days=1),
            Status=BookingStatus.CANCELLED,
        )
        booking_repo.get_by_id.return_value = booking

        with pytest.raises(InvalidStatusTransitionError):
            service.cancel_reservation(1)

    def test_modify_reservation_success(self, service, repos):
        booking_repo, room_repo, _ = repos
        cur_in = date.today() + timedelta(days=10)
        cur_out = date.today() + timedelta(days=12)
        booking = Booking(
            BookingId=1,
            CustomerId=2,
            RoomId=3,
            CheckIn=cur_in,
            CheckOut=cur_out,
            Status=BookingStatus.RESERVED,
            version=1,
        )
        booking_repo.get_by_id.return_value = booking
        booking_repo.update_version.return_value = True
        booking_repo.get_active_bookings_for_room.return_value = []

        new_in = cur_in + timedelta(days=2)
        new_out = cur_out + timedelta(days=2)
        dto = BookingUpdateDTO(check_in=new_in, check_out=new_out, expected_version=1)

        res = service.modify_reservation(1, dto)
        assert res.check_in == new_in
        assert res.check_out == new_out

    def test_modify_reservation_optimistic_lock_failure(self, service, repos):
        booking_repo, _, _ = repos
        booking = Booking(
            BookingId=1,
            CustomerId=2,
            RoomId=3,
            CheckIn=date.today() + timedelta(days=10),
            CheckOut=date.today() + timedelta(days=12),
            Status=BookingStatus.RESERVED,
            version=2,
        )
        booking_repo.get_by_id.return_value = booking
        booking_repo.update_version.return_value = False  # Stale version

        dto = BookingUpdateDTO(expected_version=1)
        with pytest.raises(OptimisticLockError):
            service.modify_reservation(1, dto)


# ─────────────────────────────────────────────────────────────────────────────
# TestCheckInOutService
# ─────────────────────────────────────────────────────────────────────────────

class TestCheckInOutService:
    @pytest.fixture()
    def repos(self):
        booking_repo = MagicMock()
        room_repo = MagicMock()
        cleaning_repo = MagicMock()
        return booking_repo, room_repo, cleaning_repo

    @pytest.fixture()
    def service(self, repos):
        booking_repo, room_repo, cleaning_repo = repos
        return CheckInOutService(
            booking_repo=booking_repo,
            room_repo=room_repo,
            cleaning_repo=cleaning_repo,
        )

    def test_checkin_success(self, service, repos):
        booking_repo, room_repo, _ = repos
        today = date.today()
        booking = Booking(
            BookingId=10,
            CustomerId=1,
            RoomId=5,
            CheckIn=today,
            CheckOut=today + timedelta(days=2),
            Status=BookingStatus.RESERVED,
            BookingRef="HK-202610-CHK10",
        )
        room = Room(
            RoomId=5,
            RoomNo="205",
            RoomType=RoomType.STANDARD,
            Capacity=2,
            BasePrice=Decimal("600"),
            Status=RoomStatus.AVAILABLE,
        )
        booking_repo.get_by_id.return_value = booking
        room_repo.get_by_id.return_value = room

        res = service.check_in(10)
        assert res.status == BookingStatus.CHECKED_IN
        assert res.room_no == "205"
        assert booking.Status == BookingStatus.CHECKED_IN
        assert room.Status == RoomStatus.OCCUPIED
        assert booking.CheckedIn_at is not None

    def test_checkin_not_eligible_status_raises(self, service, repos):
        booking_repo, _, _ = repos
        today = date.today()
        booking = Booking(
            BookingId=10,
            CustomerId=1,
            RoomId=5,
            CheckIn=today,
            CheckOut=today + timedelta(days=2),
            Status=BookingStatus.CHECKED_IN,  # Already checked in
        )
        booking_repo.get_by_id.return_value = booking

        with pytest.raises(CheckinNotEligibleError):
            service.check_in(10)

    def test_checkin_room_maintenance_raises(self, service, repos):
        booking_repo, room_repo, _ = repos
        today = date.today()
        booking = Booking(
            BookingId=10,
            CustomerId=1,
            RoomId=5,
            CheckIn=today,
            CheckOut=today + timedelta(days=2),
            Status=BookingStatus.RESERVED,
        )
        room = Room(
            RoomId=5,
            RoomNo="205",
            RoomType=RoomType.STANDARD,
            Capacity=2,
            BasePrice=Decimal("600"),
            Status=RoomStatus.MAINTENANCE,
        )
        booking_repo.get_by_id.return_value = booking
        room_repo.get_by_id.return_value = room

        with pytest.raises(RoomNotBookableError):
            service.check_in(10)

    def test_checkout_success_triggers_turnover_task(self, service, repos):
        booking_repo, room_repo, cleaning_repo = repos
        today = date.today()
        booking = Booking(
            BookingId=10,
            CustomerId=1,
            RoomId=5,
            CheckIn=today - timedelta(days=2),
            CheckOut=today,
            Status=BookingStatus.CHECKED_IN,
            BookingRef="HK-202610-CHK10",
        )
        room = Room(
            RoomId=5,
            RoomNo="205",
            RoomType=RoomType.STANDARD,
            Capacity=2,
            BasePrice=Decimal("600"),
            Status=RoomStatus.OCCUPIED,
        )
        booking_repo.get_by_id.return_value = booking
        room_repo.get_by_id.return_value = room

        res = service.check_out(10)
        assert res.status == BookingStatus.CHECKED_OUT
        assert res.room_status == RoomStatus.DIRTY
        assert booking.Status == BookingStatus.CHECKED_OUT
        assert room.Status == RoomStatus.DIRTY
        assert booking.CheckedOut_at is not None

        # Verify automatic turnover task creation
        cleaning_repo.add.assert_called_once()
        task_arg = cleaning_repo.add.call_args[0][0]
        assert isinstance(task_arg, CleaningTask)
        assert task_arg.RoomId == 5
        assert task_arg.TaskType == CleaningTaskType.TURNOVER
        assert task_arg.Priority == TaskPriority.HIGH

    def test_checkout_not_eligible_raises(self, service, repos):
        booking_repo, _, _ = repos
        booking = Booking(
            BookingId=10,
            CustomerId=1,
            RoomId=5,
            CheckIn=date.today(),
            CheckOut=date.today() + timedelta(days=1),
            Status=BookingStatus.RESERVED,  # Not checked in yet
        )
        booking_repo.get_by_id.return_value = booking

        with pytest.raises(CheckoutNotEligibleError):
            service.check_out(10)

    def test_get_expected_arrivals(self, service, repos):
        booking_repo, _, _ = repos
        booking_repo.list_arrivals_by_date.return_value = [
            Booking(
                BookingId=1,
                CustomerId=1,
                RoomId=2,
                CheckIn=date.today(),
                CheckOut=date.today() + timedelta(days=1),
                Status=BookingStatus.RESERVED,
            )
        ]
        res = service.get_expected_arrivals()
        assert len(res) == 1
        assert res[0].booking_id == 1

    def test_get_expected_departures(self, service, repos):
        booking_repo, _, _ = repos
        booking_repo.list_departures_by_date.return_value = [
            Booking(
                BookingId=2,
                CustomerId=1,
                RoomId=2,
                CheckIn=date.today() - timedelta(days=1),
                CheckOut=date.today(),
                Status=BookingStatus.CHECKED_IN,
            )
        ]
        res = service.get_expected_departures()
        assert len(res) == 1
        assert res[0].booking_id == 2

    def test_get_overdue_checkouts(self, service, repos):
        booking_repo, _, _ = repos
        booking_repo.list_overdue_checkouts.return_value = []
        res = service.get_overdue_checkouts()
        assert len(res) == 0


# ─────────────────────────────────────────────────────────────────────────────
# TestRoomManagementService
# ─────────────────────────────────────────────────────────────────────────────

class TestRoomManagementService:
    @pytest.fixture()
    def repos(self):
        room_repo = MagicMock()
        booking_repo = MagicMock()
        return room_repo, booking_repo

    @pytest.fixture()
    def service(self, repos):
        room_repo, booking_repo = repos
        return RoomManagementService(room_repo=room_repo, booking_repo=booking_repo)

    def test_get_room_found(self, service, repos):
        room_repo, _ = repos
        room = Room(
            RoomId=1,
            RoomNo="101",
            RoomType=RoomType.STANDARD,
            Capacity=2,
            BasePrice=Decimal("500"),
            Status=RoomStatus.AVAILABLE,
        )
        room_repo.get_by_id.return_value = room
        res = service.get_room(1)
        assert res.room_id == 1
        assert res.room_no == "101"

    def test_get_room_not_found_raises(self, service, repos):
        room_repo, _ = repos
        room_repo.get_by_id.return_value = None
        with pytest.raises(RoomNotFoundError):
            service.get_room(999)

    def test_update_room_status_valid(self, service, repos):
        room_repo, _ = repos
        room = Room(
            RoomId=1,
            RoomNo="101",
            RoomType=RoomType.STANDARD,
            Capacity=2,
            BasePrice=Decimal("500"),
            Status=RoomStatus.DIRTY,
        )
        room_repo.get_by_id.return_value = room
        res = service.update_room_status(1, RoomStatus.CLEANING)
        assert res.status == RoomStatus.CLEANING
        assert room.Status == RoomStatus.CLEANING

    def test_update_room_status_invalid_transition_raises(self, service, repos):
        room_repo, _ = repos
        room = Room(
            RoomId=1,
            RoomNo="101",
            RoomType=RoomType.STANDARD,
            Capacity=2,
            BasePrice=Decimal("500"),
            Status=RoomStatus.OCCUPIED,
        )
        room_repo.get_by_id.return_value = room
        # OCCUPIED can only transition to DIRTY, not AVAILABLE
        with pytest.raises(InvalidStatusTransitionError):
            service.update_room_status(1, RoomStatus.AVAILABLE)

    def test_mark_clean(self, service, repos):
        room_repo, _ = repos
        room = Room(
            RoomId=1,
            RoomNo="101",
            RoomType=RoomType.STANDARD,
            Capacity=2,
            BasePrice=Decimal("500"),
            Status=RoomStatus.DIRTY,
        )
        room_repo.get_by_id.return_value = room
        res = service.mark_clean(1)
        assert res.status == RoomStatus.AVAILABLE


# ─────────────────────────────────────────────────────────────────────────────
# TestHousekeepingService
# ─────────────────────────────────────────────────────────────────────────────

class TestHousekeepingService:
    @pytest.fixture()
    def repos(self):
        cleaning_repo = MagicMock()
        maintenance_repo = MagicMock()
        room_repo = MagicMock()
        return cleaning_repo, maintenance_repo, room_repo

    @pytest.fixture()
    def service(self, repos):
        cleaning_repo, maintenance_repo, room_repo = repos
        return HousekeepingService(
            cleaning_repo=cleaning_repo,
            maintenance_repo=maintenance_repo,
            room_repo=room_repo,
        )

    def test_create_cleaning_task_success(self, service, repos):
        cleaning_repo, _, room_repo = repos
        room_repo.get_by_id.return_value = Room(
            RoomId=1, RoomNo="101", RoomType=RoomType.STANDARD, Capacity=2, BasePrice=Decimal("500")
        )

        def mock_add(entity):
            entity.TaskId = 7
            return entity

        cleaning_repo.add.side_effect = mock_add

        dto = CleaningTaskCreateDTO(
            room_id=1,
            task_type=CleaningTaskType.DAILY,
            priority=TaskPriority.NORMAL,
            notes="Extra towels",
        )
        res = service.create_cleaning_task(dto)
        assert res.task_id == 7
        assert res.status == CleaningTaskStatus.PENDING

    def test_update_cleaning_task_done_frees_room(self, service, repos):
        cleaning_repo, _, room_repo = repos
        task = CleaningTask(
            TaskId=7,
            RoomId=1,
            TaskType=CleaningTaskType.TURNOVER,
            Status=CleaningTaskStatus.IN_PROGRESS,
            Priority=TaskPriority.NORMAL,
        )
        room = Room(
            RoomId=1,
            RoomNo="101",
            RoomType=RoomType.STANDARD,
            Capacity=2,
            BasePrice=Decimal("500"),
            Status=RoomStatus.CLEANING,
        )
        cleaning_repo.get_by_id.return_value = task
        room_repo.get_by_id.return_value = room

        dto = CleaningTaskUpdateDTO(status=CleaningTaskStatus.DONE)
        res = service.update_cleaning_task(7, dto)
        assert res.status == CleaningTaskStatus.DONE
        assert room.Status == RoomStatus.AVAILABLE

    def test_create_maintenance_request_success(self, service, repos):
        _, maintenance_repo, room_repo = repos
        room_repo.get_by_id.return_value = Room(
            RoomId=1, RoomNo="101", RoomType=RoomType.STANDARD, Capacity=2, BasePrice=Decimal("500")
        )

        def mock_add(entity):
            entity.RequestId = 12
            return entity

        maintenance_repo.add.side_effect = mock_add

        dto = MaintenanceRequestCreateDTO(room_id=1, note="Leaking air conditioner")
        res = service.create_maintenance_request(dto)
        assert res.request_id == 12
        assert res.status == MaintenanceStatus.OPEN

    def test_update_maintenance_request_done_restores_room(self, service, repos):
        _, maintenance_repo, room_repo = repos
        req = MaintenanceRequest(
            RequestId=12,
            RoomId=1,
            Note="AC fixed",
            Status=MaintenanceStatus.IN_PROGRESS,
        )
        room = Room(
            RoomId=1,
            RoomNo="101",
            RoomType=RoomType.STANDARD,
            Capacity=2,
            BasePrice=Decimal("500"),
            Status=RoomStatus.MAINTENANCE,
        )
        maintenance_repo.get_by_id.return_value = req
        room_repo.get_by_id.return_value = room

        dto = MaintenanceRequestUpdateDTO(status=MaintenanceStatus.DONE)
        res = service.update_maintenance_request(12, dto)
        assert res.status == MaintenanceStatus.DONE
        assert room.Status == RoomStatus.AVAILABLE


# ─────────────────────────────────────────────────────────────────────────────
# TestReportingService
# ─────────────────────────────────────────────────────────────────────────────

class TestReportingService:
    def test_get_daily_operational_summary(self):
        booking_repo = MagicMock()
        room_repo = MagicMock()
        cleaning_repo = MagicMock()
        maintenance_repo = MagicMock()

        booking_repo.list_arrivals_by_date.return_value = [1, 2]
        booking_repo.list_departures_by_date.return_value = [1]
        booking_repo.list_overdue_checkouts.return_value = []
        cleaning_repo.list_pending.return_value = [1, 2, 3]
        maintenance_repo.list_open.return_value = [1]
        room_repo.get_occupancy_summary.return_value = {
            "AVAILABLE": 15,
            "OCCUPIED": 5,
            "DIRTY": 2,
            "CLEANING": 1,
            "MAINTENANCE": 0,
        }

        service = ReportingService(
            booking_repo=booking_repo,
            room_repo=room_repo,
            cleaning_repo=cleaning_repo,
            maintenance_repo=maintenance_repo,
        )

        res = service.get_daily_operational_summary(date(2026, 10, 21))
        assert res.report_date == date(2026, 10, 21)
        assert res.arrivals_count == 2
        assert res.departures_count == 1
        assert res.overdue_checkouts_count == 0
        assert res.pending_cleaning_tasks_count == 3
        assert res.open_maintenance_requests_count == 1
        assert res.occupancy.total_rooms == 23
        assert res.occupancy.available_count == 15
        assert res.occupancy.occupied_count == 5
