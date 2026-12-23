"""
app/services/payments.py
────────────────────────
Billing and payment management service.
Computes stay billing summaries, tracks outstanding guest balances,
records authorized payments, processes refunds, and queries payment history.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal

from app.core.exceptions import (
    BookingNotFoundError,
    BusinessRuleViolation,
    CustomerNotFoundError,
    NotFoundError,
    ValidationError,
)
from app.db.models.booking import Booking
from app.db.models.payment import Payment
from app.db.repositories.booking import BookingRepository
from app.db.repositories.customer import CustomerRepository
from app.db.repositories.payment import PaymentRepository
from app.db.repositories.room import RoomRepository
from app.domain.enums import BookingStatus, PaymentMethod, PaymentStatus
from app.domain.policies import DEFAULT_POLICIES, HotelPolicies
from app.domain.rules import calculate_booking_price
from app.schemas.payment import (
    BookingBillingSummaryDTO,
    GuestBalanceSummaryDTO,
    PaymentCreateDTO,
    PaymentDTO,
)


class PaymentService:
    def __init__(
        self,
        payment_repo: PaymentRepository,
        booking_repo: BookingRepository,
        room_repo: RoomRepository,
        customer_repo: CustomerRepository,
        policies: HotelPolicies = DEFAULT_POLICIES,
    ) -> None:
        self._payment_repo = payment_repo
        self._booking_repo = booking_repo
        self._room_repo = room_repo
        self._customer_repo = customer_repo
        self._policies = policies

    def _build_billing_summary(self, booking: Booking) -> BookingBillingSummaryDTO:
        room = booking.room if getattr(booking, "room", None) is not None else self._room_repo.get_by_id(booking.RoomId)
        base_rate = Decimal(str(room.BasePrice)) if room else Decimal("0.00")
        pricing = calculate_booking_price(
            base_price_per_night=base_rate,
            check_in=booking.CheckIn,
            check_out=booking.CheckOut,
            tax_rate_percent=self._policies.pricing.tax_rate_percent,
        )

        payment = self._payment_repo.get_by_booking_id(booking.BookingId)
        amount_paid = Decimal("0.00")
        payment_method: PaymentMethod | None = None

        if booking.Status == BookingStatus.CANCELLED:
            total_due = Decimal("0.00")
        else:
            total_due = pricing.total

        if payment is None:
            payment_status = "UNPAID"
        elif payment.Status == PaymentStatus.PAID:
            amount_paid = Decimal(str(payment.Amount))
            payment_method = payment.Method
            payment_status = "PAID" if amount_paid >= total_due else "PARTIAL"
        else:
            payment_method = payment.Method
            payment_status = payment.Status.value

        outstanding = max(Decimal("0.00"), (total_due - amount_paid).quantize(Decimal("0.01")))

        return BookingBillingSummaryDTO(
            booking_id=booking.BookingId,
            booking_ref=booking.BookingRef,
            customer_id=booking.CustomerId,
            room_id=booking.RoomId,
            room_no=room.RoomNo if room else None,
            check_in=booking.CheckIn,
            check_out=booking.CheckOut,
            nights=pricing.nights,
            booking_status=booking.Status,
            subtotal=pricing.subtotal,
            tax_amount=pricing.tax_amount,
            total_due=total_due,
            amount_paid=amount_paid,
            outstanding_balance=outstanding,
            payment_status=payment_status,
            payment_method=payment_method,
            currency="HKD",
        )

    def get_booking_billing_summary(self, booking_id: int) -> BookingBillingSummaryDTO:
        """Compute itemized stay charges, paid amount, and outstanding balance for a booking."""
        booking = self._booking_repo.get_with_relations(booking_id) or self._booking_repo.get_by_id(
            booking_id
        )
        if booking is None:
            raise BookingNotFoundError(
                message=f"Booking with ID {booking_id} does not exist",
                details={"booking_id": booking_id},
            )
        return self._build_billing_summary(booking)

    def get_guest_outstanding_balance(self, customer_id: int) -> GuestBalanceSummaryDTO:
        """Calculate total charges, paid amount, and outstanding balance across a guest's stays."""
        customer = self._customer_repo.get_by_id(customer_id)
        if customer is None:
            raise CustomerNotFoundError(
                message=f"Customer with ID {customer_id} does not exist",
                details={"customer_id": customer_id},
            )

        bookings = self._booking_repo.list_by_customer(customer_id, limit=200)
        summaries = [
            self._build_billing_summary(b)
            for b in bookings
            if b.Status != BookingStatus.CANCELLED
        ]
        total_due = sum((s.total_due for s in summaries), Decimal("0.00")).quantize(Decimal("0.01"))
        total_paid = sum((s.amount_paid for s in summaries), Decimal("0.00")).quantize(Decimal("0.01"))
        outstanding = sum((s.outstanding_balance for s in summaries), Decimal("0.00")).quantize(
            Decimal("0.01")
        )

        return GuestBalanceSummaryDTO(
            customer_id=customer_id,
            total_due=total_due,
            total_paid=total_paid,
            outstanding_balance=outstanding,
            currency="HKD",
            bookings=summaries,
        )

    def list_unpaid_bookings(self, limit: int = 100) -> list[BookingBillingSummaryDTO]:
        """Return active or completed bookings that still carry an outstanding balance."""
        bookings = self._booking_repo.get_all(limit=limit)
        unpaid: list[BookingBillingSummaryDTO] = []
        for b in bookings:
            if b.Status == BookingStatus.CANCELLED:
                continue
            summary = self._build_billing_summary(b)
            if summary.outstanding_balance > Decimal("0.00"):
                unpaid.append(summary)
        return unpaid

    def record_payment(self, data: PaymentCreateDTO) -> PaymentDTO:
        """Record an authorized payment (CASH, CARD, TRANSFER) for a non-cancelled booking."""
        booking = self._booking_repo.get_by_id(data.booking_id)
        if booking is None:
            raise BookingNotFoundError(
                message=f"Booking with ID {data.booking_id} does not exist",
                details={"booking_id": data.booking_id},
            )
        if booking.Status == BookingStatus.CANCELLED:
            raise BusinessRuleViolation(
                message="Cannot record payment for a cancelled booking",
                details={"booking_id": data.booking_id},
            )

        existing = self._payment_repo.get_by_booking_id(data.booking_id)
        if existing is not None:
            if existing.Status == PaymentStatus.PAID:
                raise BusinessRuleViolation(
                    message=f"Booking {data.booking_id} already has a recorded payment",
                    details={"booking_id": data.booking_id, "payment_id": existing.PaymentId},
                )
            # Reuse the 1-to-1 row if a previous payment was VOID or REFUNDED
            existing.Amount = data.amount
            existing.Method = data.method
            existing.Status = PaymentStatus.PAID
            existing.Paid_at = datetime.now(UTC)
            return PaymentDTO.model_validate(existing)

        payment = Payment(
            BookingId=data.booking_id,
            Amount=data.amount,
            Method=data.method,
            Status=PaymentStatus.PAID,
            Paid_at=datetime.now(UTC),
        )
        created = self._payment_repo.add(payment)
        return PaymentDTO.model_validate(created)

    def refund_payment(self, booking_id: int) -> PaymentDTO:
        """Transition a PAID booking payment to REFUNDED."""
        payment = self._payment_repo.get_by_booking_id(booking_id)
        if payment is None:
            raise NotFoundError(
                message=f"No payment record found for booking ID {booking_id}",
                details={"booking_id": booking_id},
            )
        if payment.Status != PaymentStatus.PAID:
            raise BusinessRuleViolation(
                message=f"Only PAID payments can be refunded (current status: {payment.Status.value})",
                details={"booking_id": booking_id, "status": payment.Status.value},
            )

        payment.Status = PaymentStatus.REFUNDED
        return PaymentDTO.model_validate(payment)

    def list_payments_by_date_range(
        self,
        start_date: date,
        end_date: date,
        status: PaymentStatus | None = None,
    ) -> Sequence[PaymentDTO]:
        """Retrieve payments received within [start_date, end_date] inclusive."""
        if end_date < start_date:
            raise ValidationError(
                message="end_date must be on or after start_date",
                details={"start_date": str(start_date), "end_date": str(end_date)},
            )
        payments = self._payment_repo.list_by_date_range(start_date, end_date, status=status)
        return [PaymentDTO.model_validate(p) for p in payments]

    @staticmethod
    def get_accepted_payment_methods() -> list[str]:
        """Return the list of hotel-accepted payment methods."""
        return [m.value for m in PaymentMethod]
