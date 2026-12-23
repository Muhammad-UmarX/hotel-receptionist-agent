"""
app/api/v1/endpoints/auth.py
────────────────────────────
Authentication and token management endpoints.
"""

from __future__ import annotations

from fastapi import APIRouter, status

from app.core.config import get_settings
from app.core.security import create_access_token
from app.schemas.api import APIResponse, TokenRequestDTO, TokenResponseDTO

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/token",
    response_model=APIResponse[TokenResponseDTO],
    status_code=status.HTTP_200_OK,
    summary="Issue JWT access token",
    description="Generate a signed JWT token carrying actor identity and role for authorization.",
)
def issue_token(request: TokenRequestDTO) -> APIResponse[TokenResponseDTO]:
    settings = get_settings()
    token = create_access_token(
        actor_id=request.actor_id,
        role=request.role,
        name=request.name,
        customer_id=request.customer_id,
        staff_id=request.staff_id,
        expires_in_minutes=request.expires_in_minutes,
    )
    expires_minutes = request.expires_in_minutes or settings.jwt_access_token_expire_minutes

    payload = TokenResponseDTO(
        access_token=token,
        token_type="Bearer",
        expires_in_minutes=expires_minutes,
        role=request.role,
        actor_id=request.actor_id,
    )
    return APIResponse(success=True, data=payload)
