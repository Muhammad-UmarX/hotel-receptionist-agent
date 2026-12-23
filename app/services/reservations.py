"""
app/services/reservations.py
────────────────────────────
Reservation management service handling booking creation, lookups, modifications,
cancellations, and concurrency/idempotency controls.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal

from app.core.exceptions import (
    BookingNotFoundError,
    BusinessRuleViolation,
    CustomerNotFoundError,
    IdempotentDuplicateError,
    OptimisticLockError,
    RoomNotAvailableError,
    RoomNotBookableError,
    RoomNotFoundError,
)
from app.db.models.booking import Booking
from app.db.repositories.booking import BookingRepository
from app.db.repositories.customer import CustomerRepository
from app.db.repositories.room import RoomRepository
from app.domain.enums import BookingStatus, RoomStatus
from app.domain.policies import DEFAULT_POLICIES, HotelPolicies
from app.domain.rules import (
    calculate_booking_price,
    generate_booking_ref,
    validate_booking_dates,
    validate_booking_status_transition,
    validate_occupancy,
)
from app.schemas.booking import (
    BookingCancellationDTO,
    BookingCreateDTO,
    BookingDTO,
    BookingUpdateDTO,
)


class ReservationService:
    def __init__(
        self,
        booking_repo: BookingRepository,
        room_repo: RoomRepository,
        customer_repo: CustomerRepository,
        policies: HotelPolicies = DEFAULT_POLICIES,
    ) -> None:
        self._booking_repo = booking_repo
        self._room_repo = room_repo
        self._customer_repo = customer_repo
        self._policies = policies

    def create_reservation(self, data: BookingCreateDTO) -> BookingDTO:
        """
        Create a new reservation after validating dates, occupancy, and room availability.
        Enforces idempotency if an idempotency key is provided.
        """
        # 1. Idempotency Check
        if data.idempotency_key:
            existing = self._booking_repo.get_by_idempotency_key(data.idempotency_key)
            if existing is not None:
                # If parameters match, return existing booking idempotently
                if (
                    existing.CustomerId == data.customer_id
                    and existing.RoomId == data.room_id
                    and existing.CheckIn == data.check_in
                    and existing.CheckOut == data.check_out
                ):
                    return BookingDTO.model_validate(existing)
                raise IdempotentDuplicateError(
                    message="Idempotency key already used with different booking details",
                    details={
                        "existing_booking_id": existing.BookingId,
                        "key": data.idempotency_key,
                    },
                )

        # 2. Validate Customer
        customer = self._customer_repo.get_by_id(data.customer_id)
        if customer is None:
            raise CustomerNotFoundError(
                message=f"Customer with ID {data.customer_id} does not exist",
                details={"customer_id": data.customer_id},
            )

        # 3. Validate Dates
        validate_booking_dates(data.check_in, data.check_out)

        # 4. Validate Room & Occupancy
        room = self._room_repo.get_by_id(data.room_id)
        if room is None:
            raise RoomNotFoundError(
                message=f"Room with ID {data.room_id} does not exist",
                details={"room_id": data.room_id},
            )

        validate_occupancy(data.guest_count, room.Capacity)

        if room.Status == RoomStatus.MAINTENANCE:
            raise RoomNotBookableError(
                message=f"Room {room.RoomNo} is currently out of service for maintenance",
                details={"room_id": room.RoomId, "status": room.Status.value},
            )

        # 5. Check Availability (Half-Open Interval)
        if not self._room_repo.is_room_available(data.room_id, data.check_in, data.check_out):
            raise RoomNotAvailableError(
                message=f"Room {room.RoomNo} is not available from {data.check_in} to {data.check_out}",
                details={
                    "room_id": data.room_id,
                    "check_in": str(data.check_in),
                    "check_out": str(data.check_out),
                },
            )

        # 6. Generate Booking Reference and Save
        booking_ref = generate_booking_ref(data.check_in)
        booking = Booking(
            CustomerId=data.customer_id,
            RoomId=data.room_id,
            CheckIn=data.check_in,
            CheckOut=data.check_out,
            Status=BookingStatus.RESERVED,
            BookingRef=booking_ref,
            Notes=data.notes,
            IdempotencyKey=data.idempotency_key,
            version=1,
        )
        created = self._booking_repo.add(booking)
        return BookingDTO.model_validate(created)

    def get_reservation(self, booking_id: int) -> BookingDTO:
        """Fetch a single booking by ID with eagerly loaded relations."""
        booking = self._booking_repo.get_with_relations(booking_id) or self._booking_repo.get_by_id(
            booking_id
        )
        if booking is None:
            raise BookingNotFoundError(
                message=f"Booking with ID {booking_id} does not exist",
                details={"booking_id": booking_id},
            )
        return BookingDTO.model_validate(booking)

    def get_reservation_by_ref(self, booking_ref: str) -> BookingDTO:
        """Fetch a single booking by its unique reference string."""
        booking = self._booking_repo.get_by_ref(booking_ref)
        if booking is None:
            raise BookingNotFoundError(
                message=f"Booking with reference {booking_ref!r} does not exist",
                details={"booking_ref": booking_ref},
            )
        return BookingDTO.model_validate(booking)

    def list_reservations(
        self,
        customer_id: int | None = None,
        status: BookingStatus | None = None,
        start_date: None | datetime | date = None,
        end_date: None | datetime | date = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Sequence[BookingDTO]:
        """List bookings by customer, date range, or status."""
        if customer_id is not None:
            bookings = self._booking_repo.list_by_customer(customer_id, offset=offset, limit=limit)
        elif start_date is not None and end_date is not None:
            s_date = start_date.date() if isinstance(start_date, datetime) else start_date
            e_date = end_date.date() if isinstance(end_date, datetime) else end_date
            bookings = self._booking_repo.list_by_date_range(
                s_date, e_date, status=status, offset=offset, limit=limit
            )
        elif status is not None:
            bookings = self._booking_repo.list_by_status(status, offset=offset, limit=limit)
        else:
            bookings = self._booking_repo.get_all(offset=offset, limit=limit)

        return [BookingDTO.model_validate(b) for b in bookings]

    def cancel_reservation(
        self, booking_id: int, reason: str | None = None
    ) -> BookingCancellationDTO:
        """
        Cancel a reservation and compute any applicable cancellation fees
        according to the hotel cancellation policy.
        """
        booking = self._booking_repo.get_by_id(booking_id)
        if booking is None:
            raise BookingNotFoundError(
                message=f"Booking with ID {booking_id} does not exist",
                details={"booking_id": booking_id},
            )

        # Enforce state transition rules
        validate_booking_status_transition(booking.Status, BookingStatus.CANCELLED)

        # Calculate cancellation fee based on hours until check-in
        checkin_dt = datetime.combine(
            booking.CheckIn, self._policies.checkin_checkout.checkin_time, tzinfo=UTC
        )
        now = datetime.now(UTC)
        hours_until_checkin = (checkin_dt - now).total_seconds() / 3600.0
        fee_percent = self._policies.cancellation.get_fee_percent(hours_until_checkin)

        room = self._room_repo.get_by_id(booking.RoomId)
        base_rate = room.BasePrice if room else Decimal("1000.00")
        price = calculate_booking_price(
            base_rate,
            booking.CheckIn,
            booking.CheckOut,
            tax_rate_percent=self._policies.pricing.tax_rate_percent,
        )
        cancellation_fee = (price.total * fee_percent / Decimal("100")).quantize(Decimal("0.01"))
        refund_amount = (price.total - cancellation_fee).quantize(Decimal("0.01"))

        # Transition status
        booking.Status = BookingStatus.CANCELLED
        if reason:
            booking.Notes = f"{booking.Notes or ''}\nCancelled: {reason}".strip()

        return BookingCancellationDTO(
            booking_id=booking.BookingId,
            booking_ref=booking.BookingRef,
            status=BookingStatus.CANCELLED,
            cancellation_fee_percent=fee_percent,
            cancellation_fee=cancellation_fee,
            refund_amount=refund_amount,
            cancelled_at=now,
            notes=booking.Notes,
        )

    def modify_reservation(self, booking_id: int, data: BookingUpdateDTO) -> BookingDTO:
        """
        Modify dates or room for an active booking with availability re-validation
        and optimistic locking support.
        """
        booking = self._booking_repo.get_by_id(booking_id)
        if booking is None:
            raise BookingNotFoundError(
                message=f"Booking with ID {booking_id} does not exist",
                details={"booking_id": booking_id},
            )

        if booking.Status.is_terminal:
            raise BusinessRuleViolation(
                message=f"Cannot modify booking in terminal status {booking.Status.value}",
                details={"booking_id": booking_id, "status": booking.Status.value},
            )

        # Optimistic locking check if version requested
        if data.expected_version is not None:
            success = self._booking_repo.update_version(booking, data.expected_version)
            if not success:
                raise OptimisticLockError(
                    message="Booking was modified concurrently by another transaction",
                    details={"booking_id": booking_id, "expected_version": data.expected_version},
                )

        new_check_in = data.check_in or booking.CheckIn
        new_check_out = data.check_out or booking.CheckOut
        new_room_id = data.room_id or booking.RoomId

        if data.check_in or data.check_out:
            validate_booking_dates(new_check_in, new_check_out)

        if data.room_id and data.room_id != booking.RoomId:
            room = self._room_repo.get_by_id(new_room_id)
            if room is None:
                raise RoomNotFoundError(
                    message=f"Room with ID {new_room_id} does not exist",
                    details={"room_id": new_room_id},
                )
            if room.Status == RoomStatus.MAINTENANCE:
                raise RoomNotBookableError(
                    message=f"Room {room.RoomNo} is under maintenance",
                    details={"room_id": new_room_id},
                )

        # Check for date / room overlap against other bookings
        if (
            new_check_in != booking.CheckIn
            or new_check_out != booking.CheckOut
            or new_room_id != booking.RoomId
        ):
            active_conflicts = [
                b
                for b in self._booking_repo.get_active_bookings_for_room(
                    new_room_id, new_check_in, new_check_out
                )
                if b.BookingId != booking_id
            ]
            if active_conflicts:
                raise RoomNotAvailableError(
                    message=f"Room is not available for requested dates {new_check_in} to {new_check_out}",
                    details={"room_id": new_room_id, "conflicts": len(active_conflicts)},
                )

        booking.CheckIn = new_check_in
        booking.CheckOut = new_check_out
        booking.RoomId = new_room_id
        if data.notes is not None:
            booking.Notes = data.notes

        return BookingDTO.model_validate(booking)

    def search_reservations(self, query: str, limit: int = 20) -> list[BookingDTO]:
        """Search reservations by booking reference, customer/guest ID, phone, or guest name."""
        cleaned = query.strip()
        if not cleaned:
            return []

        # 1. Exact booking ref match
        by_ref = self._booking_repo.get_by_ref(cleaned)
        if by_ref is not None:
            return [BookingDTO.model_validate(by_ref)]

        # 2. Match numeric IDs such as "5", "#5", "Guest #5", or "Customer #5"
        import re

        id_match = re.fullmatch(r"(?:guest|customer|id)?\s*#?(\d+)", cleaned, flags=re.IGNORECASE)
        if id_match:
            cid = int(id_match.group(1))
            by_customer = self._booking_repo.list_by_customer(cid, limit=limit)
            if by_customer:
                return [BookingDTO.model_validate(b) for b in by_customer]

        # 3. Match customer by phone or name, then collect their bookings
        matched_customers = []
        by_phone = self._customer_repo.get_by_phone(cleaned)
        if by_phone is not None:
            matched_customers.append(by_phone)
        else:
            matched_customers.extend(self._customer_repo.search_by_name(cleaned, limit=10))

        results: list[BookingDTO] = []
        seen_ids: set[int] = set()
        for customer in matched_customers:
            for b in self._booking_repo.list_by_customer(customer.CustomerId, limit=limit):
                if b.BookingId not in seen_ids:
                    seen_ids.add(b.BookingId)
                    results.append(BookingDTO.model_validate(b))
                    if len(results) >= limit:
                        return results
        return results

    def list_checked_in_bookings(self, limit: int = 100) -> Sequence[BookingDTO]:
        """Return all currently checked-in bookings."""
        bookings = self._booking_repo.list_by_status(BookingStatus.CHECKED_IN, limit=limit)
        return [BookingDTO.model_validate(b) for b in bookings]

    def get_guest_stay_summary(self, customer_id: int) -> dict[str, object]:
        """Return booking counts and previous completed stays for a guest."""
        customer = self._customer_repo.get_by_id(customer_id)
        if customer is None:
            raise CustomerNotFoundError(
                message=f"Customer with ID {customer_id} does not exist",
                details={"customer_id": customer_id},
            )
        bookings = self._booking_repo.list_by_customer(customer_id, limit=200)
        return {
            "customer_id": customer_id,
            "full_name": customer.FullName,
            "total_bookings": len(bookings),
            "previous_completed_stays": sum(
                1 for b in bookings if b.Status == BookingStatus.CHECKED_OUT
            ),
            "active_bookings": sum(1 for b in bookings if b.Status.is_active),
            "cancelled_bookings": sum(
                1 for b in bookings if b.Status == BookingStatus.CANCELLED
            ),
        }
