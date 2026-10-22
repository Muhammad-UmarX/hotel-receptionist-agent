"""
app/core/security.py
─────────────────────
Authentication and authorization for the hotel receptionist agent.

Design:
  - JWT tokens carry actor identity (role, optional customer_id, optional staff_id).
  - In production, tokens are verified with the configured secret key.
  - In development (DEV_AUTH_ENABLED=true), the X-Dev-Actor header is accepted
    as a shortcut: "guest:<customer_id>", "receptionist:<staff_id>", "manager:<staff_id>".
    This MUST be disabled before production deployment.
  - Authorization checks (ownership, role) happen in the service layer, not only
    in prompts or route docstrings.
  - Passwords are never stored or logged by this module.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import jwt
from fastapi import Header, HTTPException, Request, status

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.domain.enums import ActorRole

_settings = get_settings()


# ─────────────────────────────────────────────────────────────────────────────
# Actor model — the trusted identity carried through the request
# ─────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Actor:
    """
    Represents the authenticated principal making a request.
    Constructed from a verified JWT or (in dev mode) from a header.

    Fields:
        actor_id:    Unique string identifier for this actor (sub claim in JWT).
        name:        Display name (optional).
        role:        Application role determining permissions.
        customer_id: Set for GUEST actors; links to CUSTOMER.CustomerId.
        staff_id:    Set for RECEPTIONIST/MANAGER actors; links to STAFF.StaffId.
        raw_claims:  Full JWT claims (for debugging, never logged in production).
    """
    actor_id: str
    role: ActorRole
    name: str = ""
    customer_id: int | None = None
    staff_id: int | None = None
    raw_claims: dict[str, Any] = field(default_factory=dict, compare=False, hash=False)

    @property
    def is_guest(self) -> bool:
        return self.role == ActorRole.GUEST

    @property
    def is_staff(self) -> bool:
        return self.role.is_staff

    @property
    def is_manager_or_above(self) -> bool:
        return self.role.is_manager_or_above

    def owns_booking(self, booking_customer_id: int) -> bool:
        """Returns True if this guest actor owns the booking."""
        if self.role == ActorRole.GUEST:
            return self.customer_id == booking_customer_id
        return self.is_staff  # Staff can access any booking

    def can_access_customer(self, customer_id: int) -> bool:
        """Returns True if this actor may view/modify the given customer's data."""
        if self.role == ActorRole.GUEST:
            return self.customer_id == customer_id
        return self.is_staff


# ─────────────────────────────────────────────────────────────────────────────
# JWT helpers
# ─────────────────────────────────────────────────────────────────────────────

