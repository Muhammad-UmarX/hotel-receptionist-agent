"""
tests/unit/test_rules.py
────────────────────────
Unit tests for app.domain.rules — pure business logic.
No database, no LLM, no external services.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.core.exceptions import (
    CheckinNotEligibleError,
    CheckoutNotEligibleError,
    InvalidDateRangeError,
    InvalidStatusTransitionError,
    OccupancyExceededError,
    PastDateError,
    ValidationError,
)
from app.domain.enums import (
    BookingStatus,
    CleaningTaskStatus,
    MaintenanceStatus,
    RoomStatus,
)
from app.domain.rules import (
    PriceBreakdown,
    assert_checkin_eligible,
    assert_checkout_eligible,
    calculate_booking_price,
    calculate_nights,
    generate_booking_ref,
    validate_booking_dates,
    validate_booking_status_transition,
    validate_cleaning_task_transition,
    validate_email,
    validate_maintenance_transition,
    validate_occupancy,
    validate_phone,
    validate_room_status_transition,
)


# ─────────────────────────────────────────────────────────────────────────────
# Date validation
# ─────────────────────────────────────────────────────────────────────────────

class TestValidateBookingDates:
    """Tests for validate_booking_dates()."""

    def test_valid_future_dates(self) -> None:
        """Valid future date range passes without exception."""
        tomorrow = date.today() + timedelta(days=1)
        day_after = date.today() + timedelta(days=2)
        validate_booking_dates(tomorrow, day_after)  # should not raise

    def test_checkin_equals_checkout_raises(self) -> None:
        """Same date for check-in and check-out is invalid."""
        d = date.today() + timedelta(days=1)
        with pytest.raises(InvalidDateRangeError):
            validate_booking_dates(d, d)

    def test_checkin_after_checkout_raises(self) -> None:
        """Check-in after check-out is invalid."""
        with pytest.raises(InvalidDateRangeError):
            validate_booking_dates(
                date.today() + timedelta(days=3),
                date.today() + timedelta(days=1),
            )

    def test_past_checkin_raises(self) -> None:
        """Past check-in date is rejected by default."""
        yesterday = date.today() - timedelta(days=1)
        with pytest.raises(PastDateError):
            validate_booking_dates(yesterday, date.today() + timedelta(days=1))

    def test_past_checkin_allowed_when_flagged(self) -> None:
        """Past dates allowed when allow_past=True (for test data, migrations)."""
        past = date.today() - timedelta(days=10)
        validate_booking_dates(past, date.today() - timedelta(days=8), allow_past=True)

    def test_today_checkin_is_valid(self) -> None:
        """Check-in today should be valid."""
        today = date.today()
        tomorrow = today + timedelta(days=1)
        validate_booking_dates(today, tomorrow)


class TestCalculateNights:
    """Tests for calculate_nights()."""

    def test_one_night(self) -> None:
        assert calculate_nights(date(2026, 10, 1), date(2026, 10, 2)) == 1

    def test_multi_night(self) -> None:
        assert calculate_nights(date(2026, 10, 1), date(2026, 10, 8)) == 7

    def test_month_boundary(self) -> None:
        assert calculate_nights(date(2026, 10, 30), date(2026, 11, 2)) == 3


# ─────────────────────────────────────────────────────────────────────────────
# Occupancy
# ─────────────────────────────────────────────────────────────────────────────

class TestValidateOccupancy:
    """Tests for validate_occupancy()."""

    def test_within_capacity(self) -> None:
        validate_occupancy(2, 4)  # should not raise

    def test_exact_capacity(self) -> None:
        validate_occupancy(4, 4)  # should not raise

    def test_exceeds_capacity(self) -> None:
        with pytest.raises(OccupancyExceededError):
            validate_occupancy(5, 4)

    def test_zero_guests_invalid(self) -> None:
        with pytest.raises(ValidationError):
            validate_occupancy(0, 2)

    def test_negative_guests_invalid(self) -> None:
        with pytest.raises(ValidationError):
            validate_occupancy(-1, 2)


# ─────────────────────────────────────────────────────────────────────────────
# Pricing
# ─────────────────────────────────────────────────────────────────────────────

class TestCalculateBookingPrice:
    """Tests for calculate_booking_price() — all Decimal arithmetic."""

    def test_one_night_standard(self) -> None:
        result = calculate_booking_price(
            base_price_per_night=Decimal("900.00"),
            check_in=date(2026, 10, 1),
            check_out=date(2026, 10, 2),
            tax_rate_percent=Decimal("10"),
        )
        assert isinstance(result, PriceBreakdown)
        assert result.nights == 1
        assert result.subtotal == Decimal("900.00")
        assert result.tax_amount == Decimal("90.00")
        assert result.total == Decimal("990.00")

    def test_three_nights_deluxe(self) -> None:
        result = calculate_booking_price(
            base_price_per_night=Decimal("1200.00"),
            check_in=date(2026, 10, 1),
            check_out=date(2026, 10, 4),
        )
        assert result.nights == 3
        assert result.subtotal == Decimal("3600.00")
        assert result.tax_amount == Decimal("360.00")
        assert result.total == Decimal("3960.00")

    def test_zero_tax(self) -> None:
        result = calculate_booking_price(
            base_price_per_night=Decimal("900.00"),
            check_in=date(2026, 10, 1),
            check_out=date(2026, 10, 2),
            tax_rate_percent=Decimal("0"),
        )
        assert result.tax_amount == Decimal("0.00")
        assert result.total == result.subtotal

    def test_decimal_precision(self) -> None:
        """Ensure no floating-point drift on awkward numbers."""
        result = calculate_booking_price(
            base_price_per_night=Decimal("333.33"),
            check_in=date(2026, 10, 1),
            check_out=date(2026, 10, 4),
            tax_rate_percent=Decimal("7.5"),
        )
        assert result.subtotal == Decimal("999.99")
        expected_tax = Decimal("75.00")  # 999.99 * 7.5 / 100 = 74.99925 → 75.00
        assert result.tax_amount == expected_tax
        assert result.total == Decimal("1074.99")

    def test_result_types_are_decimal(self) -> None:
        result = calculate_booking_price(
            Decimal("100.00"), date(2026, 1, 1), date(2026, 1, 2)
        )
        assert isinstance(result.subtotal, Decimal)
        assert isinstance(result.tax_amount, Decimal)
        assert isinstance(result.total, Decimal)


# ─────────────────────────────────────────────────────────────────────────────
# Booking reference
# ─────────────────────────────────────────────────────────────────────────────

class TestGenerateBookingRef:
    """Tests for generate_booking_ref()."""

    def test_format(self) -> None:
        ref = generate_booking_ref(date(2026, 10, 15))
        assert ref.startswith("HK-202610-")
        assert len(ref) == len("HK-202610-XXXXX")

    def test_uniqueness(self) -> None:
        """Two calls should produce different refs (probabilistically)."""
        refs = {generate_booking_ref() for _ in range(100)}
        assert len(refs) >= 95  # 100 random 5-char alphanumeric: collision very unlikely

    def test_default_date_uses_today(self) -> None:
        ref = generate_booking_ref()
        year_month = date.today().strftime("%Y%m")
        assert f"HK-{year_month}-" in ref


# ─────────────────────────────────────────────────────────────────────────────
# Status transitions — Booking
# ─────────────────────────────────────────────────────────────────────────────

class TestBookingStatusTransition:
    """Tests for validate_booking_status_transition()."""

    @pytest.mark.parametrize(
        "current,new",
        [
            (BookingStatus.RESERVED, BookingStatus.CHECKED_IN),
            (BookingStatus.RESERVED, BookingStatus.CANCELLED),
            (BookingStatus.CHECKED_IN, BookingStatus.CHECKED_OUT),
            (BookingStatus.CHECKED_IN, BookingStatus.CANCELLED),
        ],
    )
    def test_allowed_transitions(self, current: BookingStatus, new: BookingStatus) -> None:
        validate_booking_status_transition(current, new)  # should not raise

    @pytest.mark.parametrize(
        "current,new",
        [
            (BookingStatus.RESERVED, BookingStatus.CHECKED_OUT),
            (BookingStatus.CHECKED_OUT, BookingStatus.RESERVED),
            (BookingStatus.CHECKED_OUT, BookingStatus.CHECKED_IN),
            (BookingStatus.CANCELLED, BookingStatus.RESERVED),
            (BookingStatus.CANCELLED, BookingStatus.CHECKED_IN),
        ],
    )
    def test_disallowed_transitions(self, current: BookingStatus, new: BookingStatus) -> None:
        with pytest.raises(InvalidStatusTransitionError) as exc_info:
            validate_booking_status_transition(current, new)
        assert exc_info.value.error_code == "INVALID_STATUS_TRANSITION"
        assert "allowed_transitions" in exc_info.value.details


# ─────────────────────────────────────────────────────────────────────────────
# Status transitions — Room
# ─────────────────────────────────────────────────────────────────────────────

class TestRoomStatusTransition:
    """Tests for validate_room_status_transition()."""

    @pytest.mark.parametrize(
        "current,new",
        [
            (RoomStatus.AVAILABLE, RoomStatus.OCCUPIED),
            (RoomStatus.AVAILABLE, RoomStatus.MAINTENANCE),
            (RoomStatus.OCCUPIED, RoomStatus.DIRTY),
            (RoomStatus.DIRTY, RoomStatus.CLEANING),
            (RoomStatus.CLEANING, RoomStatus.AVAILABLE),
            (RoomStatus.MAINTENANCE, RoomStatus.AVAILABLE),
        ],
    )
    def test_allowed_transitions(self, current: RoomStatus, new: RoomStatus) -> None:
        validate_room_status_transition(current, new)

    @pytest.mark.parametrize(
        "current,new",
        [
            (RoomStatus.OCCUPIED, RoomStatus.AVAILABLE),
            (RoomStatus.DIRTY, RoomStatus.OCCUPIED),
            (RoomStatus.MAINTENANCE, RoomStatus.OCCUPIED),
        ],
    )
    def test_disallowed_transitions(self, current: RoomStatus, new: RoomStatus) -> None:
        with pytest.raises(InvalidStatusTransitionError):
            validate_room_status_transition(current, new)


# ─────────────────────────────────────────────────────────────────────────────
# Status transitions — CleaningTask
# ─────────────────────────────────────────────────────────────────────────────

class TestCleaningTaskTransition:
    @pytest.mark.parametrize(
        "current,new",
        [
            (CleaningTaskStatus.PENDING, CleaningTaskStatus.ASSIGNED),
            (CleaningTaskStatus.PENDING, CleaningTaskStatus.CANCELLED),
            (CleaningTaskStatus.ASSIGNED, CleaningTaskStatus.IN_PROGRESS),
            (CleaningTaskStatus.IN_PROGRESS, CleaningTaskStatus.DONE),
        ],
    )
    def test_allowed(self, current: CleaningTaskStatus, new: CleaningTaskStatus) -> None:
        validate_cleaning_task_transition(current, new)

    def test_done_is_terminal(self) -> None:
        with pytest.raises(InvalidStatusTransitionError):
            validate_cleaning_task_transition(
                CleaningTaskStatus.DONE, CleaningTaskStatus.PENDING
            )

    def test_cancelled_is_terminal(self) -> None:
        with pytest.raises(InvalidStatusTransitionError):
            validate_cleaning_task_transition(
                CleaningTaskStatus.CANCELLED, CleaningTaskStatus.PENDING
            )


# ─────────────────────────────────────────────────────────────────────────────
# Status transitions — Maintenance
# ─────────────────────────────────────────────────────────────────────────────

class TestMaintenanceTransition:
    def test_open_to_in_progress(self) -> None:
        validate_maintenance_transition(MaintenanceStatus.OPEN, MaintenanceStatus.IN_PROGRESS)

    def test_in_progress_to_done(self) -> None:
        validate_maintenance_transition(MaintenanceStatus.IN_PROGRESS, MaintenanceStatus.DONE)

    def test_done_is_terminal(self) -> None:
        with pytest.raises(InvalidStatusTransitionError):
            validate_maintenance_transition(MaintenanceStatus.DONE, MaintenanceStatus.OPEN)


# ─────────────────────────────────────────────────────────────────────────────
# Guest validation
# ─────────────────────────────────────────────────────────────────────────────

class TestGuestValidation:
    """Tests for validate_phone() and validate_email()."""

    @pytest.mark.parametrize(
        "phone",
        [
            "+852-2000-0000",
            "0900000001",
            "+1 (555) 123-4567",
            "1234567890",
        ],
    )
    def test_valid_phones(self, phone: str) -> None:
        validate_phone(phone)

    @pytest.mark.parametrize("phone", ["", "abc", "12", "+"])
    def test_invalid_phones(self, phone: str) -> None:
        with pytest.raises(ValidationError):
            validate_phone(phone)

    @pytest.mark.parametrize(
        "email",
        ["alice@mail.com", "user.name+tag@example.co.uk", "x@y.io"],
    )
    def test_valid_emails(self, email: str) -> None:
        validate_email(email)

    @pytest.mark.parametrize("email", ["", "@", "no-at-sign", "user@", "@domain.com"])
    def test_invalid_emails(self, email: str) -> None:
        with pytest.raises(ValidationError):
            validate_email(email)


# ─────────────────────────────────────────────────────────────────────────────
# Check-in / Check-out eligibility
# ─────────────────────────────────────────────────────────────────────────────

class TestCheckinEligibility:
    def test_reserved_on_checkin_date(self) -> None:
        """RESERVED booking on its check-in date should be eligible."""
        today = date.today()
        assert_checkin_eligible(BookingStatus.RESERVED, today, today + timedelta(days=2))

    def test_already_checked_in_raises(self) -> None:
        today = date.today()
        with pytest.raises(CheckinNotEligibleError):
            assert_checkin_eligible(BookingStatus.CHECKED_IN, today, today + timedelta(days=2))

    def test_cancelled_raises(self) -> None:
        today = date.today()
        with pytest.raises(CheckinNotEligibleError):
            assert_checkin_eligible(BookingStatus.CANCELLED, today, today + timedelta(days=2))

    def test_checkout_date_passed_raises(self) -> None:
        """Cannot check in after the checkout date has passed."""
        past = date.today() - timedelta(days=5)
        with pytest.raises(CheckinNotEligibleError):
            assert_checkin_eligible(
                BookingStatus.RESERVED, past, date.today() - timedelta(days=1)
            )


class TestCheckoutEligibility:
    def test_checked_in_is_eligible(self) -> None:
        assert_checkout_eligible(BookingStatus.CHECKED_IN)

    def test_reserved_raises(self) -> None:
        with pytest.raises(CheckoutNotEligibleError):
            assert_checkout_eligible(BookingStatus.RESERVED)

    def test_already_checked_out_raises(self) -> None:
        with pytest.raises(CheckoutNotEligibleError):
            assert_checkout_eligible(BookingStatus.CHECKED_OUT)


# ─────────────────────────────────────────────────────────────────────────────
# Enum properties
# ─────────────────────────────────────────────────────────────────────────────

class TestEnumProperties:
    def test_booking_is_active(self) -> None:
        assert BookingStatus.RESERVED.is_active
        assert BookingStatus.CHECKED_IN.is_active
        assert not BookingStatus.CHECKED_OUT.is_active
        assert not BookingStatus.CANCELLED.is_active

    def test_booking_is_terminal(self) -> None:
        assert BookingStatus.CHECKED_OUT.is_terminal
        assert BookingStatus.CANCELLED.is_terminal
        assert not BookingStatus.RESERVED.is_terminal

    def test_room_is_bookable(self) -> None:
        assert RoomStatus.AVAILABLE.is_bookable
        assert not RoomStatus.OCCUPIED.is_bookable
        assert not RoomStatus.MAINTENANCE.is_bookable
        assert not RoomStatus.DIRTY.is_bookable


# ─────────────────────────────────────────────────────────────────────────────
# Policies
# ─────────────────────────────────────────────────────────────────────────────

class TestPolicies:
    def test_cancellation_fee_within_window(self) -> None:
        from app.domain.policies import CancellationPolicy

        policy = CancellationPolicy()
        assert policy.get_fee_percent(48) == Decimal("0")  # Within free window

    def test_cancellation_fee_outside_window(self) -> None:
        from app.domain.policies import CancellationPolicy

        policy = CancellationPolicy()
        assert policy.get_fee_percent(12) == Decimal("50")  # Late cancellation

    def test_pricing_policy_calculate(self) -> None:
        from app.domain.policies import PricingPolicy

        policy = PricingPolicy(tax_rate_percent=Decimal("10"))
        subtotal, tax, total = policy.calculate_total(Decimal("1000.00"), 3)
        assert subtotal == Decimal("3000.00")
        assert tax == Decimal("300.00")
        assert total == Decimal("3300.00")
