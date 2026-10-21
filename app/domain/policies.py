"""
app/domain/policies.py
──────────────────────
Configurable business policies for the hotel.
Policies are plain Python dataclasses — no ORM, no LLM.
Default values match the hotel's current operating rules.
Override via Settings or dependency injection in tests.

All monetary values are represented as Python Decimal.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import time
from decimal import Decimal


@dataclass(frozen=True)
class CancellationPolicy:
    """
    Rules governing when and how a reservation can be cancelled.

    Attributes:
        free_cancellation_hours: Hours before check-in when cancellation is free.
        cancellation_fee_percent: Fee as a percentage of total price (0-100).
        non_refundable_statuses: Booking statuses that cannot be cancelled at all.
    """
    free_cancellation_hours: int = 24
    cancellation_fee_percent: Decimal = Decimal("0")   # free within window
    late_cancellation_fee_percent: Decimal = Decimal("50")  # 50% fee after window

    def get_fee_percent(self, hours_until_checkin: float) -> Decimal:
        """Return the applicable cancellation fee percentage."""
        if hours_until_checkin >= self.free_cancellation_hours:
            return self.cancellation_fee_percent
        return self.late_cancellation_fee_percent


@dataclass(frozen=True)
class CheckInOutPolicy:
    """
    Standard check-in and check-out times and flexibility rules.

    Attributes:
        checkin_time:         Standard check-in time (hotel local).
        checkout_time:        Standard check-out time (hotel local).
        early_checkin_allowed: Whether early check-in can be arranged.
        late_checkout_allowed: Whether late check-out can be arranged.
        max_early_checkin_hours: How many hours early a guest can check in.
        max_late_checkout_hours: How many hours late a guest can check out.
    """
    checkin_time: time = field(default_factory=lambda: time(14, 0))   # 14:00
    checkout_time: time = field(default_factory=lambda: time(12, 0))  # 12:00
    early_checkin_allowed: bool = True
    late_checkout_allowed: bool = True
    max_early_checkin_hours: int = 3
    max_late_checkout_hours: int = 3


@dataclass(frozen=True)
class OccupancyPolicy:
    """
    Rules governing guest counts per room category.
    Defaults align with the existing ROOM.Capacity column values.
    """
    max_guests_standard: int = 2
    max_guests_deluxe: int = 2
    max_guests_suite: int = 4
    minimum_guests: int = 1


@dataclass(frozen=True)
class PricingPolicy:
    """
    Rules for how prices are calculated.

    Attributes:
        tax_rate_percent:   Tax applied to the base nightly rate.
        use_base_price:     If True, use ROOM.BasePrice directly.
        minimum_stay_nights: Minimum nights that must be booked.
        maximum_stay_nights: Maximum nights that can be booked at once.
    """
    tax_rate_percent: Decimal = Decimal("10")   # 10% tax
    minimum_stay_nights: int = 1
    maximum_stay_nights: int = 30

    def calculate_total(
        self, base_price_per_night: Decimal, nights: int
    ) -> tuple[Decimal, Decimal, Decimal]:
        """
        Compute subtotal, tax amount, and grand total.

        Returns:
            (subtotal, tax_amount, total) — all as Decimal.
        """
        subtotal = base_price_per_night * nights
        tax_amount = (subtotal * self.tax_rate_percent / Decimal("100")).quantize(
            Decimal("0.01")
        )
        total = subtotal + tax_amount
        return subtotal, tax_amount, total


@dataclass(frozen=True)
class ApprovalPolicy:
    """
    Determines which operations require explicit confirmation.

    Category A: Read-only — auto-execute.
    Category B: Low-impact — auto for staff, confirm for guests.
    Category C: High-impact — always require explicit confirmation.
    """
    # Category C operations always require approval regardless of role
    category_c_requires_approval: bool = True
    # Category B requires approval from guests (not staff)
    category_b_guest_requires_approval: bool = True
    # Approval token lifetime in seconds
    approval_expiry_seconds: int = 300  # 5 minutes


@dataclass(frozen=True)
class HotelPolicies:
    """
    Aggregated hotel policies — single point of access for all policy domains.
    """
    cancellation: CancellationPolicy = field(default_factory=CancellationPolicy)
    checkin_checkout: CheckInOutPolicy = field(default_factory=CheckInOutPolicy)
    occupancy: OccupancyPolicy = field(default_factory=OccupancyPolicy)
    pricing: PricingPolicy = field(default_factory=PricingPolicy)
    approval: ApprovalPolicy = field(default_factory=ApprovalPolicy)


# Module-level default policies — used throughout the application.
# Override in tests by passing a custom HotelPolicies to the service.
DEFAULT_POLICIES = HotelPolicies()
