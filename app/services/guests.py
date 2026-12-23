"""
app/services/guests.py
──────────────────────
Guest / Customer Management Service.
Handles guest lookup, deduplication by phone number, registration, and profile updates.
Validates contact details against strict domain phone/email rules.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.exceptions import (
    CustomerNotFoundError,
    DuplicateGuestError,
    ValidationError,
)
from app.db.models.customer import Customer
from app.db.repositories.customer import CustomerRepository
from app.domain.rules import validate_email, validate_phone
from app.schemas.customer import CustomerDTO


class GuestService:
    """
    Business service for guest management.
    Ensures unique guest identification by phone number and enforces contact validation.
    """

    def __init__(
        self,
        session: Session,
        customer_repo: CustomerRepository | None = None,
    ) -> None:
        self._session = session
        self._customer_repo = customer_repo or CustomerRepository(session)

    def create_or_get_guest(
        self,
        name: str,
        phone: str,
        email: str | None = None,
    ) -> CustomerDTO:
        """
        Idempotently find an existing guest by phone, or create a new guest profile.
        If the guest exists and new email/name info is supplied, the profile is updated.
        """
        # 1. Domain contact validation (raises ValidationError on malformed phone/email)
        cleaned_phone = phone.strip()
        validate_phone(cleaned_phone)

        cleaned_email: str | None = None
        if email and email.strip():
            cleaned_email = email.strip()
            validate_email(cleaned_email)

        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValidationError(message="Guest full name must not be blank")

        # 2. Check for existing customer by phone
        existing = self._customer_repo.get_by_phone(cleaned_phone)
        if existing is not None:
            updated = False
            if cleaned_email and existing.Email != cleaned_email:
                existing.Email = cleaned_email
                updated = True
            if cleaned_name and existing.FullName != cleaned_name:
                existing.FullName = cleaned_name
                updated = True
            if updated:
                self._session.flush()
            return CustomerDTO.model_validate(existing)

        # 3. Create new customer
        new_customer = Customer(
            FullName=cleaned_name,
            Phone=cleaned_phone,
            Email=cleaned_email,
        )
        self._customer_repo.add(new_customer)
        self._session.flush()
        return CustomerDTO.model_validate(new_customer)

    def get_guest_by_id(self, customer_id: int) -> CustomerDTO:
        """Retrieve guest details by customer ID."""
        customer = self._customer_repo.get_by_id(customer_id)
        if customer is None:
            raise CustomerNotFoundError(message=f"Customer with ID {customer_id} not found")
        return CustomerDTO.model_validate(customer)

    def get_guest_by_phone(self, phone: str) -> CustomerDTO:
        """Retrieve guest details by verified phone number."""
        cleaned_phone = phone.strip()
        validate_phone(cleaned_phone)
        customer = self._customer_repo.get_by_phone(cleaned_phone)
        if customer is None:
            raise CustomerNotFoundError(message=f"Customer with phone '{cleaned_phone}' not found")
        return CustomerDTO.model_validate(customer)

    def search_guests(self, query: str, limit: int = 20) -> list[CustomerDTO]:
        """Search guests by case-insensitive name substring."""
        if not query or not query.strip():
            return []
        customers = self._customer_repo.search_by_name(query.strip(), limit=limit)
        return [CustomerDTO.model_validate(c) for c in customers]

    def update_guest(
        self,
        customer_id: int,
        name: str | None = None,
        phone: str | None = None,
        email: str | None = None,
    ) -> CustomerDTO:
        """Update guest profile fields with validation and collision checks."""
        customer = self._customer_repo.get_by_id(customer_id)
        if customer is None:
            raise CustomerNotFoundError(message=f"Customer with ID {customer_id} not found")

        if phone is not None:
            cleaned_phone = phone.strip()
            validate_phone(cleaned_phone)
            if cleaned_phone != customer.Phone:
                # Ensure no other customer has this phone
                conflict = self._customer_repo.get_by_phone(cleaned_phone)
                if conflict is not None and conflict.CustomerId != customer_id:
                    raise DuplicateGuestError(
                        message=f"A guest with phone '{cleaned_phone}' already exists",
                    )
                customer.Phone = cleaned_phone

        if email is not None:
            if email.strip():
                cleaned_email = email.strip()
                validate_email(cleaned_email)
                customer.Email = cleaned_email
            else:
                customer.Email = None

        if name is not None:
            cleaned_name = name.strip()
            if not cleaned_name:
                raise ValidationError(message="Guest full name must not be blank")
            customer.FullName = cleaned_name

        self._session.flush()
        return CustomerDTO.model_validate(customer)
