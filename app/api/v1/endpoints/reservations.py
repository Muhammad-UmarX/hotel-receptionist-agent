"""
app/api/v1/endpoints/reservations.py
────────────────────────────────────
Reservation lifecycle endpoints: creation, lookups, listing, and cancellation.
Enforces guest ownership and staff administrative authorization.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Query, status

from app.agent.tools import HotelServices
from app.api.dependencies import get_actor, get_services
from app.core.exceptions import AuthorizationError
from app.core.security import Actor
from app.domain.enums import BookingStatus
from app.schemas.api import APIResponse
from app.schemas.booking import (
    BookingCancellationDTO,
    BookingCreateDTO,
    BookingDTO,
)

router = APIRouter(prefix="/reservations", tags=["Reservations"])


@router.post(
    "",
    response_model=APIResponse[BookingDTO],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new reservation",
    description="Reserve a room with atomic transactional safety and idempotency support.",
)
def create_reservation(
    payload: BookingCreateDTO,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: Actor = Depends(get_actor),
    services: HotelServices = Depends(get_services),
) -> APIResponse[BookingDTO]:
    # If guest actor, ensure they only book for their own customer_id
    if actor.is_guest and actor.customer_id is not None:
        if payload.customer_id != actor.customer_id:
            raise AuthorizationError(
                message="Guests can only create reservations under their own customer account.",
                details={
                    "actor_customer_id": actor.customer_id,
                    "requested_customer_id": payload.customer_id,
                },
            )

    # Attach idempotency key if passed as header
    if idempotency_key and not payload.idempotency_key:
        payload = payload.model_copy(update={"idempotency_key": idempotency_key})

    booking = services.reservations.create_reservation(payload)
    return APIResponse(success=True, data=booking)


@router.get(
    "/{booking_id_or_ref}",
    response_model=APIResponse[BookingDTO],
    status_code=status.HTTP_200_OK,
    summary="Retrieve reservation by ID or reference",
    description="Look up a booking. Guests may only access their own reservations.",
)
def get_reservation(
    booking_id_or_ref: str,
    actor: Actor = Depends(get_actor),
    services: HotelServices = Depends(get_services),
) -> APIResponse[BookingDTO]:
    if booking_id_or_ref.isdigit():
        booking = services.reservations.get_reservation(int(booking_id_or_ref))
    else:
        booking = services.reservations.get_reservation_by_ref(booking_id_or_ref)

    # Enforce ownership
    if not actor.owns_booking(booking.customer_id):
        raise AuthorizationError(
            message="You do not have permission to view this reservation.",
            details={"booking_id": booking.booking_id},
        )

    return APIResponse(success=True, data=booking)


@router.get(
    "",
    response_model=APIResponse[list[BookingDTO]],
    status_code=status.HTTP_200_OK,
    summary="List reservations",
    description="List reservations. Guests see only their own; staff can filter by customer or status.",
)
def list_reservations(
    customer_id: int | None = Query(
        default=None, description="Filter by customer ID (staff only)."
    ),
    status: BookingStatus | None = Query(default=None, description="Filter by booking status."),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
    actor: Actor = Depends(get_actor),
    services: HotelServices = Depends(get_services),
) -> APIResponse[list[BookingDTO]]:
    target_customer_id = customer_id
    if actor.is_guest:
        target_customer_id = actor.customer_id

    bookings = services.reservations.list_reservations(
        customer_id=target_customer_id,
        status=status,
        offset=offset,
        limit=limit,
    )
    return APIResponse(success=True, data=list(bookings))


@router.post(
    "/{booking_id}/cancel",
    response_model=APIResponse[BookingCancellationDTO],
    status_code=status.HTTP_200_OK,
    summary="Cancel reservation",
    description="Cancel a reservation and compute any cancellation fees.",
)
def cancel_reservation(
    booking_id: int,
    reason: str | None = Query(default=None, description="Reason for cancellation."),
    actor: Actor = Depends(get_actor),
    services: HotelServices = Depends(get_services),
) -> APIResponse[BookingCancellationDTO]:
    # Check ownership first
    booking = services.reservations.get_reservation(booking_id)
    if not actor.owns_booking(booking.customer_id):
        raise AuthorizationError(
            message="You do not have permission to cancel this reservation.",
            details={"booking_id": booking_id},
        )

    cancellation = services.reservations.cancel_reservation(booking_id=booking_id, reason=reason)
    return APIResponse(success=True, data=cancellation)
