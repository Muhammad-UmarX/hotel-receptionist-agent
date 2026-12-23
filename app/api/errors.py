"""
app/api/errors.py
─────────────────
Centralized error handling for the FastAPI application.
Translates domain exceptions (HotelAgentError hierarchy) and validation failures
into consistent, structured JSON API responses with appropriate HTTP status codes.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import (
    ApprovalAlreadyProcessedError,
    ApprovalExpiredError,
    ApprovalRequiredError,
    AuthenticationError,
    AuthorizationError,
    BusinessRuleViolation,
    ConflictError,
    HotelAgentError,
    IdempotentDuplicateError,
    NotFoundError,
    OptimisticLockError,
    OverlapConflictError,
    ValidationError,
)

logger = logging.getLogger("app.api.errors")


def create_error_response(
    status_code: int,
    error_code: str,
    message: str,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Helper to return standardized error payload."""
    payload = {
        "success": False,
        "data": None,
        "error": {
            "error_code": error_code,
            "message": message,
            "details": details or {},
        },
    }
    return JSONResponse(status_code=status_code, content=payload, headers=headers)


async def hotel_agent_error_handler(request: Request, exc: HotelAgentError) -> JSONResponse:
    """
    Map domain exceptions to specific HTTP status codes based on exception type.
    """
    correlation_id = getattr(request.state, "correlation_id", "unknown")

    # 1. Authentication
    if isinstance(exc, AuthenticationError):
        logger.warning(
            "Authentication failed: %s (code=%s, correlation_id=%s)",
            exc.message,
            exc.error_code,
            correlation_id,
        )
        return create_error_response(
            status_code=status.HTTP_401_UNAUTHORIZED,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 2. Authorization
    if isinstance(exc, AuthorizationError):
        logger.warning(
            "Authorization denied: %s (code=%s, correlation_id=%s)",
            exc.message,
            exc.error_code,
            correlation_id,
        )
        return create_error_response(
            status_code=status.HTTP_403_FORBIDDEN,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    # 3. Not Found
    if isinstance(exc, NotFoundError):
        return create_error_response(
            status_code=status.HTTP_404_NOT_FOUND,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    # 4. Conflicts & Concurrency
    if isinstance(
        exc, (ConflictError, OverlapConflictError, OptimisticLockError, IdempotentDuplicateError)
    ):
        return create_error_response(
            status_code=status.HTTP_409_CONFLICT,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    # 5. Validation Errors
    if isinstance(exc, ValidationError):
        return create_error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    # 6. Business Rule Violations & Workflow Errors
    if isinstance(
        exc,
        (
            BusinessRuleViolation,
            ApprovalRequiredError,
            ApprovalExpiredError,
            ApprovalAlreadyProcessedError,
        ),
    ):
        return create_error_response(
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code=exc.error_code,
            message=exc.message,
            details=exc.details,
        )

    # Fallback for general HotelAgentError
    logger.error(
        "Unhandled domain error: %s (code=%s, correlation_id=%s)",
        exc.message,
        exc.error_code,
        correlation_id,
    )
    return create_error_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        error_code=exc.error_code,
        message=exc.message,
        details=exc.details,
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Handle FastAPI/Pydantic request body/parameter validation errors."""
    errors: list[dict[str, Any]] = []
    for err in exc.errors():
        field_path = " -> ".join(str(loc) for loc in err.get("loc", []))
        errors.append(
            {
                "field": field_path,
                "message": err.get("msg", "Invalid value"),
                "type": err.get("type", "value_error"),
            }
        )

    return create_error_response(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        error_code="REQUEST_VALIDATION_ERROR",
        message="Request parameters or body failed schema validation.",
        details={"validation_errors": errors},
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Handle standard Starlette/FastAPI HTTPExceptions."""
    code = f"HTTP_{exc.status_code}"
    message = str(exc.detail) if exc.detail else "An HTTP error occurred."
    return create_error_response(
        status_code=exc.status_code,
        error_code=code,
        message=message,
        headers=getattr(exc, "headers", None),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all handler for unexpected internal server errors."""
    correlation_id = getattr(request.state, "correlation_id", "unknown")
    logger.exception(
        "Unhandled server exception occurred: %s (correlation_id=%s)", str(exc), correlation_id
    )

    return create_error_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        error_code="INTERNAL_SERVER_ERROR",
        message="An unexpected server error occurred. Please contact front desk support.",
        details={"correlation_id": correlation_id},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register all centralized exception handlers with the FastAPI application."""
    app.add_exception_handler(HotelAgentError, hotel_agent_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_exception_handler)
