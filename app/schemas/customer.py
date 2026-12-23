"""
app/schemas/customer.py
───────────────────────
Pydantic schemas and DTOs for guest / customer management.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class CustomerDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    customer_id: int = Field(..., validation_alias="CustomerId", description="Unique customer ID")
    full_name: str = Field(..., validation_alias="FullName", description="Guest full name")
    phone: str = Field(..., validation_alias="Phone", description="Guest primary phone number")
    email: str | None = Field(
        default=None, validation_alias="Email", description="Guest email address"
    )


class CustomerCreateDTO(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=100)
    phone: str = Field(..., min_length=7, max_length=20)
    email: str | None = Field(default=None, max_length=100)


class CustomerUpdateDTO(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=100)
    phone: str | None = Field(default=None, min_length=7, max_length=20)
    email: str | None = Field(default=None, max_length=100)
