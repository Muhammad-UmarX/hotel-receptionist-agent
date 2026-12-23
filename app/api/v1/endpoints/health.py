"""
app/api/v1/endpoints/health.py
──────────────────────────────
Liveness and readiness health checks.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.core.config import get_settings
from app.schemas.api import HealthResponseDTO, ReadinessResponseDTO

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponseDTO,
    status_code=status.HTTP_200_OK,
    summary="Liveness check",
    description="Check whether the application process is running.",
)
def liveness() -> HealthResponseDTO:
    settings = get_settings()
    return HealthResponseDTO(
        status="ok",
        app_name=settings.app_name,
        app_env=settings.app_env,
        version="0.1.0",
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponseDTO,
    status_code=status.HTTP_200_OK,
    summary="Readiness probe",
    description="Check whether database connectivity and critical subsystems are healthy.",
)
def readiness(session: Session = Depends(get_db_session)) -> ReadinessResponseDTO:
    # Execute a lightweight ping query
    session.execute(text("SELECT 1"))
    return ReadinessResponseDTO(status="ready", database="connected")
