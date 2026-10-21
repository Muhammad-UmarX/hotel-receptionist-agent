"""
app/db/models/customer.py
─────────────────────────
ORM model mapping to the CUSTOMER table in hotel_hk.

Table layout (as defined in 00_schema.sql):
  CustomerId BIGINT UNSIGNED PK AUTO_INCREMENT
  FullName   VARCHAR(120) NOT NULL
  Phone      VARCHAR(30)  NOT NULL  UNIQUE
  Email      VARCHAR(120) NULL
  Created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
"""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import BigInteger, String, TIMESTAMP, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.models.base import Base

if TYPE_CHECKING:
    from app.db.models.booking import Booking


class Customer(Base):
    __tablename__ = "CUSTOMER"

    CustomerId: Mapped[int] = mapped_column(
        "CustomerId", BigInteger, primary_key=True, autoincrement=True
    )
    FullName: Mapped[str] = mapped_column("FullName", String(120), nullable=False)
    Phone: Mapped[str] = mapped_column(
        "Phone", String(30), nullable=False, unique=True, index=True
    )
    Email: Mapped[Optional[str]] = mapped_column("Email", String(120), nullable=True)
    Created_at: Mapped[datetime] = mapped_column(
        "Created_at",
        TIMESTAMP,
        nullable=False,
        server_default=func.current_timestamp(),
    )

    # Relationships
    bookings: Mapped[list["Booking"]] = relationship(
        "Booking", back_populates="customer", lazy="select"
    )

    def __repr__(self) -> str:
        return f"<Customer id={self.CustomerId} name={self.FullName!r} phone={self.Phone!r}>"
