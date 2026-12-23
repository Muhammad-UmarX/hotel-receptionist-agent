"""
app/schemas/api.py
──────────────────
Standard envelopes and auth models for FastAPI endpoints.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field, field_validator

from app.domain.enums import ActorRole

T = TypeVar("T")


class ErrorDetail(BaseModel):
    """Structured error payload compliant with clean API standards."""

    error_code: str = Field(description="Machine-readable unique error code.")
    message: str = Field(description="Human-readable safe explanation of the error.")
    details: dict[str, Any] = Field(
        default_factory=dict,
        description="Structured key-value context concerning the failure.",
    )


class APIResponse(BaseModel, Generic[T]):
    """Standard unified response envelope for all REST API endpoints."""

    success: bool = Field(description="True if request succeeded, False otherwise.")
    data: T | None = Field(default=None, description="Response payload when successful.")
    error: ErrorDetail | None = Field(default=None, description="Error detail if unsuccessful.")
    timestamp: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(),
        description="ISO-8601 UTC timestamp of response generation.",
    )


class TokenRequestDTO(BaseModel):
    """Request payload to issue a signed JWT access token for testing or client auth."""

    actor_id: str = Field(
        ...,
        min_length=1,
        max_length=100,
        description="Unique identifier for the principal (e.g. 'guest_101', 'staff_4').",
        examples=["guest_101"],
    )
    role: ActorRole = Field(
        default=ActorRole.GUEST,
        description="Role assigned to this token: GUEST, RECEPTIONIST, MANAGER, SYSTEM.",
        examples=[ActorRole.GUEST],
    )

    @field_validator("role", mode="before")
    @classmethod
    def _normalize_role(cls, v: Any) -> Any:
        if isinstance(v, str):
            v_lower = v.lower()
            try:
                return ActorRole(v_lower)
            except ValueError:
                pass
        return v

    name: str = Field(default="", max_length=150, description="Display name for the actor.")
    customer_id: int | None = Field(
        default=None,
        description="Database CustomerId for guest actors.",
        examples=[1],
    )
    staff_id: int | None = Field(
        default=None,
        description="Database StaffId for staff/manager actors.",
        examples=[None],
    )
    expires_in_minutes: int | None = Field(
        default=None,
        ge=1,
        le=10080,
        description="Custom expiration window in minutes (defaults to configured TTL).",
    )


class TokenResponseDTO(BaseModel):
    """Response containing signed JWT access token."""

    access_token: str = Field(description="Signed JWT access token.")
    token_type: str = Field(default="Bearer", description="HTTP authorization scheme.")
    expires_in_minutes: int = Field(description="Lifetime of the token in minutes.")
    role: ActorRole = Field(description="Actor role embedded in token claims.")
    actor_id: str = Field(description="Principal ID embedded in the token.")


class HealthResponseDTO(BaseModel):
    """Liveness check status."""

    status: str = Field(default="ok")
    app_name: str
    app_env: str
    version: str = "0.1.0"
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class ReadinessResponseDTO(BaseModel):
    """Readiness probe evaluating operational dependencies."""

    status: str = Field(default="ready")
    database: str = Field(default="connected")
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
