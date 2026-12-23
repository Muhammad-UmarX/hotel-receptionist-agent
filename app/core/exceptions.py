"""
app/core/exceptions.py
──────────────────────
Centralized exception hierarchy for the hotel receptionist agent.

Design rules:
  - Every domain/business failure has a dedicated exception type.
  - Every exception carries a stable, machine-readable error_code string.
  - HTTP mapping lives in the API error handler, NOT here.
  - Never swallow exceptions silently — wrap and re-raise with context.
  - Separate expected business failures from unexpected infrastructure errors.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# ─────────────────────────────────────────────────────────────────────────────
# Base
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class HotelAgentError(Exception):
    """
    Base exception for all application-level errors.

    Attributes:
        message:    Human-readable, API-safe description (no internals).
        error_code: Stable machine-readable code for clients and logging.
        details:    Optional structured context (never include credentials).
    """

    message: str
    error_code: str = "INTERNAL_ERROR"
    details: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        return f"[{self.error_code}] {self.message}"

    def __post_init__(self) -> None:
        # Initialize the Exception base class with the message
        super().__init__(self.message)


# ─────────────────────────────────────────────────────────────────────────────
# Authentication & Authorization
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class AuthenticationError(HotelAgentError):
    """Raised when identity cannot be verified (missing/invalid token)."""

    message: str = "Authentication required"
    error_code: str = "AUTHENTICATION_REQUIRED"


@dataclass
class AuthorizationError(HotelAgentError):
    """Raised when an authenticated actor lacks permission for an operation."""

    message: str = "You are not authorized to perform this action"
    error_code: str = "AUTHORIZATION_DENIED"


# ─────────────────────────────────────────────────────────────────────────────
# Resource / Lookup Errors
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class NotFoundError(HotelAgentError):
    """Raised when a requested record does not exist."""

    message: str = "Resource not found"
    error_code: str = "NOT_FOUND"


@dataclass
class CustomerNotFoundError(NotFoundError):
    message: str = "Customer not found"
    error_code: str = "CUSTOMER_NOT_FOUND"


@dataclass
class RoomNotFoundError(NotFoundError):
    message: str = "Room not found"
    error_code: str = "ROOM_NOT_FOUND"


@dataclass
class BookingNotFoundError(NotFoundError):
    message: str = "Booking not found"
    error_code: str = "BOOKING_NOT_FOUND"


@dataclass
class StaffNotFoundError(NotFoundError):
    message: str = "Staff member not found"
    error_code: str = "STAFF_NOT_FOUND"


@dataclass
class TaskNotFoundError(NotFoundError):
    message: str = "Cleaning task not found"
    error_code: str = "TASK_NOT_FOUND"


@dataclass
class MaintenanceRequestNotFoundError(NotFoundError):
    message: str = "Maintenance request not found"
    error_code: str = "MAINTENANCE_REQUEST_NOT_FOUND"


# ─────────────────────────────────────────────────────────────────────────────
# Input Validation Errors
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class ValidationError(HotelAgentError):
    """Raised when input fails business-level validation (distinct from Pydantic schema errors)."""

    message: str = "Validation failed"
    error_code: str = "VALIDATION_ERROR"


@dataclass
class InvalidDateRangeError(ValidationError):
    message: str = "Check-in date must be before check-out date"
    error_code: str = "INVALID_DATE_RANGE"


@dataclass
class PastDateError(ValidationError):
    message: str = "Booking dates cannot be in the past"
    error_code: str = "PAST_DATE_ERROR"


@dataclass
class OccupancyExceededError(ValidationError):
    message: str = "Guest count exceeds room capacity"
    error_code: str = "OCCUPANCY_EXCEEDED"


@dataclass
class MissingRequiredFieldError(ValidationError):
    message: str = "Required information is missing"
    error_code: str = "MISSING_REQUIRED_FIELD"


# ─────────────────────────────────────────────────────────────────────────────
# Business Rule Violations
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class BusinessRuleViolation(HotelAgentError):
    """Raised when an operation violates an explicit business policy."""

    message: str = "Operation violates a business rule"
    error_code: str = "BUSINESS_RULE_VIOLATION"


@dataclass
class RoomNotAvailableError(BusinessRuleViolation):
    """Raised when a room cannot be booked for the requested dates."""

    message: str = "Room is not available for the selected dates"
    error_code: str = "ROOM_NOT_AVAILABLE"


@dataclass
class RoomNotBookableError(BusinessRuleViolation):
    """Raised when a room's physical status prevents booking (dirty, maintenance)."""

    message: str = "Room cannot be booked in its current status"
    error_code: str = "ROOM_NOT_BOOKABLE"


