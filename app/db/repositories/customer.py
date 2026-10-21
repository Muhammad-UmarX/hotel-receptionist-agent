"""
app/db/repositories/customer.py
───────────────────────────────
Customer repository — data-access layer for CUSTOMER table.
"""
from __future__ import annotations

from typing import Sequence

from sqlalchemy import select

from app.db.models.customer import Customer
from app.db.repositories.base import BaseRepository


class CustomerRepository(BaseRepository[Customer]):
    model_class = Customer

    def get_by_phone(self, phone: str) -> Customer | None:
        """Find a customer by their unique phone number."""
        stmt = select(Customer).where(Customer.Phone == phone)
        return self._session.scalars(stmt).first()

    def get_by_email(self, email: str) -> Customer | None:
        """Find a customer by email address."""
        stmt = select(Customer).where(Customer.Email == email)
        return self._session.scalars(stmt).first()

    def search_by_name(self, name: str, limit: int = 20) -> Sequence[Customer]:
        """Case-insensitive name search using LIKE."""
        stmt = (
            select(Customer)
            .where(Customer.FullName.ilike(f"%{name}%"))
            .limit(limit)
        )
        return self._session.scalars(stmt).all()