def create_access_token(
    actor_id: str,
    role: ActorRole,
    name: str = "",
    customer_id: int | None = None,
    staff_id: int | None = None,
    expires_in_minutes: int | None = None,
) -> str:
    """
    Create a signed JWT access token for the given actor.

    Args:
        actor_id:    Unique identifier (e.g., customer or staff primary key as str).
        role:        ActorRole for authorization decisions.
        name:        Display name included in the token.
        customer_id: Set for guest tokens.
        staff_id:    Set for staff tokens.
        expires_in_minutes: Override the default expiry from settings.

    Returns:
        Signed JWT string.
    """
    settings = get_settings()
    expiry = expires_in_minutes or settings.jwt_access_token_expire_minutes
    now = int(time.time())
    claims: dict[str, Any] = {
        "sub": actor_id,
        "role": role.value,
        "name": name,
        "iat": now,
        "exp": now + expiry * 60,
    }
    if customer_id is not None:
        claims["customer_id"] = customer_id
    if staff_id is not None:
        claims["staff_id"] = staff_id

    return jwt.encode(claims, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def verify_token(token: str) -> Actor:
    """
    Decode and verify a JWT token.

    Raises:
        AuthenticationError: If the token is missing, expired, or invalid.
    """
    settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError:
        raise AuthenticationError(message="Token has expired", error_code="TOKEN_EXPIRED")
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError(
            message="Invalid authentication token",
            error_code="INVALID_TOKEN",
            details={"reason": str(exc)},
        )

    try:
        role = ActorRole(claims["role"])
    except (KeyError, ValueError):
        raise AuthenticationError(
            message="Token has an invalid role", error_code="INVALID_TOKEN_ROLE"
        )

    return Actor(
        actor_id=claims["sub"],
        role=role,
        name=claims.get("name", ""),
        customer_id=claims.get("customer_id"),
        staff_id=claims.get("staff_id"),
        raw_claims=claims,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Development-mode actor parsing (X-Dev-Actor header)
# ─────────────────────────────────────────────────────────────────────────────

def _parse_dev_actor(header_value: str) -> Actor:
    """
    Parse an X-Dev-Actor header value in format: "<role>[:<id>]".
    Examples:
        "guest:42"       → GUEST with customer_id=42
        "receptionist:7" → RECEPTIONIST with staff_id=7
        "manager"        → MANAGER with no specific ID

    Raises:
        AuthenticationError: If the format is invalid.
    """
    parts = header_value.strip().split(":", 1)
    role_str = parts[0].lower()

    try:
        role = ActorRole(role_str)
    except ValueError:
        raise AuthenticationError(
            message=f"Invalid dev actor role: {role_str}",
            error_code="DEV_INVALID_ROLE",
        )

    entity_id = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
    customer_id = entity_id if role == ActorRole.GUEST else None
    staff_id = entity_id if role != ActorRole.GUEST else None

    return Actor(
        actor_id=f"dev_{role_str}_{entity_id or 0}",
        role=role,
        name=f"Dev {role_str.title()}",
        customer_id=customer_id,
        staff_id=staff_id,
    )


# ─────────────────────────────────────────────────────────────────────────────
# FastAPI dependency
# ─────────────────────────────────────────────────────────────────────────────

async def get_current_actor(
    request: Request,
    authorization: str | None = Header(default=None),
    x_dev_actor: str | None = Header(default=None),
) -> Actor:
    """
    FastAPI dependency that extracts and validates the current actor.

    Authentication order:
      1. Bearer JWT in Authorization header (production path).
      2. X-Dev-Actor header (only when DEV_AUTH_ENABLED=true).

    Raises:
        HTTPException 401: If no valid credentials are provided.
        HTTPException 500: If DEV_AUTH_ENABLED is true in production.
    """
    settings = get_settings()

    # Safety guard: refuse to serve if dev auth slipped into production
    if settings.is_production and settings.dev_auth_enabled:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server misconfiguration: DEV_AUTH_ENABLED must be false in production.",
        )

    # Try JWT first
    if authorization:
        if not authorization.startswith("Bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authorization header must use Bearer scheme",
            )
        token = authorization.removeprefix("Bearer ").strip()
        try:
            return verify_token(token)
        except AuthenticationError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=exc.message,
                headers={"WWW-Authenticate": "Bearer"},
            )

    # Dev-mode fallback
    if settings.dev_auth_enabled and x_dev_actor:
        try:
            return _parse_dev_actor(x_dev_actor)
        except AuthenticationError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=exc.message,
            )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_staff_actor(actor: Actor | None = None) -> Actor:
    """
    Dependency that ensures the actor has staff-level access.
    Chain after get_current_actor.
    """
    # This is used via Depends chaining — see api/dependencies.py
    raise NotImplementedError("Use require_staff() from api/dependencies.py")


def require_role(*roles: ActorRole):
    """
    Returns a FastAPI dependency that raises 403 if the actor's role
    is not in the allowed list.

    Usage:
        @router.get("/staff-only", dependencies=[Depends(require_role(ActorRole.RECEPTIONIST))])
    """
    from fastapi import Depends

    async def _checker(actor: Actor = Depends(get_current_actor)) -> Actor:
        if actor.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )
        return actor

    return _checker