@dataclass
class InvalidStatusTransitionError(BusinessRuleViolation):
    """Raised when an attempt is made to move to a disallowed status."""

    message: str = "Invalid status transition"
    error_code: str = "INVALID_STATUS_TRANSITION"


@dataclass
class CheckinNotEligibleError(BusinessRuleViolation):
    message: str = "Booking is not eligible for check-in"
    error_code: str = "CHECKIN_NOT_ELIGIBLE"


@dataclass
class CheckoutNotEligibleError(BusinessRuleViolation):
    message: str = "Booking is not eligible for check-out"
    error_code: str = "CHECKOUT_NOT_ELIGIBLE"


@dataclass
class CancellationNotAllowedError(BusinessRuleViolation):
    message: str = "Booking cannot be cancelled"
    error_code: str = "CANCELLATION_NOT_ALLOWED"


@dataclass
class DuplicateGuestError(BusinessRuleViolation):
    """Raised when a duplicate guest profile is detected."""

    message: str = "A guest with this phone number already exists"
    error_code: str = "DUPLICATE_GUEST"


# ─────────────────────────────────────────────────────────────────────────────
# Concurrency & Idempotency
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class ConflictError(HotelAgentError):
    """Raised when a concurrent modification conflict is detected."""

    message: str = "A conflicting operation has already been committed"
    error_code: str = "CONFLICT"


@dataclass
class OverlapConflictError(ConflictError):
    """Raised when a booking overlaps with an existing active booking."""

    message: str = "This room is already booked for the selected dates"
    error_code: str = "BOOKING_OVERLAP"


@dataclass
class IdempotentDuplicateError(ConflictError):
    """
    Raised when an idempotency key is re-used for a different request.
    The existing record is returned in details['existing_id'].
    """

    message: str = "A request with this idempotency key already exists"
    error_code: str = "IDEMPOTENT_DUPLICATE"


@dataclass
class OptimisticLockError(ConflictError):
    """Raised when a stale version is detected during an update."""

    message: str = "The record was modified by another request; please retry"
    error_code: str = "OPTIMISTIC_LOCK_FAILURE"


# ─────────────────────────────────────────────────────────────────────────────
# Approval / Workflow
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class ApprovalRequiredError(HotelAgentError):
    """Raised when an operation requires human confirmation before executing."""

    message: str = "This operation requires approval"
    error_code: str = "APPROVAL_REQUIRED"


@dataclass
class ApprovalExpiredError(HotelAgentError):
    """Raised when an approval token has expired before use."""

    message: str = "The approval request has expired"
    error_code: str = "APPROVAL_EXPIRED"


@dataclass
class ApprovalAlreadyProcessedError(HotelAgentError):
    """Raised when an approval was already approved, rejected, or executed."""

    message: str = "This approval has already been processed"
    error_code: str = "APPROVAL_ALREADY_PROCESSED"


# ─────────────────────────────────────────────────────────────────────────────
# Infrastructure / External
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class DatabaseError(HotelAgentError):
    """Raised when a database operation fails unexpectedly."""

    message: str = "A database error occurred"
    error_code: str = "DATABASE_ERROR"


@dataclass
class DatabaseUnavailableError(DatabaseError):
    message: str = "The database is temporarily unavailable"
    error_code: str = "DATABASE_UNAVAILABLE"


@dataclass
class ExternalServiceError(HotelAgentError):
    """Raised when a call to an external service (e.g., LLM API) fails."""

    message: str = "An external service is unavailable"
    error_code: str = "EXTERNAL_SERVICE_ERROR"


@dataclass
class AgentError(HotelAgentError):
    """Raised for agent-level failures (tool loop, max steps, etc.)."""

    message: str = "The agent encountered an error"
    error_code: str = "AGENT_ERROR"


@dataclass
class MaxStepsExceededError(AgentError):
    message: str = "The agent exceeded the maximum number of steps"
    error_code: str = "MAX_STEPS_EXCEEDED"
