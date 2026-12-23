"""
app/schemas/payment.py
──────────────────────
Pydantic schemas and DTOs for billing summaries, payments, refunds, and revenue reports.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import BookingStatus, PaymentMethod, PaymentStatus


class PaymentDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    payment_id: int = Field(..., validation_alias="PaymentId")
    booking_id: int = Field(..., validation_alias="BookingId")
    amount: Decimal = Field(..., validation_alias="Amount")
    method: PaymentMethod = Field(..., validation_alias="Method")
    paid_at: datetime = Field(..., validation_alias="Paid_at")
    status: PaymentStatus = Field(..., validation_alias="Status")


class PaymentCreateDTO(BaseModel):
    booking_id: int = Field(..., gt=0, description="Booking ID being paid")
    amount: Decimal = Field(..., gt=Decimal("0"), description="Payment amount")
    method: PaymentMethod = Field(..., description="Accepted method: CASH, CARD, or TRANSFER")


class BookingBillingSummaryDTO(BaseModel):
    booking_id: int
    booking_ref: str | None
    customer_id: int
    room_id: int
    room_no: str | None = None
    check_in: date
    check_out: date
    nights: int
    booking_status: BookingStatus
    subtotal: Decimal
    tax_amount: Decimal
    total_due: Decimal
    amount_paid: Decimal
    outstanding_balance: Decimal
    payment_status: str  # PAID | UNPAID | PARTIAL | REFUNDED | VOID
    payment_method: PaymentMethod | None = None
    currency: str = "HKD"


class GuestBalanceSummaryDTO(BaseModel):
    customer_id: int
    total_due: Decimal
    total_paid: Decimal
    outstanding_balance: Decimal
    currency: str = "HKD"
    bookings: list[BookingBillingSummaryDTO] = Field(default_factory=list)


class RevenueReportDTO(BaseModel):
    start_date: date
    end_date: date
    total_revenue: Decimal
    paid_payments_count: int
    refunded_amount: Decimal
    revenue_by_room_type: dict[str, Decimal] = Field(default_factory=dict)
    revenue_by_payment_method: dict[str, Decimal] = Field(default_factory=dict)
    total_bookings: int
    cancelled_bookings: int
    cancellation_rate_percent: float
    average_stay_nights: float
    busiest_checkin_dates: list[dict[str, int | str]] = Field(default_factory=list)
    currency: str = "HKD"
